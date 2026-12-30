"""A session stays usable after a run stopped between a tool call and its result."""

from __future__ import annotations

from typing import Any

from quaerium.agents.testing import ScriptedLLM
from quaerium.agents.types import RiskLevel
from tests.agents.test_runner import collect, make


def assert_valid(messages: list[dict[str, Any]]) -> None:
    for i, message in enumerate(messages):
        content = message["content"]
        if message["role"] != "assistant" or isinstance(content, str):
            continue
        calls = [b["id"] for b in content if b.get("type") == "tool_use"]
        if not calls:
            continue
        after = messages[i + 1]
        assert after["role"] == "user" and isinstance(after["content"], list)
        blocks = after["content"][: len(calls)]
        assert [b.get("type") for b in blocks] == ["tool_result"] * len(calls)
        assert {b["tool_use_id"] for b in blocks} == set(calls)


def text_of(messages: list[dict[str, Any]]) -> str:
    return str(messages)


async def test_a_new_message_while_an_approval_waits(toy_registry) -> None:
    llm = ScriptedLLM(
        [ScriptedLLM.call("toy__demolish", {"target": "x"}, risk=RiskLevel.DESTRUCTIVE), ScriptedLLM.say("ok")]
    )
    runner, _, _ = make(llm, toy_registry)
    assert (await collect(runner.start("s1", "demolish x")))[-1]["type"] == "approval_required"

    events = await collect(runner.start("s1", "never mind, what time is it?"))

    assert events[-1]["type"] == "done"
    sent = llm.requests[-1]["messages"]
    assert_valid(sent)
    assert "never mind" in text_of(sent)
    assert "'is_error': True" in text_of(sent)


async def test_a_client_that_leaves_during_a_tool(toy_registry) -> None:
    llm = ScriptedLLM([ScriptedLLM.call("toy__peek", {"what": "x"}), ScriptedLLM.say("ok"), ScriptedLLM.say("ok")])
    runner, _, _ = make(llm, toy_registry)
    stream = runner.start("s1", "look at x?")
    async for event in stream:
        if event["type"] == "tool_call":
            break
    await stream.aclose()

    events = await collect(runner.start("s1", "are you there?"))

    assert events[-1]["type"] == "done"
    assert_valid(llm.requests[-1]["messages"])
    assert "are you there?" in text_of(llm.requests[-1]["messages"])


async def test_a_valid_history_is_left_alone(toy_registry) -> None:
    llm = ScriptedLLM([ScriptedLLM.call("toy__peek", {"what": "x"}), ScriptedLLM.say("saw it"), ScriptedLLM.say("ok")])
    runner, _, _ = make(llm, toy_registry)
    await collect(runner.start("s1", "look at x?"))
    await collect(runner.start("s1", "thanks?"))
    sent = llm.requests[-1]["messages"]
    assert_valid(sent)
    assert "is_error': True" not in text_of(sent)
