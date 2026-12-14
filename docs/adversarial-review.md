# FreightPulse Milestone v1-r2: Adversarial Review & Security Proofs

**Status:** 0 OPEN FINDINGS. All attack vectors and Steward review items mitigated and verified by 120 direct pytest tests, AST ABI parity checks, panel smoke tests, and live Studionet execution.

---

## Findings Summary

| ID | Title | Severity | Status | Mitigation / Proof |
|---|---|---|---|---|
| **FP-01** | Dual-Source Unreachability & Summary Fallback | Critical | **RESOLVED** | Rule 4, 6, 9: Live render of both customs manifest and thermal log required. Fail-closed (`EVIDENCE_UNAVAILABLE_FAIL_CLOSED`) enforced if either fetch returns <32 chars or HTTP errors. Text summaries never bypass live render. |
| **FP-02** | Asset-Domain Cross-Contamination | High | **RESOLVED** | Rule 3, 8, 10: Complete separation of Domain A (`FPT` Cargo Escrow) and Domain B (`Native GEN` Carrier & Challenger Bonds). Invariant `native_custody == active_bonds + refundable` guarantees 0 wei stranded residue. |
| **FP-03** | Payable Reversion & Trapped User Value | Medium | **RESOLVED** | All `@gl.public.write.payable` endpoints implement non-trapping soft-fails. Rejections credit 100% of `gl.message.value` into `refundable_balances[sender]` via `_credit_refundable` with reason stored in `last_payable_rejection[sender]`. |
| **FP-04** | EOA Native Transfer Revert & Balance Loss | High | **RESOLVED** | Claimant native GEN is dispatched via `@gl.evm.contract_interface IEoaRecipient` using `emit_transfer(value=amount)`. On failure, state reverts atomically, leaving `refundable_balances` intact. |
| **FP-05** | Validator Disagreement on Continuous Floats | Medium | **RESOLVED** | Quantized 250-bps settlement grid inside `gl.nondet`. Comparative prompt binds discrete bands with 100% validator consensus (`MAJORITY_AGREE` / `AGREE`). |
| **FP-06** | Unilateral Co-Sign & Reclaim Bypass | High | **RESOLVED** | 2-party mutual co-signed release requires distinct shipper and carrier signatures with matching basis points. Timed reclaim strictly enforces `now >= delivery_deadline_clock`. |
| **FP-07** | Admin & Steward Backdoor Privilege Escalation | Critical | **RESOLVED** | Line 1 runner pinned `# { "Depends": "py-genlayer:..." }`. Zero admin roles, zero owner overrides, zero `advance_clock` or `_deterministic` bypass methods. `get_governance_boundary()` returns empty override list. |
| **FP-08** | Repeated Challenge Deposit Overwriting Prior/Active Bonds | Critical | **RESOLVED** | `deposit_challenge_bond` checks `s.challenge_open or int(s.challenge_bond) > 0` and soft-fails with `CHALLENGE_ALREADY_ACTIVE`, accumulating via `_credit_refundable`. `verify_cold_chain_delivery` cleanly settles prior challenge bonds before subsequent challenge cycles (`challenge -> re-audit -> challenge again`). |
| **FP-09** | Missing or Aliased Thermal Source Input | High | **RESOLVED** | `submit_delivery_manifest` and `deposit_challenge_bond` require separate, valid `https://` `manifest_url` and `thermal_log_url` with a strict distinctness guard (`manifest_url != thermal_log_url`). |
| **FP-10** | Frontend ABI & `refundable_wei` Field Drift | High | **RESOLVED** | Wired `DisputeEscalationBay` to `propose_mutual_release`, `deposit_challenge_bond`, and `verify_cold_chain_delivery`, and `CustodyDesk` to `get_refundable_balance` (`refundable_wei`), `withdraw_refund`, and `claim_refundable_balance`, enforced by `scripts/verify_frontend_abi_parity.py`. |
