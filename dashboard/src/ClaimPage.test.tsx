import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import type { Step } from "./api";
import { ClaimPage } from "./ClaimPage";
import {
  awaitingClaim,
  claim,
  claimRoutes,
  paidClaim,
  stubApi,
} from "./testing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("shows the claim in full", async () => {
  stubApi(claimRoutes(claim));
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByRole("heading", { name: "CLM-1002" }),
  ).toBeDefined();
  expect(screen.getByText("Waiting")).toBeDefined();
  expect(
    screen.getByText(
      /Tom Becker\. Baggage in Barcelona, Spain on Jul 12, 2026/,
    ),
  ).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Suitcase stolen from a hotel lobby" }),
  ).toBeDefined();
  expect(screen.getByText(/My suitcase was taken/)).toBeDefined();
  const items = screen.getByRole("region", { name: "Items claimed" });
  expect(within(items).getByText("Jacket")).toBeDefined();
  expect(within(items).getByText("$750.00")).toBeDefined();
  expect(within(items).getByText("$1,150.00")).toBeDefined();
  const documents = screen.getByRole("region", { name: "Documents" });
  expect(
    within(documents).getByRole("heading", { name: "Police report" }),
  ).toBeDefined();
  expect(within(documents).getByText(/Theft of a suitcase/)).toBeDefined();
  expect(screen.getByText("No decision yet.")).toBeDefined();
  expect(
    screen.getByText("The agent has not worked on this claim yet."),
  ).toBeDefined();
  expect(screen.getByText("Nothing read yet.")).toBeDefined();
  expect(screen.queryByRole("region", { name: "Sign-off" })).toBeNull();
});

it("shows the policy and the earlier claims", async () => {
  stubApi({
    ...claimRoutes(claim),
    "/api/customers/CUS-3002/claim-history": [
      {
        claim_id: "CLM-0412",
        filed_on: "2024-08-19",
        claim_type: "baggage_delay",
        summary: "Bag arrived late",
        outcome: "approved",
        amount_paid: 140,
      },
    ],
  });
  render(<ClaimPage claimId="CLM-1002" />);
  const panel = await screen.findByRole("region", { name: "Policy" });
  expect(await within(panel).findByText("UnderCover Premium")).toBeDefined();
  expect(within(panel).getByText("Electronics Plus")).toBeDefined();
  expect(within(panel).getByText("$2,400.00")).toBeDefined();
  expect(within(panel).getByText("Tom Becker, Lena Becker")).toBeDefined();
  expect(within(panel).getByText(/Bag arrived late/)).toBeDefined();
});

it("says when a customer has no earlier claims", async () => {
  stubApi(claimRoutes(claim));
  render(<ClaimPage claimId="CLM-1002" />);
  expect(await screen.findByText("No earlier claims.")).toBeDefined();
});

it("shows the decision, the payment and the sign-off", async () => {
  stubApi(claimRoutes(paidClaim));
  render(<ClaimPage claimId="CLM-1002" />);
  const panel = await screen.findByRole("region", { name: "Decision" });
  expect(within(panel).getByText("Approved")).toBeDefined();
  expect(within(panel).getByText("$1,100.00")).toBeDefined();
  expect(within(panel).getByText(/The theft is covered/)).toBeDefined();
  expect(
    within(panel).getByText("Policy section: 5. Baggage and Personal Effects"),
  ).toBeDefined();
  expect(
    within(panel).getByText("Paid $1,100.00 on Nov 19, 2026"),
  ).toBeDefined();
  expect(
    within(panel).getByText("Signed off by Marcus Oyelaran on Nov 19, 2026"),
  ).toBeDefined();
});

it("shows an approval that is not paid yet", async () => {
  stubApi(claimRoutes(awaitingClaim));
  render(<ClaimPage claimId="CLM-1002" />);
  expect(await screen.findByText("Not paid")).toBeDefined();
});

it("signs off a payout over the limit", async () => {
  const routes = claimRoutes(awaitingClaim);
  routes["POST /api/claims/CLM-1002/sign-off"] = () => {
    routes["/api/claims/CLM-1002"] = paidClaim;
    return paidClaim;
  };
  const fetchMock = stubApi(routes);
  render(<ClaimPage claimId="CLM-1002" />);
  const handler = await screen.findByRole("combobox", { name: "Handler" });
  await screen.findByRole("option", { name: "Marcus Oyelaran" });
  fireEvent.change(handler, { target: { value: "HND-02" } });
  fireEvent.click(
    screen.getByRole("button", { name: "Sign off and pay $1,100.00" }),
  );
  expect(
    await screen.findByText("Signed off by Marcus Oyelaran on Nov 19, 2026"),
  ).toBeDefined();
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/claims/CLM-1002/sign-off",
    expect.objectContaining({
      method: "POST",
      body: JSON.stringify({ handler_id: "HND-02" }),
    }),
  );
  expect(screen.queryByRole("region", { name: "Sign-off" })).toBeNull();
});

it("says when a sign-off fails", async () => {
  stubApi(claimRoutes(awaitingClaim));
  render(<ClaimPage claimId="CLM-1002" />);
  await screen.findByRole("option", { name: "Dana Whitfield" });
  fireEvent.click(
    screen.getByRole("button", { name: "Sign off and pay $1,100.00" }),
  );
  expect((await screen.findByRole("alert")).textContent).toBe(
    "The sign-off did not go through. Please try again.",
  );
});

it("shows new steps as the agent works", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  const steps: Step[] = [
    {
      step_id: 1,
      text: "Called get_claim(claim_id=CLM-1002)",
      created_at: "2026-11-19T06:00:00+00:00",
    },
  ];
  stubApi({
    ...claimRoutes({ ...claim, status: "in_progress" }),
    "/api/claims/CLM-1002/steps": () => [...steps],
  });
  render(<ClaimPage claimId="CLM-1002" />);
  expect(
    await screen.findByText("Called get_claim(claim_id=CLM-1002)"),
  ).toBeDefined();
  expect(screen.getByText(/The agent is working on this claim/)).toBeDefined();
  steps.push({
    step_id: 2,
    text: "Called get_policy(policy_id=POL-2002)",
    created_at: "2026-11-19T06:00:05+00:00",
  });
  await vi.advanceTimersByTimeAsync(2000);
  expect(
    await screen.findByText("Called get_policy(policy_id=POL-2002)"),
  ).toBeDefined();
});

it("says when the claim cannot be loaded", async () => {
  stubApi({});
  render(<ClaimPage claimId="CLM-9999" />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Claim CLM-9999 could not be loaded.",
  );
});
