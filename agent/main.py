"""The UnderCover Agent's claim agent, which works one claim from a clean start."""

import os
import uuid
from typing import Any, Literal
from urllib.parse import quote

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

# Variables already set in the shell win over .env, as in the backend.
load_dotenv()

BACKEND_URL = os.getenv("BACKEND_URL") or "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
STEP_LENGTH = 300
ERROR_LENGTH = 200
# Enough backoff to wait out OpenRouter's per-minute rate limits.
MAX_RETRIES = 10
TIMEOUT_SECONDS = 120
# A claim agent that takes more steps than this is stuck, and the claim has failed.
STEP_LIMIT = 60

Document = Literal["policy_wording", "claims_manual"]


def backend() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=30)


def request(
    method: str, path: str, body: dict[str, Any] | None = None
) -> httpx.Response:
    """Send one request to the backend."""
    with backend() as client:
        return client.request(method, path, json=body)


def call(method: str, path: str, body: dict[str, Any] | None = None) -> str:
    """Call the backend for a tool, returning errors as text the model can read."""
    response = request(method, path, body)
    if response.is_error:
        return f"Error {response.status_code}: {response.text}"
    return response.text


@tool
def get_claim(claim_id: str) -> str:
    """Get a claim in full: the story, the items claimed and the documents."""
    return call("GET", f"/api/claims/{claim_id}")


@tool
def get_policy(policy_id: str) -> str:
    """Get a policy: its plan's limits, waiting periods and deductible, its add-ons,
    the trip and the travelers."""
    return call("GET", f"/api/policies/{policy_id}")


@tool
def get_claim_history(customer_id: str) -> str:
    """Get a customer's earlier claims."""
    return call("GET", f"/api/customers/{customer_id}/claim-history")


@tool
def list_sections(document: Document) -> str:
    """List the numbered sections of the policy wording or the claims manual."""
    return call("GET", f"/api/documents/{document}")


@tool
def search_documents(query: str) -> str:
    """Find the paragraphs of the policy wording and the claims manual that mention
    a word or phrase, each with its document and section."""
    return call("GET", f"/api/search?query={quote(query)}")


@tool
def read_section(document: Document, number: int) -> str:
    """Read one numbered section of the policy wording or the claims manual."""
    return call("GET", f"/api/documents/{document}/sections/{number}")


@tool
def record_decision(
    claim_id: str,
    decision: Literal["approve", "decline", "refer"],
    payout: float,
    reason: str,
    policy_section: str,
) -> str:
    """Record the decision on a claim: approve, decline or refer.

    The payout is 0 for a decline or a referral. The reason is two or three
    sentences. The policy section is the section's number and title, such as
    "3. Trip Delay".
    """
    return call(
        "POST",
        f"/api/claims/{claim_id}/decision",
        {
            "decision": decision,
            "payout": payout,
            "reason": reason,
            "policy_section": policy_section,
        },
    )


@tool
def pay_claim(claim_id: str, amount: float) -> str:
    """Pay an approved claim its payout, which must be the amount.

    A payout over $1,000.00 waits for a handler's sign-off instead.
    """
    return call("POST", f"/api/claims/{claim_id}/payment", {"amount": amount})


