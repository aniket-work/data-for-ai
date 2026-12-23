/**
 * Reference 2026 Pattern: Inngest Serverless Durable Agent (step.run, step.sleep, step.waitForEvent).
 * Works on Vercel, Cloudflare, AWS Lambda, or self-hosted without managing a separate workflow cluster.
 */
import { Inngest } from "inngest";

export const inngest = new Inngest({ id: "kestrel-claims-agent" });

export const kestrelClaimAgent = inngest.createFunction(
  { id: "kestrel-claim-payout-workflow", retries: 4 },
  { event: "kestrel/claim.submitted" },
  async ({ event, step }) => {
    const { claimId, amountUsd, recipient, summary } = event.data;

    // Step 1: Memoized LLM Intake Triage
    const triage = await step.run("llm-intake-triage", async () => {
      return { claimId, eligible: true, severity: "medium", summary };
    });

    // Step 2: Memoized LLM Policy & Risk Check
    const risk = await step.run("llm-policy-risk-check", async () => {
      return { riskScore: 0.14, requiresHumanApproval: true, clause: "SEC-4.2" };
    });

    // Step 3: Zero-RAM Durable Human-in-the-Loop Wait (up to 72 hours)
    const approval = await step.waitForEvent("wait-underwriter-approval", {
      event: "kestrel/claim.approved",
      timeout: "72h",
      match: "data.claimId",
    });

    if (!approval || !approval.data.approved) {
      return { claimId, status: "expired_or_declined", triage, risk };
    }

    // Step 4: Idempotent Card Payout Side Effect
    const payout = await step.run("payout-card-transfer", async () => {
      const idempotencyKey = `${event.id}:payout-card-transfer:v1`;
      return { claimId, amountUsd, idempotencyKey, status: "disbursed" };
    });

    // Optional durable follow-up sleep (zero compute billed while sleeping)
    await step.sleep("wait-settlement-window", "24h");

    // Step 5: Idempotent Customer Email
    const email = await step.run("send-customer-email", async () => {
      const idempotencyKey = `${event.id}:send-customer-email:v1`;
      return { recipient, idempotencyKey, sent: true };
    });

    return { claimId, status: "settled", payout, email };
  }
);
