"""Fakes so the whole graph runs in tests without an API key."""
from __future__ import annotations

from typing import Any, Callable, Sequence

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda

from airport_agent.agent.router import Route


class ScriptedChatModel(BaseChatModel):
    """Returns the scripted AIMessages in order and records what it was sent."""
    script: list[AIMessage]
    calls: list[list[BaseMessage]] = []

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _generate(self, messages: list[BaseMessage], stop: Any = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        self.calls.append(list(messages))
        if not self.script:
            raise AssertionError("model called more times than scripted")
        return ChatResult(generations=[ChatGeneration(message=self.script.pop(0))])


class FakeRouter:
    """Stands in for the router model: `decide(latest_text) -> Route`."""
    def __init__(self, decide: Callable[[str], Route]):
        self.decide = decide
        self.seen: list[str] = []

    def with_structured_output(self, schema: Any) -> RunnableLambda:
        def run(messages: list[BaseMessage]) -> Route:
            text = messages[-1].text.split("Latest user message:\n", 1)[-1]
            self.seen.append(text)
            return self.decide(text)
        return RunnableLambda(run)


@pytest.fixture
def scripted():
    def make(*msgs: AIMessage) -> ScriptedChatModel:
        return ScriptedChatModel(script=list(msgs), calls=[])
    return make


def tool_call(name: str, args: dict, id: str) -> dict:
    return {"name": name, "args": args, "id": id, "type": "tool_call"}
