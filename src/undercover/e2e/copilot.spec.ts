import { expect, recordDecision, test } from "./agent";
import { signIn } from "./signin";

test("a turn in the sidebar shows its steps, asks before paying, then answers", async ({
  page,
  request,
}) => {
  // CLM-1005 approved over the limit by the agent, so it waits for a sign-off
  await request.post("/api/claims/CLM-1005/start", {
    data: { thread_id: "e2e" },
  });
  const decided = await recordDecision(request, "CLM-1005", {
    decision: "approve",
    payout: 1250,
    reasons: "Covered by the wording.",
    section: "7. Emergency Medical",
  });
  expect(decided.ok()).toBe(true);

  await signIn(page);
  const copilot = page.getByRole("complementary", { name: "Copilot" });
  await expect(copilot.getByText(/^Hello Dana\./)).toBeVisible();
  const box = copilot.getByLabel("Ask the Copilot");
  await box.fill("Sign off CLM-1005.");
  await box.press("Enter");

  await expect(
    copilot.getByRole("button", { name: /get_claim CLM-1005/ }),
  ).toBeVisible();
  await expect(
    copilot.getByRole("button", { name: /start_dispatch 10/ }),
  ).toBeVisible();
  await expect(
    copilot.getByText("CLM-1001 is waiting, not awaiting_signoff"),
  ).toBeVisible();
  const card = copilot.getByRole("region", { name: "Confirm the sign-off" });
  await expect(card.getByText("$1,250.00")).toBeVisible();
  await expect(box).toBeDisabled();
  await expect(box).toHaveAttribute(
    "placeholder",
    "Answer the confirmation first",
  );

  await card.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(copilot.getByRole("table")).toBeVisible();
  await expect(copilot.getByText("Nothing else needs you.")).toBeVisible();
  await expect(box).toBeEnabled();

  await copilot.getByRole("link", { name: "CLM-1005" }).first().click();
  await expect(
    page.getByText(/Paid \$1,250\.00 on .*, signed off by HND-01/),
  ).toBeVisible();
});
