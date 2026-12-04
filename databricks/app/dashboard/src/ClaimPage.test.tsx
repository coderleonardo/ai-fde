import {
  act,
  cleanup,
  fireEvent,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Claim, Step } from "./api";
import { ClaimPage } from "./ClaimPage";
import {
  claim,
  customer,
  policy,
  steps,
  marcus,
  platformSettings,
  renderSignedIn,
  stubFetch,
  type Routes,
} from "./fixtures.test-utils";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function routes(current: Claim, extra: Routes = {}): Routes {
  return {
    "GET /api/claims/CLM-1001": current,
    "GET /api/claims/CLM-1001/steps": steps,
    "GET /api/policies/POL-2001": policy,
    "GET /api/customers/CUS-3001": customer,
    "GET /api/settings": platformSettings,
    ...extra,
  };
}

const approvedOverLimit: Claim = {
  ...claim,
  status: "awaiting_signoff",
  decision: "approve",
  payout: 1250,
  reasons: "Covered by the wording.",
  policy_section: "3. Trip Delay",
};

it("shows the claim in full", async () => {
  stubFetch(routes(claim));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText("My flight home from Rome was canceled."),
  ).toBeDefined();
  expect(screen.getByText("Airport hotel")).toBeDefined();
  expect(screen.getByText("$245.00")).toBeDefined();
  expect(screen.getByText("Cancellation notice")).toBeDefined();
  expect(await screen.findByText("UnderCover Premium")).toBeDefined();
  expect(await screen.findByText(/Checked bag arrived late/)).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(screen.getByText("Security check: no instructions.")).toBeDefined();
});

it("starts the agent and polls the steps while it works", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const fetch = stubFetch(
    routes(claim, {
      "POST /api/claims/CLM-1001/run": { ...claim, status: "in_progress" },
    }),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  fireEvent.click(await screen.findByRole("button", { name: "Run agent" }));
  expect(fetch).toHaveBeenCalledWith(
    "/api/claims/CLM-1001/run",
    expect.anything(),
  );
  const before = fetch.mock.calls.filter(([path]) =>
    path.endsWith("/steps"),
  ).length;
  await act(async () => {
    await vi.advanceTimersByTimeAsync(2100);
  });
  const after = fetch.mock.calls.filter(([path]) =>
    path.endsWith("/steps"),
  ).length;
  expect(after).toBeGreaterThan(before);
});

it("signs off a payout over the limit, then shows it paid", async () => {
  // The sign-off pays the claim, so it comes back decided and paid.
  const signedOff = {
    ...approvedOverLimit,
    status: "decided" as const,
    signed_off_by: "HND-01",
    signed_off_at: "2026-11-07T10:05:00+00:00",
    payment: {
      amount: 1250,
      paid_at: "2026-11-07T10:05:00+00:00",
      signed_off_by: "HND-01",
      signed_off_at: "2026-11-07T10:05:00+00:00",
    },
  };
  const table = routes(approvedOverLimit, {
    "POST /api/claims/CLM-1001/sign-off": signedOff,
  });
  const fetch = stubFetch(table);
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("Covered by the wording.")).toBeDefined();
  expect(screen.getByText("Policy section: 3. Trip Delay")).toBeDefined();
  expect(screen.getByText("Waiting for sign-off")).toBeDefined();
  const button = screen.getByRole("button", { name: "Sign off and pay" });
  expect(screen.getByText("as Dana Whitfield")).toBeDefined();
  expect(screen.queryByRole("combobox")).toBeNull();
  table["GET /api/claims/CLM-1001"] = signedOff;
  fireEvent.click(button);
  expect(
    await screen.findByText(
      "Paid $1,250.00 on 2026-11-07, signed off by HND-01 on 2026-11-07 at 10:05 UTC",
    ),
  ).toBeDefined();
  expect(screen.getByText("Decided")).toBeDefined();
  const signOff = fetch.mock.calls.find(([path]) => path.endsWith("/sign-off"));
  expect(signOff?.[1]?.method).toBe("POST");
  // Databricks' proxy says who signs off; the dashboard sends no token of its own.
  expect(new Headers(signOff?.[1]?.headers).get("Authorization")).toBeNull();
  expect(screen.queryByRole("button", { name: "Sign off and pay" })).toBeNull();
});

