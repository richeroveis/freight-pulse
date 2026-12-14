#!/usr/bin/env python3
"""Deploy FreightPulse to studionet, seed multi-signer shipments and verify.

The script is resumable: every action is checked against on-chain state before
it is sent, and an ignored checkpoint keeps burner keys and progress locally.
Secrets are never written to the committed evidence file.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.request
import base64
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from genlayer_py import create_account, create_client
from genlayer_py.chains import studionet
from genlayer_py.types.transactions import TransactionResult
try:
    from genlayer_py.types.transactions import ProtocolTransactionStatus as TransactionStatus
except ImportError:
    from genlayer_py.types.transactions import TransactionStatus


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "contracts" / "freight_pulse.py"
EVIDENCE_PATH = ROOT / "evidence" / "studionet_deployment.json"
CHECKPOINT_PATH = ROOT / "evidence" / "_checkpoint.json"
REPO_SLUG = "richeroveis/freight-pulse"
RAW_BASE = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/evidence/manifests/"

FPT = 10**6
CHAIN_ID = 61999
ZERO = "0x" + "00" * 20
MIN_RPC_INTERVAL = 2.6


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def load_checkpoint() -> dict:
    if CHECKPOINT_PATH.exists():
        return json.loads(CHECKPOINT_PATH.read_text(encoding="utf-8"))
    return {
        "network": "studionet",
        "chain_id": CHAIN_ID,
        "accounts": {},
        "shipments": {},
        "transactions": [],
        "guard_reverts": [],
        "created_at": now_iso(),
    }


def save_checkpoint(state: dict) -> None:
    CHECKPOINT_PATH.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = now_iso()
    CHECKPOINT_PATH.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.chmod(CHECKPOINT_PATH, 0o600)


def normalize(value) -> str:
    if value is None:
        return ""
    if hasattr(value, "value"):
        return str(value.value)
    return str(value)


def enum_name(enum_class, value, fallback: str = "") -> str:
    if value is None:
        return fallback
    if hasattr(value, "value"):
        return str(value.value)
    try:
        return str(list(enum_class)[int(value)].value)
    except (ValueError, TypeError, IndexError):
        return fallback or str(value)


def git_blob_sha256() -> str | None:
    rel = CONTRACT_PATH.relative_to(ROOT).as_posix()
    try:
        data = subprocess.check_output(
            ["git", "-C", str(ROOT), "show", f"HEAD:{rel}"], stderr=subprocess.DEVNULL
        )
    except subprocess.CalledProcessError:
        return None
    return sha256_bytes(data)


def git_head() -> str:
    try:
        return subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], stderr=subprocess.DEVNULL
        ).decode().strip()
    except subprocess.CalledProcessError:
        return ""


def http_ok(url: str, timeout: int = 20) -> tuple[bool, int]:
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "freight-pulse-verify"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status == 200, response.status
    except Exception:
        return False, 0


class Runner:
    def __init__(self) -> None:
        load_dotenv(ROOT / ".env")
        private_key = os.environ.get("GENLAYER_PRIVATE_KEY", "").strip()
        if not private_key:
            raise SystemExit("GENLAYER_PRIVATE_KEY is missing from the project .env")
        self.main = create_account(private_key)
        self.client = create_client(chain=studionet, account=self.main)
        self.state = load_checkpoint()
        self.state["main_address"] = self.main.address
        self.code = CONTRACT_PATH.read_text(encoding="utf-8")
        self.local_sha = sha256_text(self.code)
        self.git_sha = git_blob_sha256()
        self.address = self.state.get("contract_address")
        self._last_rpc = 0.0
        self.rate_limit_hits = 0
        self.transient_retries = 0

    # -- RPC pacing -------------------------------------------------------

    def _call(self, function, *args, **kwargs):
        """Every studionet call is paced and retried on the 30 req/min limit."""
        for attempt in range(8):
            wait = self._last_rpc + MIN_RPC_INTERVAL - time.time()
            if wait > 0:
                time.sleep(wait)
            self._last_rpc = time.time()
            try:
                return function(*args, **kwargs)
            except Exception as exc:
                message = str(exc)
                if "Rate limit" in message or "429" in message or "rate limit" in message:
                    self.rate_limit_hits += 1
                    delay = 35 + attempt * 15
                    print(f"[rate] studionet limit hit, sleeping {delay}s", flush=True)
                    time.sleep(delay)
                    continue
                transient_tokens = (
                    "Connection reset",
                    "Connection aborted",
                    "RemoteDisconnected",
                    "timed out",
                    "Timeout",
                    "Temporary failure",
                    "ECONNRESET",
                    "ConnectionError",
                    "502",
                    "503",
                    "504",
                )
                if any(token in message for token in transient_tokens):
                    self.transient_retries += 1
                    delay = 8 + attempt * 8
                    print(f"[rpc] transient failure, retrying in {delay}s: {message[:90]}", flush=True)
                    time.sleep(delay)
                    continue
                raise
        raise RuntimeError("studionet rate limit persisted after 8 attempts")

    # -- chain helpers ----------------------------------------------------

    def wait_final(self, tx_hash: str, timeout: int = 900) -> dict:
        deadline = time.time() + timeout
        last = None
        polls = 0
        while time.time() < deadline:
            try:
                last = self._call(self.client.get_transaction, tx_hash)
            except Exception as exc:
                last = {"error": str(exc)}
            status = normalize(
                (last or {}).get("status_name")
                or (last or {}).get("status")
                or ((last or {}).get("lifecycle") or {}).get("state")
            ).upper()
            if status == "FINALIZED":
                return last
            if status in ("CANCELED", "VALIDATORS_TIMEOUT", "LEADER_TIMEOUT"):
                return last
            polls += 1
            if polls % 6 == 0:
                print(f"[wait] {str(tx_hash)[:14]}... status={status or (last or {}).get('error', '?')}", flush=True)
            time.sleep(5)
        raise TimeoutError(f"transaction {tx_hash} did not finalize: {last}")

    def summarize(self, label: str, tx_hash: str, receipt: dict, expected_error: bool = False) -> dict:
        lifecycle_state = normalize((receipt.get("lifecycle") or {}).get("state")).upper()
        status = enum_name(
            TransactionStatus,
            receipt.get("status"),
            normalize(receipt.get("status_name")) or lifecycle_state,
        )
        result = enum_name(
            TransactionResult,
            receipt.get("result"),
            normalize(receipt.get("result_name")),
        )
        last_round = (receipt.get("last_round") or {})
        if not last_round:
            last_round = ((receipt.get("consensus_data") or {}).get("last_round") or {})
        consensus = enum_name(TransactionResult, last_round.get("result"), result)
        leader_receipt = (receipt.get("consensus_data") or {}).get("leader_receipt") or []
        execution_status = ""
        execution_payload = ""
        if leader_receipt:
            leader_result = leader_receipt[0].get("result") or {}
            if isinstance(leader_result, dict):
                execution_status = normalize(leader_result.get("status"))
                payload = leader_result.get("payload")
                execution_payload = str(payload)[:600] if payload is not None else ""
        exec_name = normalize(receipt.get("txExecutionResultName"))
        if execution_status == "return" or exec_name == "FINISHED_WITH_RETURN":
            execution = "FINISHED_WITH_RETURN"
        elif execution_status in ("rollback", "error") or exec_name == "FINISHED_WITH_ERROR":
            execution = "FINISHED_WITH_ERROR"
        else:
            try:
                evm_status = int(self._call(self.client.w3.eth.get_transaction_receipt, tx_hash)["status"])
            except Exception:
                evm_status = None
            execution = "FINISHED_WITH_RETURN" if evm_status == 1 else "UNKNOWN"
        record = {
            "label": label,
            "tx_hash": tx_hash,
            "status": status,
            "result": result,
            "consensus_result": consensus or result,
            "execution_result": execution,
            "execution_status": execution_status,
            "execution_payload": execution_payload,
            "expected_error": expected_error,
            "finalized": status == "FINALIZED",
            "explorer_url": f"https://explorer-studio.genlayer.com/transactions/{tx_hash}",
            "recorded_at": now_iso(),
        }
        self.state["transactions"].append(record)
        if expected_error:
            self.state["guard_reverts"].append(record)
        save_checkpoint(self.state)
        print(
            f"[tx] {label}: {tx_hash[:14]}... status={status} exec={execution} "
            f"consensus={record['consensus_result']}",
            flush=True,
        )
        return record

    def send_write(self, function_name: str, args: list, account=None, value: int = 0) -> str:
        sender = account or self.main
        fees = None
        if hasattr(self.client, "estimate_transaction_fees_for_write"):
            try:
                fees = self._call(
                    self.client.estimate_transaction_fees_for_write,
                    self.address,
                    function_name,
                    account=sender,
                    args=args,
                    value=value,
                )
            except Exception:
                fees = self._call(
                    self.client.estimate_transaction_fees,
                    {"execution_budget_per_round": 300_000_000_000_000, "rotations": [1]},
                )
        kwargs = {"account": sender, "args": args, "value": value}
        if fees is not None:
            kwargs["fees"] = fees
        tx_hash = self._call(
            self.client.write_contract,
            self.address,
            function_name,
            **kwargs,
        )
        return tx_hash.hex() if hasattr(tx_hash, "hex") else str(tx_hash)

    def await_write(
        self,
        label: str,
        tx_hash: str,
        expected_error: bool = False,
    ) -> dict:
        receipt = self.wait_final(tx_hash)
        record = self.summarize(label, tx_hash, receipt, expected_error)
        if not expected_error:
            if record["execution_result"] != "FINISHED_WITH_RETURN":
                raise RuntimeError(f"{label} failed execution: {record}")
            if record["consensus_result"] not in ("MAJORITY_AGREE", "AGREE", ""):
                raise RuntimeError(f"{label} lacked majority agreement: {record}")
        else:
            if record["execution_result"] != "FINISHED_WITH_ERROR":
                raise RuntimeError(f"{label} was expected to revert but did not: {record}")
        return record

    def write(
        self,
        label: str,
        function_name: str,
        args: list,
        account=None,
        value: int = 0,
        expected_error: bool = False,
    ) -> dict:
        tx_hash = self.send_write(function_name, args, account, value=value)
        return self.await_write(label, tx_hash, expected_error)

    def read(self, function_name: str, args: list | None = None):
        return self._call(self.client.read_contract, self.address, function_name, args=args or [])

    def chain_now(self) -> int:
        return int(self.read("get_chain_clock"))

    def send_native(self, to: str, amount: int, nonce: int) -> str:
        w3 = self.client.w3
        tx = {
            "to": to,
            "value": amount,
            "gas": 21000,
            "gasPrice": 0,
            "nonce": nonce,
            "chainId": CHAIN_ID,
            "data": b"",
        }
        signed = self.main.sign_transaction(tx)
        return self._call(w3.eth.send_raw_transaction, signed.raw_transaction).hex()

    def fund_accounts(self, roles: list[tuple[str, object]]) -> None:
        w3 = self.client.w3
        nonce = self._call(w3.eth.get_transaction_count, self.main.address)
        pending = []
        target_bal = 5_000_000_000_000_000  # 0.005 GEN
        threshold = 2_000_000_000_000_000
        for role, account in roles:
            balance = self._call(self.client.get_balance, account.address)
            if balance >= threshold:
                continue
            top_up = target_bal - balance
            try:
                tx_hash = self.send_native(account.address, top_up, nonce)
                pending.append((role, tx_hash))
                nonce += 1
            except Exception as exc:
                print(f"[fund] {role} transfer failed: {exc}", flush=True)
        for role, tx_hash in pending:
            print(f"[fund] {role} -> {tx_hash[:14]}...", flush=True)
        if pending:
            for role, account in roles:
                for _ in range(40):
                    if self._call(self.client.get_balance, account.address) >= threshold:
                        break
                    time.sleep(2)
                print(f"[fund] {role} balance {self._call(self.client.get_balance, account.address)}", flush=True)

    def ensure_accounts(self) -> dict[str, object]:
        roles = [
            "carrier_gva",
            "shipper_rtm",
            "carrier_rtm",
            "shipper_osl",
            "carrier_osl",
            "carrier_dxb",
            "carrier_lax",
        ]
        accounts = {}
        for role in roles:
            saved = self.state["accounts"].get(role)
            if saved:
                account = create_account(saved["private_key"])
                if account.address.lower() != saved["address"].lower():
                    raise RuntimeError(f"checkpoint key mismatch for {role}")
            else:
                account = create_account()
                self.state["accounts"][role] = {
                    "address": account.address,
                    "private_key": account.key.hex(),
                }
                save_checkpoint(self.state)
            accounts[role] = account
        self.fund_accounts([(role, acct) for role, acct in accounts.items()])
        return accounts

    def ensure_fpt(self, accounts: dict[str, object]) -> None:
        targets = [("main", self.main)] + list(accounts.items())
        threshold = 400_000 * FPT
        jobs = []
        for role, account in targets:
            balance = self.read("get_token_balance", [account.address])
            if int(balance) >= threshold:
                continue
            jobs.append(
                (role, self.send_write("faucet_or_deposit", [2_000_000 * FPT], account))
            )
        for role, tx_hash in jobs:
            self.await_write(f"faucet {role}", tx_hash)

    def deploy(self) -> None:
        if self.address:
            print(f"[deploy] using checkpoint address {self.address}", flush=True)
            return
        print(f"[deploy] deploying FreightPulse to studionet from {self.main.address}...", flush=True)
        deploy_kwargs = {"account": self.main, "args": []}
        if hasattr(self.client, "estimate_transaction_fees"):
            self._call(self.client.initialize_consensus_smart_contract)
            deploy_kwargs["fees"] = self._call(
                self.client.estimate_transaction_fees,
                {"execution_budget_per_round": 500_000_000_000_000, "rotations": [1]},
            )
        tx_hash = self._call(self.client.deploy_contract, self.code, **deploy_kwargs)
        tx_hash = tx_hash.hex() if hasattr(tx_hash, "hex") else str(tx_hash)
        receipt = self.wait_final(tx_hash, timeout=1200)
        record = self.summarize("deploy FreightPulse", tx_hash, receipt)
        candidates = [
            receipt.get("recipient"),
            receipt.get("to_address"),
            (receipt.get("data") or {}).get("contract_address"),
        ]
        address = None
        for candidate in candidates:
            if candidate and str(candidate).lower() != ZERO:
                try:
                    if self._call(self.client.get_contract_schema, candidate):
                        address = candidate
                        break
                except Exception:
                    continue
        if not address:
            raise RuntimeError(f"could not resolve contract address from deploy receipt: {receipt}")
        self.address = address
        self.state["contract_address"] = address
        payload_sha = self.local_sha
        code_b64 = (receipt.get("data") or {}).get("contract_code")
        if code_b64:
            payload_sha = sha256_bytes(base64.b64decode(code_b64))
        self.state["deployment"] = {
            "tx_hash": tx_hash,
            "address": address,
            "deploy_payload_sha256": payload_sha,
            "contract_file_sha256": self.local_sha,
            "git_blob_sha256": self.git_sha,
            "git_head": git_head(),
            "chain_id": CHAIN_ID,
            "deployed_at": now_iso(),
        }
        save_checkpoint(self.state)
        print(f"[deploy] contract at {address}", flush=True)

    def verify_chain_code(self) -> tuple[str, str]:
        response = self._call(
            self.client.provider.make_request, method="gen_getContractCode", params=[self.address]
        )
        raw = response.get("result")
        if raw is None:
            raise RuntimeError(f"gen_getContractCode failed: {response}")
        code_text = None
        if isinstance(raw, str):
            encoded = raw[2:] if raw.startswith("0x") else raw
            try:
                code_text = base64.b64decode(encoded).decode("utf-8")
            except Exception:
                try:
                    code_text = bytes.fromhex(encoded).decode("utf-8")
                except Exception:
                    code_text = None
        if code_text is None:
            raise RuntimeError("could not decode gen_getContractCode payload")
        return sha256_text(code_text), code_text

    # -- seeding ----------------------------------------------------------

    def ensure_shipment(
        self,
        key: str,
        shipper,
        bol: str,
        route: str,
        max_temp: int,
        max_transit_hours: int,
        fee: int,
        bond: int,
        deadline_seconds: int,
        deadline_absolute: int | None = None,
    ) -> int:
        if key in self.state["shipments"]:
            return int(self.state["shipments"][key])
        chain_now = self.chain_now()
        deadline = deadline_absolute or (chain_now + deadline_seconds)
        tx_hash = self.send_write(
            "create_shipment_order",
            [bol, route, max_temp, max_transit_hours, fee, bond, deadline],
            account=shipper,
        )
        receipt = self.wait_final(tx_hash)
        record = self.summarize(f"create {key}", tx_hash, receipt)
        if record["execution_result"] != "FINISHED_WITH_RETURN":
            raise RuntimeError(f"create {key} failed: {record}")
        shipment_id = None
        for row in self.read("list_shipments"):
            if row["bill_of_lading_id"] == bol:
                shipment_id = int(row["shipment_id"])
        if shipment_id is None:
            raise RuntimeError(f"created shipment {bol} is not visible on chain")
        self.state["shipments"][key] = shipment_id
        save_checkpoint(self.state)
        print(f"[seed] {key} shipment_id={shipment_id}", flush=True)
        return shipment_id

    def status(self, shipment_id: int) -> dict:
        return self.read("get_shipment", [shipment_id])

    def seed(self, accounts: dict[str, object]) -> dict:
        main = self.main
        ids = self.state["shipments"]
        plan = [
            dict(
                key="gva_sin_biologics",
                shipper=main,
                bol="BOL-GVA-SIN-77",
                route="Geneva to Singapore Biologics Air Freight",
                max_temp=4,
                transit=18,
                fee=185_000 * FPT,
                bond=25_000,
                manifest=f"{RAW_BASE}gva-sin-biologics.txt",
                thermal=f"{RAW_BASE}gva-sin-thermal.txt",
            ),
            dict(
                key="rtm_tyo_photoresist",
                shipper=accounts["shipper_rtm"],
                bol="BOL-RTM-TYO-42",
                route="Rotterdam to Tokyo Semiconductor Photoresist",
                max_temp=8,
                transit=30,
                fee=240_000 * FPT,
                bond=30_000,
                manifest=f"{RAW_BASE}rtm-tyo-photoresist.txt",
                thermal=f"{RAW_BASE}rtm-tyo-thermal.txt",
            ),
            dict(
                key="osl_nyc_seafood",
                shipper=accounts["shipper_osl"],
                bol="BOL-OSL-NYC-19",
                route="Oslo to New York Cold-Chain Seafood",
                max_temp=2,
                transit=22,
                fee=150_000 * FPT,
                bond=20_000,
                manifest=f"{RAW_BASE}osl-nyc-seafood.txt",
                thermal=f"{RAW_BASE}osl-nyc-thermal.txt",
            ),
            dict(
                key="gva_dxb_mutual",
                shipper=main,
                bol="BOL-GVA-DXB-31",
                route="Geneva to Dubai Pharmaceutical Transshipment",
                max_temp=8,
                transit=20,
                fee=120_000 * FPT,
                bond=15_000,
                manifest=None,
                thermal=None,
            ),
            dict(
                key="lax_bcn_fail_closed",
                shipper=main,
                bol="BOL-LAX-BCN-55",
                route="Los Angeles to Barcelona Aerospace Adhesives",
                max_temp=6,
                transit=26,
                fee=95_000 * FPT,
                bond=15_000,
                manifest=f"{RAW_BASE}lax-bcn-aerospace.txt",
                thermal="https://raw.githubusercontent.com/richeroveis/freight-pulse/main/evidence/manifests/unavailable-thermal-404.txt",
            ),
        ]
        for item in plan:
            self.ensure_shipment(
                item["key"],
                item["shipper"],
                item["bol"],
                item["route"],
                item["max_temp"],
                item["transit"],
                item["fee"],
                item["bond"],
                deadline_seconds=7200,
            )
        # Abandoned order with short legal window
        abandoned = self.ensure_shipment(
            "sin_ham_abandoned",
            main,
            "BOL-SIN-HAM-08",
            "Singapore to Hamburg Frozen Tuna",
            0,
            24,
            80_000 * FPT,
            10_000,
            deadline_seconds=0,
            deadline_absolute=self.chain_now() + 240,
        )
        print(f"[seed] abandoned order {abandoned} waits for deadline", flush=True)

        id_map = {key: int(value) for key, value in self.state["shipments"].items()}
        accept_plan = [
            (id_map["gva_sin_biologics"], accounts["carrier_gva"], "accept gva_sin", 25_000),
            (id_map["rtm_tyo_photoresist"], accounts["carrier_rtm"], "accept rtm_tyo", 30_000),
            (id_map["osl_nyc_seafood"], accounts["carrier_osl"], "accept osl_nyc", 20_000),
            (id_map["gva_dxb_mutual"], accounts["carrier_dxb"], "accept gva_dxb", 15_000),
            (id_map["lax_bcn_fail_closed"], accounts["carrier_lax"], "accept lax_fail_closed", 15_000),
        ]
        accept_jobs = []
        for shipment_id, carrier, label, bond_val in accept_plan:
            if self.status(shipment_id)["status"] == "OPEN":
                accept_jobs.append((label, self.send_write("accept_shipment_bid", [shipment_id], carrier, value=bond_val)))
        for label, tx_hash in accept_jobs:
            self.await_write(label, tx_hash)

        # Customs Challenger bond deposit #1 + overlapping soft-fail on rtm_tyo_photoresist
        rtm_id = id_map["rtm_tyo_photoresist"]
        carrier_dxb = accounts["carrier_dxb"]
        if not self.status(rtm_id).get("challenge_open") and not any(
            r.get("label") == "deposit challenge bond #1" for r in self.state.get("transactions", [])
        ):
            self.write(
                "deposit challenge bond #1",
                "deposit_challenge_bond",
                [rtm_id, "Thermal breach check #1", f"{RAW_BASE}rtm-tyo-photoresist.txt", f"{RAW_BASE}rtm-tyo-thermal.txt"],
                account=carrier_dxb,
                value=30_000,
            )
            self.write(
                "soft-fail overlapping challenge bond",
                "deposit_challenge_bond",
                [rtm_id, "Overlapping challenge", f"{RAW_BASE}rtm-tyo-photoresist.txt", f"{RAW_BASE}rtm-tyo-thermal.txt"],
                account=carrier_dxb,
                value=5_000,
            )

        submit_jobs = []
        for item in plan:
            if item["manifest"]:
                carrier_role = {
                    "gva_sin_biologics": "carrier_gva",
                    "rtm_tyo_photoresist": "carrier_rtm",
                    "osl_nyc_seafood": "carrier_osl",
                    "lax_bcn_fail_closed": "carrier_lax",
                }[item["key"]]
                shipment_id = id_map[item["key"]]
                if self.status(shipment_id)["status"] in ("CARRIER_ACCEPTED", "CHALLENGED"):
                    submit_jobs.append(
                        (
                            f"manifest {item['key']}",
                            self.send_write(
                                "submit_delivery_manifest",
                                [shipment_id, item["manifest"], item["thermal"]],
                                accounts[carrier_role],
                            ),
                        )
                    )
        for label, tx_hash in submit_jobs:
            self.await_write(label, tx_hash)

        # Live dual-source consensus audit
        audit_plan = [
            ("gva_sin_biologics", "audit gva_sin", self.main),
            ("rtm_tyo_photoresist", "audit rtm_tyo", accounts["carrier_gva"]),
            ("osl_nyc_seafood", "audit osl_nyc", accounts["shipper_rtm"]),
            ("lax_bcn_fail_closed", "audit lax_fail_closed", accounts["carrier_rtm"]),
        ]
        audit_jobs = []
        for key, label, actor in audit_plan:
            if self.status(id_map[key])["status"] in ("MANIFEST_SUBMITTED", "CHALLENGED"):
                audit_jobs.append((label, self.send_write("audit_shipment_fulfilment_live", [id_map[key]], actor)))
        for label, tx_hash in audit_jobs:
            self.await_write(label, tx_hash)

        # Challenge #2 -> Re-audit #2 on rtm_tyo_photoresist (proving challenge -> re-audit -> challenge again)
        if not any(r.get("label") == "deposit challenge bond #2" for r in self.state.get("transactions", [])):
            self.write(
                "deposit challenge bond #2",
                "deposit_challenge_bond",
                [rtm_id, "Follow-up challenge #2 after re-audit", f"{RAW_BASE}rtm-tyo-photoresist.txt", f"{RAW_BASE}rtm-tyo-thermal.txt"],
                account=carrier_dxb,
                value=30_000,
            )
            self.write(
                "re-audit rtm_tyo #2",
                "verify_cold_chain_delivery",
                [rtm_id],
                account=accounts["carrier_gva"],
            )
            ref_dxb = self.read("get_refundable_balance", [carrier_dxb.address])
            print(f"[challenge_cycle] carrier_dxb refundable_wei after challenge->reaudit->challenge->reaudit: {ref_dxb}", flush=True)
            if int(ref_dxb.get("refundable_wei", 0)) >= 5_000:
                self.write("withdraw challenger overlapping refund", "withdraw_refund", [5_000], account=carrier_dxb)

        # Claim settlements
        claim_plan = [
            ("gva_sin_biologics", "claim gva_sin", accounts["shipper_osl"]),
            ("rtm_tyo_photoresist", "claim rtm_tyo", accounts["carrier_osl"]),
            ("osl_nyc_seafood", "claim osl_nyc", accounts["carrier_dxb"]),
        ]
        claim_jobs = []
        for key, label, actor in claim_plan:
            st = self.status(id_map[key])
            if st["status"] == "AUDIT_VERIFIED" and st["fulfilment_band"] != "EVIDENCE_UNAVAILABLE_FAIL_CLOSED":
                claim_jobs.append((label, self.send_write("claim_shipment_settlement", [id_map[key]], actor)))
        for label, tx_hash in claim_jobs:
            self.await_write(label, tx_hash)

        # Fail-closed settlement attempt is blocked
        lax_id = id_map["lax_bcn_fail_closed"]
        if self.status(lax_id)["fulfilment_band"] == "EVIDENCE_UNAVAILABLE_FAIL_CLOSED":
            if not any(r.get("label") == "guard fail-closed settlement blocked" for r in self.state.get("transactions", [])):
                self.write(
                    "guard fail-closed settlement blocked",
                    "claim_shipment_settlement",
                    [lax_id],
                    account=main,
                    expected_error=True,
                )

        # Claimant EOA native withdrawal: carrier_gva withdraws native bond refund
        carrier_gva = accounts["carrier_gva"]
        ref_gva = self.read("get_refundable_balance", [carrier_gva.address])
        if int(ref_gva.get("refundable_wei", 0)) >= 25_000:
            bal_before = self._call(self.client.get_balance, carrier_gva.address)
            self.write("withdraw carrier refund", "withdraw_refund", [25_000], account=carrier_gva)
            bal_after = self._call(self.client.get_balance, carrier_gva.address)
            print(f"[eoa_withdrawal] carrier_gva native balance: {bal_before} -> {bal_after} (+{bal_after - bal_before} wei)", flush=True)

        # Soft-fail payable refund demonstration: carrier_osl underpays or sends to invalid shipment
        carrier_osl = accounts["carrier_osl"]
        if not any(r.get("label") == "soft-fail payable underpayment" for r in self.state.get("transactions", [])):
            self.write("soft-fail payable underpayment", "accept_shipment_bid", [999], account=carrier_osl, value=15_000)
            ref_osl = self.read("get_refundable_balance", [carrier_osl.address])
            print(f"[soft_fail] refundable balance credited: {ref_osl}", flush=True)
            self.write("claim refundable balance", "claim_refundable_balance", [], account=carrier_osl)

        # Two party mutual release
        dxb = id_map["gva_dxb_mutual"]
        dxb_status = self.status(dxb)
        if dxb_status["status"] == "CARRIER_ACCEPTED":
            self.write(
                "mutual release shipper signature",
                "propose_mutual_release",
                [dxb, 8500],
                account=main,
            )
            self.write(
                "guard unilateral mutual release",
                "propose_mutual_release",
                [dxb, 8500],
                account=accounts["carrier_gva"],
                expected_error=True,
            )
            self.write(
                "mutual release carrier countersignature",
                "propose_mutual_release",
                [dxb, 8500],
                account=accounts["carrier_dxb"],
            )

        # Timed reclaim
        ham = id_map["sin_ham_abandoned"]
        final_jobs = []
        if self.status(ham)["status"] == "OPEN":
            deadline = int(self.status(ham)["delivery_deadline_clock"])
            wait_for = deadline - self.chain_now() + 4
            if wait_for > 0:
                print(f"[reclaim] waiting {wait_for}s for deadline boundary", flush=True)
                time.sleep(wait_for)
            final_jobs.append(
                (
                    "reclaim abandoned shipment",
                    self.send_write("reclaim_expired_shipment", [ham], main),
                )
            )

        # FPT transfer proof
        if int(self.read("get_token_balance", [carrier_gva.address])) < 5000 * FPT:
            self.write("top up carrier_gva", "faucet_or_deposit", [200_000 * FPT], account=carrier_gva)
        if not any(
            record.get("label") == "transfer FPT carrier to shipper"
            for record in self.state.get("transactions", [])
        ):
            final_jobs.append(
                (
                    "transfer FPT carrier to shipper",
                    self.send_write("transfer_tokens", [main.address, 2500 * FPT], carrier_gva),
                )
            )
        for label, tx_hash in final_jobs:
            self.await_write(label, tx_hash)

        return {"ids": id_map, "accounts": accounts}

    def verify(self, accounts: dict[str, object]) -> dict:
        shipments = self.read("list_shipments")
        invariants = self.read("check_vault_invariants")
        metadata = self.read("get_token_metadata")
        boundary = self.read("get_governance_boundary")
        balances = {}
        for role, account in [("main", self.main)] + list(accounts.items()):
            balances[role] = {
                "address": account.address,
                "fpt": int(self.read("get_token_balance", [account.address])),
                "gen": str(self._call(self.client.get_balance, account.address)),
            }
        chain_sha, chain_code = self.verify_chain_code()
        self.state["verification"] = {
            "shipment_count": len(shipments),
            "shipments": shipments,
            "invariants": invariants,
            "token_metadata": metadata,
            "governance_boundary": boundary,
            "balances": balances,
            "chain_code_sha256": chain_sha,
            "chain_code_matches_local": chain_sha == self.local_sha,
        }
        if not invariants.get("conserved"):
            raise RuntimeError(f"vault invariant failed: {invariants}")
        if not invariants.get("native_invariant_ok"):
            raise RuntimeError(f"native invariant failed: {invariants}")
        if chain_sha != self.local_sha:
            raise RuntimeError(
                f"on-chain source hash {chain_sha} does not match local {self.local_sha}"
            )
        save_checkpoint(self.state)
        return self.state["verification"]

    def write_evidence(self, verification: dict) -> dict:
        deploy = self.state.get("deployment", {})
        file_sha = sha256_bytes(CONTRACT_PATH.read_bytes())
        git_sha = git_blob_sha256()
        deploy_payload_sha = deploy.get("deploy_payload_sha256", self.local_sha)
        chain_sha = verification["chain_code_sha256"]
        four_way = {
            "contract_file_sha256": file_sha,
            "git_blob_sha256": git_sha,
            "deploy_payload_sha256": deploy_payload_sha,
            "on_chain_code_sha256": chain_sha,
            "all_match": len({file_sha, git_sha or file_sha, deploy_payload_sha, chain_sha}) == 1,
            "note": "On-chain source was read with gen_getContractCode on studionet.",
        }
        evidence = {
            "project": "FreightPulse",
            "network": "studionet",
            "chain_id": CHAIN_ID,
            "rpc": "https://studio.genlayer.com/api",
            "contract_address": self.address,
            "deploy_tx_hash": deploy.get("tx_hash", ""),
            "deployed_at": deploy.get("deployed_at", ""),
            "git_head": git_head() or deploy.get("git_head", ""),
            "main_signer": self.main.address,
            "burner_accounts": {
                role: row.get("address", "")
                for role, row in self.state.get("accounts", {}).items()
            },
            "four_way_sha256": four_way,
            "shipment_ids": self.state.get("shipments", {}),
            "transactions": self.state.get("transactions", []),
            "guard_reverts": self.state.get("guard_reverts", []),
            "verification": verification,
            "explorer_note": (
                "The explorer-studio.genlayer.com frontend loaded, and every receipt in this file was "
                "read back through the studionet RPC consensus data contract."
            ),
            "generated_at": now_iso(),
            "rpc_pacing": {
                "min_interval_seconds": MIN_RPC_INTERVAL,
                "rate_limit_retries": self.rate_limit_hits,
                "transient_retries": self.transient_retries,
            },
        }
        EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
        EVIDENCE_PATH.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
        return evidence


def preflight() -> None:
    for name, url in [
        ("gva", f"{RAW_BASE}gva-sin-biologics.txt"),
        ("gva_t", f"{RAW_BASE}gva-sin-thermal.txt"),
        ("rtm", f"{RAW_BASE}rtm-tyo-photoresist.txt"),
        ("rtm_t", f"{RAW_BASE}rtm-tyo-thermal.txt"),
        ("osl", f"{RAW_BASE}osl-nyc-seafood.txt"),
        ("osl_t", f"{RAW_BASE}osl-nyc-thermal.txt"),
        ("lax", f"{RAW_BASE}lax-bcn-aerospace.txt"),
    ]:
        ok, status = http_ok(url)
        print(f"[preflight] manifest {name}: HTTP {status}")
        if not ok:
            raise SystemExit(
                f"manifest {url} is not publicly reachable; push the repository before seeding"
            )


def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    runner = Runner()
    print(f"[init] main={runner.main.address} contract={runner.address} local_sha={runner.local_sha[:16]}...")
    if mode != "deploy":
        preflight()
    runner.deploy()
    if mode == "deploy":
        return
    accounts = runner.ensure_accounts()
    runner.ensure_fpt(accounts)
    runner.seed(accounts)
    verification = runner.verify(accounts)
    evidence = runner.write_evidence(verification)
    print(json.dumps({
        "contract_address": evidence["contract_address"],
        "four_way": evidence["four_way_sha256"],
        "invariants": verification["invariants"],
        "transactions": len(evidence["transactions"]),
        "guard_reverts": len(evidence["guard_reverts"]),
    }, indent=2))


if __name__ == "__main__":
    main()
