import itertools
import logging

from langchain_core.messages import AIMessage
from langchain_core.tools import tool

from agent.config import Settings
from agent.harness import AgentSpec, StepRecorder, chat_model, run_agent, shorten
from agent.tests.stubs import StubModel, calls, stub


@tool
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b


def spec(model, steps):
    return AgentSpec(
        model=model,
        instructions="Add numbers.",
        tools=[add],
        context_schema=dict,
        middleware=[StepRecorder(lambda context, text: steps.append((context, text)))],
        step_limit=10,
    )


def test_every_step_is_recorded_with_the_context(caplog):
    steps = []
    model = stub(calls(("add", {"a": 1, "b": 2})), AIMessage(content="It is 3."))
    assert run_agent(spec(model, steps), "Add 1 and 2.", {"run": 7}) is None
    assert steps == [
        ({"run": 7}, "Called add(a=1, b=2)"),
        ({"run": 7}, "add returned: 3"),
        ({"run": 7}, "It is 3."),
    ]
    assert model.seen[0][0].content == "Add numbers."


def test_a_failure_is_returned_and_logged_with_its_traceback(caplog):
    error = TimeoutError("Request timed out")
    assert run_agent(spec(stub(error=error), []), "Add.", {}) is error
    assert caplog.records[-1].message == "The agent stopped with an error"
    assert caplog.records[-1].exc_info
    assert caplog.records[-1].levelno == logging.ERROR


def test_an_agent_past_its_step_limit_has_failed():
    endless = (calls(("add", {"a": 1, "b": 1})) for _ in itertools.count())
    error = run_agent(spec(StubModel(messages=endless), []), "Add.", {})
    assert type(error).__name__ == "GraphRecursionError"


def test_shorten():
    assert shorten("abc", 5) == "abc"
    assert shorten("abcdef", 3) == "abc..."


def test_chat_model():
    model = chat_model(
        Settings(
            backend_url="http://backend",
            openrouter_api_key="test-key",
            model_name="deepseek/deepseek-v4.1-flash",
            reasoning_effort="low",
        )
    )
    assert model.model_name == "deepseek/deepseek-v4.1-flash"
    assert model.reasoning_effort == "low"
    assert model.request_timeout == 120
    assert model.max_retries == 10
