import { type APIRequestContext } from "@playwright/test";
import { agentCalls, expect, finishRuns, recordDecision, test } from "./agent";
import { asHandler, signIn } from "./signin";

interface Copy {
  claim_id: string;
  source_claim_id: string;
}

async function answer(
  request: APIRequestContext,
  copy: Copy,
  runId: string,
  decision: string,
  payout: number,
) {
  await request.post(`/api/claims/${copy.claim_id}/start`, {
    data: { thread_id: "e2e" },
  });
  const decided = await recordDecision(request, copy.claim_id, {
    decision,
    payout,
    reasons: "Recorded by the end-to-end test.",
    section: "3. Trip Delay",
  });
  expect(decided.ok()).toBe(true);
  await request.post(`/api/claims/${copy.claim_id}/work`, {
    data: {
      run_id: runId,
      started_at: "2026-11-28T10:00:00+00:00",
      seconds: 60,
    },
  });
}

test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("starting an evaluation on the scoreboard hands its set and N to the agent", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Scoreboard" }).click();
  await expect(page.getByRole("heading", { name: "Scoreboard" })).toBeVisible();
  await page.getByRole("combobox", { name: "Set" }).selectOption("held_out");
  await page
    .getByRole("checkbox", { name: "Only its five tiny claims" })
    .check();
  await page
    .getByRole("spinbutton", { name: "Claim agents at once" })
    .fill("5");
  await page.getByRole("button", { name: "Start" }).click();
  await expect
    .poll(async () => (await agentCalls(request)).map((c) => c.operation))
    .toContain("work_run");
  const evaluations = await request.get("/api/evaluations", {
    headers: await asHandler(request),
  });
  const [newest] = (await evaluations.json()) as {
    eval_set: string;
    tiny: boolean;
    concurrency: number;
  }[];
  expect([newest.eval_set, newest.tiny, newest.concurrency]).toEqual([
    "held_out",
    true,
    5,
  ]);
  await finishRuns(request);
});

test("an evaluation played out through the API shows on the scoreboard and opens to its claims", async ({
  page,
  request,
}) => {
  const created = await request.post("/api/evaluations", {
    headers: await asHandler(request),
    data: { concurrency: 5, eval_set: "evaluation", tiny: true },
  });
  expect(created.ok()).toBe(true);
  const run = (await created.json()) as { run_id: string; claims: Copy[] };
  // Every copy is declined: right where the handler declined, a miss elsewhere.
  for (const copy of run.claims) {
    await answer(request, copy, run.run_id, "decline", 0);
  }
  expect((await request.post(`/api/runs/${run.run_id}/finish`)).ok()).toBe(
    true,
  );
  // Other tests change the queue meanwhile, so check what the evaluation must keep.
  const queue = (await (await request.get("/api/claims")).json()) as {
    claim_id: string;
  }[];
  expect(queue).toHaveLength(26);
  const copies = new Set(run.claims.map((copy) => copy.claim_id));
  expect(queue.filter((claim) => copies.has(claim.claim_id))).toEqual([]);

  const scored = (await (
    await request.get(`/api/evaluations/${run.run_id}`, {
      headers: await asHandler(request),
    })
  ).json()) as { rows: { right: boolean }[] };
  const misses = scored.rows.filter((row) => !row.right).length;

  await page.goto("/#/scoreboard");
  const row = page
    .getByRole("table", { name: "Evaluations" })
    .getByRole("row")
    .filter({ hasText: run.run_id });
  await expect(row).toContainText("Evaluation set, tiny (5)");
  await expect(row).toContainText("Finished");
  await expect(row).toContainText("100%"); // straight through: no referrals
  await expect(row).toContainText("1m 0s"); // time per claim
  await row.getByRole("link", { name: run.run_id }).click();

  const claims = page.getByRole("table", { name: "Evaluation claims" });
  await expect(claims.locator("tbody tr")).toHaveCount(5);
  await expect(claims.locator("tbody tr.miss")).toHaveCount(misses);
  await expect(page.getByText(`${String(misses)} of 5 missed`)).toBeVisible();
  // The judge's stand-in grades every explanation a B, at 2.10 of 3
  await expect(claims.getByText("B, 2.10 of 3")).toHaveCount(5);
  await expect(page.getByLabel("Measures")).toContainText("2.10 of 3");
  const first = run.claims[0];
  await claims.getByRole("link", { name: first.source_claim_id }).click();
  await expect(page.getByText(/A copy worked in evaluation/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Sign off and pay" }),
  ).toHaveCount(0);
});