it("shows a paid claim with who signed off and when", async () => {
  stubFetch(
    routes({
      ...approvedOverLimit,
      status: "decided",
      signed_off_by: "HND-01",
      signed_off_at: "2026-11-07T10:05:00+00:00",
      payment: {
        amount: 1250,
        paid_at: "2026-11-07T10:05:03+00:00",
        signed_off_by: "HND-01",
        signed_off_at: "2026-11-07T10:05:00+00:00",
      },
    }),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText(
      "Paid $1,250.00 on 2026-11-07, signed off by HND-01 on 2026-11-07 at 10:05 UTC",
    ),
  ).toBeDefined();
});

it("shows a customer with no earlier claims", async () => {
  stubFetch(
    routes(
      { ...claim, status: "decided", decision: "refer", payout: 0 },
      { "GET /api/customers/CUS-3001": { ...customer, previous_claims: [] } },
    ),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
  expect(screen.getByText("Refer")).toBeDefined();
});

it("shows each kind of step, with refusals labeled by whose they were", async () => {
  stubFetch(routes(claim));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText(
      'Called undercover-context___lookup_term({"term": "Carrier"})',
    ),
  ).toBeDefined();
  const list = within(screen.getByRole("region", { name: "Agent steps" }));
  expect(list.getAllByText(/Looked up The term Carrier/)).toHaveLength(2);
  expect(list.getAllByText("in glossary.yaml")).toHaveLength(2);
  expect(list.getByText(/A giraffe ate his passport/)).toBeDefined();
  expect(list.getByText("Refused by the app")).toBeDefined();
  expect(list.getByText("Refused by the Gateway")).toBeDefined();
  expect(
    list.getByText("Saved the claim and the decision to memory"),
  ).toBeDefined();
});

it("lists the context used once each, by file with its source", async () => {
  stubFetch(routes(claim));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  const glossary = await screen.findByRole("list", {
    name: "Looked up in glossary.yaml",
  });
  expect(within(glossary).getAllByRole("listitem")).toHaveLength(1);
  expect(within(glossary).getByText("The term Carrier")).toBeDefined();
  const manual = screen.getByRole("list", {
    name: "Looked up in claims_manual.md",
  });
  expect(
    within(manual).getByText("Claims manual 9. Repeat claims"),
  ).toBeDefined();
  expect(
    screen.getByText(
      "From Claims operations, owned by Head of claims operations, reviewed 2026-09-01",
    ),
  ).toBeDefined();
});

it("says when the agent has looked nothing up yet", async () => {
  stubFetch(routes(claim, { "GET /api/claims/CLM-1001/steps": [] }));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText("The agent hasn't looked anything up yet."),
  ).toBeDefined();
});

it("shows the whole decision record with its calculation", async () => {
  stubFetch(
    routes({
      ...claim,
      status: "decided",
      decision: "approve",
      payout: 195,
      reasons: "One night's hotel, less what the airline paid.",
      policy_section: "3. Trip Delay",
      calculation: {
        lines: [
          { step: "Airport hotel", amount: 245 },
          { step: "Less what others have paid or refunded", amount: -50 },
        ],
        payout: 195,
      },
      decided_by: "UnderCover Agent, configuration version 1",
      decided_at: "2026-11-07T10:01:00+00:00",
      manual_version: "2026.2",
    }),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  const calculation = await screen.findByRole("table", { name: "Calculation" });
  expect(within(calculation).getByText("Airport hotel")).toBeDefined();
  expect(within(calculation).getByText("-$50.00")).toBeDefined();
  expect(within(calculation).getByText("Payout")).toBeDefined();
  expect(
    screen.getByText(
      "Decided by UnderCover Agent, configuration version 1 on 2026-11-07 at 10:01 UTC, under claims manual version 2026.2",
    ),
  ).toBeDefined();
});

it("shows the failures on a claim", async () => {
  stubFetch(routes({ ...claim, failures: 1 }));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/failed on this claim once/)).toBeDefined();
  cleanup();
  stubFetch(
    routes({
      ...claim,
      status: "decided",
      decision: "refer",
      payout: 0,
      failures: 2,
    }),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/left for a handler/)).toBeDefined();
});

