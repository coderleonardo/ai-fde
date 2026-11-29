import { expect, test } from "@playwright/test";
import { signIn } from "./signin";

const AGENT = "http://127.0.0.1:8003";

test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("a senior handler approves the improver's proposal, which reaches the agent's service", async ({
  page,
  request,
}) => {
  // Played out through the API, as the agent's service records a round
  const created = await request.post("/api/rounds", {
    data: { thread_id: "e2e-round", started_by: "HND-01" },
  });
  expect(created.ok()).toBe(true);
  const { round_id: roundId } = (await created.json()) as { round_id: string };
  const current = (await (
    await request.get("/api/configuration/current")
  ).json()) as { instructions: string };
  const proposed = await request.post(`/api/rounds/${roundId}/changes`, {
    data: {
      instructions: `${current.instructions}\nRead every document in full.`,
      model: "openai/gpt-oss-20b",
      reasoning_effort: "low",
      reason: "Fewer referrals for missing documents",
    },
  });
  expect(proposed.ok()).toBe(true);
  const round = (await proposed.json()) as {
    proposals: { proposal_id: number }[];
  };
  const proposalId = round.proposals[0].proposal_id;

  await page.getByRole("link", { name: "Improvement" }).click();
  await expect(
    page.getByRole("heading", { name: "Improvement" }),
  ).toBeVisible();
  await expect(
    page.getByText("A change waits for approval").first(),
  ).toBeVisible();
  const diff = page.getByRole("list", { name: "Changes to the instructions" });
  await expect(diff.locator("li.diff-added")).toContainText([
    "Read every document in full.",
  ]);
  await page.getByRole("button", { name: "Approve" }).click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Approve" })
    .click();
  await expect
    .poll(
      async () =>
        (await (await request.get(`${AGENT}/calls`)).json()) as unknown[],
    )
    .toContainEqual({
      path: `/rounds/${roundId}/proposals/${String(proposalId)}/answer`,
      body: { decision: "approve", reason: "", handler_id: "HND-01" },
    });
});
