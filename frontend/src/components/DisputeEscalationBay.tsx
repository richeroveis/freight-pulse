import { useState } from "react";
import { Handshake, Scale, ShieldAlert, ArrowRight, CheckCircle2, AlertTriangle, Send } from "lucide-react";
import type { Shipment } from "../types";
import { Panel, SectionTitle } from "./ui";
import { formatFpt, shortAddress } from "../lib/format";
import { walletClient, type WalletSession } from "../lib/wallet";
import { CONTRACT_ADDRESS } from "../config";

interface DisputeEscalationBayProps {
  shipment: Shipment | undefined;
  session: WalletSession | null;
  onRefresh?: () => void;
}

export function DisputeEscalationBay({ shipment, session, onRefresh }: DisputeEscalationBayProps) {
  const [shipperBps, setShipperBps] = useState(5000);
  const [carrierBps, setCarrierBps] = useState(5000);
  const [disputeUrl, setDisputeUrl] = useState("");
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
      const tx = await client.writeContract({
        address: CONTRACT_ADDRESS,
        functionName: "co_sign_settlement_split",
        args: [shipment.shipment_id, shipperBps, carrierBps],
        value: 0n,
      });
      const txHash = typeof tx === "object" && tx !== null && "hash" in tx ? (tx as any).hash : String(tx);
      setTxMessage(`Co-sign transaction submitted: ${shortAddress(txHash)}. Awaiting finalization...`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to co-sign split");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleRaiseDispute() {
    if (!session || !shipment || !disputeUrl) return;
    setActionBusy(true);
    setTxMessage(null);
    try {
      const client = walletClient(session);
      const tx = await client.writeContract({
        address: CONTRACT_ADDRESS,
        functionName: "raise_customs_manifest_dispute",
        args: [shipment.shipment_id, disputeUrl],
        value: 10000n, // 10,000 wei challenger bond
      });
      const txHash = typeof tx === "object" && tx !== null && "hash" in tx ? (tx as any).hash : String(tx);
      setTxMessage(`Dispute challenge submitted with 10,000 wei bond: ${shortAddress(txHash)}`);
      if (onRefresh) onRefresh();
    } catch (err) {
      setTxMessage(err instanceof Error ? err.message : "Failed to submit challenge");
    } finally {
      setActionBusy(false);
    }
  }

  const isMutualSettled = shipment.fulfilment_band === "MUTUAL_RELEASE_CO_SIGNED";
  const hasDispute = shipment.customs_dispute_active;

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
          {/* Section A: 2-Party Mutual Co-Sign Bay */}
          <div className="rounded-xl border border-rail/70 bg-bridge/30 p-4 space-y-4">
            <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
              <div className="flex items-center gap-2">
                <Handshake size={16} className="text-ice" />
                <span className="text-xs font-semibold uppercase tracking-wider text-white">2-Party Mutual Settlement</span>
              </div>
              <span className="text-[11px] text-mist">Shipper + Carrier Co-Signing</span>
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

          {/* Section B: Port Customs Dispute Escalation */}
          <div className="rounded-xl border border-rail/70 bg-bridge/30 p-4 space-y-4">
            <div className="flex items-center justify-between border-b border-rail/40 pb-2.5">
              <div className="flex items-center gap-2">
                <Scale size={16} className="text-amber" />
                <span className="text-xs font-semibold uppercase tracking-wider text-white">Customs Manifest Dispute Escalation</span>
              </div>
              <span className="text-[11px] text-amber font-mono">10,000 wei Bond</span>
            </div>

            <p className="text-xs text-mist">
              If port authorities or third parties contest carrier customs clearance, an adversarial challenge can be filed with an attached native GEN challenge bond.
            </p>

            {hasDispute ? (
              <div className="rounded-lg border border-coral/40 bg-coral/10 p-3 text-xs space-y-1.5">
                <div className="flex items-center gap-2 text-coral font-semibold">
                  <AlertTriangle size={15} /> Active Dispute Pending Re-Evaluation
                </div>
                <div className="text-[11px] text-mist">
                  Challenger: <span className="font-mono text-white">{shortAddress(shipment.challenger || "")}</span>
                  <br />
                  Bond Staked: <span className="font-mono text-white">{shipment.challenge_bond?.toLocaleString() || "10,000"} wei</span>
                </div>
              </div>
            ) : (
              <div className="space-y-3">
                <input
                  type="text"
                  value={disputeUrl}
                  onChange={(e) => setDisputeUrl(e.target.value)}
                  placeholder="URL of contradictory customs seizure or notice..."
                  className="w-full rounded-lg border border-rail bg-black/40 px-3 py-2 font-mono text-xs text-white placeholder:text-mist/50 focus:border-amber focus:outline-none"
                  disabled={shipment.status === "SETTLED"}
                />

                <button
                  type="button"
                  onClick={handleRaiseDispute}
                  disabled={actionBusy || !session || !disputeUrl || shipment.status === "SETTLED"}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-lg bg-amber text-slate-950 px-4 py-2.5 text-xs font-semibold hover:bg-amber/90 transition disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  <ShieldAlert size={14} />
                  Stake 10,000 wei & Escalate Dispute
                </button>
              </div>
            )}

            <div className="text-[11px] text-mist space-y-1">
              <span className="font-medium text-white">Challenge Bond Routing Guarantee:</span>
              <p>
                100% of the challenge bond is conserved. If the challenge succeeds, the bond is refunded with penalty awards. If rejected, it routes to the honest party.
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
