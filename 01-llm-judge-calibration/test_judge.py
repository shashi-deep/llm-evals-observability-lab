from pathlib import Path

import judge
import pytest

from recorded_chat import RecordedChat

DATA = Path(__file__).parent / "data"
PAIR = {"id": "t", "kind": "short_right", "label": "x", "question": "2+2?", "x": "4", "y": "5"}


def fake(answer):
    """A chat function whose reply is chosen by looking at the user message."""
    return lambda messages, **_: {"content": answer(messages[1]["content"])}


def always_b(_text):
    return "B"


def knows_the_answer(text):
    return "A" if "Answer A: 4" in text else "B"


def test_kappa_matches_a_hand_worked_table():
    # 20 yes/yes, 5 yes/no, 10 no/yes, 15 no/no: observed 0.7, expected 0.5, kappa 0.4
    labels = ["y"] * 25 + ["n"] * 25
    verdicts = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert judge.kappa(labels, verdicts) == pytest.approx(0.4)


def test_kappa_is_zero_for_a_judge_that_ignores_the_input():
    labels = ["x"] * 90 + ["y"] * 10
    assert judge.agreement(labels, ["x"] * 100) == 0.9
    assert judge.kappa(labels, ["x"] * 100) == 0


def test_a_fair_judge_gives_the_same_verdict_in_both_orders():
    chat = fake(knows_the_answer)
    assert judge.compare(chat, judge.PLAIN, PAIR, swapped=False) == "x"
    assert judge.compare(chat, judge.PLAIN, PAIR, swapped=True) == "x"


def test_a_judge_stuck_on_one_slot_is_caught_and_dropped():
    chat = fake(always_b)
    normal = [judge.compare(chat, judge.PLAIN, PAIR, swapped=False)] * 10
    swapped = [judge.compare(chat, judge.PLAIN, PAIR, swapped=True)] * 10
    assert judge.agreement(["x"] * 10, swapped) == 1.0  # looks perfect in one order
    bias = judge.position_bias(normal, swapped)
    assert (bias["always_a"], bias["always_b"], bias["changed"]) == (0, 10, 10)
    assert bias["p"] < 0.01
    assert judge.survives_swap(normal, swapped) == ["unsure"] * 10


def test_grading_alone_never_shows_both_answers():
    seen = []

    def chat(messages, **_):
        seen.append(messages[1]["content"])
        return {"content": "yes." if "Answer: 4" in seen[-1] else "No"}

    assert judge.grade_alone(chat, PAIR) == "x"
    assert [("4" in text, "5" in text) for text in seen] == [(True, False), (False, True)]


@pytest.mark.parametrize("text", ["", "Both are fine", "Answer A", "A tie."])
def test_an_unreadable_reply_is_not_counted_as_a_verdict(text):
    assert judge.compare(fake(lambda _: text), judge.PLAIN, PAIR, swapped=False) == "invalid"


def test_saved_replies_show_position_bias_and_that_grading_alone_does_better():
    chat = RecordedChat(DATA / "replies.jsonl")
    pairs = judge.load_pairs(DATA / "pairs.jsonl")
    labels = [pair["label"] for pair in pairs]
    normal = [judge.compare(chat, judge.PLAIN, pair, swapped=False) for pair in pairs]
    swapped = [judge.compare(chat, judge.PLAIN, pair, swapped=True) for pair in pairs]
    bias = judge.position_bias(normal, swapped)
    assert (bias["changed"], bias["always_a"], bias["always_b"]) == (43, 0, 27)
    alone = [judge.grade_alone(chat, pair) for pair in pairs]
    assert judge.kappa(labels, alone) > judge.kappa(labels, swapped) + 0.5
