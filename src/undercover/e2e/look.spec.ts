import { expect, test } from "@playwright/test";
import { signIn } from "./signin";

const PAGES = [
  "/#/",
  "/#/claims/CLM-1001",
  "/#/scoreboard",
  "/#/improvement",
  "/#/configuration",
  "/#/settings",
];

test.beforeEach(async ({ page }) => {
  await signIn(page);
});

test("a senior handler changes a setting, which records who made it", async ({
  page,
}) => {
  await page.getByRole("link", { name: "Settings" }).click();
  const concurrency = page.getByLabel("Claim agents at once, 1 to 25");
  await concurrency.fill("20");
  await page.getByRole("button", { name: "Save settings" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText("Claim agents at once");
  await dialog.getByRole("button", { name: "Save settings" }).click();
  const changes = page.getByRole("table", { name: "Setting changes" });
  await expect(changes).toContainText("Dana Whitfield");
  await page.reload();
  await expect(page.getByLabel("Claim agents at once, 1 to 25")).toHaveValue(
    "20",
  );
});

test("the appearance switches and stays after a reload", async ({ page }) => {
  await page.getByRole("link", { name: "Settings" }).click();
  await page.getByLabel("Dark").check();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.getByLabel("Same as the computer").check();
  await expect(page.locator("html")).not.toHaveAttribute("data-theme", /.+/);
});

for (const [width, height] of [
  [1366, 768],
  [1920, 1080],
] as const) {
  for (const scheme of ["light", "dark"] as const) {
    test(`no page scrolls sideways at ${String(width)}×${String(height)} in ${scheme} mode`, async ({
      page,
    }) => {
      await page.setViewportSize({ width, height });
      await page.emulateMedia({ colorScheme: scheme });
      for (const path of PAGES) {
        await page.goto(path);
        await expect(
          page.locator(".page-header, .claim-head").first(),
        ).toBeVisible();
        const sideways = await page.evaluate(
          () =>
            document.documentElement.scrollWidth -
            document.documentElement.clientWidth,
        );
        expect(sideways, path).toBeLessThanOrEqual(0);
      }
    });
  }
}
