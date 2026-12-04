import {
  act,
  cleanup,
  fireEvent,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Round, RoundStage } from "./api";
import {
  marcus,
  platformSettings,
  renderSignedIn,
  stubFetch,
  type Routes,
} from "./fixtures.test-utils";
import { Improvement } from "./Improvement";
import { chartPoints, stageLabel } from "./rounds";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const scores = (accuracy: number, grade: number) => ({
  decision_accuracy: accuracy,
  accuracy,
  grade,
  cost_of_mistakes: 0,
  straight_through: 1,
  cost_per_claim: 0.01,
  seconds_per_claim: 20,
  run_seconds: 60,
  runs: 2,
});

function round(stage: RoundStage, extra: Partial<Round> = {}): Round {
  return {
    round_id: "ROUND-1",
    number: 1,
    stage,
    progress: 2,
    recipe_version: 1,
    settings: platformSettings,
    version_before: 1,
    version_tried: null,
    reason: null,
    held_out_before: null,
    held_out_after: null,
    kept: null,
    why: null,
    started_by: "Dana Whitfield",
    started_at: "2026-11-28T10:00:00+00:00",
    ended_at: null,
    stopped_by: null,
    stop_reason: null,
    heard_at: null,
    cost: 0.12,
    spending_left: 0.38,
    proposals: [],
    ...extra,
  };
}

const waiting = round("awaiting_change", {
  proposals: [
    {
      proposal_id: 7,
      kind: "change",
      status: "waiting",
      reason: "Fewer needless referrals",
      instructions: "New instructions.",
      model: "openai/gpt-oss-20b",
      reasoning_effort: "low",
      recipe: null,
      decided_by: null,
      decided_at: null,
      rejection: null,
      created_at: "2026-11-28T10:05:00+00:00",
    },
  ],
});

function routes(rounds: Round[], extra: Routes = {}): Routes {
  return {
    "GET /api/rounds": rounds,
    "GET /api/recipes": [
      {
        version: 1,
        recipe: "1. Read.",
        reason: "The first recipe",
        proposed_by: "seed",
        approved_by: null,
        approved_at: null,
        created_at: "2026-11-28T09:00:00+00:00",
        current: true,
      },
    ],
    "GET /api/rounds/ROUND-1/proposals/7/diff": {
      kind: "change",
      before_model: "qwen/qwen3.8-27b",
      before_effort: "default",
      after_model: "openai/gpt-oss-20b",
      after_effort: "low",
      lines: [
        { kind: "removed", text: "Old line." },
        { kind: "added", text: "New line." },
      ],
    },
    ...extra,
  };
}

it.each([
  ["first_evaluations", "First evaluations, 2 of 3"],
  ["improving", "The improver is working"],
  ["awaiting_change", "A change waits for approval"],
  ["evaluating", "Evaluations, 2 of 3"],
  ["verdict", "The verdict is in"],
  ["awaiting_recipe", "A recipe waits for approval"],
  ["finished", "Finished"],
  ["stopped", "Stopped"],
] as const)("says where a round has got to: %s", (stage, label) => {
  expect(stageLabel(round(stage))).toBe(label);
});

it("shows an open round's stage, moving as it refreshes", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const current = routes([round("first_evaluations")]);
  stubFetch(current);
  renderSignedIn(<Improvement />);
  const track = await screen.findByRole("list", {
    name: "Where the round has got to",
  });
  expect(
    within(track)
      .getByText("First evaluations, 2 of 3")
      .getAttribute("aria-current"),
  ).toBe("step");
  current["GET /api/rounds"] = [round("evaluating", { progress: 3 })];
  await act(async () => {
    await vi.advanceTimersByTimeAsync(2100);
  });
  expect(await screen.findByText("Evaluations, 3 of 3")).toBeDefined();
  expect(screen.getByText(/Spent \$0\.1200 of \$0\.5000/)).toBeDefined();
});

it("shows a proposal's diff and asks before approving it", async () => {
  const fetch = stubFetch(
    routes([waiting], { "POST /api/rounds/ROUND-1/proposals/7/answer": {} }),
  );
  renderSignedIn(<Improvement />);
  const diff = await screen.findByRole("list", {
    name: "Changes to the instructions",
  });
  expect([...diff.querySelectorAll("li")].map((li) => li.className)).toEqual([
    "diff-removed",
    "diff-added",
  ]);
  expect(document.body.textContent).toContain(
    "Model: qwen/qwen3.8-27b, default effort to openai/gpt-oss-20b, low effort",
  );
  expect(screen.getByText("Fewer needless referrals")).toBeDefined();
  fireEvent.click(screen.getByRole("button", { name: "Approve" }));
  const dialog = await screen.findByRole("dialog");
  expect(dialog.textContent).toContain("our rule keeps it or rolls it back");
  fireEvent.click(within(dialog).getByRole("button", { name: "Approve" }));
  await act(async () => {
    await Promise.resolve();
  });
  const answer = fetch.mock.calls.find(([path]) => path.endsWith("/answer"));
  expect(JSON.parse(answer?.[1]?.body as string)).toEqual({
    decision: "approve",
    reason: "",
  });
});

