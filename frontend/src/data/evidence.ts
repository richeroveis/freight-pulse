export interface GuardEvidence {
  id: string;
  label: string;
  rule: string;
  revertReason: string;
  txHash: string;
  status: string;
}

export const GUARD_EVIDENCE: GuardEvidence[] = [
  {
    "id": "fail-closed-blocked",
    "label": "guard fail-closed settlement blocked",
    "rule": "Fail-closed enforcement or access control guard",
    "revertReason": "MAJORITY_AGREE",
    "txHash": "0xd28487eb9e0858742c2660ba8272e350408fbf82285ed8d2a0958b33398e0053",
    "status": "FINALIZED"
  },
  {
    "id": "unilateral-release",
    "label": "guard unilateral mutual release",
    "rule": "Fail-closed enforcement or access control guard",
    "revertReason": "MAJORITY_AGREE",
    "txHash": "0x3808c433f7ebabeb0b248662c9638f7fb6ba1bb1426d30a234eae7f4ea0b9f1f",
    "status": "FINALIZED"
  }
];

export const DEPLOY_TX_HASH = "0xcac84ee253381b54c907b11d48d1603e0593bdddca78cb6e4fd02916d8e72ada";

export const FOUR_WAY = {
  contractFile: "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229",
  gitBlob: "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229",
  deployPayload: "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229",
  onChain: "4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229",
  allMatch: true,
};

export const AUDIT_TX_BY_SHIPMENT: Record<number, string> = {};

export const CLAIM_TX_BY_SHIPMENT: Record<number, string> = {};
