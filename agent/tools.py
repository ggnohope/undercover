"""The tools of the claim agent and the queue agent. Each tool reaches UnderCover
through the backend's API, and gets the claim or the run it works on from its
context, passed by LangChain."""

import json
import threading
from _thread import LockType
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Annotated, Any, Literal

from langchain.agents.middleware import ToolCallRequest, ToolErrorMiddleware
from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import BaseModel, WithJsonSchema

from agent.api import Backend, BackendError

Document = Literal["policy_wording", "claims_manual"]
TodoStatus = Literal["to_do", "in_progress", "done", "left_for_handler"]
# The model sends a JSON number; the tool gets an exact decimal.
Money = Annotated[Decimal, WithJsonSchema({"type": "number"})]

WAITING_CLAIM_FIELDS = [
    "claim_id",
    "claim_type",
    "summary",
    "amount_claimed",
    "submitted_on",
    "failures",
]


@dataclass(frozen=True)
class ClaimContext:
    """What a claim agent works on: one claim."""

    api: Backend
    claim_id: str


@dataclass(frozen=True)
class QueueContext:
    """What a queue agent works on: one run, handing each claim to work."""

    api: Backend
    run_id: int
    # Works a claim the run has started with a fresh claim agent, and returns
    # its outcome in one line.
    work: Callable[[str], str]
    # LangChain runs the tool calls of one reply in parallel, but claims are
    # worked one at a time, to stay within the model provider's rate limits.
    lock: LockType = field(default_factory=threading.Lock)


class Todo(BaseModel):
    content: str
    status: TodoStatus


def text(data: Any) -> str:
    return json.dumps(data)


def backend_error(error: Exception, _: ToolCallRequest) -> str | None:
    """Return the backend's refusals to the model as text, so it can correct
    itself. Any other error stops the agent."""
    return str(error) if isinstance(error, BackendError) else None


TOOL_ERRORS = ToolErrorMiddleware(on_error=backend_error)


@tool
def get_claim(runtime: ToolRuntime[ClaimContext]) -> str:
    """Get the claim you are deciding in full: the story, the items claimed and
    the documents."""
    context = runtime.context
    return text(context.api.get_claim(context.claim_id))


@tool
def get_policy(policy_id: str, runtime: ToolRuntime[ClaimContext]) -> str:
    """Get a policy: its plan's limits, waiting periods and deductible, its
    add-ons, the trip and the travelers."""
    return text(runtime.context.api.get_policy(policy_id))


@tool
def get_claim_history(customer_id: str, runtime: ToolRuntime[ClaimContext]) -> str:
    """Get a customer's earlier claims."""
    return text(runtime.context.api.get_claim_history(customer_id))


@tool
def list_sections(document: Document, runtime: ToolRuntime[ClaimContext]) -> str:
    """List the numbered sections of the policy wording or the claims manual."""
    return text(runtime.context.api.list_sections(document))


@tool
def search_documents(query: str, runtime: ToolRuntime[ClaimContext]) -> str:
    """Find the paragraphs of the policy wording and the claims manual that
    mention a word or phrase, each with its document and section."""
    return text(runtime.context.api.search_documents(query))


@tool
def read_section(
    document: Document, number: int, runtime: ToolRuntime[ClaimContext]
) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    context = runtime.context
    section = context.api.read_section(document, number)
    context.api.record_read(context.claim_id, document, number)
    return section


@tool
def record_decision(
    decision: Literal["approve", "decline", "refer"],
    payout: Money,
    reason: str,
    policy_section: str,
    runtime: ToolRuntime[ClaimContext],
) -> str:
    """Record the decision on the claim: approve, decline or refer.

    The payout is 0 for a decline or a referral. The reason is two or three
    sentences. The policy section is the section's number and title, such as
    "3. Trip Delay".
    """
    context = runtime.context
    recorded = context.api.record_decision(
        context.claim_id,
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    )
    return text(recorded)


@tool
def pay_claim(amount: Money, runtime: ToolRuntime[ClaimContext]) -> str:
    """Pay the approved claim its payout, which must be the amount.

    A payout over $1,000.00 waits for a handler's sign-off instead.
    """
    context = runtime.context
    return text(context.api.pay_claim(context.claim_id, amount))


CLAIM_TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    search_documents,
    read_section,
    record_decision,
    pay_claim,
]


def work_in_run(context: QueueContext, claim_id: str) -> str:
    """Start a claim as part of the run, within its cap, and work it."""
    with context.lock:
        context.api.start_run_claim(context.run_id, claim_id)
        return context.work(claim_id)


@tool
def list_waiting_claims(runtime: ToolRuntime[QueueContext]) -> str:
    """List the claims waiting in the queue, each with its id, type, summary,
    amount claimed, submitted date and earlier failures."""
    return text(
        [
            {key: claim[key] for key in WAITING_CLAIM_FIELDS}
            for claim in runtime.context.api.list_claims()
            if claim["status"] == "waiting"
        ]
    )


@tool
def write_todos(todos: list[Todo], runtime: ToolRuntime[QueueContext]) -> str:
    """Write the run's to-do list, replacing the one before. Each item has its
    content and a status: to_do, in_progress, done or left_for_handler."""
    context = runtime.context
    context.api.write_todos(context.run_id, [todo.model_dump() for todo in todos])
    return f"Saved {len(todos)} items."


@tool
def update_todo(
    number: int, status: TodoStatus, runtime: ToolRuntime[QueueContext]
) -> str:
    """Set the status of one item on the run's to-do list, by its number."""
    context = runtime.context
    context.api.update_todo(context.run_id, number, status)
    return f"Item {number} is {status}."


@tool
def work_claim(claim_id: str, runtime: ToolRuntime[QueueContext]) -> str:
    """Hand one waiting claim to a fresh claim agent, which decides it, and get
    back one line: the decision and payout, or what went wrong."""
    return work_in_run(runtime.context, claim_id)


@tool
def finish_run(summary: str, runtime: ToolRuntime[QueueContext]) -> str:
    """Finish the run with a short summary for the handlers. It is refused while
    a claim within the cap is still waiting."""
    context = runtime.context
    context.api.finish_run(context.run_id, summary)
    return "Finished."


QUEUE_TOOLS = [list_waiting_claims, write_todos, update_todo, work_claim, finish_run]
