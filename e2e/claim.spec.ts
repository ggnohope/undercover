import { expect, test } from "@playwright/test";

// These tests stand in for the agent by calling the API directly.

test("the agent's steps appear while it works", async ({ page, request }) => {
  await request.post("/api/claims/CLM-1004/start");
  for (const text of [
    "Called get_claim(claim_id=CLM-1004)",
    "Read the claim",
  ]) {
    await request.post("/api/claims/CLM-1004/steps", { data: { text } });
  }
  await page.goto("/#/claims/CLM-1004");
  await expect(page.locator(".claim-title")).toContainText("In progress");
  await expect(
    page.getByText("Called get_claim(claim_id=CLM-1004)"),
  ).toBeVisible();
  await expect(page.getByText("Read the claim")).toBeVisible();
  await request.post("/api/claims/CLM-1004/steps", {
    data: { text: "Called get_policy(policy_id=POL-2004)" },
  });
  await expect(
    page.getByText("Called get_policy(policy_id=POL-2004)"),
  ).toBeVisible();
});

test("a decision shows with its reason", async ({ page, request }) => {
  await page.goto("/#/claims/CLM-1005");
  await expect(page.getByText("No decision yet.")).toBeVisible();
  await request.post("/api/claims/CLM-1005/start");
  await request.post("/api/claims/CLM-1005/decision", {
    data: {
      decision: "decline",
      payout: 0,
      reason: "The passport was left in a taxi. The wording does not cover it.",
      policy_section: "6. Passport and Travel Documents",
    },
  });
  const decision = page.getByRole("region", { name: "Decision" });
  await expect(page.locator(".claim-title")).toContainText("Decided");
  await expect(decision.getByText("Declined")).toBeVisible();
  await expect(decision.getByText("$0.00")).toBeVisible();
  await expect(
    decision.getByText(/The wording does not cover it/),
  ).toBeVisible();
  await expect(
    decision.getByText("Policy section: 6. Passport and Travel Documents"),
  ).toBeVisible();
});

test("a payout over $1,000 is paid only after sign-off", async ({
  page,
  request,
}) => {
  await request.post("/api/claims/CLM-1002/start");
  await request.post("/api/claims/CLM-1002/decision", {
    data: {
      decision: "approve",
      payout: 1150,
      reason: "The stolen items are covered. The payout is within the limits.",
      policy_section: "5. Baggage and Personal Effects",
    },
  });
  await page.goto("/#/claims/CLM-1002");
  await expect(page.locator(".claim-title")).toContainText(
    "Waiting for sign-off",
  );
  await expect(page.getByText("Not paid")).toBeVisible();

  const payment = await request.post("/api/claims/CLM-1002/payment", {
    data: { amount: 1150 },
  });
  expect(payment.status()).toBe(409);

  await page.getByLabel("Handler").selectOption({ label: "Dana Whitfield" });
  await page
    .getByRole("button", { name: "Sign off and pay $1,150.00" })
    .click();
  await expect(page.locator(".claim-title")).toContainText("Decided");
  await expect(page.getByText(/^Paid \$1,150\.00 on/)).toBeVisible();
  await expect(
    page.getByText(/^Signed off by Dana Whitfield on/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: /Sign off/ })).toHaveCount(0);
});

test("the sections the agent read are shown", async ({ page, request }) => {
  await page.goto("/#/claims/CLM-1006");
  const reading = page.getByRole("region", { name: "What the agent read" });
  await expect(reading).toContainText("Nothing read yet.");
  for (const [document, number] of [
    ["claims_manual", "7"],
    ["policy_wording", "5"],
  ]) {
    await request.post("/api/claims/CLM-1006/reads", {
      data: { document, number },
    });
  }
  await expect(
    reading.getByText("Claims manual, 7. Interpretation notes"),
  ).toBeVisible();
  await expect(
    reading.getByText("Policy wording, 5. Baggage and Personal Effects"),
  ).toBeVisible();
});
