import { act, cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { App } from "./App";
import {
  claim,
  customer,
  dana,
  evaluation,
  policy,
  Reply,
  stubFetch,
  summaries,
  versionOne,
} from "./fixtures.test-utils";
import { label, modelCost, money, seconds } from "./format";

beforeEach(() => {
  window.location.hash = "";
  stubFetch({
    "GET /api/claims": summaries,
    "GET /api/me": dana,
    "GET /api/conversations": [],
    "GET /api/configuration/versions": [versionOne],
    "GET /api/claims/CLM-1001": claim,
    "GET /api/claims/CLM-1001/steps": [],
    "GET /api/policies/POL-2001": policy,
    "GET /api/customers/CUS-3001": customer,
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

async function go(hash: string) {
  await act(async () => {
    window.location.hash = hash;
    window.dispatchEvent(new HashChangeEvent("hashchange"));
    await Promise.resolve();
  });
}

it("shows the queue with counts by status", async () => {
  render(<App />);
  expect(await screen.findByText("Maya Patel")).toBeDefined();
  const counts = screen.getByRole("list", { name: "Claims by status" });
  expect(within(counts).getByText("Waiting").textContent).toBe("1Waiting");
  expect(within(counts).getByText("Decided").textContent).toBe("1Decided");
  expect(screen.getByText("$1,250.00")).toBeDefined();
  expect(screen.getByText("Decline")).toBeDefined();
  expect(screen.getByText("Trip delay")).toBeDefined();
  const chip = screen
    .getAllByText("Waiting")
    .find((el) => el.classList.contains("chip"));
  expect(chip?.className).toBe("chip waiting");
});

it("opens a claim from the queue", async () => {
  render(<App />);
  await screen.findByText("Maya Patel");
  await go("#/claims/CLM-1001");
  expect(await screen.findByText("Flight home canceled")).toBeDefined();
  expect(
    screen.getByRole("link", { name: "Queue" }).getAttribute("aria-current"),
  ).toBe("page");
});

it("shows the configuration in place of the instructions", async () => {
  render(<App />);
  await go("#/configuration");
  expect(
    await screen.findByRole("heading", { name: /Current version/ }),
  ).toBeDefined();
  expect(screen.getByText(/Decide the claim\./)).toBeDefined();
  expect(screen.queryByRole("link", { name: "Agent instructions" })).toBeNull();
  expect(
    screen
      .getByRole("link", { name: "Configuration" })
      .getAttribute("aria-current"),
  ).toBe("page");
});
it("formats money, model cost, times and codes", () => {
  expect(modelCost(0.0123)).toBe("$0.0123");
  expect(seconds(42)).toBe("42s");
  expect(seconds(150)).toBe("2m 30s");
  expect(money(1250)).toBe("$1,250.00");
  expect(money(0)).toBe("$0.00");
  expect(label("trip_delay")).toBe("Trip delay");
});

it("opens the scoreboard and an evaluation from the nav", async () => {
  stubFetch({
    "GET /api/claims": summaries,
    "GET /api/me": dana,
    "GET /api/conversations": [],
    "GET /api/evaluations": [],
    "GET /api/evaluations/RUN-9f8e7d6c": evaluation,
  });
  render(<App />);
  await go("#/scoreboard");
  expect(
    await screen.findByRole("heading", { name: "Scoreboard" }),
  ).toBeDefined();
  expect(
    screen
      .getByRole("link", { name: "Scoreboard" })
      .getAttribute("aria-current"),
  ).toBe("page");
  await go("#/scoreboard/RUN-9f8e7d6c");
  expect(
    await screen.findByRole("table", { name: "Evaluation claims" }),
  ).toBeDefined();
});

it("shows who Databricks signed in", async () => {
  render(<App />);
  const who = await screen.findByLabelText("Signed in");
  expect(who.textContent).toContain("Dana Whitfield");
});

it("says so when the workspace account isn't one of our handlers", async () => {
  stubFetch({ "GET /api/me": new Reply(401, { detail: "no" }) });
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "isn't one of our handlers",
  );
});
