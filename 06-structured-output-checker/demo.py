"""Extract orders from emails with a real local model, then see what a repair loop fixes.

python demo.py          replay the saved replies
python demo.py --live   ask the local model for anything not saved yet
"""

import sys
from collections import Counter

from checker import KINDS
from experiment import DATA, MAX_TOKENS, measure

from recorded_chat import RecordedChat


def main() -> None:
    chat = RecordedChat(DATA / "replies.jsonl", live="--live" in sys.argv)
    result = measure(chat)
    columns = {"first try": "first", "after repair": "repaired", "schema enforced": "enforced"}
    counts = {title: Counter(result[key]) for title, key in columns.items()}
    print(f"{len(result['first'])} orders, max_tokens {MAX_TOKENS}\n")
    print(f"{'':<17}" + "".join(f"{title:>17}" for title in columns))
    for kind in KINDS:
        print(f"{kind:<17}" + "".join(f"{counts[title][kind]:>17}" for title in columns))
    calls = sum((len(path) - 1) * count for path, count in result["paths"].items())
    print(f"\nWhat happened to each bad answer in the repair loop ({calls} extra calls)")
    for path, count in sorted(result["paths"].items()):
        print(f"  {count} x {' -> '.join(path)}")

    fenced = result["fenced"]
    print("\nReplies wrapped in a ```json fence, which an enforced schema cannot produce")
    print(f"  no schema sent:                 {fenced['plain']}")
    print(f"  schema sent, date uses \\d:      {fenced['escaped']}")
    print(f"  schema sent, date uses [0-9]:   {fenced['plain class']}")


if __name__ == "__main__":
    main()
