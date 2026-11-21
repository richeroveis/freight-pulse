import { useState } from "react";
import { CheckCircle2, XCircle, AlertTriangle, ExternalLink, ShieldAlert, Cpu, FileText, Activity } from "lucide-react";
import type { Shipment } from "../types";
import { Panel, SectionTitle } from "./ui";

interface ManifestInspectorProps {
  shipment: Shipment | undefined;
}

export function ManifestInspector({ shipment }: ManifestInspectorProps) {
  const [selectedTab, setSelectedTab] = useState<"manifest" | "thermal" | "rules">("manifest");

  if (!shipment) {
    return (
      <Panel>
        <SectionTitle
          eyebrow="Milestone v1 Consensus Engine"
          title="Dual-Source Customs & Thermal Manifest Inspector"
        />
        <div className="p-8 text-center text-sm text-mist">
          Select a shipment order to inspect dual-source verification telemetry.
        </div>
      </Panel>
    );
  }

  const isFailClosed = shipment.fulfilment_band === "EVIDENCE_UNAVAILABLE_FAIL_CLOSED";
  const isVerified = shipment.manifest_verified && shipment.thermal_log_verified;
  const integrityPct = shipment.quantized_integrity_bps !== undefined
    ? (shipment.quantized_integrity_bps / 100).toFixed(2)
    : "100.00";
  const targetPct = shipment.target_integrity_bps !== undefined
    ? (shipment.target_integrity_bps / 100).toFixed(2)
    : "95.00";

  return (
    <Panel className="border-rail/80 bg-deck/90">
      <SectionTitle
        eyebrow="Milestone v1 Consensus Engine"
        title="Dual-Source Customs & Thermal Manifest Inspector"
        action={
          <div className="flex items-center gap-2">
            {isFailClosed ? (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-coral/40 bg-coral/10 px-2.5 py-1 text-xs font-semibold text-coral">
                <ShieldAlert size={14} /> FAIL-CLOSED ENFORCED
              </span>
            ) : isVerified ? (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-teal/40 bg-teal/10 px-2.5 py-1 text-xs font-semibold text-teal">
                <CheckCircle2 size={14} /> DUAL SOURCES VERIFIED
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-amber/40 bg-amber/10 px-2.5 py-1 text-xs font-semibold text-amber">
                <Activity size={14} /> {shipment.evidence_verification_status || "PENDING AUDIT"}
              </span>
            )}
          </div>
        }
      />

      <div className="p-5 space-y-5">
        {/* Verification Status Badges */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="rounded-lg border border-rail/60 bg-bridge/50 p-3.5">
            <div className="flex items-center justify-between text-xs text-mist">
              <span>Port Customs Manifest</span>
              {shipment.manifest_verified ? (
                <CheckCircle2 size={15} className="text-teal" />
              ) : isFailClosed ? (
                <XCircle size={15} className="text-coral" />
              ) : (
                <Activity size={15} className="text-amber" />
              )}
            </div>
            <div className="mt-1.5 font-mono text-sm font-medium text-white">
              {shipment.manifest_verified ? "PASSED (Live Render)" : isFailClosed ? "FAILED / UNREACHABLE" : "Pending Check"}
            </div>
            <div className="mt-1 text-[11px] text-mist truncate">
              {shipment.manifest_url || shipment.telemetry_manifest_url || "No URL bound"}
            </div>
          </div>

          <div className="rounded-lg border border-rail/60 bg-bridge/50 p-3.5">
            <div className="flex items-center justify-between text-xs text-mist">
              <span>Thermal Sensor Log</span>
              {shipment.thermal_log_verified ? (
                <CheckCircle2 size={15} className="text-teal" />
              ) : isFailClosed ? (
                <XCircle size={15} className="text-coral" />
              ) : (
                <Activity size={15} className="text-amber" />
              )}
            </div>
            <div className="mt-1.5 font-mono text-sm font-medium text-white">
              {shipment.thermal_log_verified ? "PASSED (Live Render)" : isFailClosed ? "UNAVAILABLE" : "Pending Check"}
            </div>
            <div className="mt-1 text-[11px] text-mist truncate">
              {shipment.thermal_log_url || shipment.telemetry_manifest_url || "No URL bound"}
            </div>
          </div>

          <div className="rounded-lg border border-rail/60 bg-bridge/50 p-3.5">
            <div className="flex items-center justify-between text-xs text-mist">
              <span>Quantized Integrity</span>
              <Cpu size={15} className="text-ice" />
            </div>
            <div className="mt-1.5 font-mono text-sm font-medium text-white">
              {integrityPct}% <span className="text-xs text-mist font-normal">(target {targetPct}%)</span>
            </div>
            <div className="mt-1 text-[11px] text-mist">
              Discrete 250-bps settlement grid
            </div>
          </div>

          <div className="rounded-lg border border-rail/60 bg-bridge/50 p-3.5">
            <div className="flex items-center justify-between text-xs text-mist">
              <span>Customs Clearance</span>
              {shipment.customs_cleared ? (
                <CheckCircle2 size={15} className="text-teal" />
              ) : (
                <XCircle size={15} className="text-coral" />
              )}
            </div>
            <div className="mt-1.5 font-mono text-sm font-medium text-white">
              {shipment.customs_cleared ? "CLEARED BY AUTHORITIES" : "NOT CLEARED / HELD"}
            </div>
            <div className="mt-1 text-[11px] text-mist">
              Carrier fee slashed if uncleared
            </div>
          </div>
        </div>

        {/* Fail-Closed Guard Banner if active */}
        {isFailClosed && (
          <div className="rounded-lg border border-coral/50 bg-coral/10 p-4 text-xs text-coral space-y-1">
            <div className="flex items-center gap-2 font-semibold text-sm">
              <AlertTriangle size={16} /> Dual-Source Fail-Closed Protocol Engaged (Rule 4, 6, 9)
            </div>
            <p className="text-mist">
              One or both live telemetry sources (Customs Manifest or Cold-Chain Thermal Log) failed to return substantive proof (HTTP error or &lt; 32 characters).
              Under Milestone v1 fail-closed rules, the contract strictly refuses to settle or release cargo escrow based on unverifiable shipper claims.
            </p>
          </div>
        )}

        {/* URL Inspection & Live Sources Bar */}
        <div className="rounded-lg border border-rail/70 bg-bridge/30 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rail/40 pb-3">
            <div className="flex items-center gap-2">
              <FileText size={16} className="text-amber" />
              <span className="text-xs font-semibold uppercase tracking-wider text-white">Dual Verification Feeds</span>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setSelectedTab("manifest")}
                className={`rounded px-2.5 py-1 text-xs font-medium transition ${
                  selectedTab === "manifest"
                    ? "bg-amber text-slate-950 font-semibold"
                    : "text-mist hover:text-white hover:bg-bridge"
                }`}
              >
                Customs Manifest
              </button>
              <button
                type="button"
                onClick={() => setSelectedTab("thermal")}
                className={`rounded px-2.5 py-1 text-xs font-medium transition ${
                  selectedTab === "thermal"
                    ? "bg-amber text-slate-950 font-semibold"
                    : "text-mist hover:text-white hover:bg-bridge"
                }`}
              >
                Thermal Telemetry
              </button>
              <button
                type="button"
                onClick={() => setSelectedTab("rules")}
                className={`rounded px-2.5 py-1 text-xs font-medium transition ${
                  selectedTab === "rules"
                    ? "bg-amber text-slate-950 font-semibold"
                    : "text-mist hover:text-white hover:bg-bridge"
                }`}
              >
                12-Rule Audit Summary
              </button>
            </div>
          </div>

          <div className="mt-3 text-xs">
            {selectedTab === "manifest" && (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-mist">
                  <span>Carrier & Port Authority Manifest URL:</span>
                  {shipment.manifest_url && (
                    <a
                      href={shipment.manifest_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-amber hover:underline"
                    >
                      Open source in new tab <ExternalLink size={12} />
                    </a>
                  )}
                </div>
                <div className="rounded bg-black/40 p-3 font-mono text-[11px] text-ice break-all select-all">
                  {shipment.manifest_url || shipment.telemetry_manifest_url || "Awaiting carrier manifest submission"}
                </div>
                {shipment.evidence_excerpt && (
                  <div className="mt-2 text-mist">
                    <span className="font-semibold text-white">Parsed Manifest Excerpt:</span>
                    <pre className="mt-1 rounded bg-black/30 p-2 font-mono text-[11px] text-amber/90 whitespace-pre-wrap">
                      {shipment.evidence_excerpt}
                    </pre>
                  </div>
                )}
              </div>
            )}

            {selectedTab === "thermal" && (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-mist">
                  <span>Calibrated IoT Cold-Chain Log URL:</span>
                  {shipment.thermal_log_url && (
                    <a
                      href={shipment.thermal_log_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-amber hover:underline"
                    >
                      Open source in new tab <ExternalLink size={12} />
                    </a>
                  )}
                </div>
                <div className="rounded bg-black/40 p-3 font-mono text-[11px] text-ice break-all select-all">
                  {shipment.thermal_log_url || shipment.telemetry_manifest_url || "Awaiting cold-chain telemetry submission"}
                </div>
                <div className="grid grid-cols-2 gap-3 mt-2 text-[11px]">
                  <div className="rounded bg-black/30 p-2 text-mist">
                    Max Temp Allowed: <span className="font-mono text-white">{shipment.max_temp_celsius}°C</span>
                    <br />
                    Peak Recorded Temp: <span className={`font-mono font-semibold ${shipment.temp_breached ? "text-coral" : "text-teal"}`}>
                      {shipment.recorded_temp_celsius}°C
                    </span>
                  </div>
                  <div className="rounded bg-black/30 p-2 text-mist">
                    Max Allowed Transit: <span className="font-mono text-white">{shipment.max_transit_hours} hrs</span>
                    <br />
                    Actual Transit: <span className={`font-mono font-semibold ${shipment.transit_over ? "text-coral" : "text-teal"}`}>
                      {shipment.recorded_transit_hours} hrs
                    </span>
                  </div>
                </div>
              </div>
            )}

            {selectedTab === "rules" && (
              <div className="space-y-2 text-mist text-[11px]">
                <p className="text-white font-medium">Steward Compliance Guarantees:</p>
                <ul className="list-disc list-inside space-y-1">
                  <li><span className="text-white font-semibold">Rule 4 & 6:</span> Live web render of both sources via <code className="text-amber">gl.nondet.web.render</code>. No summary fallbacks.</li>
                  <li><span className="text-white font-semibold">Rule 5:</span> Fully compliant shipments (zero breach, full customs clearance) are strictly guaranteed 0 wei slash.</li>
                  <li><span className="text-white font-semibold">Rule 9:</span> Validator comparative prompt enforces 100% exact consensus on fulfilment band, breach status, and payout splits.</li>
                  <li><span className="text-white font-semibold">Audit Verdict:</span> <span className="font-mono text-white">{shipment.audit_note || "Consensus evaluation in progress"}</span></li>
                </ul>
              </div>
            )}
          </div>
        </div>
      </div>
    </Panel>
  );
}
