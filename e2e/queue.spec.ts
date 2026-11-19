import { expect, test } from "@playwright/test";

test("the queue lists every claim with its status", async ({ page }) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Claims queue" }),
  ).toBeVisible();
  await expect(page.locator("tbody tr")).toHaveCount(25);
  await expect(
    page.getByText("25 claims, refreshed every 5 seconds"),
  ).toBeVisible();
  const row = page.getByRole("row").filter({ hasText: "CLM-1025" });
  await expect(row.getByText("Waiting")).toBeVisible();
  await expect(row.getByText("$71.00")).toBeVisible();
});

test("a claim id opens its claim", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "CLM-1025" }).click();
  await expect(page).toHaveURL(/#\/claims\/CLM-1025$/);
});
