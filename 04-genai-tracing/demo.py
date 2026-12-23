"""Trace two agent runs to a file and look for customer data in the result.

python demo.py          replay the saved model replies
python demo.py --live   ask the local model for anything not saved yet
"""

import io
import json
import os
import sys
from pathlib import Path

from agent import answer, find_order
from check import problems
from tracing import CAPTURE_SETTING, AgentTracer, file_exporter, make_tracer

from recorded_chat import RecordedChat

HERE = Path(__file__).parent
QUESTIONS = {
    "conv-1": "Where is my order? My email is mira@example.com",
    "conv-2": "Where is my order? My email is tomas@example.com",
}


def trace_runs(chat) -> tuple[list[dict], dict[str, str]]:
    stream = io.StringIO()
    tracer = make_tracer(file_exporter(stream))
    answers = {}
    for conversation, question in QUESTIONS.items():
        agent_tracer = AgentTracer(
            tracer, "order-helper", "lab-chat", "lm_studio", ("127.0.0.1", 1234), conversation
        )
        answers[conversation] = answer(chat, agent_tracer, question)
    return [json.loads(line) for line in stream.getvalue().splitlines()], answers


def sdk_default_span() -> str:
    """The same failing tool, wrapped the way most examples show it."""
    stream = io.StringIO()
    tracer = make_tracer(file_exporter(stream))
    email = QUESTIONS["conv-2"].split()[-1]
    try:
        with tracer.start_as_current_span("execute_tool find_order"):
            find_order(email)
    except LookupError:
        pass
    return stream.getvalue()


def print_tree(spans: list[dict], parent: str | None = None, depth: int = 0) -> None:
    for span in sorted(spans, key=lambda s: s["start_time"]):
        if span["parent_id"] != parent:
            continue
        a = span["attributes"]
        notes = []
        if "gen_ai.usage.input_tokens" in a:
            notes.append(f"{a['gen_ai.usage.input_tokens']} in")
            notes.append(f"{a['gen_ai.usage.output_tokens']} out")
        if "gen_ai.response.finish_reasons" in a:
            notes.append(a["gen_ai.response.finish_reasons"][0])
        if "error.type" in a:
            notes.append(f"error.type={a['error.type']}")
        print(f"  {'  ' * depth}{span['name']:<{34 - 2 * depth}}{', '.join(notes)}".rstrip())
        print_tree(spans, span["context"]["span_id"], depth + 1)


def main() -> None:
    chat = RecordedChat(HERE / "data" / "replies.jsonl", live="--live" in sys.argv)
    os.environ.pop(CAPTURE_SETTING, None)
    spans, answers = trace_runs(chat)
    print("Two runs of the agent. The second customer has no order, so the tool raises.\n")
    print_tree(spans)
    print("\nThe first chat span, all attributes:")
    first = next(s for s in spans if s["name"].startswith("chat"))
    for key, value in sorted(first["attributes"].items()):
        print(f"  {key} = {value if key != 'gen_ai.response.id' else 'chatcmpl-...'}")
    everything = sum(s["attributes"].get("gen_ai.usage.input_tokens", 0) for s in spans)
    model_calls = sum(
        s["attributes"]["gen_ai.usage.input_tokens"] for s in spans if s["name"].startswith("chat")
    )
    print(
        f"\nInput tokens: {model_calls} over the chat spans, {everything} if you add up every span"
    )
    print(f"Problems against the conventions: {sum((problems(s) for s in spans), []) or 'none'}")

    print("\nHow often does '@example.com' appear in the exported spans?")
    print(f"  one failing tool, SDK default:       {sdk_default_span().count('@example.com')}")
    print(f"  all {len(spans)} spans, content off (default): {count_emails(spans)}")
    os.environ[CAPTURE_SETTING] = "SPAN_ONLY"
    spans, _ = trace_runs(chat)
    print(f"  all {len(spans)} spans, {CAPTURE_SETTING}=SPAN_ONLY: {count_emails(spans)}")
    print("\nAnswers: " + " | ".join(answers.values()))


def count_emails(spans: list[dict]) -> int:
    return json.dumps(spans).count("@example.com")


if __name__ == "__main__":
    main()