it("needs a reason to reject a proposal", async () => {
  const fetch = stubFetch(
    routes([waiting], { "POST /api/rounds/ROUND-1/proposals/7/answer": {} }),
  );
  renderSignedIn(<Improvement />);
  const reject = await screen.findByRole("button", { name: "Reject" });
  expect((reject as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(screen.getByLabelText("Your reason, if you reject it"), {
    target: { value: "Too broad" },
  });
  fireEvent.click(reject);
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Reject",
    }),
  );
  await act(async () => {
    await Promise.resolve();
  });
  const answer = fetch.mock.calls.find(([path]) => path.endsWith("/answer"));
  expect(JSON.parse(answer?.[1]?.body as string)).toEqual({
    decision: "reject",
    reason: "Too broad",
  });
});

it("tells a handler who can't sign off over the limit why they can't act", async () => {
  stubFetch(routes([waiting]));
  renderSignedIn(<Improvement />, marcus);
  expect(
    await screen.findByText(
      /only a handler who can sign off payouts over the limit can start or stop one/,
    ),
  ).toBeDefined();
  expect(screen.queryByRole("button", { name: "Approve" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Stop the round" })).toBeNull();
});

it("starts a round after confirming, and stops one after confirming", async () => {
  const finished = round("finished", { held_out_before: scores(0.6, 1.5) });
  const fetch = stubFetch(routes([finished], { "POST /api/rounds/start": {} }));
  renderSignedIn(<Improvement />);
  fireEvent.click(await screen.findByRole("button", { name: "Start a round" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Start the round",
    }),
  );
  await act(async () => {
    await Promise.resolve();
  });
  expect(fetch.mock.calls.some(([path]) => path === "/api/rounds/start")).toBe(
    true,
  );
  cleanup();
  const stopping = stubFetch(
    routes([round("improving")], { "POST /api/rounds/ROUND-1/stop": {} }),
  );
  renderSignedIn(<Improvement />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Stop the round" }),
  );
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Stop the round",
    }),
  );
  await act(async () => {
    await Promise.resolve();
  });
  expect(
    stopping.mock.calls.some(([path]) => path === "/api/rounds/ROUND-1/stop"),
  ).toBe(true);
});

it("lists the rounds newest first, with the scores, verdict and cost", async () => {
  const kept = round("finished", {
    number: 2,
    round_id: "ROUND-2",
    version_before: 1,
    version_tried: 2,
    held_out_before: scores(0.6, 1.5),
    held_out_after: scores(0.8, 1.7),
    kept: true,
    why: "accuracy improved by more than the noise",
    reason: "Fewer needless referrals",
  });
  const rolledBack = round("finished", {
    version_tried: 3,
    held_out_after: scores(0.5, 1.6),
    kept: false,
    why: "no measure improved by more than the noise",
  });
  stubFetch(routes([kept, rolledBack]));
  renderSignedIn(<Improvement />);
  const table = await screen.findByRole("table", { name: "Rounds" });
  const rows = within(table).getAllByRole("row").slice(1);
  expect(within(rows[0]).getByText("Kept")).toBeDefined();
  expect(within(rows[0]).getByText("60% to 80%")).toBeDefined();
  expect(within(rows[1]).getByText("Rolled back")).toBeDefined();
  const accuracy = screen.getByRole("img", { name: /^Accuracy/ });
  expect(accuracy.getAttribute("aria-label")).toBe(
    "Accuracy: version 1 60%, version 3 50%, version 2 80%",
  );
  expect(accuracy.querySelectorAll("circle")).toHaveLength(3);
});

it("shows why a round stopped", async () => {
  const stopped = round("stopped", {
    stop_reason: "The agent stopped answering",
  });
  stubFetch(routes([stopped]));
  renderSignedIn(<Improvement />);
  const table = await screen.findByRole("table", { name: "Rounds" });
  expect(within(table).getByText("Stopped")).toBeDefined();
  expect(within(table).getByText("The agent stopped answering")).toBeDefined();
});

it("draws one point for the version before the rounds and one for each tried", () => {
  const first = round("finished", {
    version_tried: 2,
    held_out_before: scores(0.6, 1.5),
    held_out_after: scores(0.7, 1.6),
    kept: false,
  });
  const none = round("finished", { number: 2, round_id: "ROUND-2" });
  expect(chartPoints([none, first], "grade")).toEqual([
    { version: 1, value: 1.5, kept: null },
    { version: 2, value: 1.6, kept: false },
  ]);
});

it("says so when there are no rounds yet", async () => {
  stubFetch(routes([]));
  renderSignedIn(<Improvement />);
  expect(await screen.findByText(/No rounds yet/)).toBeDefined();
  expect(
    screen.getAllByText("No version has held-out scores yet."),
  ).toHaveLength(2);
});
