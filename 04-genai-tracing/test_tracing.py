import json

import check
import pytest
from agent import answer, call_tool
from demo import HERE, QUESTIONS, sdk_default_span
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from tracing import CAPTURE_SETTING, AgentTracer, make_tracer

from recorded_chat import RecordedChat


@pytest.fixture
def run(monkeypatch):
    """Run the agent on one saved conversation and return the finished spans as JSON."""

    def start(conversation: str, capture: str | None = None) -> list[dict]:
        monkeypatch.delenv(CAPTURE_SETTING, raising=False)
        if capture is not None:
            monkeypatch.setenv(CAPTURE_SETTING, capture)
        exporter = InMemorySpanExporter()
        tracer = AgentTracer(
            make_tracer(exporter), "order-helper", "lab-chat", "lm_studio", ("h", 1), conversation
        )
        answer(RecordedChat(HERE / "data" / "replies.jsonl"), tracer, QUESTIONS[conversation])
        return [json.loads(span.to_json()) for span in exporter.get_finished_spans()]

    return start


def test_every_span_matches_the_conventions(run):
    for conversation in QUESTIONS:
        for capture in (None, "SPAN_ONLY"):
            for span in run(conversation, capture):
                assert check.problems(span) == []


def test_model_calls_and_tools_are_children_of_the_agent_run(run):
    *children, root = run("conv-1")
    assert [s["name"] for s in children] == [
        "chat lab-chat",
        "execute_tool find_order",
        "chat lab-chat",
    ]
    assert root["name"] == "invoke_agent order-helper"
    assert root["parent_id"] is None
    assert {s["parent_id"] for s in children} == {root["context"]["span_id"]}


def test_agent_usage_is_the_sum_of_its_model_calls(run):
    *children, root = run("conv-1")
    chats = [s["attributes"] for s in children if s["name"].startswith("chat")]
    for key in ("gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens"):
        assert root["attributes"][key] == sum(chat[key] for chat in chats) > 0


@pytest.mark.parametrize("capture", [None, "", "NO_CONTENT", "EVENT_ONLY", "yes please"])
def test_no_customer_text_reaches_the_spans_by_default(run, capture):
    """conv-2 fails inside a tool whose error message quotes the customer's email."""
    for conversation in QUESTIONS:
        exported = json.dumps(run(conversation, capture))
        for secret in ("@example.com", "Where is my order", "A-1007"):
            assert secret not in exported


def test_a_failed_tool_is_still_visible_without_its_message(run):
    tool = next(s for s in run("conv-2") if s["name"] == "execute_tool find_order")
    assert tool["attributes"]["error.type"] == "LookupError"
    assert tool["status"] == {"status_code": "ERROR"}


def test_a_tool_the_agent_does_not_have_is_an_error_and_runs_nothing():
    exporter = InMemorySpanExporter()
    tracer = AgentTracer(make_tracer(exporter), "a", "m", "p", ("h", 1), "c")
    arguments = json.dumps({"email": "mira@example.com"})
    call = {"id": "1", "function": {"name": "cancel_order", "arguments": arguments}}
    assert call_tool(tracer, call) == "error: no tool called cancel_order"
    [span] = exporter.get_finished_spans()
    assert span.name == "execute_tool cancel_order"
    assert span.attributes["error.type"] == "LookupError"


def test_the_sdk_default_would_have_leaked_it():
    span = json.loads(sdk_default_span())
    assert "tomas@example.com" in span["status"]["description"]
    assert "tomas@example.com" in span["events"][0]["attributes"]["exception.message"]


def test_content_is_recorded_when_asked_for(run):
    spans = run("conv-1", "span_only")
    chat = next(s for s in spans if s["name"].startswith("chat"))["attributes"]
    assert chat["gen_ai.input.messages"][0]["parts"][0]["content"] == QUESTIONS["conv-1"]
    assert chat["gen_ai.output.messages"][0]["parts"][0]["type"] == "tool_call"
    tool = next(s for s in spans if s["name"].startswith("execute_tool"))["attributes"]
    assert tool["gen_ai.tool.call.arguments"] == {"email": "mira@example.com"}
    assert tool["gen_ai.tool.call.result"]["order"] == "A-1007"


def test_names_from_older_versions_are_reported(run):
    span = run("conv-1")[0]
    span["attributes"]["gen_ai.system"] = span["attributes"].pop("gen_ai.provider.name")
    span["attributes"]["gen_ai.usage.prompt_tokens"] = 1
    found = " / ".join(check.problems(span))
    assert "gen_ai.system is not defined" in found
    assert "gen_ai.usage.prompt_tokens is not defined" in found
    assert "gen_ai.provider.name is required" in found
