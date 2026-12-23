"""Extract orders from emails with a real local model, then see what a repair loop fixes.

python demo.py          replay the saved replies
python demo.py --live   ask the local model for anything not saved yet
"""

import copy
import json
import sys
from collections import Counter
from pathlib import Path

from checker import DETECTABLE, KINDS, classify, extract, repair
from orders import SCHEMA, make_orders

from recorded_chat import RecordedChat

MAX_TOKENS = 300
PROMPT = (
    "Extract the order from the email as JSON. Leave out cancelled lines. Write quantities as "
    "numbers and the date as YYYY-MM-DD. "
    "Reply with JSON only, matching this schema:\n" + json.dumps(SCHEMA)
)


def without_pattern(schema: dict) -> dict:
    """The local server stops enforcing the whole schema if any part of it has a "pattern"."""
    schema = copy.deepcopy(schema)
    del schema["properties"]["order_date"]["pattern"]
    return schema


def strict_format(schema: dict) -> dict:
    return {
        "type": "json_schema",
        "json_schema": {"name": "order", "strict": True, "schema": schema},
    }


def is_fenced(reply: dict) -> bool:
    return reply["content"].lstrip().startswith("```")


def measure(chat) -> dict:
    result = {"first": [], "repaired": [], "enforced": []}
    fenced = Counter()
    extra_calls = 0
    for order in make_orders():
        email, truth = order["email"], order["truth"]
        plain = extract(chat, PROMPT, email, MAX_TOKENS)
        fenced["plain"] += is_fenced(plain)
        result["first"].append(classify(plain, SCHEMA, truth))

        final, calls = repair(chat, PROMPT, email, SCHEMA, plain, MAX_TOKENS)
        extra_calls += calls
        result["repaired"].append(classify(final, SCHEMA, truth))

        for name, schema in (("full schema", SCHEMA), ("no pattern", without_pattern(SCHEMA))):
            reply = extract(chat, PROMPT, email, MAX_TOKENS, response_format=strict_format(schema))
            fenced[name] += is_fenced(reply)
        result["enforced"].append(classify(reply, SCHEMA, truth))
    return result | {"fenced": fenced, "extra_calls": extra_calls}


def main() -> None:
    chat = RecordedChat(Path(__file__).parent / "data" / "replies.jsonl", live="--live" in sys.argv)
    result = measure(chat)
    columns = {"first try": "first", "after repair": "repaired", "schema enforced": "enforced"}
    counts = {title: Counter(result[key]) for title, key in columns.items()}
    print(f"{len(result['first'])} orders, max_tokens {MAX_TOKENS}\n")
    print(f"{'':<17}" + "".join(f"{title:>17}" for title in columns))
    for kind in KINDS:
        print(f"{kind:<17}" + "".join(f"{counts[title][kind]:>17}" for title in columns))
    print(f"\nExtra model calls made by the repair loop: {result['extra_calls']}")

    moved = Counter(zip(result["first"], result["repaired"], strict=True))
    print("\nWhat the repair loop did with the answers it could see were bad")
    for (before, after), count in sorted(moved.items()):
        if before in DETECTABLE:
            print(f"  {before:<16} -> {after:<16} {count}")

    fenced = result["fenced"]
    print("\nReplies wrapped in a ```json fence, which an enforced schema cannot produce")
    print(f"  no schema sent:                   {fenced['plain']}")
    print(f"  schema sent, with a date pattern: {fenced['full schema']}")
    print(f"  schema sent, pattern removed:     {fenced['no pattern']}")


if __name__ == "__main__":
    main()
