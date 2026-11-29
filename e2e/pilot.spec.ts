import { type APIRequestContext } from "@playwright/test";
import { expect, test } from "./agent";
import { signIn } from "./signin";

async function decide(
  request: APIRequestContext,
  claimId: string,
  decision: string,
  payout: number,
) {
  await request.post(`/api/claims/${claimId}/start`, {
    data: { thread_id: "e2e" },
  });
  const response = await request.post(`/api/claims/${claimId}/decision`, {
    data: {
      decision,
      payout,
      reasons: `Recorded by the end-to-end test as a ${decision}.`,
      policy_section: "9. General exclusions",
    },
  });
  expect(response.ok()).toBe(true);
}

test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("the queue lists the claims and opens one", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.locator(".table-wrap tbody tr")).toHaveCount(26);
  await page.getByRole("link", { name: "CLM-1001" }).click();
  await expect(page.getByText("Airport hotel, one night")).toBeVisible();
  await expect(page.getByText("UnderCover Premium")).toBeVisible();
  await expect(page.getByRole("button", { name: "Run agent" })).toBeVisible();
});

test("a declined claim shows its decision and reasons", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1002", "decline", 0);
  await page.goto("/#/claims/CLM-1002");
  await expect(page.getByText("Decline", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Recorded by the end-to-end test as a decline."),
  ).toBeVisible();
  await expect(
    page.getByText("Policy section: 9. General exclusions"),
  ).toBeVisible();
  await expect(page.locator(".chip.decided")).toBeVisible();
});

test("a sign-off on the dashboard reaches the agent, which pays the claim", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1003", "approve", 1250);
  const pay = await request.post("/api/claims/CLM-1003/pay", {
    data: { amount: 1250 },
  });
  expect(pay.status()).toBe(409);

  await page.goto("/#/claims/CLM-1003");
  await expect(page.locator(".chip.awaiting_signoff")).toBeVisible();
  await expect(page.getByText(/^Paid/)).toHaveCount(0);
  await expect(page.getByText("as Dana Whitfield")).toBeVisible();
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.locator(".chip.in_progress")).toBeVisible();
  await expect(
    page.getByText(/Signed off by HND-01 on .* UTC\. The agent is paying it\./),
  ).toBeVisible();
  await expect
    .poll(async () => {
      const calls = await request.get("http://127.0.0.1:8003/calls");
      return ((await calls.json()) as { path: string }[]).map((c) => c.path);
    })
    .toContain("/claims/CLM-1003/resume");

  // The stand-in doesn't pay, so the test pays as the agent would.
  const paid = await request.post("/api/claims/CLM-1003/pay", {
    data: { amount: 1250 },
  });
  expect(paid.ok()).toBe(true);
  await expect(page.locator(".chip.decided")).toBeVisible();
  await expect(
    page.getByText(
      /Paid \$1,250\.00 on .*, signed off by HND-01 on .* at \d\d:\d\d UTC/,
    ),
  ).toBeVisible();
});

test("the configuration shows version 1 read only, in place of the instructions", async ({
  page,
}) => {
  await page.getByRole("link", { name: "Configuration" }).click();
  await expect(
    page.getByRole("heading", { name: "Current version 1" }),
  ).toBeVisible();
  await expect(page.getByText("qwen/qwen3.8-27b").first()).toBeVisible();
  await expect(page.getByText(/You are the UnderCover Agent/)).toHaveCount(1);
  await expect(page.getByRole("textbox")).toHaveCount(0);
  await page.getByRole("button", { name: "Show changes" }).click();
  await expect(
    page.getByRole("list", { name: "Changes to the instructions" }),
  ).toBeVisible();
});

test("a claim shows the sections the agent read", async ({ page, request }) => {
  for (const [document, number] of [
    ["wording", 3],
    ["manual", 10],
  ] as const) {
    const response = await request.post("/api/claims/CLM-1012/reads", {
      data: { document, number },
    });
    expect(response.ok()).toBe(true);
  }
  await page.goto("/#/claims/CLM-1012");
  const reads = page.locator('section[aria-labelledby="reads"] li');
  await expect(reads).toHaveText([
    "Policy wording 3. Trip Delay",
    "Claims manual 10. Meals without receipts",
  ]);
});
