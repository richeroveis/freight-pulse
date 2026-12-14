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
    "revertReason": "AGREE",
    "txHash": "0xcd3af6a783c151643b5fb8266774d7c9dac4514d543b0c9dc0f36e3d083c5463",
    "status": "FINALIZED"
  },
  {
    "id": "unilateral-release",
    "label": "guard unilateral mutual release",
    "rule": "Fail-closed enforcement or access control guard",
    "revertReason": "AGREE",
    "txHash": "0x3d15ca31c5ec97cdb51ba1a6daa3a3d5461039934da1af97c4f3951156734694",
    "status": "FINALIZED"
  }
];

export const DEPLOY_TX_HASH = "0xe20ba5b71badd198721a6cddc1e04edde56e8e03ede1226b367a3bd58255896f";

export const FOUR_WAY = {
  contractFile: "d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e",
  gitBlob: "d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e",
  deployPayload: "d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e",
  onChain: "d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e",
  allMatch: true,
};

export const AUDIT_TX_BY_SHIPMENT: Record<number, string> = {};

export const CLAIM_TX_BY_SHIPMENT: Record<number, string> = {};
