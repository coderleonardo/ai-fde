import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { auth } from "./auth";
import { Copilot } from "./Copilot";
import type { Conversation, CopilotStep, Turn } from "./copilotTypes";
import { fakeAuth } from "./fakeSupabase.test-utils";
import { linkClaims } from "./format";
import { Markdown } from "./Markdown";
import { renderSignedIn, stubFetch, type Routes } from "./fixtures.test-utils";

const ID = "3f2b6c1e-8d4a-4b7e-9c1f-0a2b3c4d5e6f";

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function turn(extra: Partial<Turn> = {}): Turn {
  return {
    turn_id: "T-1",
    position: 0,
    question: "What needs me today?",
    status: "done",
    answer: "Nothing needs you.",
    confirmation: null,
    error: null,
    model_calls: 2,
    cost: 0.0012,
    started_at: "2026-12-01T10:00:00+00:00",
    answered_at: null,
    ended_at: "2026-12-01T10:00:09+00:00",
    ...extra,
  };
}

function step(extra: Partial<CopilotStep> = {}): CopilotStep {
  return {
    step_id: 1,
    turn_id: "T-1",
    kind: "claims",
    tool: "get_claim",
    input: "CLM-1012",
    detail: 'Asked: {"claim_id": "CLM-1012"}\nThe claim in full',
    state: "done",
    reason: null,
    started_at: "2026-12-01T10:00:01+00:00",
    ended_at: "2026-12-01T10:00:03+00:00",
    ...extra,
  };
}

function conversation(turns: Turn[], steps: CopilotStep[] = []): Conversation {
  return {
    conversation_id: ID,
    title: turns[0]?.question ?? "",
    created_at: "2026-12-01T10:00:00+00:00",
    turns,
    steps,
  };
}

function routes(current: Conversation | null, extra: Routes = {}): Routes {
  return {
    "GET /api/conversations": current
      ? [
          {
            conversation_id: ID,
            title: current.title,
            created_at: current.created_at,
          },
        ]
      : [],
    ...(current ? { [`GET /api/conversations/${ID}`]: current } : {}),
    ...extra,
  };
}

async function openEarlier() {
  const earlier = await screen.findByLabelText("Earlier conversations");
  fireEvent.change(earlier, { target: { value: ID } });
}

it("opens the first time, collapses to a tab and remembers the choice", () => {
  stubFetch(routes(null));
  const { unmount } = renderSignedIn(<Copilot />);
  expect(screen.getByRole("complementary", { name: "Copilot" })).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Close the Copilot" }));
  expect(screen.queryByRole("complementary", { name: "Copilot" })).toBeNull();
  unmount();
  renderSignedIn(<Copilot />);
  const tab = screen.getByRole("button", { name: "Open the Copilot" });
  fireEvent.click(tab);
  expect(screen.getByRole("complementary", { name: "Copilot" })).toBeDefined();
  expect(localStorage.getItem("undercover.copilot.open")).toBe("true");
});

it("greets the handler by first name and asks a suggested question", async () => {
  const fetch = stubFetch(
    routes(null, {
      "POST /api/conversations": conversation([
        turn({ status: "working", answer: null, ended_at: null }),
      ]),
    }),
  );
  renderSignedIn(<Copilot />);
  expect(screen.getByText(/^Hello Dana\./)).toBeDefined();
  const suggestions = screen.getByRole("list", {
    name: "Suggested questions",
  });
  fireEvent.click(
    within(suggestions).getByRole("button", { name: "What needs me today?" }),
  );
  expect(await screen.findByText("Working")).toBeDefined();
  const sent = fetch.mock.calls.find(([, init]) => init?.method === "POST");
  expect(sent?.[1]?.body).toBe(
    JSON.stringify({ message: "What needs me today?" }),
  );
  expect(fakeAuth.getSession).toHaveBeenCalled();
});

it("shows each step as a card that opens to what was asked", async () => {
  stubFetch(
    routes(
      conversation(
        [turn()],
        [
          step(),
          step({
            step_id: 2,
            kind: "action",
            tool: "send_back_claim",
            input: "CLM-1001",
            state: "refused",
            reason: "CLM-1001 is waiting, not awaiting_signoff",
          }),
        ],
      ),
    ),
  );
  renderSignedIn(<Copilot />);
  await openEarlier();
  const card = await screen.findByRole("button", {
    name: /get_claim CLM-1012/,
  });
  expect(within(card).getByText("2s")).toBeDefined();
  expect(within(card).getByRole("img", { name: "Claims" })).toBeDefined();
  fireEvent.click(card);
  expect(screen.getByText(/The claim in full/)).toBeDefined();
  expect(screen.getByText("Refused")).toBeDefined();
  expect(
    screen.getByText("CLM-1001 is waiting, not awaiting_signoff"),
  ).toBeDefined();
  expect(screen.getByText("2 model calls, $0.0012, 9s")).toBeDefined();
});

it("counts the seconds on a step that works", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  vi.setSystemTime(Date.parse("2026-12-01T10:00:05+00:00"));
  stubFetch(
    routes(
      conversation(
        [turn({ status: "working", answer: null, ended_at: null })],
        [step({ state: "working", ended_at: null })],
      ),
    ),
  );
  renderSignedIn(<Copilot />);
  await openEarlier();
  const card = await screen.findByRole("button", { name: /get_claim/ });
  expect(within(card).getByText("4s")).toBeDefined();
});

