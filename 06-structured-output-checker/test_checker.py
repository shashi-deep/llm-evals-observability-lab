import json

import checker
import experiment
import pytest
from orders import SCHEMA, make_orders

from recorded_chat import RecordedChat

ORDER = make_orders()[0]
TRUTH = ORDER["truth"]


def reply(value, finish_reason: str = "stop") -> dict:
    content = value if isinstance(value, str) else json.dumps(value)
    return {"content": content, "finish_reason": finish_reason}


def kind(answer: dict) -> str:
    return checker.classify(answer, SCHEMA, TRUTH)


def changed(**changes) -> dict:
    return TRUTH | changes


def test_every_kind_of_failure_is_told_apart():
    text = json.dumps(TRUTH)
    assert kind(reply(TRUTH)) == "correct"
    assert kind(reply(f"```json\n{text}\n```")) == "correct"
    assert kind(reply(f"Sure:\n```json\n{text}\n```\nAnything else?")) == "correct"
    assert kind(reply(f"```json\n{text}```")) == "correct"
    assert kind(reply(f"```{text}```")) == "correct"
    assert kind(reply("Here is the order: " + text)) == "not json"
    assert kind(reply(changed(total=float("nan")))) == "not json"
    assert kind(reply(text[:60], "length")) == "truncated"
    assert kind(reply(changed(order_date="3 March 2026"))) == "wrong shape"
    assert kind(reply(changed(total=str(TRUTH["total"])))) == "wrong shape"
    assert kind(reply(changed(note="extra"))) == "wrong shape"
    assert kind(reply(changed(total=TRUTH["total"] + 1))) == "totals disagree"
    assert kind(reply(changed(customer="Someone Else"))) == "wrong value"


def test_a_complete_answer_at_the_token_limit_is_not_called_truncated():
    assert kind(reply(TRUTH, "length")) == "correct"


class FakeModel:
    """Gives the listed answers one after another and remembers the requests."""

    def __init__(self, *answers: dict):
        self.answers = list(answers)
        self.requests: list[dict] = []

    def __call__(self, messages, **options) -> dict:
        self.requests.append({"messages": list(messages), **options})
        return self.answers.pop(0)


def run_repair(first: dict, *later: dict) -> tuple[str, list[str], list[dict]]:
    model = FakeModel(*later)
    final, reasons = checker.repair(model, "p", "e", SCHEMA, first, max_tokens=100)
    return kind(final), reasons, model.requests


def test_repair_tells_the_model_what_was_wrong():
    outcome, reasons, requests = run_repair(reply(changed(currency="euros")), reply(TRUTH))
    assert (outcome, reasons) == ("correct", ["wrong shape"])
    assert "$.currency" in requests[0]["messages"][-1]["content"]
    assert requests[0]["max_tokens"] == 100


def test_repair_gives_a_truncated_answer_more_room_instead_of_a_complaint():
    outcome, _, requests = run_repair(reply("{", "length"), reply(TRUTH))
    assert outcome == "correct"
    assert requests[0]["max_tokens"] == 400
    assert len(requests[0]["messages"]) == 2


def test_repair_stops_after_two_rounds():
    bad = reply("no")
    assert run_repair(bad, bad, bad)[:2] == ("not json", ["not json", "not json"])


def test_repair_cannot_see_a_wrong_value():
    wrong = reply(changed(customer="Someone Else"))
    assert run_repair(wrong) == ("wrong value", [], [])


@pytest.mark.parametrize("order", make_orders())
def test_the_generated_truth_passes_its_own_checks(order):
    answer = reply(order["truth"])
    assert checker.classify(answer, SCHEMA, order["truth"]) == "correct"


def test_saved_replies_show_what_the_loop_does_and_that_backslash_d_stops_enforcement():
    result = experiment.measure(RecordedChat(experiment.DATA / "replies.jsonl"))
    truncated_first = [path for path in result["paths"] if path[0] == "truncated"]
    assert truncated_first
    assert all(path[1] != "truncated" for path in truncated_first)
    assert result["repaired"].count("wrong value") > result["first"].count("wrong value")
    assert result["fenced"]["escaped"] == len(result["first"])
    assert result["fenced"]["plain class"] == 0
