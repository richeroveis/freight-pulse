import { useState } from "react";
import { Coins, ShieldCheck, Wallet, ArrowDownRight, RefreshCw, CheckCircle2, Lock } from "lucide-react";
import type { VaultInvariants } from "../types";
import { Panel, SectionTitle } from "./ui";
import { formatFpt, shortAddress } from "../lib/format";
import { publicClient, walletClient, type WalletSession } from "../lib/wallet";
import { CONTRACT_ADDRESS } from "../config";
import {
  fetchRefundableBalance,
  submitClaimRefundableBalance,
  submitWithdrawRefund,
} from "../lib/panels";

interface CustodyDeskProps {
  invariants: VaultInvariants;
  session: WalletSession | null;
  onRefresh?: () => void;
}

export function CustodyDesk({ invariants, session, onRefresh }: CustodyDeskProps) {
  const [queryAddress, setQueryAddress] = useState(session?.address || "");
  const [refundableBalance, setRefundableBalance] = useState<number | null>(null);
  const [partialAmount, setPartialAmount] = useState("");
  const [lastRejection, setLastRejection] = useState<string | null>(null);
  const [loadingRefund, setLoadingRefund] = useState(false);
  const [actionBusy, setActionBusy] = useState(false);
  const [txMessage, setTxMessage] = useState<string | null>(null);

  async function checkRefundable(addrToCheck: string) {
    if (!addrToCheck || !addrToCheck.startsWith("0x")) return;
    setLoadingRefund(true);
    setTxMessage(null);
    try {
      const client = publicClient();
      const res = await fetchRefundableBalance(client, CONTRACT_ADDRESS, addrToCheck);
      setRefundableBalance(res.refundableWei);
      setLastRejection(res.lastRejection);
    } catch (err) {
      console.error(err);
      setRefundableBalance(0);
      setLastRejection("");
    } finally {
      setLoadingRefund(false);
    }
  }

  async function handlePartialWithdraw() {
    if (!session) return;
    const amt = Number(partialAmount);
    if (!Number.isFinite(amt) || amt <= 0) {
      setTxMessage("Enter a valid positive wei amount to withdraw.");
      return;
    }
    setActionBusy(true);
    setTxMessage(null);
    try {
      const client = walletClient(session);
      const txHash = await submitWithdrawRefund(client as any, CONTRACT_ADDRESS, amt);
      setTxMessage(`Partial withdraw_refund(${amt}) submitted: ${shortAddress(txHash)}.`);
      await checkRefundable(session.address);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to withdraw refund");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleClaimRefund() {
    if (!session) return;
    setActionBusy(true);
    setTxMessage(null);
    try {
      const client = walletClient(session);
      const txHash = await submitClaimRefundableBalance(client as any, CONTRACT_ADDRESS);
      setTxMessage(`Full claim_refundable_balance submitted: ${shortAddress(txHash)}.`);
      await checkRefundable(session.address);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to claim refundable balance");
    } finally {
      setActionBusy(false);
    }
  }

  const nativeCustody = invariants.native_custody_balance ?? 0;
  const carrierBonds = invariants.active_carrier_bonds ?? 0;
  const challengeBonds = invariants.active_challenge_bonds ?? 0;
  const refundableBonds = invariants.total_refundable_balances ?? 0;
  const isDomainBConserved = invariants.native_bonds_conserved ?? (nativeCustody === (carrierBonds + challengeBonds + refundableBonds));

  return (
    <Panel className="border-rail/80 bg-deck/90">
      <SectionTitle
        eyebrow="Strict Asset-Domain Separation & Accounting"
        title="Dual-Domain Custody Reconciliation Desk"
        action={
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-semibold ${
                invariants.conserved && isDomainBConserved
                  ? "border-teal/40 bg-teal/10 text-teal"
                  : "border-coral/40 bg-coral/10 text-coral"
              }`}
            >
              <ShieldCheck size={14} />
              {invariants.conserved && isDomainBConserved ? "0 WEI STRANDED RESIDUE" : "DISCREPANCY DETECTED"}
            </span>
          </div>
        }
      />

      <div className="p-5 space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-rail/80 bg-bridge/40 p-4 space-y-3">
            <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
              <div className="flex items-center gap-2">
                <Coins size={16} className="text-ice" />
                <span className="text-xs font-semibold uppercase tracking-wider text-white">Domain A: FPT Cargo Escrow</span>
              </div>
              <span className="text-[11px] font-mono text-ice">ERC-20 FPT</span>
            </div>

            <div className="space-y-2 text-xs">
              <div className="flex justify-between items-center text-mist">
                <span>Vault Custody Balance:</span>
                <span className="font-mono text-white font-medium">{formatFpt(invariants.vault_custody_balance, true)}</span>
              </div>
              <div className="flex justify-between items-center text-mist">
                <span>Active Locked Escrow:</span>
                <span className="font-mono text-white font-medium">{formatFpt(invariants.locked_escrow, true)}</span>
              </div>
              <div className="flex justify-between items-center text-mist">
                <span>Total Circulating Supply:</span>
                <span className="font-mono text-white font-medium">{formatFpt(invariants.total_supply, true)}</span>
              </div>
              <div className="flex justify-between items-center pt-2 border-t border-rail/30 text-[11px]">
                <span className="text-mist">Escrow Vault Conservation:</span>
                <span className={`font-mono font-semibold ${invariants.vault_matches_escrow ? "text-teal" : "text-coral"}`}>
                  {invariants.vault_matches_escrow ? "100% MATCH (0 FPT Drift)" : "DRIFT DETECTED"}
                </span>
              </div>
            </div>
            <p className="text-[11px] text-mist">
              Domain A only escrows shipper freight fees. Bonds or native GEN are strictly forbidden from polluting token balances.
            </p>
          </div>

          <div className="rounded-xl border border-rail/80 bg-bridge/40 p-4 space-y-3">
            <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
              <div className="flex items-center gap-2">
                <Lock size={16} className="text-amber" />
                <span className="text-xs font-semibold uppercase tracking-wider text-white">Domain B: Native GEN Bonds</span>
              </div>
              <span className="text-[11px] font-mono text-amber">Native GEN (wei)</span>
            </div>

            <div className="space-y-2 text-xs">
              <div className="flex justify-between items-center text-mist">
                <span>Total Native Bond Custody:</span>
                <span className="font-mono text-white font-medium">{nativeCustody.toLocaleString()} wei</span>
              </div>
              <div className="flex justify-between items-center text-mist">
                <span>Active Carrier Bonds:</span>
                <span className="font-mono text-white font-medium">{carrierBonds.toLocaleString()} wei</span>
              </div>
              <div className="flex justify-between items-center text-mist">
                <span>Active Challenge Bonds:</span>
                <span className="font-mono text-white font-medium">{challengeBonds.toLocaleString()} wei</span>
              </div>
              <div className="flex justify-between items-center text-mist">
                <span>Soft-Fail Refundable Ledger:</span>
                <span className="font-mono text-white font-medium">{refundableBonds.toLocaleString()} wei</span>
              </div>
              <div className="flex justify-between items-center pt-2 border-t border-rail/30 text-[11px]">
                <span className="text-mist">Native Bond Conservation:</span>
                <span className={`font-mono font-semibold ${isDomainBConserved ? "text-teal" : "text-coral"}`}>
                  {isDomainBConserved ? "100% CONSERVED (0 wei Stranded)" : "RESIDUE DETECTED"}
                </span>
              </div>
            </div>
            <p className="text-[11px] text-mist">
              Domain B holds carrier bids and dispute bonds. 100% is explicitly routed upon terminal settlement or returned without loss.
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-rail/70 bg-bridge/30 p-4 space-y-3">
          <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
            <div className="flex items-center gap-2">
              <Wallet size={16} className="text-teal" />
              <span className="text-xs font-semibold uppercase tracking-wider text-white">Claimant EOA Native Payout & Soft-Fail Refunds</span>
            </div>
            <span className="text-[11px] text-mist">Dispatched via IEoaRecipient.emit_transfer</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-3 pt-1">
            <div className="md:col-span-2 flex gap-2">
              <input
                type="text"
                value={queryAddress}
                onChange={(e) => setQueryAddress(e.target.value)}
                placeholder="Enter EOA address (0x...)"
                className="flex-1 rounded-lg border border-rail bg-black/40 px-3 py-2 font-mono text-xs text-white placeholder:text-mist/50 focus:border-amber focus:outline-none"
              />
              <button
                type="button"
                onClick={() => checkRefundable(queryAddress)}
                disabled={loadingRefund || !queryAddress}
                className="inline-flex items-center gap-1.5 rounded-lg border border-rail bg-bridge px-3 py-2 text-xs font-medium text-white hover:bg-rail/60 disabled:opacity-50"
              >
                <RefreshCw size={13} className={loadingRefund ? "animate-spin" : ""} />
                Check
              </button>
            </div>

            <div className="flex gap-2">
              <input
                type="number"
                min="1"
                value={partialAmount}
                onChange={(e) => setPartialAmount(e.target.value)}
                placeholder="Partial wei"
                className="w-full rounded-lg border border-rail bg-black/40 px-3 py-2 font-mono text-xs text-white placeholder:text-mist/50 focus:border-amber focus:outline-none"
              />
              <button
                type="button"
                onClick={handlePartialWithdraw}
                disabled={actionBusy || !session || !partialAmount}
                className="inline-flex items-center gap-1.5 rounded-lg border border-teal/40 bg-teal/15 px-3 py-2 text-xs font-semibold text-teal hover:bg-teal/25 disabled:opacity-40 disabled:cursor-not-allowed whitespace-nowrap"
              >
                Withdraw
              </button>
            </div>

            <div className="flex items-center justify-end gap-2">
              <button
                type="button"
                onClick={handleClaimRefund}
                disabled={actionBusy || !session || refundableBalance === 0 || refundableBalance === null}
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-lg bg-teal px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-teal/90 disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <ArrowDownRight size={14} />
                Claim Full GEN
              </button>
            </div>
          </div>

          {refundableBalance !== null && (
            <div className="rounded-lg bg-black/30 p-3 text-xs flex flex-wrap items-center justify-between gap-2">
              <div>
                <span className="text-mist">Refundable Balance for {shortAddress(queryAddress)}: </span>
                <span className="font-mono font-semibold text-white">{refundableBalance.toLocaleString()} wei</span>
                {lastRejection && (
                  <span className="block mt-0.5 text-[11px] text-amber">
                    Notice: {lastRejection}
                  </span>
                )}
              </div>
              {refundableBalance > 0 && (
                <span className="text-[11px] text-teal flex items-center gap-1">
                  <CheckCircle2 size={13} /> Available for immediate withdrawal
                </span>
              )}
            </div>
          )}

          {txMessage && (
            <div className="rounded-lg border border-amber/40 bg-amber/10 p-2.5 text-xs text-amber font-mono break-all">
              {txMessage}
            </div>
          )}
        </div>
      </div>
    </Panel>
  );
}
