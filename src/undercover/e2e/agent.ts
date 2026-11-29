import { test as base } from "@playwright/test";

// The test backend's key for the agent's side, never a real one.
export const API_KEY = "e2e-agent-key-for-the-test-backend-only";

/** The tests' `request` plays the agent's side, so it carries the agent's key. */
export const test = base.extend({
  request: async ({ playwright, baseURL }, use) => {
    const context = await playwright.request.newContext({
      baseURL,
      extraHTTPHeaders: { "X-API-Key": API_KEY },
    });
    await use(context);
    await context.dispose();
  },
});

export { expect } from "@playwright/test";
