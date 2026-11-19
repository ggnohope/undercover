import { vi } from "vitest";
import type { QueueClaim } from "./api";

export type Routes = Record<string, unknown>;

export function stubApi(routes: Routes) {
  const fetchMock = vi.fn((path: string, init?: RequestInit) => {
    const key = init?.method === "POST" ? `POST ${path}` : path;
    if (!(key in routes)) {
      return Promise.resolve(new Response("Not found", { status: 404 }));
    }
    const body = routes[key];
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
