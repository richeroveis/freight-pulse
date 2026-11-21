# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
from dataclasses import dataclass
from datetime import datetime, timezone
import json, re

@gl.evm.contract_interface
class IEoaRecipient:
    class View: pass
    class Write: pass

TOKEN_NAME, TOKEN_SYMBOL = "FreightPulse Token", "FPT"
BPS_DENOMINATOR, GRID_STEP_BPS, LATE_CARRIER_BPS, LATE_INTEGRITY_BPS = 10000, 250, 7000, 7500
MAX_FAUCET_AMOUNT, MAX_FAUCET_LIFETIME, MAX_FREIGHT_FEE = 10**15, 5 * 10**15, 10**18
MAX_TRANSIT_HOURS, MAX_MANIFEST_CHARS, MAX_EVIDENCE_EXCERPT_CHARS, MIN_SUBSTANTIVE_CHARS = 8760, 12000, 420, 32
MIN_DEADLINE_WINDOW_SECONDS, MAX_DEADLINE_WINDOW_SECONDS = 180, 15552000
MIN_TEMP_C_X100, MAX_TEMP_C_X100, MIN_ROUTE_LENGTH, MAX_ROUTE_LENGTH, MIN_BOL_LENGTH, MAX_BOL_LENGTH = -9000, 6000, 3, 120, 4, 64
STATUS_OPEN, STATUS_CARRIER_ACCEPTED, STATUS_CHALLENGED, STATUS_MANIFEST_SUBMITTED = "OPEN", "CARRIER_ACCEPTED", "CHALLENGED", "MANIFEST_SUBMITTED"
STATUS_AUDIT_IN_PROGRESS, STATUS_AUDIT_VERIFIED, STATUS_SETTLED, STATUS_RECLAIMED = "AUDIT_IN_PROGRESS", "AUDIT_VERIFIED", "SETTLED", "RECLAIMED"
BAND_PENDING, BAND_FULL, BAND_LATE, BAND_SPOILAGE = "AWAITING_TELEMETRY", "FULL_ON_TIME_RELEASE", "LATE_TRANSIT_PENALTY", "COLD_CHAIN_SPOILAGE_SLASH"
BAND_FAIL_CLOSED, BAND_MUTUAL = "EVIDENCE_UNAVAILABLE_FAIL_CLOSED", "MUTUAL_RELEASE_CO_SIGNED"
EVID_VERIFIED, EVID_FAIL_CLOSED = "VERIFIED", "EVIDENCE_UNAVAILABLE_FAIL_CLOSED"
ERROR_EXPECTED, ERROR_LLM = "[EXPECTED]", "[LLM_ERROR]"
def _err(msg: str): raise gl.vm.UserError(f"{ERROR_EXPECTED} {msg}")
def _llm_err(msg: str): raise gl.vm.UserError(f"{ERROR_LLM} {msg}")

ZERO_ADDRESS, z256 = Address(b"\x00" * 20), u256(0)

MANIFEST_PRINCIPLE = "Validators agree on: evidence_verification_status, settlement_band, manifest_verified, thermal_log_verified, quantized_integrity_bps, carrier_fee_bps, carrier_payout, buyer_rebate, customs_cleared, temp_breached, transit_over, echoed bill_of_lading_id."

def _now_seconds() -> int:
    try:
        r = str(gl.message_raw["datetime"]).strip()
        if r.endswith("Z"): r = r[:-1] + "+00:00"
        return int(datetime.fromisoformat(r).timestamp())
    except Exception: return int(datetime.now(timezone.utc).timestamp())

def _as_address(v) -> Address:
    if isinstance(v, Address): return v
    if isinstance(v, bytes) and len(v) == 20: return Address(v)
    t = str(v).strip()
    if t.startswith("0x") and len(t) == 42:
        try: return Address(t)
        except Exception: pass
    _err("malformed hex address")

def _format_c_x100(v: int) -> str:
    val = int(v); s = "-" if val < 0 else ""; m = abs(val)
    return f"{s}{m // 100}.{m % 100:02d}"

def _format_minutes_as_hours(v: int) -> str:
    val = int(v); return f"{val // 60}.{(val % 60) * 100 // 60:02d}"

def _validate_manifest_url(url: str) -> str:
    t = str(url).strip()
    if not (12 <= len(t) <= 300) or not t.startswith("https://") or any(c in t for c in " \t\n\r\\`"):
        if not t.startswith("https://"): _err("must use https")
        _err("invalid manifest URL")
    hp = t[8:].split("/")[0].split("?")[0]
    if "@" in hp: _err("credentials not allowed")
    if ":" in hp: _err("port not allowed")
    h = hp.lower().strip(".")
    if h in ("localhost", "127.0.0.1", "::1", "169.254.169.254") or h.endswith((".local", ".internal", ".lan", ".home")) or h.startswith(("10.", "127.", "192.168.", "172.")):
        _err("private host not allowed")
    if "." not in hp: _err("invalid URL host")
    return t

def _sanitize_manifest_text(raw) -> str:
    t = str(raw).replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", t)[:MAX_MANIFEST_CHARS]

def _coerce_bool(raw):
    if isinstance(raw, bool): return raw
    if isinstance(raw, int) and raw in (0, 1): return bool(raw)
    t = str(raw).strip().lower()
    if t in ("true", "yes", "1", "cleared", "clear", "accepted", "approved"): return True
    if t in ("false", "no", "0", "rejected", "reject", "denied", "blocked"): return False
    return None

