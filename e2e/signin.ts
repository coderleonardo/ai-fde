import { expect, type Page } from "@playwright/test";

export const DANA = "dana.whitfield@undercover.example";
export const MARCUS = "marcus.oyelaran@undercover.example";
// The password the stand-in for Supabase Auth takes, never a real one.
const PASSWORD = "e2e-password";

/** Sign in on the dashboard, as a handler does. */
export async function signIn(page: Page, email = DANA) {
  await page.goto("/");
  await page.getByLabel("Email address").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByLabel("Signed in")).toBeVisible();
}
