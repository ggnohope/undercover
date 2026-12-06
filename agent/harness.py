"""A harness for running a LangChain agent to the end: it builds the agent,
passes each step it takes to a recorder, holds it to a step limit, and reports
a failure instead of raising it. Nothing here is specific to one product."""

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware, AgentState, ToolCallRequest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.tools import BaseTool
from langchain_openai import ChatOpenAI
from langgraph.runtime import Runtime
from langgraph.types import Command
from pydantic import SecretStr

from agent.config import Settings

logger = logging.getLogger(__name__)

OPENROUTER_URL = "https://openrouter.ai/api/v1"
STEP_LENGTH = 300


def chat_model(settings: Settings) -> ChatOpenAI:
    """Return the model in the settings, on OpenRouter."""
    return ChatOpenAI(
        model=settings.model_name,
        base_url=OPENROUTER_URL,
        api_key=SecretStr(settings.openrouter_api_key),
        reasoning_effort=settings.reasoning_effort,
        timeout=settings.timeout_seconds,
        max_retries=settings.max_retries,
    )


def shorten(text: str, length: int = STEP_LENGTH) -> str:
    return text if len(text) <= length else text[:length] + "..."


def model_steps(message: BaseMessage) -> list[str]:
    """Describe what the model said and each tool it called."""
    steps: list[str] = [message.text] if message.text else []
    if isinstance(message, AIMessage):
        for call in message.tool_calls:
            args = ", ".join(f"{key}={value}" for key, value in call["args"].items())
            steps.append(f"Called {call['name']}({args})")
    return steps


class StepRecorder(AgentMiddleware):
    """Pass every step of an agent, with the agent's context, to a recorder:
    what the model said, each tool it called and each result."""

    def __init__(self, record: Callable[[Any, str], None]) -> None:
        super().__init__()
        self.record = record

    def after_model(
        self, state: AgentState, runtime: Runtime[Any]
    ) -> dict[str, Any] | None:
        for step in model_steps(state["messages"][-1]):
            self.record(runtime.context, step)
        return None

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        result = handler(request)
        if isinstance(result, ToolMessage):
            self.record(
                request.runtime.context,
                f"{result.name} returned: {shorten(result.text)}",
            )
        return result


@dataclass(frozen=True)
class AgentSpec:
    """An agent: its model, instructions and tools, the type of the context its
    tools get, its middleware, and the most steps it may take."""

    model: BaseChatModel
    instructions: str
    tools: Sequence[BaseTool]
    context_schema: type[Any]
    middleware: Sequence[AgentMiddleware]
    step_limit: int


def run_agent(spec: AgentSpec, task: str, context: Any) -> Exception | None:
    """Run an agent on a task to the end, and return the error that stopped it,
    if one did."""
    agent = create_agent(
        spec.model,
        tools=list(spec.tools),
        system_prompt=spec.instructions,
        context_schema=spec.context_schema,
        middleware=list(spec.middleware),
    )
    try:
        agent.invoke(
            {"messages": [{"role": "user", "content": task}]},
            config={"recursion_limit": spec.step_limit},
            context=context,
        )
    # The harness boundary: a timeout, an error from the model provider, a
    # failed tool or the step limit stops the agent, and the caller decides
    # what that means for its work.
    except Exception as error:
        logger.exception("The agent stopped with an error")
        return error
    return None
