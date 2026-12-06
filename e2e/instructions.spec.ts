import { expect, test } from "@playwright/test";

test("the agent's instructions are shown read only", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Instructions" }).click();
  await expect(
    page.getByRole("heading", { name: "Agent instructions" }),
  ).toBeVisible();
  const queue = page.getByRole("region", { name: "Running the queue" });
  const claim = page.getByRole("region", { name: "Working a claim" });
  await expect(
    queue.getByText("You are the UnderCover Agent, running the queue"),
  ).toBeVisible();
  await expect(
    claim.getByText("You are the UnderCover Agent. Your goal is to decide one"),
  ).toBeVisible();
  await expect(page.getByRole("textbox")).toHaveCount(0);
});
