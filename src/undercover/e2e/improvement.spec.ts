import { agentCalls, expect, test } from "./agent";
import { asHandler, signIn } from "./signin";

test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("a senior handler approves the improver's proposal, which reaches the agent", async ({
  page,
  request,
}) => {
  // Started as Dana, then played out through the API, as the agent records it
  const created = await request.post("/api/rounds/start", {
    headers: await asHandler(request),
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
    .poll(async () => agentCalls(request))
    .toContainEqual({
      operation: "carry_round_on",
      round_id: roundId,
      proposal_id: proposalId,
    });
  // The agent would carry the round on; the stand-in stops it instead
  const stopped = await request.post(`/api/rounds/${roundId}/fail`, {
    data: { error: "The end-to-end test stops here" },
  });
  expect(stopped.ok()).toBe(true);
});