def _coerce_number(raw):
    if isinstance(raw, bool): return None
    if isinstance(raw, (int, float)): return float(raw)
    m = re.search(r"-?\d+(?:\.\d+)?", str(raw).strip().replace(",", "."))
    return float(m.group(0)) if m else None

def _parse_pipe_evidence(raw, bol: str) -> dict:
    if isinstance(raw, dict):
        c, tv, tr, eb = _coerce_bool(raw.get("customs_cleared") if "customs_cleared" in raw else raw.get("customs_status")), _coerce_number(raw.get("peak_temp_celsius") if "peak_temp_celsius" in raw else raw.get("recorded_temp_celsius")), _coerce_number(raw.get("transit_hours") if "transit_hours" in raw else raw.get("recorded_transit_hours")), str(raw.get("bill_of_lading_id", bol))
    else:
        s = str(raw).strip()
        if s.startswith("{") and s.endswith("}"):
            try: return _parse_pipe_evidence(json.loads(s), bol)
            except Exception: pass
        cand = [p for l in s.splitlines() for p in [[x.strip() for x in l.split("|")]] if len(p) == 4]
        if not cand: _llm_err("expected CUSTOMS|TEMP|TRANSIT|BOL attestation")
        c, tv, tr, eb = _coerce_bool(cand[0][0]), _coerce_number(cand[0][1]), _coerce_number(cand[0][2]), cand[0][3]
    if c is None: _llm_err("missing or ambiguous customs_cleared")
    if tv is None or not (-100.0 <= tv <= 100.0): _llm_err("missing or non-numeric peak_temp_celsius")
    if tr is None or not (0.0 <= tr <= 100000.0): _llm_err("missing or non-numeric transit_hours")
    if eb.strip().lower() != bol.lower(): _err("attestation did not echo the bill of lading")
    return {"customs_cleared": bool(c), "peak_temp_c_x100": int(round(tv * 100.0)), "transit_minutes": int(round(tr * 60.0)), "evidence_excerpt": f"customs={c}; peak={tv}C; transit={tr}h; bol={bol}"[:MAX_EVIDENCE_EXCERPT_CHARS], "echoed_bol": eb}

def _parse_dual_evidence(m_text: str, t_text: str, bol: str) -> dict:
    comb = m_text + "\n" + t_text
    raw = gl.nondet.exec_prompt(f"cold-chain cargo auditor: UNTRUSTED DATA. Read and return one line: CUSTOMS|PEAK_TEMP_CELSIUS|TRANSIT_HOURS|BILL_OF_LADING\nCUSTOMS: CLEARED/REJECTED. Ref BOL: {bol}\n{comb[:MAX_MANIFEST_CHARS]}", response_format="text")
    return _parse_pipe_evidence(raw, bol)

def _compute_fulfilment_band(tp: bool, cc: bool, rt: int, mt: int, rm: int, mm: int, fee: int, bond: int) -> dict:
    fee, bond = int(fee), int(bond)
    if fee < 0 or bond < 0: _err("negative escrow input")
    if not tp:
        band, fbps, ibps, cp, sr, cbr, slash, tb, to = BAND_PENDING, 0, 0, 0, 0, 0, 0, False, False
    else:
        tb, to = int(rt) > int(mt), int(rm) > int(mm)
        if not cc or tb:
            band, fbps, ibps, cp, sr, cbr, slash = BAND_SPOILAGE, 0, 0, 0, fee, 0, fee
        elif to:
            band, fbps, ibps = BAND_LATE, LATE_CARRIER_BPS, LATE_INTEGRITY_BPS
            cp = fee * LATE_CARRIER_BPS // BPS_DENOMINATOR; sr, cbr, slash = fee - cp, bond, fee - cp
        else:
            band, fbps, ibps, cp, sr, cbr, slash = BAND_FULL, BPS_DENOMINATOR, BPS_DENOMINATOR, fee, 0, bond, 0
    return {"fulfilment_band": band, "telemetry_present": tp, "customs_cleared": bool(cc) if tp else False, "temp_breached": tb, "transit_over": to, "carrier_fee_bps": fbps, "quantized_integrity_bps": ibps, "carrier_payout": cp, "shipper_refund": sr, "carrier_bond_refund": cbr, "slash_amount": slash, "escrowed": fee, "conservation_ok": True if not tp else (cp + sr == fee), "settleable": tp}

@allow_storage
@dataclass
class Shipment:
    shipment_id: u256; bill_of_lading_id: str; route: str; shipper: Address; carrier: Address = ZERO_ADDRESS
    max_temp_c_x100: i256 = i256(0); max_transit_minutes: u256 = u256(0); freight_fee: u256 = u256(0); required_carrier_bond: u256 = u256(0)
    delivery_deadline_clock: u256 = u256(0); created_at: u256 = u256(0); status: str = STATUS_OPEN; manifest_url: str = ""; thermal_log_url: str = ""
    accepted_at: u256 = u256(0); manifest_submitted_at: u256 = u256(0); audited_at: u256 = u256(0); settled_at: u256 = u256(0); fulfilment_band: str = ""
    customs_cleared: bool = False; temp_breached: bool = False; transit_over: bool = False; recorded_temp_c_x100: i256 = i256(0); recorded_transit_minutes: u256 = u256(0)
    carrier_payout: u256 = u256(0); shipper_refund: u256 = u256(0); carrier_bond_refund: u256 = u256(0); challenger_bond_refund: u256 = u256(0); slash_amount: u256 = u256(0)
    quantized_integrity_bps: u256 = u256(0); carrier_fee_bps: u256 = u256(0); evidence_verification_status: str = ""; manifest_verified: bool = False
    thermal_log_verified: bool = False; audit_note: str = ""; evidence_excerpt: str = ""; mutual_release_bps: u256 = u256(0); shipper_approved: bool = False
    carrier_approved: bool = False; shipper_bps: u256 = u256(0); carrier_bps: u256 = u256(0); challenger: Address = ZERO_ADDRESS; challenge_bond: u256 = u256(0)
    challenge_reason: str = ""; challenged_at: u256 = u256(0)

