"""The UnderCover Agent."""

import os
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

load_dotenv(override=True)

BACKEND_URL = os.getenv("BACKEND_URL") or "http://localhost:8000"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
STEP_LENGTH = 300
# Enough backoff to wait out OpenRouter's per-minute rate limits.
MAX_RETRIES = 10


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
def get_policy_wording() -> str:
    """Get the policy wording, which says what is covered and how payouts are worked
    out."""
    return call("GET", "/api/policy-wording")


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
    get_policy_wording,
    record_decision,
    pay_claim,
]


def model() -> ChatOpenAI:
    """Return the model in MODEL_NAME at the effort in REASONING_EFFORT.

    The default is GPT-6 Luna at low reasoning effort.
    """
    name = os.getenv("MODEL_NAME")
    effort = os.getenv("REASONING_EFFORT") or (None if name else "low")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=effort,
        max_retries=MAX_RETRIES,
    )


def shorten(text: str) -> str:
    """Cut a long text down to the length kept in a step."""
    return text if len(text) <= STEP_LENGTH else text[:STEP_LENGTH] + "..."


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


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Run the agent on one claim and return its final reply."""
    request("POST", f"/api/claims/{claim_id}/start").raise_for_status()
    instructions = request("GET", "/api/instructions").text
    agent = create_agent(llm or model(), tools=TOOLS, system_prompt=instructions)
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Please decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="updates",
    ):
        for state in update.values():
            for message in state["messages"]:
                for text in describe(message):
                    record_step(claim_id, text)
                if isinstance(message, AIMessage) and not message.tool_calls:
                    reply = message.text
    if request("GET", f"/api/claims/{claim_id}").json()["decision"] is None:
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
    return reply