it("asks before it pays, and answers with the handler's choice", async () => {
  const waiting = conversation([
    turn({
      status: "waiting",
      answer: null,
      ended_at: null,
      confirmation: {
        claim_id: "CLM-1003",
        customer: "Ana Ruiz",
        amount: 3750,
        reason: "Covered under section 7.",
      },
    }),
  ]);
  const fetch = stubFetch(
    routes(waiting, {
      [`POST /api/conversations/${ID}/turns/T-1/confirmation`]: waiting,
    }),
  );
  renderSignedIn(<Copilot />);
  await openEarlier();
  const card = await screen.findByRole("region", {
    name: "Confirm the sign-off",
  });
  expect(within(card).getByText("$3,750.00")).toBeDefined();
  expect(within(card).getByText(/Ana Ruiz/)).toBeDefined();
  const box = screen.getByLabelText("Ask the Copilot");
  expect(box).toHaveProperty("disabled", true);
  expect(box.getAttribute("placeholder")).toBe("Answer the confirmation first");
  fireEvent.click(
    within(card).getByRole("button", { name: "Sign off and pay" }),
  );
  await vi.waitFor(() => {
    const answer = fetch.mock.calls.find(([path]) =>
      path.endsWith("/confirmation"),
    );
    expect(answer?.[1]?.body).toBe(JSON.stringify({ answer: "sign_off" }));
  });
});

it("sends on Enter, starts a new line on Shift+Enter, and is off while working", async () => {
  const working = conversation([
    turn(),
    turn({
      turn_id: "T-2",
      position: 1,
      question: "Thanks",
      status: "working",
      answer: null,
      ended_at: null,
    }),
  ]);
  const fetch = stubFetch(
    routes(conversation([turn()]), {
      [`POST /api/conversations/${ID}/messages`]: working,
    }),
  );
  renderSignedIn(<Copilot />);
  await openEarlier();
  const box = await screen.findByLabelText("Ask the Copilot");
  fireEvent.change(box, { target: { value: "Thanks" } });
  fireEvent.keyDown(box, { key: "Enter", shiftKey: true });
  expect(fetch.mock.calls.some(([path]) => path.endsWith("/messages"))).toBe(
    false,
  );
  fireEvent.keyDown(box, { key: "Enter" });
  await vi.waitFor(() => {
    expect(box).toHaveProperty("disabled", true);
  });
  expect(fetch.mock.calls.some(([path]) => path.endsWith("/messages"))).toBe(
    true,
  );
});

it("checks for new steps once a second while a turn works, and not when idle", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const working = conversation([
    turn({ status: "working", answer: null, ended_at: null }),
  ]);
  const fetch = stubFetch(routes(working));
  renderSignedIn(<Copilot />);
  await openEarlier();
  const reads = () =>
    fetch.mock.calls.filter(([path]) => path === `/api/conversations/${ID}`)
      .length;
  await screen.findByText("Working");
  const before = reads();
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3100);
  });
  expect(reads()).toBeGreaterThanOrEqual(before + 3);
  cleanup();
  const idle = stubFetch(routes(conversation([turn()])));
  renderSignedIn(<Copilot />);
  await openEarlier();
  await screen.findByText("Nothing needs you.");
  const idleBefore = idle.mock.calls.length;
  await act(async () => {
    await vi.advanceTimersByTimeAsync(3100);
  });
  expect(idle.mock.calls).toHaveLength(idleBefore);
});

it("shows a failed turn and a stopped one", async () => {
  stubFetch(
    routes(
      conversation([
        turn({ status: "failed", answer: null, error: "It broke" }),
        turn({ turn_id: "T-2", status: "stopped", answer: null }),
      ]),
    ),
  );
  renderSignedIn(<Copilot />);
  await openEarlier();
  expect(await screen.findByText("That didn't work: It broke")).toBeDefined();
  expect(
    screen.getByText(/This turn stopped before it finished/),
  ).toBeDefined();
});

it("formats an answer in markdown with claim ids linked to their pages", () => {
  render(
    <Markdown
      text={
        "| Claim | Paid |\n|---|---|\n| CLM-1003 | $3,750.00 |\n\nSee [CLM-1010](#/claims/CLM-1010)."
      }
    />,
  );
  expect(screen.getByRole("table")).toBeDefined();
  const links = screen.getAllByRole("link");
  expect(links.map((l) => l.getAttribute("href"))).toEqual([
    "#/claims/CLM-1003",
    "#/claims/CLM-1010",
  ]);
  expect(linkClaims("CLM-1003 and **CLM\u20111004**")).toBe(
    "[CLM-1003](#/claims/CLM-1003) and **[CLM\u20111004](#/claims/CLM-1004)**",
  );
});

it("renews a sign-in with less than 20 minutes left, and not one with more", async () => {
  fakeAuth.expiresAt = Date.now() / 1000 + 19 * 60;
  await auth.freshToken();
  expect(fakeAuth.refreshSession).toHaveBeenCalledTimes(1);
  fakeAuth.refreshSession.mockClear();
  fakeAuth.expiresAt = Date.now() / 1000 + 50 * 60;
  await auth.freshToken();
  expect(fakeAuth.refreshSession).not.toHaveBeenCalled();
});
