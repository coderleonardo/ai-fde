import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Run } from "./api";
import {
  Reply,
  run,
  stubFetch,
  summaries,
  type Routes,
} from "./fixtures.test-utils";
import { Queue } from "./Queue";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function routes(latest: Run | null, extra: Routes = {}): Routes {
  return {
    "GET /api/claims": summaries,
    ...(latest ? { "GET /api/dispatches/latest": latest } : {}),
    ...extra,
  };
}

const held = {
  ...run.claims[1],
  claim_id: "CLM-1004",
  status: "awaiting_signoff" as const,
  decision: "approve" as const,
  payout: 1250,
};

const finished: Run = {
  ...run,
  status: "finished",
  ended_at: "2026-11-07T10:05:00+00:00",
  claims: [run.claims[0], held],
  summary: {
    approved: 1,
    declined: 1,
    referred: 0,
    awaiting_signoff: [held],
    left_for_handler: [{ ...run.claims[0], claim_id: "CLM-1009" }],
    in_progress: [{ ...run.claims[1], claim_id: "CLM-1011" }],
  },
};

function agents() {
  return screen.findByRole("spinbutton", { name: "Claim agents at once" });
}

it("starts a dispatch with the number of claim agents chosen", async () => {
  const fetch = stubFetch(routes(null, { "POST /api/dispatches": {} }));
  render(<Queue />);
  const input = await agents();
  expect((input as HTMLInputElement).value).toBe("3");
  expect(screen.queryByLabelText("Latest dispatch")).toBeNull();
  fireEvent.change(input, { target: { value: "7" } });
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  await act(async () => {
    await Promise.resolve();
  });
  const start = fetch.mock.calls.find(([, init]) => init?.method === "POST");
  expect(start?.[0]).toBe("/api/dispatches");
  expect(start?.[1]?.body).toBe(JSON.stringify({ concurrency: 7 }));
});

it.each(["0", "26", "2.5"])("needs 1 to 25 claim agents, not %s", async (n) => {
  stubFetch(routes(null));
  render(<Queue />);
  fireEvent.change(await agents(), { target: { value: n } });
  const start = screen.getByRole("button", { name: "Start" });
  expect((start as HTMLButtonElement).disabled).toBe(true);
});

it.each([
  [409, "A dispatch or evaluation is already running"],
  [503, "The agent's service isn't running"],
])("says why a start was refused (%i)", async (status, detail) => {
  stubFetch(
    routes(null, { "POST /api/dispatches": new Reply(status, { detail }) }),
  );
  render(<Queue />);
  await agents();
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  expect((await screen.findByRole("alert")).textContent).toBe(detail);
});

it("shows a running dispatch's claims, cost and time, with Start off", async () => {
  stubFetch(routes(run));
  render(<Queue />);
  const table = await screen.findByRole("table", { name: "Dispatch claims" });
  const rows = within(table).getAllByRole("row");
  expect(rows).toHaveLength(3);
  expect(within(rows[1]).getByText("Decline")).toBeDefined();
  expect(within(rows[2]).getByText("In progress")).toBeDefined();
  expect(
    within(table).getByRole("link", { name: "CLM-1002" }).getAttribute("href"),
  ).toBe("#/claims/CLM-1002");
  expect(screen.getByLabelText("Cost and time").textContent).toBe(
    "Model cost $0.0123, agent time 2m 30s, run time 1m 5s",
  );
  expect(
    screen.getByText(/Running, started 10:00:00, 3 at once/),
  ).toBeDefined();
  expect(screen.queryByLabelText("Summary")).toBeNull();
  const start = screen.getByRole("button", { name: "Start" });
  expect((start as HTMLButtonElement).disabled).toBe(true);
});

it("refreshes the dispatch while it runs, then shows its summary", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const current: Routes = routes(run);
  stubFetch(current);
  render(<Queue />);
  expect(
    await screen.findByRole("table", { name: "Dispatch claims" }),
  ).toBeDefined();
  current["GET /api/dispatches/latest"] = finished;
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1100);
  });
  const summary = await screen.findByLabelText("Summary");
  expect(
    within(summary).getByText("1 approved, 1 declined, 0 referred."),
  ).toBeDefined();
  const held = within(summary).getByRole("list", {
    name: "Waiting for a sign-off",
  });
  expect(held.textContent).toBe("CLM-1004 $1,250.00");
  expect(
    within(summary).getByRole("list", { name: "Left for a handler" })
      .textContent,
  ).toBe("CLM-1009");
  expect(
    within(summary).getByRole("list", { name: "Still in progress" })
      .textContent,
  ).toBe("CLM-1011");
  expect(screen.getByText(/Finished, started/)).toBeDefined();
});

it("shows why a dispatch failed", async () => {
  stubFetch(
    routes({ ...run, status: "failed", error: "RuntimeError: It broke" }),
  );
  render(<Queue />);
  expect(await screen.findByText("RuntimeError: It broke")).toBeDefined();
});

it("shows why a dispatch stopped", async () => {
  stubFetch(
    routes({
      ...run,
      status: "stopped",
      stop_reason: "The agent stopped answering",
    }),
  );
  render(<Queue />);
  expect(
    await screen.findByText("Stopped: The agent stopped answering"),
  ).toBeDefined();
});

it("says a start didn't go through when the backend can't answer", async () => {
  stubFetch(
    routes(null, { "POST /api/dispatches": new Reply(504, "Gateway") }),
  );
  render(<Queue />);
  await agents();
  fireEvent.click(screen.getByRole("button", { name: "Start" }));
  expect((await screen.findByRole("alert")).textContent).toBe(
    "That didn't go through. Try again in a moment.",
  );
});
