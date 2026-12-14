# FreightPulse Milestone v1-r2: Studionet Deployment Report

- **Network:** GenLayer Studionet (Chain ID `61999`)
- **RPC:** `https://studio.genlayer.com/api`
- **Explorer:** `https://explorer-studio.genlayer.com`
- **Contract Address:** [`0x093293D376194C1DC4bC35C3f83aFb523cD47d3d`](https://explorer-studio.genlayer.com/address/0x093293D376194C1DC4bC35C3f83aFb523cD47d3d)
- **Deploy Transaction:** [`0xe20ba5b71badd198721a6cddc1e04edde56e8e03ede1226b367a3bd58255896f`](https://explorer-studio.genlayer.com/transactions/0xe20ba5b71badd198721a6cddc1e04edde56e8e03ede1226b367a3bd58255896f)
- **Deployed Tag:** `milestone-v1-r2`
- **Deployer Signer:** `0x154a452b0755EE812014C1405B15D905BA06f9c7`

---

## 4-Way SHA-256 Code Identity

Every touchpoint resolves to the exact same normalized SHA-256 digest:

| Target | SHA-256 Digest | Match |
|---|---|---|
| **Local Contract File** (`contracts/freight_pulse.py`) | `d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e` | **MATCH** |
| **Git Blob at HEAD** | `d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e` | **MATCH** |
| **Deploy Payload** | `d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e` | **MATCH** |
| **On-Chain Code** (`gen_getContractCode`) | `d80750c39cdbbd496161a991d4779d55f3b241cd2ed2b150e1cb3f17aad0c20e` | **MATCH** |

---

## Multi-Signer Lifecycle Summary

37 transactions executed and finalized on Studionet across 8 independent accounts:

1. **Deploy FreightPulse:** Tx `0xe20ba5b71badd198721a6cddc1e04edde56e8e03ede1226b367a3bd58255896f` (`FINALIZED`, `MAJORITY_AGREE`).
2. **Burner Funding & Faucet:** All 8 accounts funded with native gas + FPT cargo currency.
3. **Shipment Seeding (Shipments 2-7):**
   - `gva_sin_biologics` (ID 2): Separate `gva-sin-biologics.txt` + `gva-sin-thermal.txt`, full on-time release.
   - `rtm_tyo_photoresist` (ID 3): Separate `rtm-tyo-photoresist.txt` + `rtm-tyo-thermal.txt`, challenge #1 -> overlapping soft-fail -> re-audit #1 -> challenge #2 -> re-audit #2 -> settlement + challenger refund withdrawal.
   - `osl_nyc_seafood` (ID 4): Separate `osl-nyc-seafood.txt` + `osl-nyc-thermal.txt`, cold-chain spoilage slash.
   - `gva_dxb_mutual` (ID 5): 2-party mutual co-signed release (85% shipper / 15% carrier).
   - `lax_bcn_fail_closed` (ID 6): Valid `lax-bcn-aerospace.txt` paired with unavailable thermal URL (`unavailable-thermal-404.txt`), demonstrating fail-closed enforcement.
   - `sin_ham_abandoned` (ID 7): Timed shipment expiration & reclaim.
4. **Fail-Closed Settlement Guard Revert:**
   - Tx `0xcd3af6a783c1...`: Attempted settlement on fail-closed shipment #6 reverted with `FINISHED_WITH_ERROR`.
5. **Claimant EOA Native Dispatch & Soft-Fail Refunds:**
   - Tx `0xb55cc4b8e9f0...`: `withdraw_refund(5000)` returned overlapping challenge bond to `carrier_dxb`.
   - Tx `0xeb2fa52fa891...`: `withdraw_refund(25000)` dispatched native GEN to `carrier_gva` via `IEoaRecipient`.
   - Tx `0xc645db597d2d...`: Soft-fail payable underpayment credited `15000` wei to `refundable_balances[carrier_osl]`, reclaimed cleanly in Tx `0x25b819a2518d...`.

---

## Final On-Chain Invariant State

```json
{
  "vault_custody_balance": 280000000000,
  "locked_escrow": 280000000000,
  "vault_matches_escrow": true,
  "sum_token_balances": 15720000000000,
  "total_supply": 16000000000000,
  "supply_matches_balances_plus_vault": true,
  "domain_a_invariant_ok": true,
  "native_custody_balance": 140000,
  "active_carrier_bonds": 5000,
  "active_challenge_bonds": 0,
  "total_refundable_balances": 135000,
  "native_invariant_ok": true,
  "zero_stranded_residue": true,
  "settled_conservation_ok": true,
  "all_shipments_conserved": true,
  "conserved": true
}
```
