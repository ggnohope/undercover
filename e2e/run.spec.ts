import { expect, test } from "@playwright/test";

// This test stands in for the queue agent by calling the API directly.

test("the to-do list fills in and is ticked off", async ({ page, request }) => {
  const response = await request.post("/api/runs", { data: { cap: 3 } });
  const { run_id: runId } = (await response.json()) as { run_id: number };
  const path = `/api/runs/${String(runId)}`;
  await request.put(`${path}/todos`, {
    data: {
      todos: ["CLM-1021", "CLM-1022", "CLM-1023"].map((claimId) => ({
        content: `${claimId}: to work`,
        status: "to_do",
      })),
    },
  });
  await page.goto("/");
  const panel = page.getByRole("region", { name: "Current run" });
  await expect(panel).toContainText("capped at 3 claims");
  const items = panel.getByRole("listitem");
  await expect(items).toHaveCount(3);
  await expect(items.first()).toContainText("To doCLM-1021: to work");
  await request.post(`${path}/todos/1`, {
    data: { status: "done" },
  });
  await expect(items.first()).toContainText("DoneCLM-1021: to work");
  for (const claimId of ["CLM-1021", "CLM-1022", "CLM-1023"]) {
    await request.post(`${path}/claims/${claimId}`);
    await request.post(`/api/claims/${claimId}/decision`, {
      data: {
        decision: "decline",
        payout: 0,
        reason: "Not covered. The loss is excluded.",
        policy_section: "9. General exclusions",
      },
    });
  }
  await request.post(`${path}/finish`, {
    data: { summary: "One claim worked in the test." },
  });
  await expect(panel).toContainText("One claim worked in the test.");
});
