import { vi } from "vitest";
import type { Claim, EarlierClaim, Policy, QueueClaim, Run, Step } from "./api";

export type Routes = Record<string, unknown>;

export function stubApi(routes: Routes) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const key = init?.method === "POST" ? `POST ${path}` : path;
    if (!(key in routes)) {
      return Promise.resolve(new Response("Not found", { status: 404 }));
    }
    const route = routes[key];
    const body =
      typeof route === "function" ? (route as () => unknown)() : route;
    return Promise.resolve(
      typeof body === "string" ? new Response(body) : Response.json(body),
    );
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export const queueClaims: QueueClaim[] = [
  {
    claim_id: "CLM-1001",
    customer_name: "Maya Patel",
    claim_type: "trip_delay",
    summary: "Flight home canceled",
    amount_claimed: 420,
    submitted_on: "2026-06-24",
    status: "decided",
    decision: "approve",
    payout: 420,
  },
  {
    claim_id: "CLM-1002",
    customer_name: "Tom Becker",
    claim_type: "baggage",
    summary: "Suitcase stolen",
    amount_claimed: 1150,
    submitted_on: "2026-07-02",
    status: "awaiting_sign_off",
    decision: "approve",
    payout: 1150,
  },
  {
    claim_id: "CLM-1003",
    customer_name: "Ana Lima",
    claim_type: "emergency_medical",
    summary: "Broken wrist",
    amount_claimed: 3800,
    submitted_on: "2026-07-05",
    status: "waiting",
    decision: null,
    payout: null,
  },
];

export const claim: Claim = {
  claim_id: "CLM-1002",
  policy_id: "POL-2002",
  customer_id: "CUS-3002",
  customer_name: "Tom Becker",
  claim_type: "baggage",
  submitted_on: "2026-07-20",
  incident_date: "2026-07-12",
  incident_location: "Barcelona, Spain",
  summary: "Suitcase stolen from a hotel lobby",
  story: "My suitcase was taken from the hotel lobby while I checked in.",
  items: [
    { description: "Suitcase", category: "luggage", amount: 400 },
    { description: "Jacket", category: "clothing", amount: 750 },
  ],
  amount_claimed: 1150,
  documents: [
    {
      name: "Police report",
      type: "police_report",
      content: "Theft of a suitcase reported on July 12, 2026.",
    },
  ],
  status: "waiting",
  failures: 0,
  decision: null,
  sign_off: null,
  payment: null,
  sections_read: [],
};

export const awaitingClaim: Claim = {
  ...claim,
  status: "awaiting_sign_off",
  decision: {
    decision: "approve",
    payout: 1100,
    reason: "The theft is covered. The deductible of $50.00 is taken off.",
    policy_section: "5. Baggage and Personal Effects",
    decided_at: "2026-11-19T06:00:00+00:00",
  },
};

export const paidClaim: Claim = {
  ...awaitingClaim,
  status: "decided",
  sign_off: {
    handler_id: "HND-02",
    handler_name: "Marcus Oyelaran",
    signed_off_at: "2026-11-19T07:00:00+00:00",
  },
  payment: { amount: 1100, paid_at: "2026-11-19T07:00:00+00:00" },
};

export const policy: Policy = {
  policy_id: "POL-2002",
  plan: "premium",
  purchased_on: "2026-05-01",
  trip: {
    destination: "Barcelona, Spain",
    departs_on: "2026-07-10",
    returns_on: "2026-07-20",
    trip_cost: 2400,
  },
  travelers: ["Tom Becker", "Lena Becker"],
  plan_details: { name: "UnderCover Premium" },
  add_on_details: [{ add_on: "electronics_plus", name: "Electronics Plus" }],
};

export const handlers = [
  {
    handler_id: "HND-01",
    name: "Dana Whitfield",
    role: "Senior Claims Handler",
  },
  { handler_id: "HND-02", name: "Marcus Oyelaran", role: "Claims Handler" },
];

export function claimRoutes(current: Claim): Routes {
  return {
    [`/api/claims/${current.claim_id}`]: current,
    [`/api/claims/${current.claim_id}/steps`]: [],
    "/api/policies/POL-2002": policy,
    "/api/customers/CUS-3002/claim-history": [],
    "/api/handlers": handlers,
  };
}

export const steps: Step[] = [
  {
    step_id: 1,
    text: "Called get_claim(claim_id=CLM-1002)",
    created_at: "2026-11-19T06:00:00+00:00",
  },
];

export const earlierClaims: EarlierClaim[] = [
  {
    claim_id: "CLM-0412",
    filed_on: "2024-08-19",
    claim_type: "baggage_delay",
    summary: "Bag arrived late",
    outcome: "approved",
    amount_paid: 140,
  },
];

export const run: Run = {
  run_id: 1,
  cap: 5,
  started_at: "2026-12-06T09:00:00+00:00",
  finished_at: null,
  summary: null,
  todos: [
    { number: 1, content: "CLM-1001: trip delay, $420.00", status: "done" },
    {
      number: 2,
      content: "CLM-1002: baggage, $1,150.00",
      status: "in_progress",
    },
    {
      number: 3,
      content: "CLM-1003: emergency medical, $3,800.00",
      status: "to_do",
    },
    {
      number: 4,
      content: "CLM-1004: passport, $250.00",
      status: "left_for_handler",
    },
  ],
};

export const finishedRun: Run = {
  ...run,
  finished_at: "2026-12-06T09:10:00+00:00",
  summary: "Four claims worked.",
};