it("never offers a sign-off on an evaluation's copy", async () => {
  stubFetch(routes({ ...approvedOverLimit, evaluation_id: "RUN-9f8e7d6c" }));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/A copy worked in evaluation/)).toBeDefined();
  expect(screen.getByText("RUN-9f8e7d6c")).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off" })).toBeNull();
  expect(screen.queryByRole("combobox")).toBeNull();
  expect(
    screen
      .getByRole("link", { name: "Back to the evaluation" })
      .getAttribute("href"),
  ).toBe("#/scoreboard/RUN-9f8e7d6c");
});

it("never runs the agent on a waiting copy from its page", async () => {
  stubFetch(routes({ ...claim, evaluation_id: "RUN-9f8e7d6c" }));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText(/A copy worked in evaluation/)).toBeDefined();
  expect(screen.queryByRole("button", { name: "Run agent" })).toBeNull();
});

it("tells a handler who can't sign off over the limit why not", async () => {
  stubFetch(routes(approvedOverLimit));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />, marcus);
  expect(
    await screen.findByText(/You can't sign off this payout/),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Sign off and pay" })).toBeNull();
});

it("shows the approval limit from the settings on a held payout", async () => {
  stubFetch(
    routes(approvedOverLimit, {
      "GET /api/settings": { ...platformSettings, approval_limit: 750 },
    }),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText(/over the approval limit of \$750\.00/),
  ).toBeDefined();
});

it("says when the Gateway refused the payment, not the approval limit", async () => {
  stubFetch(routes({ ...approvedOverLimit, payment_refused_by_gateway: true }));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(
    await screen.findByText(/The Gateway refused this payment/),
  ).toBeDefined();
  expect(screen.queryByText(/over the approval limit/)).toBeNull();
});

it("says when a lookup found nothing", async () => {
  const empty: Step = {
    step_id: 1,
    at: "2026-11-07T10:00:01+00:00",
    kind: "lookup",
    text: 'The documents on "giraffes"',
    detail: { tool: "search_documents", looked_up: "giraffes", files: [] },
  };
  stubFetch(routes(claim, { "GET /api/claims/CLM-1001/steps": [empty] }));
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  expect(await screen.findByText("and found nothing")).toBeDefined();
});

it("sends a payout back with a note, then shows the decision it sent back", async () => {
  const sentBack: Claim = {
    ...claim,
    status: "sent_back",
    sent_back: [
      {
        decision: "approve",
        payout: 1250,
        reasons: "Covered by the wording.",
        policy_section: "3. Trip Delay",
        calculation: null,
        decided_by: "UnderCover Agent, configuration version 1",
        decided_at: "2026-11-07T10:00:00+00:00",
        manual_version: "1.0",
        note: "The hotel receipt is for two nights.",
        sent_back_by: "Dana Whitfield",
        sent_back_at: "2026-11-07T10:05:00+00:00",
      },
    ],
  };
  const fetch = stubFetch(
    routes(approvedOverLimit, {
      "POST /api/claims/CLM-1001/send-back": sentBack,
    }),
  );
  renderSignedIn(<ClaimPage claimId="CLM-1001" />);
  const button = await screen.findByRole("button", { name: "Send back" });
  expect(button).toHaveProperty("disabled", true);
  const note = screen.getByLabelText(/send it back to the agent/);
  expect(note).toHaveProperty("maxLength", 1000);
  fireEvent.change(note, {
    target: { value: "The hotel receipt is for two nights." },
  });
  expect(screen.getByText("36 of 1,000 characters")).toBeDefined();
  fireEvent.click(button);
  expect(
    await screen.findByText(
      "Sent back by Dana Whitfield on 2026-11-07 at 10:05 UTC:",
    ),
  ).toBeDefined();
  expect(
    screen.getByText("The hotel receipt is for two nights."),
  ).toBeDefined();
  expect(
    screen.getByText(
      "Sent back to the agent and waiting for the next dispatch.",
    ),
  ).toBeDefined();
  const call = fetch.mock.calls.find(([path]) => path.endsWith("/send-back"));
  expect(call?.[1]?.body).toBe(
    JSON.stringify({ note: "The hotel receipt is for two nights." }),
  );
  expect(screen.queryByRole("button", { name: "Send back" })).toBeNull();
});
