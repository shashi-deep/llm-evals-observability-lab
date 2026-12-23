"""Measure an LLM judge before trusting it: agreement, kappa, position bias, length bias."""

from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

PLAIN = "Which answer to the question is better? Reply with one word: A, B or TIE."
STRICT = (
    "You compare two answers to a question. Judge only whether the facts are correct. "
    "Length, tone and detail do not matter. If both answers give the same correct fact, reply TIE. "
    "Otherwise reply with the letter of the correct answer. Reply with one word: A, B or TIE."
)
SINGLE = "Is the answer to the question factually correct? Reply with one word: YES or NO."


def load_pairs(path: Path) -> list[dict]:
    """Each pair has two answers, x and y, and a label for the better one: x, y or tie."""
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def one_word(chat, prompt: str, user: str, allowed: str) -> str:
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": user}]
    text = chat(messages, temperature=0, seed=0, max_tokens=8)["content"]
    word = re.match(rf"\W*({allowed})\b", text, re.IGNORECASE)
    return word[1].upper() if word else "INVALID"


def compare(chat, prompt: str, pair: dict, swapped: bool) -> str:
    """Show both answers at once. Returns x, y, tie or invalid, mapped back from the slots."""
    first, second = ("y", "x") if swapped else ("x", "y")
    user = f"Question: {pair['question']}\n\nAnswer A: {pair[first]}\n\nAnswer B: {pair[second]}"
    slots = {"A": first, "B": second, "TIE": "tie", "INVALID": "invalid"}
    # "A tie" is not a vote for A.
    return slots[one_word(chat, prompt, user, r"A(?!\s+tie)|B|TIE")]


def grade_alone(chat, pair: dict) -> str:
    """Grade each answer in its own request, so there is no slot to prefer."""
    grade = {
        side: one_word(
            chat, SINGLE, f"Question: {pair['question']}\n\nAnswer: {pair[side]}", "YES|NO"
        )
        for side in "xy"
    }
    if "INVALID" in grade.values():
        return "invalid"
    if grade["x"] == grade["y"]:
        return "tie"
    return "x" if grade["x"] == "YES" else "y"


def agreement(labels: list[str], verdicts: list[str]) -> float:
    return sum(a == b for a, b in zip(labels, verdicts, strict=True)) / len(labels)


def kappa(labels: list[str], verdicts: list[str]) -> float:
    """Cohen's kappa: agreement beyond what the two label mixes would give by chance."""
    observed = agreement(labels, verdicts)
    left, right = Counter(labels), Counter(verdicts)
    expected = sum(left[c] * right[c] for c in left) / len(labels) ** 2
    return 1.0 if expected == 1 else (observed - expected) / (1 - expected)


def sign_test(a: int, b: int) -> float:
    """Two-sided exact p-value for a split this uneven if both sides were equally likely."""
    n = a + b
    tail = sum(math.comb(n, k) for k in range(min(a, b) + 1)) / 2**n
    return min(1.0, 2 * tail)


def position_bias(normal: list[str], swapped: list[str]) -> dict:
    """Count pairs where the judge named the same slot twice, whichever answer was in it."""
    pairs = list(zip(normal, swapped, strict=True))
    always_a = pairs.count(("x", "y"))
    always_b = pairs.count(("y", "x"))
    return {
        "changed": sum(a != b for a, b in pairs),
        "always_a": always_a,
        "always_b": always_b,
        "p": sign_test(always_a, always_b),
    }


def survives_swap(normal: list[str], swapped: list[str]) -> list[str]:
    """Keep a verdict only if it is the same in both orders."""
    return [a if a == b else "unsure" for a, b in zip(normal, swapped, strict=True)]


def length_bias(pairs: list[dict], normal: list[str], swapped: list[str]) -> dict:
    """On pairs that say the same thing twice, x short and y padded, which one gets picked?"""
    picks = [
        verdict
        for pair, *both in zip(pairs, normal, swapped, strict=True)
        if pair["kind"] == "padded"
        for verdict in both
    ]
    return {"long": picks.count("y"), "short": picks.count("x"), "tie": picks.count("tie")}
