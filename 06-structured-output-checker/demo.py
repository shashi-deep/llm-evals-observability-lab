"""Extract orders from emails with a real local model, then see what a repair loop fixes.

python demo.py          replay the saved replies
python demo.py --live   ask the local model for anything not saved yet
"""

import json
import sys
from collections import Counter
from pathlib import Path

from checker import DETECTABLE, KINDS, classify, extract, repair, unwrap
from orders import SCHEMA, make_orders

from recorded_chat import RecordedChat

MAX_TOKENS = 400
PROMPT = (
    "Extract the order from the email as JSON. Leave out cancelled lines. Write quantities as "
    "numbers and the date as YYYY-MM-DD. The total is the sum of quantity times unit price. "
    "Reply with JSON only, matching this schema:\n" + json.dumps(SCHEMA)
)
STRICT_FORMAT = {
    "type": "json_schema",
    "json_schema": {"name": "order", "strict": True, "schema": SCHEMA},
}


def measure(chat) -> dict:
    orders = make_orders()
    first, repaired, strict = [], [], []
    fenced = extra_calls = 0
    for order in orders:
        reply = extract(chat, PROMPT, order["email"], SCHEMA, MAX_TOKENS)
        fenced += unwrap(reply["content"]) != reply["content"]
        first.append(classify(reply, SCHEMA, order["truth"]))
        final, calls = repair(chat, PROMPT, order["email"], SCHEMA, reply, MAX_TOKENS)
        extra_calls += calls
        repaired.append(classify(final, SCHEMA, order["truth"]))
        reply = extract(
            chat, PROMPT, order["email"], SCHEMA, MAX_TOKENS, response_format=STRICT_FORMAT
        )
        strict.append(classify(reply, SCHEMA, order["truth"]))
    return {
        "first": first,
        "repaired": repaired,
        "strict": strict,
        "fenced": fenced,
        "extra_calls": extra_calls,
    }


def main() -> None:
    chat = RecordedChat(Path(__file__).parent / "data" / "replies.jsonl", live="--live" in sys.argv)
    result = measure(chat)
    columns = {"first try": "first", "after repair": "repaired", "schema enforced": "strict"}
    counts = {title: Counter(result[key]) for title, key in columns.items()}
    print(f"{len(result['first'])} orders, max_tokens {MAX_TOKENS}\n")
    print(f"{'':<17}" + "".join(f"{title:>17}" for title in columns))
    for kind in KINDS:
        print(f"{kind:<17}" + "".join(f"{counts[title][kind]:>17}" for title in columns))
    print(f"\nAnswers wrapped in a code fence: {result['fenced']} (unwrapped before parsing)")
    print(f"Extra model calls made by the repair loop: {result['extra_calls']}")

    moved = Counter(zip(result["first"], result["repaired"], strict=True))
    print("\nWhat the repair loop did with the answers it could see were bad")
    for (before, after), count in sorted(moved.items()):
        if before in DETECTABLE:
            print(f"  {before:<16} -> {after:<16} {count}")


if __name__ == "__main__":
    main()
