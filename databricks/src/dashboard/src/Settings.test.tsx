import {
  act,
  cleanup,
  fireEvent,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Configuration } from "./Configuration";
import {
  marcus,
  platformSettings,
  renderSignedIn,
  Reply,
  stubFetch,
  versionOne,
  type Routes,
} from "./fixtures.test-utils";
import { Settings } from "./Settings";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  document.documentElement.removeAttribute("data-theme");
  localStorage.clear();
});

const models = [
  {
    model: "qwen/qwen3.8-27b",
    reasoning_efforts: ["default"],
    input_price: 0.8,
    output_price: 4,
  },
];

function routes(extra: Routes = {}): Routes {
  return {
    "GET /api/settings": platformSettings,
    "GET /api/settings/changes": [],
    "GET /api/models": models,
    ...extra,
  };
}

it("lets a senior handler change a setting after confirming", async () => {
  const fetch = stubFetch(routes({ "PUT /api/settings": platformSettings }));
  renderSignedIn(<Settings />);
  const limit = await screen.findByLabelText(
    "Spending limit for each round in US dollars",
  );
  const save = screen.getByRole("button", { name: "Save settings" });
  expect((save as HTMLButtonElement).disabled).toBe(true);
  fireEvent.change(limit, { target: { value: "10" } });
  fireEvent.click(save);
  const dialog = await screen.findByRole("dialog");
  expect(dialog.textContent).toContain("Spending limit for each round");
  expect(
    fetch.mock.calls.find(([, init]) => init?.method === "PUT"),
  ).toBeUndefined();
  fireEvent.click(
    within(dialog).getByRole("button", { name: "Save settings" }),
  );
  await act(async () => {
    await Promise.resolve();
  });
  const put = fetch.mock.calls.find(([, init]) => init?.method === "PUT");
  expect(JSON.parse(put?.[1]?.body as string)).toEqual({
    ...platformSettings,
    round_spending_limit: 10,
  });
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("cancelling the confirmation changes nothing", async () => {
  const fetch = stubFetch(routes());
  renderSignedIn(<Settings />);
  fireEvent.change(
    await screen.findByLabelText("Approval limit in US dollars"),
    {
      target: { value: "500" },
    },
  );
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Cancel",
    }),
  );
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(
    fetch.mock.calls.find(([, init]) => init?.method === "PUT"),
  ).toBeUndefined();
});

it("tells anyone else why they can't change a setting", async () => {
  stubFetch(routes());
  renderSignedIn(<Settings />, marcus);
  const limit = await screen.findByLabelText("Approval limit in US dollars");
  expect((limit as HTMLInputElement).disabled).toBe(true);
  expect(screen.getByRole("note").textContent).toContain(
    "only a handler who can sign off payouts over the limit can change them",
  );
  expect(screen.queryByRole("button", { name: "Save settings" })).toBeNull();
});

it("says why a change was refused", async () => {
  stubFetch(
    routes({
      "PUT /api/settings": new Reply(403, { detail: "Not allowed" }),
    }),
  );
  renderSignedIn(<Settings />);
  fireEvent.change(
    await screen.findByLabelText("Approval limit in US dollars"),
    {
      target: { value: "500" },
    },
  );
  fireEvent.click(screen.getByRole("button", { name: "Save settings" }));
  fireEvent.click(
    within(await screen.findByRole("dialog")).getByRole("button", {
      name: "Save settings",
    }),
  );
  expect((await screen.findByRole("alert")).textContent).toBe("Not allowed");
});

it("lists the models allowed and the changes, and switches the appearance", async () => {
  stubFetch(
    routes({
      "GET /api/settings/changes": [
        {
          setting: "approval_limit",
          value: "500.0",
          handler_id: "HND-01",
          handler_name: "Dana Whitfield",
          at: "2026-11-28T10:00:00+00:00",
        },
      ],
    }),
  );
  renderSignedIn(<Settings />);
  const table = await screen.findByRole("table", { name: "Models allowed" });
  expect(await within(table).findByText("qwen/qwen3.8-27b")).toBeDefined();
  expect(within(table).getByText("$4.00")).toBeDefined();
  const changes = await screen.findByRole("table", { name: "Setting changes" });
  expect(within(changes).getByText("Dana Whitfield")).toBeDefined();
  fireEvent.click(screen.getByLabelText("Dark"));
  expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  expect(localStorage.getItem("undercover-theme")).toBe("dark");
  fireEvent.click(screen.getByLabelText("Same as the computer"));
  expect(document.documentElement.hasAttribute("data-theme")).toBe(false);
});

it("shows the versions and what one changed", async () => {
  stubFetch({
    "GET /api/configuration/versions": [
      { ...versionOne, current: false },
      {
        ...versionOne,
        version: 2,
        model: "openai/gpt-oss-20b",
        reasoning_effort: "low",
        proposed_by: "improver",
        approved_by: "HND-01",
        approved_at: "2026-11-28T11:00:00+00:00",
        current: true,
      },
    ],
    "GET /api/configuration/versions/2/diff": {
      version: 2,
      before: versionOne,
      after: { ...versionOne, version: 2, model: "openai/gpt-oss-20b" },
      lines: [
        { kind: "gap", text: "@@ -1,1 +1,1 @@" },
        { kind: "removed", text: "Decide the claim." },
        { kind: "added", text: "Decide the claim carefully." },
      ],
    },
  });
  renderSignedIn(<Configuration />);
  expect(
    await screen.findByRole("heading", { name: "Current version 2" }),
  ).toBeDefined();
  const rows = within(
    screen.getByRole("table", { name: "Configuration versions" }),
  ).getAllByRole("row");
  fireEvent.click(
    within(rows[2]).getByRole("button", { name: "Show changes" }),
  );
  const diff = await screen.findByRole("list", {
    name: "Changes to the instructions",
  });
  expect([...diff.querySelectorAll("li")].map((li) => li.className)).toEqual([
    "diff-gap",
    "diff-removed",
    "diff-added",
  ]);
  expect(screen.getByText(/to openai\/gpt-oss-20b/)).toBeDefined();
});
