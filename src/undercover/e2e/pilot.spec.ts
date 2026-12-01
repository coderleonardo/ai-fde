import { type APIRequestContext } from "@playwright/test";
import { expect, recordDecision, test } from "./agent";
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
  const response = await recordDecision(request, claimId, {
    decision,
    payout,
    reasons: `Recorded by the end-to-end test as a ${decision}.`,
    section: "9. General exclusions",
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

test("a sign-off on the dashboard pays the claim, and the agent is told", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1003", "approve", 1250);
  const pay = await request.post("/api/claims/CLM-1003/pay", {
    data: { amount: 1250 },
  });
  expect(pay.status()).toBe(403);

  await page.goto("/#/claims/CLM-1003");
  await expect(page.locator(".chip.awaiting_signoff")).toBeVisible();
  await expect(page.getByText(/^Paid/)).toHaveCount(0);
  await expect(page.getByText("as Dana Whitfield")).toBeVisible();
  await page.getByRole("button", { name: "Sign off and pay" }).click();
  await expect(page.locator(".chip.decided")).toBeVisible();
  await expect(
    page.getByText(
      /Paid \$1,250\.00 on .*, signed off by HND-01 on .* at \d\d:\d\d UTC/,
    ),
  ).toBeVisible();
  await expect
    .poll(async () => {
      const calls = await request.get("http://127.0.0.1:8003/calls");
      return (await calls.json()) as unknown[];
    })
    .toContainEqual({ operation: "resume_claim", claim_id: "CLM-1003" });
});

test("a payout sent back with a note keeps the decision, and the agent is told", async ({
  page,
  request,
}) => {
  await decide(request, "CLM-1004", "approve", 1250);
  await page.goto("/#/claims/CLM-1004");
  await expect(page.locator(".chip.awaiting_signoff")).toBeVisible();
  const send = page.getByRole("button", { name: "Send back" });
  await expect(send).toBeDisabled();
  await page
    .getByLabel(/send it back to the agent/)
    .fill("The receipt covers one night, not two.");
  await send.click();
  await expect(page.locator(".chip.sent_back")).toBeVisible();
  await expect(page.getByText("No decision yet.")).toBeVisible();
  const sentBack = page.getByRole("region", { name: "Sent back" });
  await expect(sentBack.getByText("$1,250.00")).toBeVisible();
  await expect(
    sentBack.getByText(/^Sent back by Dana Whitfield on .* UTC:$/),
  ).toBeVisible();
  await expect(
    sentBack.getByText("The receipt covers one night, not two."),
  ).toBeVisible();
  await expect(
    page.getByText("Sent back to the agent and waiting for the next dispatch."),
  ).toBeVisible();
  await expect
    .poll(async () => {
      const calls = await request.get("http://127.0.0.1:8003/calls");
      return (await calls.json()) as unknown[];
    })
    .toContainEqual({ operation: "resume_claim", claim_id: "CLM-1004" });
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

test("a claim shows the context the agent used and its whole decision", async ({
  page,
  request,
}) => {
  const source = {
    system: "The policy wording",
    owner: "Legal",
    reviewed: "2026-09-01",
  };
  for (const text of ["The term Carrier", "The term Carrier"]) {
    const step = await request.post("/api/claims/CLM-1012/steps", {
      data: {
        kind: "lookup",
        text,
        detail: {
          tool: "lookup_term",
          looked_up: text,
          files: [{ file: "glossary.yaml", source }],
        },
      },
    });
    expect(step.ok()).toBe(true);
  }
  await request.post("/api/claims/CLM-1012/steps", {
    data: {
      kind: "refusal",
      text: "Tool Execution Denied",
      detail: { by: "gateway", tool: "pay_claim" },
    },
  });
  await decide(request, "CLM-1012", "approve", 120);
  await page.goto("/#/claims/CLM-1012");
  await expect(
    page
      .getByRole("list", { name: "Looked up in glossary.yaml" })
      .getByRole("listitem"),
  ).toHaveText(["The term Carrier"]);
  await expect(page.getByText("Refused by the Gateway")).toBeVisible();
  const calculation = page.getByRole("table", { name: "Calculation" });
  await expect(calculation.getByText("Payout")).toBeVisible();
  await expect(page.getByText(/Decided by UnderCover Agent/)).toBeVisible();
});
