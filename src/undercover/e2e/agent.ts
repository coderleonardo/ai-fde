import { type APIRequestContext, test as base } from "@playwright/test";

// The test backend's key for the agent's side, never a real one.
export const API_KEY = "e2e-agent-key-for-the-test-backend-only";

/** The tests' `request` plays the agent's side, so it carries the agent's key. */
export const test = base.extend({
  request: async ({ playwright, baseURL }, use) => {
    const context = await playwright.request.newContext({
      baseURL,
      extraHTTPHeaders: { "X-API-Key": API_KEY },
    });
    await use(context);
    await context.dispose();
  },
});

export { expect } from "@playwright/test";

/** The payloads the backend has sent the agent's stand-in, in order. */
export async function agentCalls(
  request: APIRequestContext,
): Promise<Record<string, unknown>[]> {
  const calls = await request.get("http://127.0.0.1:8003/calls");
  return (await calls.json()) as Record<string, unknown>[];
}

/** How many runs the backend has handed the agent's stand-in so far. */
export async function runsHanded(request: APIRequestContext): Promise<number> {
  const calls = await agentCalls(request);
  return calls.filter((call) => call.operation === "work_run").length;
}

/**
 * Finish the runs the backend has handed the agent's stand-in, as the agent does
 * once it has worked them, so the next start isn't refused while they run.
 */
export async function finishRuns(request: APIRequestContext) {
  for (const call of await agentCalls(request)) {
    if (call.operation === "work_run") {
      await request.post(`/api/runs/${String(call.run_id)}/finish`);
    }
  }
}

// Who the tests' decisions are recorded as made by (claims manual section 14).
export const MAKER = "UnderCover Agent, configuration version 1";

async function calculate(
  request: APIRequestContext,
  claimId: string,
  amount: number,
): Promise<number> {
  const line = {
    description: "Medical bill",
    amount,
    quantity: 1,
    kind: "expense",
    nights: 0,
    hours: 0,
  };
  const response = await request.post(`/api/claims/${claimId}/payout`, {
    data: { benefit: "emergency_medical", lines: [line], paid_by_others: 0 },
  });
  const worked = (await response.json()) as { payout: number };
  return worked.payout;
}

/**
 * Record a decision as the agent does, with an approval's calculation on file
 * first: one expense under emergency medical for the payout plus the plan's
 * deductible, which a first calculation of the payout alone shows.
 */
export async function recordDecision(
  request: APIRequestContext,
  claimId: string,
  decision: {
    decision: string;
    payout: number;
    reasons: string;
    section: string;
  },
) {
  if (decision.decision === "approve") {
    const deductible =
      decision.payout - (await calculate(request, claimId, decision.payout));
    await calculate(request, claimId, decision.payout + deductible);
  }
  return request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision: decision.decision,
      payout: decision.payout,
      reasons: decision.reasons,
      policy_section: decision.section,
      decided_by: MAKER,
    },
  });
}
