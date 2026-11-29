import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { EvaluationPage } from "./EvaluationPage";
import { evaluation, Reply, stubFetch, summary } from "./fixtures.test-utils";
import { Scoreboard } from "./Scoreboard";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it("lists the evaluations with every measure", async () => {
  stubFetch({
    "GET /api/evaluations": [
      summary,
      { ...summary, run_id: "RUN-0a0b0c0d", status: "stopped" },
    ],
  });
  render(<Scoreboard />);
  const table = await screen.findByRole("table", { name: "Evaluations" });
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(3);
  const cells = within(rows[1])
    .getAllByRole("cell")
    .map((cell) => cell.textContent);
  expect(cells).toEqual([
    "RUN-9f8e7d6c",
    "Held-out set, tiny (5)",
    "Finished",
    "5",
    "qwen/qwen3.8-27b",
    "80%",
    "60%",
    "1.75 of 3",
    "$1,550.00",
    "80%",
    "$0.0042",
    "1m 15s",
    "2m 10s",
  ]);
  expect(within(rows[2]).getByText("Stopped")).toBeDefined();
  expect(within(rows[1]).getByRole("link").getAttribute("href")).toBe(
    "#/scoreboard/RUN-9f8e7d6c",
  );
});

it("starts an evaluation of the set chosen, with N", async () => {
  const fetch = stubFetch({
    "GET /api/evaluations": [],
    "POST /api/evaluations": {},
  });
  render(<Scoreboard />);
  expect(await screen.findByText(/No evaluations yet/)).toBeDefined();
  fireEvent.change(screen.getByRole("combobox", { name: "Set" }), {
    target: { value: "held_out" },
  });
  fireEvent.click(
    screen.getByRole("checkbox", { name: "Only its five tiny claims" }),
  );
  fireEvent.change(
    screen.getByRole("spinbutton", { name: "Claim agents at once" }),
    {
      target: { value: "5" },
    },
  );
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  await act(async () => {
    await Promise.resolve();
  });
  const start = fetch.mock.calls.find(([, init]) => init?.method === "POST");
  expect(start?.[0]).toBe("/api/evaluations");
  expect(start?.[1]?.body).toBe(
    JSON.stringify({ concurrency: 5, eval_set: "held_out", tiny: true }),
  );
});

it("says why an evaluation was refused, and stays off while one runs", async () => {
  stubFetch({
    "GET /api/evaluations": [{ ...summary, status: "running" }],
    "POST /api/evaluations": new Reply(503, {
      detail: "The agent's service isn't running",
    }),
  });
  render(<Scoreboard />);
  await screen.findByRole("table", { name: "Evaluations" });
  const start = screen.getByRole("button", { name: "Start" });
  expect((start as HTMLButtonElement).disabled).toBe(true);
  fireEvent.submit(start);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The agent's service isn't running",
  );
});

it("shows an evaluation's claims with the misses marked", async () => {
  stubFetch({ "GET /api/evaluations/RUN-9f8e7d6c": evaluation });
  render(<EvaluationPage runId="RUN-9f8e7d6c" />);
  const table = await screen.findByRole("table", { name: "Evaluation claims" });
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows.map((row) => row.className)).toEqual(["", "miss", ""]);
  expect(within(rows[0]).getAllByText("Approve $580.00")).toHaveLength(2);
  expect(within(rows[1]).getByText("Miss")).toBeDefined();
  expect(within(rows[1]).getByText("Decline")).toBeDefined();
  expect(within(rows[1]).getByText("$1,500.00")).toBeDefined();
  expect(
    within(rows[2]).getByText("Not decided, counts as a referral"),
  ).toBeDefined();
  expect(
    within(rows[1])
      .getByRole("link", { name: "CLM-1104" })
      .getAttribute("href"),
  ).toBe("#/claims/CLM-1104-9f8e7d6c");
  expect(screen.getByText("1 of 3 missed")).toBeDefined();
  expect(within(rows[0]).getByText("B, 2.40 of 3")).toBeDefined();
  expect(
    within(rows[1])
      .getAllByText(/^(Yes|No)$/)
      .map((c) => c.textContent),
  ).toEqual(["No", "Yes"]);
  expect(within(rows[2]).getByText("Not graded")).toBeDefined();
  const measuresList = screen.getByRole("list", { name: "Measures" });
  expect(within(measuresList).getByText("$1,550.00")).toBeDefined();
  expect(
    screen.getByText(/Held-out set, its five tiny claims, 5 at once/),
  ).toBeDefined();
});
