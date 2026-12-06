"""The shapes of the API's requests and responses."""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from backend.claims import ClaimStatus, DecisionKind, ReleaseOutcome
from backend.money import Money
from backend.runs import TodoStatus

DocumentName = Literal["policy_wording", "claims_manual"]


class StepInput(BaseModel):
    text: str = Field(min_length=1, description="What the agent did or found")


class ReadInput(BaseModel):
    document: str = Field(description="policy_wording or claims_manual")
    number: str = Field(description="The section's number, such as 7")


# A sentence ends at a full stop, question mark or exclamation mark before a
# space or the end, so the point in an amount such as $1,250.00 does not count.
SENTENCE_END = re.compile(r"[.!?](?=\s|$)")


class DecisionInput(BaseModel):
    decision: DecisionKind
    payout: Money = Field(
        ge=0, description="The payout in US dollars, 0 for a decline or referral"
    )
    reason: str = Field(
        min_length=1, description="Two or three sentences explaining the decision"
    )
    policy_section: str = Field(
        min_length=1, description="The policy wording section, such as 3. Trip Delay"
    )

    @field_validator("reason")
    @classmethod
    def two_or_three_sentences(cls, reason: str) -> str:
        sentences = len(SENTENCE_END.findall(reason.strip()))
        if sentences not in (2, 3):
            counted = "1 sentence" if sentences == 1 else f"{sentences} sentences"
            raise ValueError(f"The reason has {counted}; it needs two or three.")
        return reason


class PaymentInput(BaseModel):
    amount: Money = Field(gt=0, description="The approved payout in US dollars")


class SignOffInput(BaseModel):
    handler_id: str = Field(description="The handler signing off, such as HND-01")


class ReleaseInput(BaseModel):
    error: str = Field(min_length=1, description="What went wrong")


class RunInput(BaseModel):
    cap: int = Field(ge=1, description="The most claims the run may work")


class PlanInput(BaseModel):
    claim_ids: list[str] = Field(
        description="The waiting claims the run will work, in the order it will"
    )


class FinishInput(BaseModel):
    summary: str = Field(min_length=1, description="A short summary for the handlers")


class Health(BaseModel):
    status: str


class ClaimSummary(BaseModel):
    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    amount_claimed: Money
    submitted_on: str
    status: ClaimStatus
    decision: DecisionKind | None
    payout: Money | None
    failures: int


class Item(BaseModel):
    description: str
    category: str
    amount: Money


class ClaimDocument(BaseModel):
    name: str
    type: str
    content: str


class Decision(BaseModel):
    decision: DecisionKind
    payout: Money
    reason: str
    policy_section: str
    decided_at: str


class SignOff(BaseModel):
    handler_id: str
    handler_name: str
    signed_off_at: str


class Payment(BaseModel):
    amount: Money
    paid_at: str


class PaymentMade(Payment):
    claim_id: str


class SectionRead(BaseModel):
    document: DocumentName
    number: str
    title: str
    read_at: str


class Claim(BaseModel):
    claim_id: str
    policy_id: str
    customer_id: str
    customer_name: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: Money
    documents: list[ClaimDocument]
    status: ClaimStatus
    failures: int
    decision: Decision | None
    sign_off: SignOff | None
    payment: Payment | None
    sections_read: list[SectionRead]


class ClaimState(BaseModel):
    claim_id: str
    status: ClaimStatus


class Released(BaseModel):
    outcome: ReleaseOutcome
    claim: Claim


class DecisionRecorded(BaseModel):
    claim_id: str
    status: ClaimStatus
    decision: DecisionKind
    payout: Money
    reason: str
    policy_section: str


class Trip(BaseModel):
    destination: str
    departs_on: str
    returns_on: str
    trip_cost: Money


class PlanDetails(BaseModel):
    plan: str
    name: str
    trip_cancellation_max: Money
    trip_delay_waiting_hours: int
    trip_delay_max: Money
    baggage_delay_waiting_hours: int
    baggage_delay_max: Money
    baggage_max: Money
    per_item_limit: Money
    passport_max: Money
    emergency_medical_max: Money
    deductible: Money


class AddOnDetails(BaseModel):
    add_on: str
    name: str
    effect: str


class Policy(BaseModel):
    policy_id: str
    customer_id: str
    plan: str
    add_ons: list[str]
    purchased_on: str
    sold_through: str
    trip: Trip
    travelers: list[str]
    status: str
    plan_details: PlanDetails
    add_on_details: list[AddOnDetails]


class EarlierClaim(BaseModel):
    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: Money


class Section(BaseModel):
    number: str
    title: str


class SearchHit(Section):
    document: DocumentName
    text: str


class Handler(BaseModel):
    handler_id: str
    name: str
    role: str
    email: str
    can_approve_over_limit: bool


class Step(BaseModel):
    step_id: int
    text: str
    created_at: str


class Todo(BaseModel):
    number: int
    content: str
    status: TodoStatus


class Run(BaseModel):
    run_id: int
    cap: int
    started_at: str
    finished_at: str | None
    summary: str | None
    todos: list[Todo]
