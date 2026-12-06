export type Status =
  "waiting" | "in_progress" | "awaiting_sign_off" | "decided";
export type DecisionKind = "approve" | "decline" | "refer";
export type TodoStatus = "to_do" | "in_progress" | "done" | "left_for_handler";
export type DocumentName = "policy_wording" | "claims_manual";

export interface QueueClaim {
  claim_id: string;
  customer_name: string;
  claim_type: string;
  summary: string;
  amount_claimed: number;
  submitted_on: string;
  status: Status;
  decision: DecisionKind | null;
  payout: number | null;
}

export interface Item {
  description: string;
  category: string;
  amount: number;
}

export interface ClaimDocument {
  name: string;
  type: string;
  content: string;
}

export interface Decision {
  decision: DecisionKind;
  payout: number;
  reason: string;
  policy_section: string;
  decided_at: string;
}

export interface SignOff {
  handler_id: string;
  handler_name: string;
  signed_off_at: string;
}

export interface Payment {
  amount: number;
  paid_at: string;
}

export interface SectionRead {
  document: DocumentName;
  number: string;
  title: string;
  read_at: string;
}

export interface Claim {
  claim_id: string;
  policy_id: string;
  customer_id: string;
  customer_name: string;
  claim_type: string;
  submitted_on: string;
  incident_date: string;
  incident_location: string;
  summary: string;
  story: string;
  items: Item[];
  amount_claimed: number;
  documents: ClaimDocument[];
  status: Status;
  failures: number;
  decision: Decision | null;
  sign_off: SignOff | null;
  payment: Payment | null;
  sections_read: SectionRead[];
}

export interface Policy {
  policy_id: string;
  plan: string;
  purchased_on: string;
  trip: {
    destination: string;
    departs_on: string;
    returns_on: string;
    trip_cost: number;
  };
  travelers: string[];
  plan_details: { name: string };
  add_on_details: { add_on: string; name: string }[];
}

export interface EarlierClaim {
  claim_id: string;
  filed_on: string;
  claim_type: string;
  summary: string;
  outcome: string;
  amount_paid: number;
}

export interface Step {
  step_id: number;
  text: string;
  created_at: string;
}

export interface Todo {
  number: number;
  content: string;
  status: TodoStatus;
}

export interface Run {
  run_id: number;
  cap: number;
  started_at: string;
  finished_at: string | null;
  summary: string | null;
  todos: Todo[];
}

export interface Handler {
  handler_id: string;
  name: string;
  role: string;
}

async function send(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(path, init);
  if (!response.ok)
    throw new Error(`${path} returned ${String(response.status)}`);
  return response;
}

async function getJson<T>(path: string): Promise<T> {
  return (await send(path)).json() as Promise<T>;
}

export const fetchClaims = () => getJson<QueueClaim[]>("/api/claims");

export const fetchClaim = (claimId: string) =>
  getJson<Claim>(`/api/claims/${claimId}`);

export const fetchSteps = (claimId: string) =>
  getJson<Step[]>(`/api/claims/${claimId}/steps`);

export const fetchPolicy = (policyId: string) =>
  getJson<Policy>(`/api/policies/${policyId}`);

export const fetchClaimHistory = (customerId: string) =>
  getJson<EarlierClaim[]>(`/api/customers/${customerId}/claim-history`);

export const fetchHandlers = () => getJson<Handler[]>("/api/handlers");

export const fetchLatestRun = () => getJson<Run | null>("/api/runs/latest");

export const fetchInstructions = async (name: "queue" | "claim") =>
  (await send(`/api/instructions/${name}`)).text();

export const signOff = async (claimId: string, handlerId: string) =>
  (
    await send(`/api/claims/${claimId}/sign-off`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ handler_id: handlerId }),
    })
  ).json() as Promise<Claim>;
