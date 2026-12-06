import { expect, test } from "@playwright/test";

// This test stands in for the queue agent and its claim agents by calling the
// API directly.

test("the to-do list follows the claims as they are worked", async ({
  page,
  request,
}) => {
  const response = await request.post("/api/runs", { data: { cap: 1 } });
  const { run_id: runId } = (await response.json()) as { run_id: number };
  const run = `/api/runs/${String(runId)}`;
  await request.put(`${run}/todos`, { data: { claim_ids: ["CLM-1021"] } });
  await page.goto("/");
  const panel = page.getByRole("region", { name: "Current run" });
  await expect(panel).toContainText("capped at 1 claims");
  const item = panel.getByRole("listitem");
  await expect(item).toHaveCount(1);
  await expect(item).toContainText("To doCLM-1021:");
  await request.post(`${run}/claims/CLM-1021`);
  await expect(item).toContainText("In progressCLM-1021:");
  await request.post("/api/claims/CLM-1021/decision", {
    data: {
      decision: "decline",
      payout: 0,
      reason: "Not covered. The loss is excluded.",
      policy_section: "9. General exclusions",
    },
  });
  await expect(item).toContainText("DoneCLM-1021:");
  await request.post(`${run}/finish`, {
    data: { summary: "One claim worked in the test." },
  });
  await expect(panel).toContainText("One claim worked in the test.");
});
