import { TransactionStatus } from "genlayer-js/types";
import { CONTRACT_ADDRESS } from "../config";
import type {
  Band,
  DashboardData,
  Shipment,
  SettlementInput,
  SettlementSplit,
  TokenMetadata,
  VaultInvariants,
} from "../types";
import { computeFulfilmentSplit } from "./settlement";
import { publicClient, type WalletSession, walletClient } from "./wallet";

export function toNum(value: unknown): number {
  if (typeof value === "bigint") return Number(value);
  if (typeof value === "number") return Number.isFinite(value) ? value : 0;
  if (typeof value === "string") {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : 0;
  }
  return 0;
}

function toBool(value: unknown): boolean {
  return value === true || value === 1 || value === "true";
}

function toStr(value: unknown, fallback = ""): string {
  return typeof value === "string" ? value : fallback;
}

const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

async function withRetry<T>(task: () => Promise<T>, attempts = 3): Promise<T> {
  let lastError: unknown;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      return await task();
    } catch (error) {
      lastError = error;
      const message = error instanceof Error ? error.message : String(error);
      const rateLimited = message.includes("429") || message.toLowerCase().includes("rate");
      await sleep(rateLimited ? 1200 * (attempt + 1) : 350 * (attempt + 1));
    }
  }
  throw lastError instanceof Error ? lastError : new Error(String(lastError));
}

export function normalizeShipment(raw: Record<string, unknown>): Shipment {
  return {
    shipment_id: toNum(raw.shipment_id),
    bill_of_lading_id: toStr(raw.bill_of_lading_id),
    route: toStr(raw.route),
    shipper: toStr(raw.shipper),
    carrier: toStr(raw.carrier),
    carrier_assigned: toBool(raw.carrier_assigned),
    max_temp_celsius: String(raw.max_temp_celsius ?? "0.00"),
    max_temp_c_x100: toNum(raw.max_temp_c_x100),
    max_transit_hours: String(raw.max_transit_hours ?? "0.00"),
    max_transit_minutes: toNum(raw.max_transit_minutes),
    freight_fee: toNum(raw.freight_fee),
    required_carrier_bond: toNum(raw.required_carrier_bond),
    delivery_deadline_clock: toNum(raw.delivery_deadline_clock),
    created_at: toNum(raw.created_at),
    status: toStr(raw.status, "OPEN") as Shipment["status"],
    telemetry_manifest_url: toStr(raw.telemetry_manifest_url),
    manifest_url: toStr(raw.manifest_url),
    thermal_log_url: toStr(raw.thermal_log_url),
    evidence_verification_status: toStr(raw.evidence_verification_status, "PENDING"),
    manifest_verified: toBool(raw.manifest_verified),
    thermal_log_verified: toBool(raw.thermal_log_verified),
    quantized_integrity_bps: toNum(raw.quantized_integrity_bps),
    target_integrity_bps: toNum(raw.target_integrity_bps),
    challenger: toStr(raw.challenger),
    challenge_bond: toNum(raw.challenge_bond),
    challenge_open: toBool(raw.challenge_open),
    challenge_manifest_url: toStr(raw.challenge_manifest_url),
    challenge_thermal_log_url: toStr(raw.challenge_thermal_log_url),
    customs_dispute_active: toBool(raw.challenge_open || raw.customs_dispute_active),
    settleable: toBool(raw.settleable),
    accepted_at: toNum(raw.accepted_at),
    manifest_submitted_at: toNum(raw.manifest_submitted_at),
    audited_at: toNum(raw.audited_at),
    settled_at: toNum(raw.settled_at),
    fulfilment_band: (toStr(raw.fulfilment_band) || "") as Band | "",
    invariant_band: toStr(raw.invariant_band, "AWAITING_TELEMETRY") as Band,
    customs_cleared: toBool(raw.customs_cleared),
    temp_breached: toBool(raw.temp_breached),
    transit_over: toBool(raw.transit_over),
    recorded_temp_celsius: String(raw.recorded_temp_celsius ?? "0.00"),
    recorded_temp_c_x100: toNum(raw.recorded_temp_c_x100),
    recorded_transit_hours: String(raw.recorded_transit_hours ?? "0.00"),
    recorded_transit_minutes: toNum(raw.recorded_transit_minutes),
    carrier_payout: toNum(raw.carrier_payout),
    shipper_refund: toNum(raw.shipper_refund),
    bond_refund: toNum(raw.bond_refund),
    slash_amount: toNum(raw.slash_amount),
    carrier_fee_bps: toNum(raw.carrier_fee_bps),
    audit_note: toStr(raw.audit_note),
    evidence_excerpt: toStr(raw.evidence_excerpt),
    mutual_release_bps: toNum(raw.mutual_release_bps),
    shipper_approved: toBool(raw.shipper_approved),
    carrier_approved: toBool(raw.carrier_approved),
    shipper_bps: toNum(raw.shipper_bps),
    carrier_bps: toNum(raw.carrier_bps),
    escrowed: toNum(raw.escrowed),
    invariant_conservation_ok: toBool(raw.invariant_conservation_ok),
  };
}