TOOLS = [
    get_claim,
    get_policy,
    get_claim_history,
    list_sections,
    search_documents,
    read_section,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model in MODEL_NAME at the effort in REASONING_EFFORT.

    The default is DeepSeek V4.1 Flash at low reasoning effort.
    """
    name = os.getenv("MODEL_NAME")
    effort = os.getenv("REASONING_EFFORT") or (None if name else "low")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=effort,
        timeout=TIMEOUT_SECONDS,
        max_retries=MAX_RETRIES,
    )


def shorten(text: str, length: int = STEP_LENGTH) -> str:
    """Cut a long text down to a length."""
    return text if len(text) <= length else text[:length] + "..."


def describe(message: BaseMessage) -> list[str]:
    """Describe one message from the agent as the steps to show the claims team."""
    if isinstance(message, ToolMessage):
        return [f"{message.name} returned: {shorten(message.text)}"]
    steps: list[str] = [message.text] if message.text else []
    if isinstance(message, AIMessage):
        for tool_call in message.tool_calls:
            args = ", ".join(
                f"{key}={value}" for key, value in tool_call["args"].items()
            )
            steps.append(f"Called {tool_call['name']}({args})")
    return steps


def record_step(claim_id: str, text: str) -> None:
    """Save one step to the backend so the dashboard can show it."""
    request("POST", f"/api/claims/{claim_id}/steps", {"text": text}).raise_for_status()


def money(amount: float) -> str:
    """Format an amount in US dollars, such as $1,250.00."""
    return f"${amount:,.2f}"


def outcome(claim: dict[str, Any]) -> str:
    """Describe a decided claim in one line."""
    decision = claim["decision"]
    return (
        f"{claim['claim_id']}: {decision['decision']} {money(decision['payout'])}"
        f" ({claim['status']})"
    )


def get(claim_id: str) -> dict[str, Any]:
    """Read a claim from the backend."""
    response = request("GET", f"/api/claims/{claim_id}")
    response.raise_for_status()
    return response.json()


def record(
    claim_id: str, message: BaseMessage, reads: dict[str, dict[str, Any]]
) -> None:
    """Save a message from the claim agent as steps, and each section it read.

    reads holds the arguments of the read_section calls not yet answered.
    """
    for text in describe(message):
        record_step(claim_id, text)
    if isinstance(message, AIMessage):
        for tool_call in message.tool_calls:
            if tool_call["name"] == "read_section":
                reads[tool_call["id"] or ""] = tool_call["args"]
    if (
        isinstance(message, ToolMessage)
        and message.tool_call_id in reads
        and not message.text.startswith("Error")
    ):
        read = reads.pop(message.tool_call_id)
        request(
            "POST",
            f"/api/claims/{claim_id}/reads",
            {"document": read["document"], "number": str(read["number"])},
        ).raise_for_status()


def run_claim(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run a claim agent on one claim and return its outcome in one line."""
    request("POST", f"/api/claims/{claim_id}/start").raise_for_status()
    instructions = request("GET", "/api/instructions/claim").text
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    reads: dict[str, dict[str, Any]] = {}
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please decide claim {claim_id}."}]},
        config={
            "configurable": {"thread_id": thread_id},
            "recursion_limit": STEP_LIMIT,
        },
        stream_mode="updates",
    ):
        for state in update.values():
            for message in state["messages"]:
                record(claim_id, message, reads)
    if get(claim_id)["decision"] is None:
        request(
            "POST",
            f"/api/claims/{claim_id}/decision",
            {
                "decision": "refer",
                "payout": 0,
                "reason": "The agent finished without a decision.",
                "policy_section": "None",
            },
        ).raise_for_status()
        record_step(claim_id, "Referred, because the agent finished without a decision")
    return outcome(get(claim_id))


def recover(claim_id: str, error: Exception) -> str:
    """Put a claim right after its claim agent failed, and say what happened."""
    reason = shorten(f"{type(error).__name__}: {error}", ERROR_LENGTH)
    claim = get(claim_id)
    if claim["status"] == "in_progress":
        response = request("POST", f"/api/claims/{claim_id}/release", {"error": reason})
        response.raise_for_status()
        if response.json()["status"] == "waiting":
            return f"{claim_id}: failed ({reason}), back in the queue"
        return f"{claim_id}: failed twice ({reason}), referred for a handler"
    decision = claim["decision"]
    if decision is None:
        return f"{claim_id}: failed before it started ({reason})"
    if (
        decision["decision"] == "approve"
        and claim["status"] == "decided"
        and claim["payment"] is None
    ):
        request(
            "POST", f"/api/claims/{claim_id}/payment", {"amount": decision["payout"]}
        ).raise_for_status()
        claim = get(claim_id)
    return f"{outcome(claim)}, then failed ({reason})"


def work_claim(claim_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim with a fresh claim agent and report its outcome in one line,
    putting the claim right if the agent fails."""
    try:
        return run_claim(claim_id, str(uuid.uuid4()), llm)
    # Timeouts, errors from the model provider and failed steps all end up here.
    except Exception as error:
        return recover(claim_id, error)
