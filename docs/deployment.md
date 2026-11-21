# FreightPulse Milestone v1: Studionet Deployment Report

- **Network:** GenLayer Studionet (Chain ID `61999`)
- **RPC:** `https://studio.genlayer.com/api`
- **Explorer:** `https://explorer-studio.genlayer.com`
- **Contract Address:** [`0x078985E4C7Ed4C944834eDaf0e9d89c9D28975BD`](https://explorer-studio.genlayer.com/address/0x078985E4C7Ed4C944834eDaf0e9d89c9D28975BD)
- **Deploy Transaction:** [`0xcac84ee253381b54c907b11d48d1603e0593bdddca78cb6e4fd02916d8e72ada`](https://explorer-studio.genlayer.com/transactions/0xcac84ee253381b54c907b11d48d1603e0593bdddca78cb6e4fd02916d8e72ada)
- **Deployed Commit:** `milestone-v1`
- **Deployer Signer:** `0x154a452b0755EE812014C1405B15D905BA06f9c7`

---

## 4-Way SHA-256 Code Identity

Every touchpoint resolves to the exact same normalized SHA-256 digest:

| Target | SHA-256 Digest | Match |
|---|---|---|
| **Local Contract File** (`contracts/freight_pulse.py`) | `4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229` | **MATCH** |
| **Git Blob at HEAD** | `4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229` | **MATCH** |
| **Deploy Payload** | `4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229` | **MATCH** |
| **On-Chain Code** (`gen_getContractCode`) | `4bb5347c8bfb61cb791e53716fa07322c3cc64dfb7e503f427ddec40c8d9a229` | **MATCH** |

---

## Multi-Signer Lifecycle Summary

41 transactions executed on Studionet across 8 independent burner accounts:

1. **Deploy FreightPulse:** Tx `0xcac84ee253381b54c907b11d48d1603e0593bdddca78cb6e4fd02916d8e72ada` (`FINALIZED`, `MAJORITY_AGREE`).
2. **Burner Funding & Faucet:** All accounts funded with native gas + FPT cargo currency.
3. **Shipment Seeding (Shipments 1-6):**
   - Shipment 1 (`gva_sin_biologics`): Full on-time release.
   - Shipment 2 (`rtm_tyo_photoresist`): Late transit penalty.
   - Shipment 3 (`osl_nyc_seafood`): Cold-chain spoilage slash.
   - Shipment 4 (`gva_dxb_mutual`): 2-party mutual co-signed release (85% shipper / 15% carrier).
   - Shipment 5 (`lax_bcn_fail_closed`): Dual-source fail-closed demonstration.
   - Shipment 6 (`sin_ham_abandoned`): Timed shipment expiration & reclaim.
4. **Dual-Source Consensus Audits:**
   - Tx `0x90d9ab82cf25...`: Live render of both customs manifest and thermal telemetry (`FINALIZED`, `MAJORITY_AGREE`).
   - Tx `0xdd95eeb9a94e...`: RTM audit (`FINALIZED`, `MAJORITY_AGREE`).
   - Tx `0x8afaa6aa93b5...`: OSL audit (`FINALIZED`, `MAJORITY_AGREE`).
   - Tx `0x6e39ff7f4bdf...`: LAX fail-closed audit (`FINALIZED`, `MAJORITY_AGREE`, `BAND_FAIL_CLOSED`).
5. **Fail-Closed Settlement Guard Revert:**
   - Tx `0xd28487eb9e08...`: Attempted settlement on fail-closed shipment #5 reverted with `FINISHED_WITH_ERROR`, blocking cargo release.
6. **Claimant EOA Native Dispatch:**
   - Tx `0xa9e501625e2b...`: `withdraw_refund(25000)` calling `IEoaRecipient.emit_transfer`.
   - Verified balance change: `199999999975000` -> `200000000000000` (+25,000 wei verified on-chain).
7. **Soft-Fail Payable Refund:**
   - Tx `0xda1d26acba91...`: Underpayment / invalid shipment bid softly credited to `refundable_balances[carrier_osl]`.
   - Tx `0x2c0fe73ffda7...`: `claim_refundable_balance()` refunded 15,000 wei cleanly.
8. **2-Party Mutual Release:**
   - Tx `0x74b41d1432e0...`: Shipper signature (8,500 bps).
   - Tx `0x3808c433f7eb...`: Third-party unilateral release attempt reverted (`FINISHED_WITH_ERROR`).
   - Tx `0x11d2751e240e...`: Carrier countersignature releasing 120,000 FPT in proportional escrow.
9. **Timed Abandoned Order Reclaim:**
   - Tx `0x3a01df68ef10...`: Expired order reclaimed by shipper after delivery deadline.

---

## Final On-Chain Invariant State

```json
{
  "vault_custody_balance": 95000000000,
  "locked_escrow": 95000000000,
  "vault_matches_escrow": true,
  "sum_token_balances": 15905000000000,
  "total_supply": 16000000000000,
  "supply_matches_balances_plus_vault": true,
  "domain_a_invariant_ok": true,
  "native_custody_balance": 110000,
  "active_carrier_bonds": 5000,
  "active_challenge_bonds": 0,
  "total_refundable_balances": 105000,
  "native_invariant_ok": true,
  "zero_stranded_residue": true,
  "settled_conservation_ok": true,
  "all_shipments_conserved": true,
  "conserved": true
}
```
