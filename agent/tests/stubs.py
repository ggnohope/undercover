"""Stub models that give scripted replies, so no test calls a real model."""

import itertools
from typing import Any

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from pydantic import Field

ids = itertools.count()


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model, and
    keeps the messages it was sent."""

    seen: list[Any] = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, stop, run_manager, **kwargs)


def stub(*replies, error=None):
    """A stub model that gives the replies in turn, then raises the error."""

    def script():
        yield from replies
        if error:
            raise error

    return StubModel(messages=script())


def calls(*tool_calls):
    """A reply that calls tools, each given as its name and arguments."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"{name}-{next(ids)}"}
            for name, args in tool_calls
        ],
    )
