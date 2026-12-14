export interface ContractReadClient {
  readContract: (params: {
    address: `0x${string}`;
    functionName: string;
    args: any[];
  }) => Promise<unknown>;
}

export interface ContractWriteClient {
  writeContract: (params: {
    address: `0x${string}`;
    functionName: string;
    args: any[];
    value: bigint;
  }) => Promise<unknown>;
}

export interface RefundableBalanceResult {
  account: string;
  refundableWei: number;
  lastRejection: string;
}

export function extractTxHash(tx: unknown): string {
  if (typeof tx === "object" && tx !== null && "hash" in tx) {
    return String((tx as { hash: unknown }).hash);
  }
  return String(tx ?? "");
}

export function validateDistinctEvidenceUrls(
  manifestUrl: string,
  thermalLogUrl: string,
): { ok: true; manifest: string; thermal: string } | { ok: false; error: string } {
  const m = manifestUrl.trim();
  const t = thermalLogUrl.trim();
  if (!m) return { ok: false, error: "Customs manifest URL is required." };
  if (!t) return { ok: false, error: "Thermal telemetry URL is required." };
  if (!m.startsWith("https://") || !t.startsWith("https://")) {
    return { ok: false, error: "Both manifest_url and thermal_log_url must use https://." };
  }
  if (m === t) {
    return { ok: false, error: "manifest_url and thermal_log_url must be distinct URLs." };
  }
  return { ok: true, manifest: m, thermal: t };
}

export async function fetchRefundableBalance(
  client: ContractReadClient,
  contractAddress: `0x${string}`,
  accountAddress: string,
): Promise<RefundableBalanceResult> {
  const raw = (await client.readContract({
    address: contractAddress,
    functionName: "get_refundable_balance",
    args: [accountAddress],
  })) as Record<string, unknown> | null | undefined;

  const refundableWei = Number(raw?.refundable_wei ?? 0);
  const lastRejection = String(raw?.last_rejection ?? raw?.last_payable_rejection ?? "");
  return {
    account: String(raw?.account ?? raw?.address ?? accountAddress),
    refundableWei: Number.isFinite(refundableWei) ? refundableWei : 0,
    lastRejection,
  };
}

export async function submitWithdrawRefund(
  client: ContractWriteClient,
  contractAddress: `0x${string}`,
  amountWei: number,
): Promise<string> {
  const tx = await client.writeContract({
    address: contractAddress,
    functionName: "withdraw_refund",
    args: [Math.max(1, Math.floor(amountWei))],
    value: 0n,
  });
  return extractTxHash(tx);
}

export async function submitClaimRefundableBalance(
  client: ContractWriteClient,
  contractAddress: `0x${string}`,
): Promise<string> {
  const tx = await client.writeContract({
    address: contractAddress,
    functionName: "claim_refundable_balance",
    args: [],
    value: 0n,
  });
  return extractTxHash(tx);
}

export async function submitMutualReleaseCoSign(
  client: ContractWriteClient,
  contractAddress: `0x${string}`,
  shipmentId: number,
  carrierPayoutBps: number,
): Promise<string> {
  const tx = await client.writeContract({
    address: contractAddress,
    functionName: "propose_mutual_release",
    args: [shipmentId, carrierPayoutBps],
    value: 0n,
  });
  return extractTxHash(tx);
}

export async function submitChallengeBond(
  client: ContractWriteClient,
  contractAddress: `0x${string}`,
  shipmentId: number,
  reason: string,
  manifestUrl: string,
  thermalLogUrl: string,
  bondWei: bigint,
): Promise<string> {
  const checked = validateDistinctEvidenceUrls(manifestUrl, thermalLogUrl);
  if (!checked.ok) {
    throw new Error(checked.error);
  }
  const tx = await client.writeContract({
    address: contractAddress,
    functionName: "deposit_challenge_bond",
    args: [shipmentId, reason.trim() || "Customs/cold-chain dispute", checked.manifest, checked.thermal],
    value: bondWei,
  });
  return extractTxHash(tx);
}

export async function submitReAuditVerification(
  client: ContractWriteClient,
  contractAddress: `0x${string}`,
  shipmentId: number,
): Promise<string> {
  const tx = await client.writeContract({
    address: contractAddress,
    functionName: "verify_cold_chain_delivery",
    args: [shipmentId],
    value: 0n,
  });
  return extractTxHash(tx);
}

export async function submitDeliveryManifest(
  client: ContractWriteClient,
  contractAddress: `0x${string}`,
  shipmentId: number,
  manifestUrl: string,
  thermalLogUrl: string,
): Promise<string> {
  const checked = validateDistinctEvidenceUrls(manifestUrl, thermalLogUrl);
  if (!checked.ok) {
    throw new Error(checked.error);
  }
  const tx = await client.writeContract({
    address: contractAddress,
    functionName: "submit_delivery_manifest",
    args: [shipmentId, checked.manifest, checked.thermal],
    value: 0n,
  });
  return extractTxHash(tx);
}
