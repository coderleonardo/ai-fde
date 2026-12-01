import { type APIRequestContext } from "@playwright/test";
import { agentCalls, expect, finishRuns, recordDecision, test } from "./agent";
import { asHandler, signIn } from "./signin";

async function decide(
  request: APIRequestContext,
  claimId: string,
  decision: string,
  payout: number,
) {
  await request.post(`/api/claims/${claimId}/start`, {
    data: { thread_id: "e2e" },
  });
  const response = await recordDecision(request, claimId, {
    decision,
    payout,
    reasons: "Recorded by the end-to-end test.",
    section: "9. General exclusions",
  });
  expect(response.ok()).toBe(true);
}

test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("starting a dispatch on the dashboard hands N to the agent", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Dispatch the queue" }),
  ).toBeVisible();
  await page
    .getByRole("spinbutton", { name: "Claim agents at once" })
    .fill("7");
  await page.getByRole("button", { name: "Start" }).click();
  await expect
    .poll(async () => (await agentCalls(request)).map((c) => c.operation))
    .toContain("work_run");
  const latest = await request.get("/api/dispatches/latest", {
    headers: await asHandler(request),
  });
  expect(((await latest.json()) as { concurrency: number }).concurrency).toBe(
    7,
  );
  await finishRuns(request);
});

test("a dispatch shows its claims, its cost and time, and its summary", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/dispatches", {
    headers: await asHandler(request),
    data: { concurrency: 2 },
  });
  expect(created.ok()).toBe(true);
  const { run_id: runId } = (await created.json()) as { run_id: string };
  for (const claimId of ["CLM-1010", "CLM-1011"]) {
    const taken = await request.post(`/api/runs/${runId}/claims/${claimId}`);
    expect(taken.ok()).toBe(true);
  }
  await decide(request, "CLM-1010", "decline", 0);
  await request.post("/api/claims/CLM-1010/usage", {
    data: {
      run_id: runId,
      model: "qwen/qwen3.8-27b",
      // 12,500 tokens in at Qwen's $0.80 a million is $0.01
      input_tokens: 12500,
      output_tokens: 0,
    },
  });
  await request.post("/api/claims/CLM-1010/work", {
    data: {
      run_id: runId,
      started_at: "2026-11-28T10:00:00+00:00",
      seconds: 90,
    },
  });

  await page.goto("/");
  const table = page.getByRole("table", { name: "Dispatch claims" });
  await expect(table.locator("tbody tr")).toHaveCount(2);
  await expect(page.getByRole("button", { name: "Start" })).toBeDisabled();
  await expect(page.getByLabel("Cost and time")).toHaveText(
    "Model cost $0.0100, agent time 1m 30s, run time 1m 30s",
  );

  await decide(request, "CLM-1011", "approve", 1250);
  const finished = await request.post(`/api/runs/${runId}/finish`);
  expect(finished.ok()).toBe(true);
  const summary = page.getByLabel("Summary");
  await expect(
    summary.getByText("1 approved, 1 declined, 0 referred."),
  ).toBeVisible();
  await expect(
    summary.getByRole("list", { name: "Waiting for a sign-off" }),
  ).toHaveText("CLM-1011 $1,250.00");
  await expect(page.getByText(/Finished, started/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Start" })).toBeEnabled();
});
