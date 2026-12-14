#!/usr/bin/env node
/**
 * scripts/test_frontend_panels.mjs
 * Smoke-tests the Dispute/Co-Sign and Refund panel RPC helpers in frontend/src/lib/panels.ts
 * using esbuild (bundled with Vite) + Node's assert/strict.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, "..");
const require = createRequire(path.join(root, "frontend", "package.json"));
const esbuild = require("esbuild");

const panelsTs = fs.readFileSync(path.join(root, "frontend/src/lib/panels.ts"), "utf8");
const compiled = await esbuild.transform(panelsTs, { loader: "ts", format: "esm" });
const dataUrl = `data:text/javascript;base64,${Buffer.from(compiled.code, "utf8").toString("base64")}`;
const panels = await import(dataUrl);

const CONTRACT = "0x093293D376194C1DC4bC35C3f83aFb523cD47d3d";
const USER = "0x3EB50fF26F0ADE7ea746762c729B41ecF963E8d3";

// 1. Test fetchRefundableBalance parses refundable_wei and last_rejection
{
  const readCalls = [];
  const mockReadClient = {
    async readContract(req) {
      readCalls.push(req);
      return {
        account: USER,
        address: USER,
        refundable_wei: 45000,
        last_rejection: "CHALLENGE_ALREADY_ACTIVE",
      };
    },
  };
  const res = await panels.fetchRefundableBalance(mockReadClient, CONTRACT, USER);
  assert.equal(readCalls.length, 1);
  assert.equal(readCalls[0].functionName, "get_refundable_balance");
  assert.deepEqual(readCalls[0].args, [USER]);
  assert.equal(res.refundableWei, 45000);
  assert.equal(res.lastRejection, "CHALLENGE_ALREADY_ACTIVE");
}

// 2. Test Refund panel write helpers: withdraw_refund & claim_refundable_balance
{
  const writeCalls = [];
  const mockWriteClient = {
    async writeContract(req) {
      writeCalls.push(req);
      return "0xabc123";
    },
  };
  const h1 = await panels.submitWithdrawRefund(mockWriteClient, CONTRACT, 15000);
  assert.equal(h1, "0xabc123");
  assert.equal(writeCalls[0].functionName, "withdraw_refund");
  assert.deepEqual(writeCalls[0].args, [15000]);
  assert.equal(writeCalls[0].value, 0n);

  const h2 = await panels.submitClaimRefundableBalance(mockWriteClient, CONTRACT);
  assert.equal(h2, "0xabc123");
  assert.equal(writeCalls[1].functionName, "claim_refundable_balance");
  assert.deepEqual(writeCalls[1].args, []);
  assert.equal(writeCalls[1].value, 0n);
}

// 3. Test Mutual Co-Sign panel helper: propose_mutual_release
{
  const writeCalls = [];
  const mockWriteClient = {
    async writeContract(req) {
      writeCalls.push(req);
      return { hash: "0xcosign99" };
    },
  };
  const h = await panels.submitMutualReleaseCoSign(mockWriteClient, CONTRACT, 4, 8500);
  assert.equal(h, "0xcosign99");
  assert.equal(writeCalls[0].functionName, "propose_mutual_release");
  assert.deepEqual(writeCalls[0].args, [4, 8500]);
  assert.equal(writeCalls[0].value, 0n);
}

// 4. Test Dispute/Challenge & Re-Audit helpers + distinct URL guard
{
  const writeCalls = [];
  const mockWriteClient = {
    async writeContract(req) {
      writeCalls.push(req);
      return "0xchal88";
    },
  };

  // Reject missing thermal URL
  await assert.rejects(
    () =>
      panels.submitChallengeBond(
        mockWriteClient,
        CONTRACT,
        2,
        "Thermal spike",
        "https://example.com/m.txt",
        "",
        20000n,
      ),
    /Thermal telemetry URL is required/,
  );

  // Reject identical manifest and thermal URLs
  await assert.rejects(
    () =>
      panels.submitChallengeBond(
        mockWriteClient,
        CONTRACT,
        2,
        "Thermal spike",
        "https://example.com/m.txt",
        "https://example.com/m.txt",
        20000n,
      ),
    /must be distinct/,
  );

  // Valid distinct URLs call deposit_challenge_bond with exact 4 args + value
  const h1 = await panels.submitChallengeBond(
    mockWriteClient,
    CONTRACT,
    2,
    "Customs hold",
    "https://example.com/m.txt",
    "https://example.com/t.txt",
    20000n,
  );
  assert.equal(h1, "0xchal88");
  assert.equal(writeCalls[0].functionName, "deposit_challenge_bond");
  assert.deepEqual(writeCalls[0].args, [
    2,
    "Customs hold",
    "https://example.com/m.txt",
    "https://example.com/t.txt",
  ]);
  assert.equal(writeCalls[0].value, 20000n);

  // Re-audit calls verify_cold_chain_delivery
  const h2 = await panels.submitReAuditVerification(mockWriteClient, CONTRACT, 2);
  assert.equal(h2, "0xchal88");
  assert.equal(writeCalls[1].functionName, "verify_cold_chain_delivery");
  assert.deepEqual(writeCalls[1].args, [2]);
  assert.equal(writeCalls[1].value, 0n);
}

console.log("[panels-test] All frontend panel ABI & refundable_wei tests passed!");
