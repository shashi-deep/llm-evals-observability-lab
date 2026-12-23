"""Run every order through the model three ways and sort the answers."""

import json
from collections import Counter
from pathlib import Path

from checker import classify, extract, repair
from orders import SCHEMA, make_orders

DATA = Path(__file__).parent / "data"
MAX_TOKENS = 300
PROMPT = (
    "Extract the order from the email as JSON. Leave out cancelled lines. Write quantities as "
    "numbers and the date as YYYY-MM-DD. "
    "Reply with JSON only, matching this schema:\n" + json.dumps(SCHEMA)
)


def without_backslash_d(schema: dict) -> dict:
    """LM Studio 0.4.2 enforces nothing at all if a pattern contains \\d. [0-9] works."""
    return json.loads(json.dumps(schema).replace(r"\\d", "[0-9]"))


def strict_format(schema: dict) -> dict:
    return {
        "type": "json_schema",
        "json_schema": {"name": "order", "strict": True, "schema": schema},
    }


def is_fenced(reply: dict) -> bool:
    return reply["content"].lstrip().startswith("```")


def measure(chat) -> dict:
    result = {"first": [], "repaired": [], "enforced": []}
    fenced, paths = Counter(), Counter()
    for order in make_orders():
        email, truth = order["email"], order["truth"]
        plain = extract(chat, PROMPT, email, MAX_TOKENS)
        fenced["plain"] += is_fenced(plain)
        result["first"].append(classify(plain, SCHEMA, truth))

        final, reasons = repair(chat, PROMPT, email, SCHEMA, plain, MAX_TOKENS)
        result["repaired"].append(classify(final, SCHEMA, truth))
        if reasons:
            paths[*reasons, result["repaired"][-1]] += 1

        for name, schema in (("escaped", SCHEMA), ("plain class", without_backslash_d(SCHEMA))):
            reply = extract(chat, PROMPT, email, MAX_TOKENS, response_format=strict_format(schema))
            fenced[name] += is_fenced(reply)
        result["enforced"].append(classify(reply, SCHEMA, truth))
    return result | {"fenced": fenced, "paths": paths}