export function normalizeInvariants(raw: Record<string, unknown>): VaultInvariants {
  return {
    vault_custody_balance: toNum(raw.vault_custody_balance),
    locked_escrow: toNum(raw.locked_escrow),
    vault_matches_escrow: toBool(raw.vault_matches_escrow),
    sum_token_balances: toNum(raw.sum_token_balances),
    total_supply: toNum(raw.total_supply),
    supply_matches_balances_plus_vault: toBool(raw.supply_matches_balances_plus_vault),
    settled_conservation_ok: toBool(raw.settled_conservation_ok),
    native_custody_balance: toNum(raw.native_custody_balance),
    active_carrier_bonds: toNum(raw.active_carrier_bonds),
    active_challenge_bonds: toNum(raw.active_challenge_bonds),
    total_refundable_balances: toNum(raw.total_refundable_balances),
    native_bonds_conserved: toBool(raw.native_bonds_conserved),
    shipment_count: toNum(raw.shipment_count),
    conserved: toBool(raw.conserved),
  };
}

export function normalizeMetadata(raw: Record<string, unknown>): TokenMetadata {
  return {
    name: toStr(raw.name, "FreightPulse Token"),
    symbol: toStr(raw.symbol, "FPT"),
    decimals: toNum(raw.decimals) || 6,
    total_supply: toNum(raw.total_supply),
    vault_custody_balance: toNum(raw.vault_custody_balance),
  };
}

export async function loadDashboard(): Promise<DashboardData> {
  const client = publicClient();
  const address = CONTRACT_ADDRESS;

  // Exactly four RPC reads on first paint. No ABI override is passed.
  const shipmentsRaw = await withRetry(() =>
    client.readContract({ address, functionName: "list_shipments", args: [] }),
  );
  await sleep(120);
  const invariantsRaw = await withRetry(() =>
    client.readContract({ address, functionName: "check_vault_invariants", args: [] }),
  );
  await sleep(120);
  const metadataRaw = await withRetry(() =>
    client.readContract({ address, functionName: "get_token_metadata", args: [] }),
  );
  await sleep(120);
  const chainTimeRaw = await withRetry(() =>
    client.readContract({ address, functionName: "get_chain_clock", args: [] }),
  );

  const shipments = Array.isArray(shipmentsRaw)
    ? (shipmentsRaw as Record<string, unknown>[]).map(normalizeShipment)
    : [];
  return {
    shipments,
    invariants: normalizeInvariants((invariantsRaw ?? {}) as Record<string, unknown>),
    metadata: normalizeMetadata((metadataRaw ?? {}) as Record<string, unknown>),
    chainTime: toNum(chainTimeRaw),
    source: "live",
  };
}

export async function readFptBalance(address: string): Promise<number> {
  const client = publicClient();
  const raw = await withRetry(() =>
    client.readContract({
      address: CONTRACT_ADDRESS,
      functionName: "get_token_balance",
      args: [address],
    }),
  );
  return toNum(raw);
}

export async function simulateOnChain(input: SettlementInput): Promise<SettlementSplit> {
  const client = publicClient();
  const raw = (await withRetry(() =>
    client.readContract({
      address: CONTRACT_ADDRESS,
      functionName: "simulate_settlement_split",
      args: [
        Math.round(input.freightFee),
        Math.round(input.carrierBond),
        Math.round(input.maxTempCX100),
        Math.round(input.recordedTempCX100),
        Math.round(input.maxTransitMinutes),
        Math.round(input.recordedTransitMinutes),
        input.customsCleared,
      ],
    }),
  )) as Record<string, unknown>;

  const local = computeFulfilmentSplit(input);
  if (!raw || Object.keys(raw).length === 0) return local;
  return {
    ...local,
    fulfilmentBand: toStr(raw.fulfilment_band, local.fulfilmentBand) as Band,
    carrierFeeBps: toNum(raw.carrier_fee_bps),
    carrierPayout: toNum(raw.carrier_payout),
    shipperRefund: toNum(raw.shipper_refund),
    bondRefund: toNum(raw.bond_refund),
    slashAmount: toNum(raw.slash_amount),
    conservationOk: toBool(raw.conservation_ok),
  };
}

export interface WriteResult {
  hash: string;
  accepted: boolean;
  executionError: string | null;
  raw: Record<string, unknown> | null;
}

export async function sendWrite(
  session: WalletSession,
  functionName: string,
  args: Array<string | number | boolean>,
): Promise<WriteResult> {
  const client = walletClient(session);
  const hash = await client.writeContract({
    account: session.kind === "burner" ? session.account : undefined,
    address: CONTRACT_ADDRESS,
    functionName,
    args,
    value: 0n,
  });
  const receipt = (await client.waitForTransactionReceipt({
    hash,
    status: TransactionStatus.ACCEPTED,
    retries: 80,
    interval: 3000,
  })) as unknown as Record<string, unknown>;

  const executionName = String(receipt.txExecutionResultName ?? receipt.tx_execution_result_name ?? "");
  const executionError =
    executionName === "FINISHED_WITH_ERROR"
      ? String(receipt.txExecutionError ?? receipt.error ?? "Contract execution reverted")
      : null;

  return {
    hash: String(hash),
    accepted: !executionError,
    executionError,
    raw: receipt,
  };
}
