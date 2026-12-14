import { useState } from "react";
import { Handshake, Scale, ShieldAlert, CheckCircle2, AlertTriangle, Send, RefreshCw } from "lucide-react";
import type { Shipment } from "../types";
import { Panel, SectionTitle } from "./ui";
import { formatFpt, shortAddress } from "../lib/format";
import { walletClient, type WalletSession } from "../lib/wallet";
import { CONTRACT_ADDRESS } from "../config";
import {
  submitChallengeBond,
  submitMutualReleaseCoSign,
  submitReAuditVerification,
  validateDistinctEvidenceUrls,
} from "../lib/panels";

interface DisputeEscalationBayProps {
  shipment: Shipment | undefined;
  session: WalletSession | null;
  onRefresh?: () => void;
}

export function DisputeEscalationBay({ shipment, session, onRefresh }: DisputeEscalationBayProps) {
  const [shipperBps, setShipperBps] = useState(5000);
  const [carrierBps, setCarrierBps] = useState(5000);
  const [disputeReason, setDisputeReason] = useState("");
  const [manifestUrl, setManifestUrl] = useState("");
  const [thermalLogUrl, setThermalLogUrl] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [txMessage, setTxMessage] = useState<string | null>(null);

  if (!shipment) {
    return (
      <Panel>
        <SectionTitle
          eyebrow="Maritime Dispute Resolution"
          title="Mutual Co-Sign & Dispute Escalation Bay"
        />
        <div className="p-8 text-center text-sm text-mist">
          Select a shipment order to view co-signing or dispute escalation options.
        </div>
      </Panel>
    );
  }

  function handleShipperSlider(value: number) {
    setShipperBps(value);
    setCarrierBps(10000 - value);
  }

  async function handleCoSign() {
    if (!session || !shipment) return;
    setActionBusy(true);
    setTxMessage(null);
    try {
      const client = walletClient(session);
      const txHash = await submitMutualReleaseCoSign(
        client as any,
        CONTRACT_ADDRESS,
        shipment.shipment_id,
        carrierBps,
      );
      setTxMessage(`Co-sign propose_mutual_release submitted: ${shortAddress(txHash)}. Awaiting finalization...`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to co-sign split");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleRaiseDispute() {
    if (!session || !shipment) return;
    const urlCheck = validateDistinctEvidenceUrls(manifestUrl, thermalLogUrl);
    if (!urlCheck.ok) {
      setTxMessage(urlCheck.error);
      return;
    }
    setActionBusy(true);
    setTxMessage(null);
    try {
      const client = walletClient(session);
      const bondWei = BigInt(Math.max(1000, shipment.required_carrier_bond || 10000));
      const txHash = await submitChallengeBond(
        client as any,
        CONTRACT_ADDRESS,
        shipment.shipment_id,
        disputeReason,
        manifestUrl,
        thermalLogUrl,
        bondWei,
      );
      setTxMessage(`Challenge deposit_challenge_bond submitted (${bondWei.toString()} wei): ${shortAddress(txHash)}`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to submit challenge");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleReAudit() {
    if (!session || !shipment) return;
    setActionBusy(true);
    setTxMessage(null);
    try {
      const client = walletClient(session);
      const txHash = await submitReAuditVerification(
        client as any,
        CONTRACT_ADDRESS,
        shipment.shipment_id,
      );
      setTxMessage(`Re-audit verify_cold_chain_delivery submitted: ${shortAddress(txHash)}.`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to trigger re-audit");
    } finally {
      setActionBusy(false);
    }
  }

  const isMutualSettled = shipment.fulfilment_band === "MUTUAL_RELEASE_CO_SIGNED";
  const hasDispute = Boolean(shipment.challenge_open || (shipment.challenge_bond ?? 0) > 0 || shipment.status === "CHALLENGED");
  const urlValidation = validateDistinctEvidenceUrls(manifestUrl, thermalLogUrl);
  const canChallenge = Boolean(session && urlValidation.ok && !hasDispute && shipment.status !== "SETTLED" && shipment.status !== "RECLAIMED");

  return (
    <Panel className="border-rail/80 bg-deck/90">
      <SectionTitle
        eyebrow="Maritime Dispute Resolution"
        title="Mutual Co-Sign & Dispute Escalation Bay"
        action={
          <div className="flex items-center gap-2">
            {isMutualSettled ? (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-teal/40 bg-teal/10 px-2.5 py-1 text-xs font-semibold text-teal">
                <CheckCircle2 size={14} /> MUTUAL RELEASE SETTLED
              </span>
            ) : hasDispute ? (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-coral/40 bg-coral/10 px-2.5 py-1 text-xs font-semibold text-coral">
                <ShieldAlert size={14} /> ACTIVE CUSTOMS DISPUTE
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-ice/40 bg-ice/10 px-2.5 py-1 text-xs font-semibold text-ice">
                <Handshake size={14} /> 2-PARTY RESOLUTION READY
              </span>
            )}
          </div>
        }
      />

      <div className="p-5 space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="rounded-xl border border-rail/70 bg-bridge/30 p-4 space-y-4">
            <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
              <div className="flex items-center gap-2">
                <Handshake size={16} className="text-ice" />
                <span className="text-xs font-semibold uppercase tracking-wider text-white">2-Party Mutual Settlement</span>
              </div>
              <span className="text-[11px] text-mist">propose_mutual_release</span>
            </div>

            <p className="text-xs text-mist">
              Both parties can agree on a custom basis point split without waiting for oracle adjudication. 100% of escrowed freight ({formatFpt(shipment.freight_fee, true)}) is released once co-signed.
            </p>

            <div className="space-y-3 rounded-lg bg-black/30 p-3.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-mist">Shipper Refund: <strong className="text-white font-mono">{shipperBps / 100}%</strong> ({formatFpt((shipment.freight_fee * shipperBps) / 10000, true)})</span>
                <span className="text-mist">Carrier Payout: <strong className="text-white font-mono">{carrierBps / 100}%</strong> ({formatFpt((shipment.freight_fee * carrierBps) / 10000, true)})</span>
              </div>
              <input
                type="range"
                min="0"
                max="10000"
                step="250"
                value={shipperBps}
                onChange={(e) => handleShipperSlider(Number(e.target.value))}
                className="w-full accent-amber cursor-pointer"
                disabled={isMutualSettled || shipment.status === "SETTLED"}
              />

              <div className="flex items-center justify-between pt-1 text-[11px] border-t border-rail/30">
                <div className="flex items-center gap-1.5">
                  <span className="text-mist">Shipper Signed:</span>
                  <span className={shipment.shipper_approved ? "text-teal font-semibold" : "text-mist"}>
                    {shipment.shipper_approved ? "YES" : "NO"}
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <span className="text-mist">Carrier Signed:</span>
                  <span className={shipment.carrier_approved ? "text-teal font-semibold" : "text-mist"}>
                    {shipment.carrier_approved ? "YES" : "NO"}
                  </span>
                </div>
              </div>
            </div>

            <button
              type="button"
              onClick={handleCoSign}
              disabled={actionBusy || !session || isMutualSettled || shipment.status === "SETTLED"}
              className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-ice/20 border border-ice/40 px-4 py-2.5 text-xs font-semibold text-ice hover:bg-ice/30 transition disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <Send size={14} />
              Submit Mutual Co-Sign Authorization
            </button>
          </div>

          <div className="rounded-xl border border-rail/70 bg-bridge/30 p-4 space-y-4">
            <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
              <div className="flex items-center gap-2">
                <Scale size={16} className="text-amber" />
                <span className="text-xs font-semibold uppercase tracking-wider text-white">Dual-Source Dispute & Re-Audit</span>
              </div>
              <span className="text-[11px] text-amber font-mono">{(shipment.required_carrier_bond || 10000).toLocaleString()} wei Bond</span>
            </div>

            <p className="text-xs text-mist">
              Submitting a challenge requires distinct public HTTPS URLs for BOTH the Customs Manifest and Cold-Chain Thermal Telemetry.
            </p>

            {hasDispute ? (
              <div className="rounded-lg border border-coral/40 bg-coral/10 p-3 text-xs space-y-2.5">
                <div className="flex items-center gap-2 text-coral font-semibold">
                  <AlertTriangle size={15} /> Active Challenge Pending Re-Audit
                </div>
                <div className="text-[11px] text-mist">
                  Challenger: <span className="font-mono text-white">{shortAddress(shipment.challenger || "")}</span>
                  <br />
                  Bond Staked: <span className="font-mono text-white">{(shipment.challenge_bond ?? 0).toLocaleString()} wei</span>
                </div>
                <button
                  type="button"
                  onClick={handleReAudit}
                  disabled={actionBusy || !session}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-amber text-slate-950 px-4 py-2 text-xs font-semibold hover:bg-amber/90 transition disabled:opacity-40"
                >
                  <RefreshCw size={14} />
                  Run Dual-Source Re-Audit (verify_cold_chain_delivery)
                </button>
              </div>
            ) : (
              <div className="space-y-2.5">
                <input
                  type="text"
                  value={disputeReason}
                  onChange={(e) => setDisputeReason(e.target.value)}
                  placeholder="Dispute reason (e.g. Customs hold or thermal excursion)..."
                  className="w-full rounded-lg border border-rail bg-black/40 px-3 py-2 text-xs text-white placeholder:text-mist/50 focus:border-amber focus:outline-none"
                  disabled={shipment.status === "SETTLED" || shipment.status === "RECLAIMED"}
                />
                <input
                  type="url"
                  value={manifestUrl}
                  onChange={(e) => setManifestUrl(e.target.value)}
                  placeholder="Required manifest_url (https://...)"
                  className="w-full rounded-lg border border-rail bg-black/40 px-3 py-2 font-mono text-xs text-white placeholder:text-mist/50 focus:border-amber focus:outline-none"
                  disabled={shipment.status === "SETTLED" || shipment.status === "RECLAIMED"}
                />
                <input
                  type="url"
                  value={thermalLogUrl}
                  onChange={(e) => setThermalLogUrl(e.target.value)}
                  placeholder="Required distinct thermal_log_url (https://...)"
                  className="w-full rounded-lg border border-rail bg-black/40 px-3 py-2 font-mono text-xs text-white placeholder:text-mist/50 focus:border-amber focus:outline-none"
                  disabled={shipment.status === "SETTLED" || shipment.status === "RECLAIMED"}
                />
                {!urlValidation.ok && (manifestUrl || thermalLogUrl) && (
                  <p className="text-[11px] text-coral">{urlValidation.error}</p>
                )}

                <button
                  type="button"
                  onClick={handleRaiseDispute}
                  disabled={actionBusy || !canChallenge}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-amber text-slate-950 px-4 py-2.5 text-xs font-semibold hover:bg-amber/90 transition disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ShieldAlert size={14} />
                  Stake Bond & Escalate Dispute
                </button>
              </div>
            )}

            <div className="text-[11px] text-mist space-y-1">
              <span className="font-medium text-white">Challenge Bond Routing Guarantee:</span>
              <p>
                100% of every challenge bond is conserved and accumulated in refundable_balances without overwriting prior bonds.
              </p>
            </div>
          </div>
        </div>

        {txMessage && (
          <div className="rounded-lg border border-amber/40 bg-amber/10 p-2.5 text-xs text-amber font-mono break-all">
            {txMessage}
          </div>
        )}
      </div>
    </Panel>
  );
}