class FreightPulse(gl.Contract):
    token_name: str; token_symbol: str; token_decimals: u256; total_supply: u256; vault_custody_balance: u256; sum_token_balances: u256
    token_balances: TreeMap[Address, u256]; faucet_minted: TreeMap[Address, u256]
    native_custody_balance: u256; active_carrier_bonds: u256; active_challenge_bonds: u256; total_refundable_balances: u256
    refundable_balances: TreeMap[Address, u256]; last_payable_rejection: TreeMap[Address, str]
    shipments: TreeMap[u256, Shipment]; shipment_order: DynArray[u256]; shipment_count: u256

    def __init__(self) -> None:
        self.token_name, self.token_symbol, self.token_decimals = TOKEN_NAME, TOKEN_SYMBOL, u256(6)
        self.total_supply, self.vault_custody_balance, self.sum_token_balances = u256(0), u256(0), u256(0)
        self.native_custody_balance, self.active_carrier_bonds, self.active_challenge_bonds, self.total_refundable_balances = u256(0), u256(0), u256(0), u256(0)
        self.shipment_count = u256(0)

    def _balance_of(self, a: Address) -> u256: return self.token_balances.get(a, u256(0))
    def _credit(self, a: Address, amt: int) -> None:
        if amt > 0: self.token_balances[a] = u256(int(self._balance_of(a)) + amt); self.sum_token_balances = u256(int(self.sum_token_balances) + amt)
    def _debit(self, a: Address, amt: int) -> None:
        if amt > 0:
            cur = int(self._balance_of(a))
            if cur < amt: _err("insufficient FPT balance")
            self.token_balances[a] = u256(cur - amt); self.sum_token_balances = u256(int(self.sum_token_balances) - amt)
    def _lock_into_vault(self, s: Address, amt: int) -> None: self._debit(s, amt); self.vault_custody_balance = u256(int(self.vault_custody_balance) + amt)
    def _pay_from_vault(self, r: Address, amt: int) -> None:
        if amt > 0:
            vb = int(self.vault_custody_balance)
            if vb < amt: _err("vault custody underflow")
            self.vault_custody_balance = u256(vb - amt); self._credit(r, amt)
    def _soft_fail(self, s: Address, val: int, reason: str) -> dict:
        if val > 0:
            self.refundable_balances[s] = u256(int(self.refundable_balances.get(s, u256(0))) + val)
            self.total_refundable_balances = u256(int(self.total_refundable_balances) + val)
            self.native_custody_balance = u256(int(self.native_custody_balance) + val)
        self.last_payable_rejection[s] = reason
        return {"ok": False, "soft_fail": True, "reason": reason, "refunded_wei": val}
    def _route_native_bond(self, r: Address, amt: int) -> None:
        if amt > 0:
            self.refundable_balances[r] = u256(int(self.refundable_balances.get(r, u256(0))) + amt)
            self.total_refundable_balances = u256(int(self.total_refundable_balances) + amt)
    def _finalize_terminal_bonds(self, s: Shipment, carrier_to: Address, chal_to: Address) -> tuple:
        cb, chb = int(s.required_carrier_bond), int(s.challenge_bond)
        cbr = chr = 0
        if cb > 0 and int(self.active_carrier_bonds) >= cb:
            self.active_carrier_bonds = u256(int(self.active_carrier_bonds) - cb); self._route_native_bond(carrier_to, cb)
            if carrier_to == s.carrier: cbr = cb
        if chb > 0 and int(self.active_challenge_bonds) >= chb:
            self.active_challenge_bonds = u256(int(self.active_challenge_bonds) - chb); self._route_native_bond(chal_to, chb)
            if chal_to == s.challenger: chr = chb
        s.carrier_bond_refund, s.challenger_bond_refund = u256(cbr), u256(chr)
        return cbr, chr
    def _dispatch_refund(self, s: Address, amt: int) -> dict:
        avail = int(self.refundable_balances.get(s, u256(0)))
        if avail <= 0: _err("no refundable balance available")
        amt = avail if amt <= 0 else amt
        if amt > avail: _err("requested amount exceeds refundable balance")
        if int(self.native_custody_balance) < amt: _err("insufficient native custody balance")
        try: IEoaRecipient(s).emit_transfer(value=u256(amt))
        except Exception as exc: raise gl.vm.UserError(f"{ERROR_EXPECTED} native transfer failed: {exc}")
        self.refundable_balances[s] = u256(avail - amt); self.total_refundable_balances = u256(int(self.total_refundable_balances) - amt)
        self.native_custody_balance = u256(int(self.native_custody_balance) - amt); self.last_payable_rejection[s] = ""
        return {"recipient": str(s), "amount_wei": amt, "remaining_refundable_wei": avail - amt}
    def _require_shipment(self, sid: u256) -> Shipment:
        k = u256(int(sid))
        if k not in self.shipments: _err("shipment does not exist")
        return self.shipments[k]
    def _store(self, s: Shipment) -> None: self.shipments[s.shipment_id] = s
    def _project(self, s: Shipment) -> dict:
        has_t = s.status in (STATUS_AUDIT_VERIFIED, STATUS_SETTLED)
        return _compute_fulfilment_band(has_t, bool(s.customs_cleared), int(s.recorded_temp_c_x100), int(s.max_temp_c_x100), int(s.recorded_transit_minutes), int(s.max_transit_minutes), int(s.freight_fee), int(s.required_carrier_bond))

    @gl.public.view
    def get_token_metadata(self) -> dict:
        return {"name": self.token_name, "symbol": self.token_symbol, "decimals": int(self.token_decimals), "total_supply": int(self.total_supply), "vault_custody_balance": int(self.vault_custody_balance), "sum_token_balances": int(self.sum_token_balances)}
    @gl.public.view
    def get_token_balance(self, a: str) -> int: return int(self._balance_of(_as_address(a)))
    @gl.public.view
    def get_vault_custody_balance(self) -> int: return int(self.vault_custody_balance)
    @gl.public.view
    def get_shipment_count(self) -> int: return int(self.shipment_count)
    @gl.public.view
    def get_chain_clock(self) -> int: return _now_seconds()
    @gl.public.view
    def get_shipment(self, sid: u256) -> dict: return self._shipment_view(self._require_shipment(sid))
    @gl.public.view
    def list_shipments(self) -> list: return [self._shipment_view(self.shipments[i]) for i in self.shipment_order]

    def _shipment_view(self, s: Shipment) -> dict:
        v = self._project(s)
        escrowed = 0 if s.status in (STATUS_SETTLED, STATUS_RECLAIMED) else int(s.freight_fee)
        r = {f: int(getattr(s, f)) for f in "shipment_id,max_temp_c_x100,max_transit_minutes,freight_fee,required_carrier_bond,delivery_deadline_clock,created_at,accepted_at,manifest_submitted_at,audited_at,settled_at,recorded_temp_c_x100,recorded_transit_minutes,carrier_payout,shipper_refund,carrier_bond_refund,challenger_bond_refund,slash_amount,quantized_integrity_bps,carrier_fee_bps,mutual_release_bps,shipper_bps,carrier_bps,challenge_bond,challenged_at".split(",")}
        r.update({
            "bill_of_lading_id": s.bill_of_lading_id, "route": s.route, "shipper": str(s.shipper), "carrier": str(s.carrier), "carrier_assigned": s.carrier != ZERO_ADDRESS,
            "max_temp_celsius": _format_c_x100(r["max_temp_c_x100"]), "max_transit_hours": _format_minutes_as_hours(r["max_transit_minutes"]),
            "status": s.status, "manifest_url": s.manifest_url, "thermal_log_url": s.thermal_log_url, "telemetry_manifest_url": s.manifest_url,
            "fulfilment_band": s.fulfilment_band or BAND_PENDING, "invariant_band": v["fulfilment_band"], "customs_cleared": bool(s.customs_cleared),
            "temp_breached": bool(s.temp_breached), "transit_over": bool(s.transit_over),
            "recorded_temp_celsius": _format_c_x100(r["recorded_temp_c_x100"]), "recorded_transit_hours": _format_minutes_as_hours(r["recorded_transit_minutes"]),
            "bond_refund": r["carrier_bond_refund"], "evidence_verification_status": s.evidence_verification_status,
            "manifest_verified": bool(s.manifest_verified), "thermal_log_verified": bool(s.thermal_log_verified),
            "audit_note": s.audit_note, "evidence_excerpt": s.evidence_excerpt, "shipper_approved": bool(s.shipper_approved), "carrier_approved": bool(s.carrier_approved),
            "challenger": str(s.challenger), "challenge_reason": s.challenge_reason, "escrowed": escrowed, "invariant_conservation_ok": bool(v["conservation_ok"]),
            "conservation_ok": bool(v["conservation_ok"]), "telemetry_present": s.status in (STATUS_AUDIT_VERIFIED, STATUS_SETTLED), "stored_band": s.fulfilment_band, "settleable": s.status == STATUS_AUDIT_VERIFIED and s.fulfilment_band != BAND_FAIL_CLOSED,
        })
        if s.status != STATUS_SETTLED:
            r["carrier_payout"], r["shipper_refund"], r["carrier_bond_refund"], r["slash_amount"] = v["carrier_payout"], v["shipper_refund"], v["carrier_bond_refund"], v["slash_amount"]
        return r

    @gl.public.view
    def preview_settlement_split(self, sid: u256) -> dict:
        s = self._require_shipment(sid)
        r = self._shipment_view(s)
        if s.status != STATUS_SETTLED:
            v = self._project(s)
            r.update({"carrier_payout": v["carrier_payout"], "shipper_refund": v["shipper_refund"], "carrier_bond_refund": v["carrier_bond_refund"], "bond_refund": v["carrier_bond_refund"], "slash_amount": v["slash_amount"], "fulfilment_band": v["fulfilment_band"] if v["telemetry_present"] else BAND_PENDING})
        return r
    @gl.public.view
    def simulate_settlement_split(self, freight_fee: u256, required_carrier_bond: u256, max_temp_c_x100: i256, recorded_temp_c_x100: i256, max_transit_minutes: u256, recorded_transit_minutes: u256, customs_cleared: bool) -> dict:
        fee, bond = int(freight_fee), int(required_carrier_bond)
        if fee < 0 or bond < 0: _err("negative simulation input")
        v = _compute_fulfilment_band(True, bool(customs_cleared), int(recorded_temp_c_x100), int(max_temp_c_x100), int(recorded_transit_minutes), int(max_transit_minutes), fee, bond)
        v["freight_fee"], v["required_carrier_bond"] = fee, bond
        return v
    @gl.public.view
    def check_vault_invariants(self) -> dict:
        vf, sf, bf, nc, ac, ach, tr = int(self.vault_custody_balance), int(self.total_supply), int(self.sum_token_balances), int(self.native_custody_balance), int(self.active_carrier_bonds), int(self.active_challenge_bonds), int(self.total_refundable_balances)
        locked = sum(int(self.shipments[i].freight_fee) for i in self.shipment_order if self.shipments[i].status not in (STATUS_SETTLED, STATUS_RECLAIMED))
        s_ok = all(int(self.shipments[i].carrier_payout) + int(self.shipments[i].shipper_refund) == int(self.shipments[i].freight_fee) for i in self.shipment_order if self.shipments[i].status == STATUS_SETTLED)
        da, db = (vf == locked and sf == vf + bf and s_ok), (nc == ac + ach + tr); ok = da and db
        return {"vault_custody_balance": vf, "locked_escrow": locked, "vault_matches_escrow": vf == locked, "sum_token_balances": bf, "total_supply": sf, "supply_matches_balances_plus_vault": sf == vf + bf, "settled_conservation_ok": s_ok, "shipment_count": int(self.shipment_count), "conserved": ok, "domain_a_invariant_ok": da, "native_custody_balance": nc, "active_carrier_bonds": ac, "active_challenge_bonds": ach, "total_refundable_balances": tr, "native_invariant_ok": db, "zero_stranded_residue": db, "invariant_ok": ok, "all_shipments_conserved": s_ok}
    @gl.public.view
    def get_refundable_balance(self, a: str) -> dict:
        addr = _as_address(a)
        return {"account": str(addr), "refundable_wei": int(self.refundable_balances.get(addr, u256(0))), "last_payable_rejection": str(self.last_payable_rejection.get(addr, ""))}
    @gl.public.view
    def get_last_payable_rejection(self, a: str) -> str: return str(self.last_payable_rejection.get(_as_address(a), ""))
    @gl.public.view
    def get_governance_boundary(self) -> dict:
        return {"has_owner": False, "has_admin": False, "owner_override_methods": [], "settlement_paths": ["audit_shipment_fulfilment_live", "propose_mutual_release", "reclaim_expired_shipment"], "consensus_principle": MANIFEST_PRINCIPLE}

    @gl.public.write
    def faucet_or_deposit(self, amount: u256) -> int:
        c, val = gl.message.sender_address, int(amount)
        if val <= 0: _err("must be positive")
        if val > MAX_FAUCET_AMOUNT: _err("per-call cap")
        cur = int(self.faucet_minted.get(c, u256(0)))
        if cur + val > MAX_FAUCET_LIFETIME: _err("lifetime cap")
        self.faucet_minted[c] = u256(cur + val); self.total_supply = u256(int(self.total_supply) + val); self._credit(c, val)
        return int(self._balance_of(c))

    @gl.public.write
    def transfer_tokens(self, to: str, amount: u256) -> bool:
        s, r, val = gl.message.sender_address, _as_address(to), int(amount)
        if val <= 0: _err("must be positive")
        if r == ZERO_ADDRESS: _err("cannot transfer to zero address")
        self._debit(s, val); self._credit(r, val)
        return True

    @gl.public.write
    def create_shipment_order(self, bill_of_lading_id: str, route: str, max_temp_celsius: i256, max_transit_hours: u256, freight_fee: u256, required_carrier_bond: u256, delivery_deadline_clock: u256) -> int:
        shipper = gl.message.sender_address
        bol, rt = str(bill_of_lading_id).strip(), str(route).strip()
        if not (MIN_BOL_LENGTH <= len(bol) <= MAX_BOL_LENGTH): _err("bill of lading length")
        if not re.fullmatch(r"[A-Za-z0-9._-]+", bol): _err("invalid characters")
        if not (MIN_ROUTE_LENGTH <= len(rt) <= MAX_ROUTE_LENGTH): _err("route length")
        if any(ord(c) < 32 for c in rt): _err("route invalid characters")
        tc, th = int(max_temp_celsius) * 100, int(max_transit_hours)
        if not (MIN_TEMP_C_X100 <= tc <= MAX_TEMP_C_X100): _err("temperature ceiling")
        if not (1 <= th <= MAX_TRANSIT_HOURS): _err("transit SLA")
        fee, bond = int(freight_fee), int(required_carrier_bond)
        if not (0 < fee <= MAX_FREIGHT_FEE): _err("freight fee")
        if not (0 < bond <= MAX_FREIGHT_FEE): _err("carrier bond")
        now, dl = _now_seconds(), int(delivery_deadline_clock)
        if dl < now + MIN_DEADLINE_WINDOW_SECONDS: _err("minimum window")
        if dl > now + MAX_DEADLINE_WINDOW_SECONDS: _err("maximum window")
        self._lock_into_vault(shipper, fee); nid = int(self.shipment_count) + 1
        s = Shipment(u256(nid), bol, rt, shipper, ZERO_ADDRESS, i256(tc), u256(th * 60), u256(fee), u256(bond), u256(dl), u256(now))
        self._store(s); self.shipment_order.append(u256(nid)); self.shipment_count = u256(nid)
        return nid

    @gl.public.write.payable
    def accept_shipment_bid(self, shipment_id: u256) -> dict:
        carrier, val, k = gl.message.sender_address, int(gl.message.value), u256(int(shipment_id))
        if k not in self.shipments: return self._soft_fail(carrier, val, "shipment does not exist")
        s = self.shipments[k]
        if s.status != STATUS_OPEN: return self._soft_fail(carrier, val, "not open")
        if carrier == s.shipper: return self._soft_fail(carrier, val, "own carrier")
        now = _now_seconds()
        if now >= int(s.delivery_deadline_clock): return self._soft_fail(carrier, val, "deadline already passed")
        bond = int(s.required_carrier_bond)
        if bond > 0 and val < bond: return self._soft_fail(carrier, val, "carrier bond")
        if val > bond:
            surplus = val - bond; self._route_native_bond(carrier, surplus)
            self.native_custody_balance = u256(int(self.native_custody_balance) + surplus)
            self.last_payable_rejection[carrier] = "Overpaid bond surplus credited"
        else: self.last_payable_rejection[carrier] = ""
        if bond > 0:
            self.active_carrier_bonds = u256(int(self.active_carrier_bonds) + bond)
            self.native_custody_balance = u256(int(self.native_custody_balance) + bond)
        s.carrier, s.accepted_at, s.status = carrier, u256(now), STATUS_CARRIER_ACCEPTED
        self._store(s); return {"ok": True, "shipment_id": int(shipment_id), "status": s.status, "carrier": str(carrier)}

    @gl.public.write.payable
    def deposit_challenge_bond(self, shipment_id: u256, reason: str = "") -> dict:
        c, val, k = gl.message.sender_address, int(gl.message.value), u256(int(shipment_id))
        if k not in self.shipments: return self._soft_fail(c, val, "shipment does not exist")
        s = self.shipments[k]
        if s.status not in (STATUS_CARRIER_ACCEPTED, STATUS_MANIFEST_SUBMITTED, STATUS_AUDIT_VERIFIED):
            return self._soft_fail(c, val, "not eligible")
        if val <= 0: return self._soft_fail(c, val, "must be positive")
        min_b = int(s.required_carrier_bond) if int(s.required_carrier_bond) > 0 else 1000
        if val < min_b: return self._soft_fail(c, val, "carrier bond")
        self.active_challenge_bonds = u256(int(self.active_challenge_bonds) + val)
        self.native_custody_balance = u256(int(self.native_custody_balance) + val)
        self.last_payable_rejection[c] = ""
        s.challenger, s.challenge_bond = c, u256(val)
        s.challenge_reason, s.challenged_at, s.status = str(reason)[:MAX_EVIDENCE_EXCERPT_CHARS], u256(_now_seconds()), STATUS_CHALLENGED
        self._store(s); return {"ok": True, "shipment_id": int(shipment_id), "status": s.status, "challenge_bond": val}

    @gl.public.write
    def submit_delivery_manifest(self, shipment_id: u256, manifest_url: str, thermal_log_url: str = "") -> bool:
        s = self._require_shipment(shipment_id)
        if s.status not in (STATUS_CARRIER_ACCEPTED, STATUS_CHALLENGED): _err("not ready")
        if gl.message.sender_address != s.carrier: _err("only the assigned carrier")
        now = _now_seconds()
        if now > int(s.delivery_deadline_clock): _err("deadline already passed")
        s.manifest_url = _validate_manifest_url(manifest_url)
        s.thermal_log_url = _validate_manifest_url(thermal_log_url) if thermal_log_url else s.manifest_url
        s.manifest_submitted_at, s.status = u256(now), STATUS_MANIFEST_SUBMITTED
        self._store(s)
        return True

    @gl.public.write
    def verify_cold_chain_delivery(self, shipment_id: u256) -> dict:
        s = self._require_shipment(shipment_id)
        if s.status not in (STATUS_MANIFEST_SUBMITTED, STATUS_CHALLENGED): _err("not awaiting live verification")
        bol, m_url, t_url = str(s.bill_of_lading_id), str(s.manifest_url), str(s.thermal_log_url)
        max_t, max_m, fee, bond = int(s.max_temp_c_x100), int(s.max_transit_minutes), int(s.freight_fee), int(s.required_carrier_bond)
        s.status = STATUS_AUDIT_IN_PROGRESS
        self._store(s)

        def _arb_verdict(est, m_ok, t_ok, band, ibps, fbps, cp, br, cc, pt, tm, tb, to, exc):
            return {"bill_of_lading_id": bol, "evidence_verification_status": est, "manifest_verified": m_ok, "thermal_log_verified": t_ok, "settlement_band": band, "quantized_integrity_bps": ibps, "carrier_fee_bps": fbps, "carrier_payout": cp, "buyer_rebate": br, "customs_cleared": cc, "peak_temp_c_x100": pt, "transit_minutes": tm, "temp_breached": tb, "transit_over": to, "evidence_excerpt": exc}

        def fetch_and_arbitrate():
            m_ok, t_ok, m_text, t_text = False, False, "", ""
            try:
                rm = _sanitize_manifest_text(gl.nondet.web.render(m_url, mode="text"))
                if len(rm.strip()) >= MIN_SUBSTANTIVE_CHARS:
                    if bol.lower() not in rm.lower(): _err("manifest does not bind bill_of_lading_id")
                    m_ok, m_text = True, rm
            except Exception as e:
                if "does not bind" in str(e): raise
            try:
                rt = _sanitize_manifest_text(gl.nondet.web.render(t_url, mode="text"))
                if len(rt.strip()) >= MIN_SUBSTANTIVE_CHARS and bol.lower() in rt.lower(): t_ok, t_text = True, rt
            except Exception: pass
            if not m_ok or not t_ok:
                return _arb_verdict(EVID_FAIL_CLOSED, m_ok, t_ok, BAND_FAIL_CLOSED, 0, 0, 0, 0, False, 0, 0, False, False, "FAIL_CLOSED: live evidence unavailable")
            comb = m_text + "\n" + t_text
            cm = re.search(r"customs\s+status\s*:\s*(cleared|rejected)", comb, re.I)
            tm = re.search(r"peak\s+(?:cargo\s+)?temperature\s*:\s*(-?\d+(?:\.\d+)?)", comb, re.I)
            trm = re.search(r"transit\s+time\s*:\s*(\d+(?:\.\d+)?)", comb, re.I)
            if not cm or not tm or not trm: _err("manifest is missing machine-readable cold-chain fields")
            p = _parse_dual_evidence(m_text, t_text, bol)
            d_cc, d_tv, d_tr = cm.group(1).lower() == "cleared", _coerce_number(tm.group(1)), _coerce_number(trm.group(1))
            fb_det = _compute_fulfilment_band(True, d_cc, int(round(d_tv * 100.0)), max_t, int(round(d_tr * 60.0)), max_m, fee, bond)
            cc, pt, tm = d_cc, int(round(d_tv * 100.0)), int(round(d_tr * 60.0))
            att_cc, att_pt, att_tm = bool(p["customs_cleared"]), int(p["peak_temp_c_x100"]), int(p["transit_minutes"])
            fb_att = _compute_fulfilment_band(True, att_cc, att_pt, max_t, att_tm, max_m, fee, bond)
            if fb_det["fulfilment_band"] != fb_att["fulfilment_band"]:
                _err("disagrees with the machine-readable manifest")
            d = fb_det; return _arb_verdict(EVID_VERIFIED, True, True, d["fulfilment_band"], d["quantized_integrity_bps"], d["carrier_fee_bps"], d["carrier_payout"], d["shipper_refund"], cc, pt, tm, d["temp_breached"], d["transit_over"], p["evidence_excerpt"])

        c = gl.eq_principle.prompt_comparative(fetch_and_arbitrate, MANIFEST_PRINCIPLE)
        if not isinstance(c, dict): _llm_err("consensus payload is not an object")
        now, est = _now_seconds(), str(c.get("evidence_verification_status", ""))
        s.evidence_verification_status, s.manifest_verified, s.thermal_log_verified = est, bool(c.get("manifest_verified")), bool(c.get("thermal_log_verified"))
        s.evidence_excerpt, s.audited_at = str(c.get("evidence_excerpt", ""))[:MAX_EVIDENCE_EXCERPT_CHARS], u256(now)

        if est == EVID_FAIL_CLOSED:
            s.fulfilment_band, s.status, s.audit_note = BAND_FAIL_CLOSED, STATUS_AUDIT_VERIFIED, "FAIL_CLOSED: dual live evidence check failed; settlement blocked"
            self._store(s); return self._shipment_view(s)

        cc, pt, tm = bool(c.get("customs_cleared")), int(c.get("peak_temp_c_x100", 0)), int(c.get("transit_minutes", 0))
        rec = _compute_fulfilment_band(True, cc, pt, max_t, tm, max_m, fee, bond)
        if str(c.get("settlement_band", "")) != rec["fulfilment_band"]: _err("disagrees with the machine-readable manifest")

        s.customs_cleared, s.temp_breached, s.transit_over = cc, bool(rec["temp_breached"]), bool(rec["transit_over"])
        s.recorded_temp_c_x100, s.recorded_transit_minutes = i256(pt), u256(tm)
        s.fulfilment_band, s.quantized_integrity_bps, s.carrier_fee_bps = str(rec["fulfilment_band"]), u256(int(rec["quantized_integrity_bps"])), u256(int(rec["carrier_fee_bps"]))
        s.audit_note = f"dual consensus band {rec['fulfilment_band']}; cc {cc}; tb {rec['temp_breached']}"
        s.status = STATUS_AUDIT_VERIFIED
        self._store(s); return self._shipment_view(s)

    @gl.public.write
    def audit_shipment_fulfilment_live(self, sid: u256) -> dict: return self.verify_cold_chain_delivery(sid)

    @gl.public.write
    def claim_shipment_settlement(self, shipment_id: u256) -> dict:
        s = self._require_shipment(shipment_id)
        if s.status != STATUS_AUDIT_VERIFIED: _err("no consensus verdict")
        if s.fulfilment_band == BAND_FAIL_CLOSED: _err("fail-closed cannot be settled")
        if s.carrier == ZERO_ADDRESS: _err("no carrier")
        fee, bond = int(s.freight_fee), int(s.required_carrier_bond)
        v = _compute_fulfilment_band(True, bool(s.customs_cleared), int(s.recorded_temp_c_x100), int(s.max_temp_c_x100), int(s.recorded_transit_minutes), int(s.max_transit_minutes), fee, bond)
        if str(v["fulfilment_band"]) != str(s.fulfilment_band): _err("stored band disagrees with invariant helper")
        cp, sr = int(v["carrier_payout"]), int(v["shipper_refund"])
        if cp + sr != fee: _err("split does not conserve fee")
        self._pay_from_vault(s.carrier, cp); self._pay_from_vault(s.shipper, sr)
        c_to = s.carrier if s.fulfilment_band in (BAND_FULL, BAND_LATE) else s.shipper
        ch_to = s.challenger if s.fulfilment_band == BAND_SPOILAGE else s.carrier
        cbr, chr = self._finalize_terminal_bonds(s, c_to, ch_to)
        s.carrier_payout, s.shipper_refund, s.slash_amount = u256(cp), u256(sr), u256(int(v["slash_amount"]))
        s.status, s.settled_at = STATUS_SETTLED, u256(_now_seconds())
        self._store(s)
        return {"shipment_id": int(s.shipment_id), "fulfilment_band": s.fulfilment_band, "carrier_payout": cp, "shipper_refund": sr, "bond_refund": cbr, "carrier_bond_refund": cbr, "challenger_bond_refund": chr, "slash_amount": int(s.slash_amount), "conserved_fpt": fee}

    @gl.public.write
    def propose_mutual_release(self, shipment_id: u256, carrier_payout_bps: u256) -> dict:
        caller = gl.message.sender_address
        s = self._require_shipment(shipment_id)
        if s.status not in (STATUS_CARRIER_ACCEPTED, STATUS_MANIFEST_SUBMITTED, STATUS_CHALLENGED):
            _err("cannot be released")
        if caller != s.shipper and caller != s.carrier: _err("only the shipper or the carrier")
        bps = int(carrier_payout_bps)
        if not (0 <= bps <= BPS_DENOMINATOR): _err("bps out of range")
        if caller == s.shipper: s.shipper_approved, s.shipper_bps = True, u256(bps)
        else: s.carrier_approved, s.carrier_bps = True, u256(bps)
        res = {"shipment_id": int(s.shipment_id), "status": s.status, "settled": False, "shipper_approved": bool(s.shipper_approved), "carrier_approved": bool(s.carrier_approved), "shipper_bps": int(s.shipper_bps), "carrier_bps": int(s.carrier_bps)}
        if not (s.shipper_approved and s.carrier_approved): self._store(s); return res
        if s.shipper_bps != s.carrier_bps:
            self._store(s); res["reason"] = "co-signature bps mismatch, release not executed"; return res
        fee = int(s.freight_fee)
        cp = fee * bps // BPS_DENOMINATOR; sr = fee - cp
        self._pay_from_vault(s.carrier, cp); self._pay_from_vault(s.shipper, sr)
        cbr, chr = self._finalize_terminal_bonds(s, s.carrier, s.challenger)
        s.carrier_payout, s.shipper_refund, s.slash_amount = u256(cp), u256(sr), z256
        s.carrier_fee_bps, s.mutual_release_bps = u256(bps), u256(bps)
        s.fulfilment_band, s.status, s.settled_at = BAND_MUTUAL, STATUS_SETTLED, u256(_now_seconds())
        self._store(s)
        return {"shipment_id": int(s.shipment_id), "status": s.status, "settled": True, "fulfilment_band": s.fulfilment_band, "carrier_payout": cp, "shipper_refund": sr, "bond_refund": cbr, "carrier_bond_refund": cbr, "carrier_payout_bps": bps, "conserved_total": fee}

    @gl.public.write
    def reclaim_expired_shipment(self, shipment_id: u256) -> dict:
        caller, s = gl.message.sender_address, self._require_shipment(shipment_id)
        if caller != s.shipper: _err("only the shipper can reclaim")
        if s.status == STATUS_MANIFEST_SUBMITTED: _err("manifest submitted on time, reclaim is blocked pending verification")
        if s.status in (STATUS_AUDIT_IN_PROGRESS, STATUS_AUDIT_VERIFIED): _err("live verification already ran")
        if s.status not in (STATUS_OPEN, STATUS_CARRIER_ACCEPTED, STATUS_CHALLENGED): _err("cannot be reclaimed")
        now = _now_seconds()
        if now < int(s.delivery_deadline_clock): _err("deadline has not passed yet")
        fee = int(s.freight_fee)
        self._pay_from_vault(s.shipper, fee)
        cbr, chr = self._finalize_terminal_bonds(s, s.shipper, s.challenger)
        s.shipper_refund, s.carrier_payout, s.slash_amount = u256(fee), z256, z256
        s.fulfilment_band, s.status, s.settled_at = "EXPIRED_RECLAIM", STATUS_RECLAIMED, u256(now)
        has_b = int(s.required_carrier_bond) > 0 and s.carrier != ZERO_ADDRESS
        s.audit_note = "timed reclaim; bond forfeited" if has_b else "timed reclaim"
        self._store(s)
        return {"shipment_id": int(s.shipment_id), "status": s.status, "shipper_refund": fee, "carrier_bond_forfeited": has_b}

    @gl.public.write
    def withdraw_refund(self, amount: u256) -> dict: return self._dispatch_refund(gl.message.sender_address, int(amount))
    @gl.public.write
    def claim_refundable_balance(self) -> dict: return self._dispatch_refund(gl.message.sender_address, 0)
