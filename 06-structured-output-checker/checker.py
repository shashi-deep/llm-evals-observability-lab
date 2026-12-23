"""Sort a model's JSON answers by what is wrong with them, and repair what can be detected."""

from __future__ import annotations

import json
import re

from jsonschema import Draft202012Validator

KINDS = ["correct", "wrong value", "totals disagree", "wrong shape", "not json", "truncated"]


def unwrap(text: str) -> str:
    """Take the answer out of a ```json fence. This needs no second model call."""
    fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    return fenced[1] if fenced else text


def refuse_constant(name: str) -> None:
    """Python reads NaN and Infinity, which are not JSON. A NaN total would pass the checks."""
    raise ValueError(f"{name} is not allowed")


def inspect(reply: dict, schema: dict) -> tuple[str | None, str, dict | None]:
    """Everything that can be seen without knowing the right answer: (problem, detail, value)."""
    try:
        value = json.loads(unwrap(reply["content"]), parse_constant=refuse_constant)
    except ValueError as error:  # includes JSONDecodeError
        if reply["finish_reason"] == "length":
            return "truncated", "the reply hit the token limit", None
        return "not json", f"not valid JSON: {error}", None
    errors = sorted(Draft202012Validator(schema).iter_errors(value), key=lambda e: str(e.path))
    if errors:
        detail = "; ".join(f"{e.json_path}: {e.message[:120]}" for e in errors[:3])
        return "wrong shape", detail, None
    added_up = round(sum(i["quantity"] * i["unit_price"] for i in value["items"]), 2)
    if abs(added_up - value["total"]) > 0.005:
        return "totals disagree", f"items add up to {added_up}, total is {value['total']}", value
    return None, "", value


def classify(reply: dict, schema: dict, truth: dict) -> str:
    problem, _, value = inspect(reply, schema)
    return problem or ("correct" if value == truth else "wrong value")


def extract(chat, prompt: str, email: str, max_tokens: int, **options) -> dict:
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": email}]
    return chat(messages, temperature=0, seed=0, max_tokens=max_tokens, **options)


def repair(
    chat, prompt: str, email: str, schema: dict, reply: dict, max_tokens: int, rounds: int = 2
) -> tuple[dict, list[str]]:
    """Try again until nothing detectable is wrong. Returns the last reply and why it retried."""
    messages = [{"role": "system", "content": prompt}, {"role": "user", "content": email}]
    reasons: list[str] = []
    while len(reasons) < rounds:
        problem, detail, _ = inspect(reply, schema)
        if problem is None:
            break
        reasons.append(problem)
        if problem == "truncated":
            max_tokens *= 4  # asking the model to "fix" a cut-off answer would cut it off again
        else:
            messages += [
                {"role": "assistant", "content": reply["content"]},
                {
                    "role": "user",
                    "content": f"Problem: {detail}. Reply with the corrected JSON only.",
                },
            ]
        reply = chat(messages, temperature=0, seed=0, max_tokens=max_tokens)
    return reply, reasons
