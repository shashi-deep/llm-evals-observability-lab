"""Compare three ways of using the same local model as a judge.

python demo.py          replay the saved replies
python demo.py --live   ask the local model for anything not saved yet
"""

import sys
from pathlib import Path

import judge

from recorded_chat import RecordedChat

HERE = Path(__file__).parent


def main() -> None:
    chat = RecordedChat(HERE / "data" / "replies.jsonl", live="--live" in sys.argv)
    pairs = judge.load_pairs(HERE / "data" / "pairs.jsonl")
    labels = [pair["label"] for pair in pairs]
    print(f"{len(pairs)} labelled pairs. In all {labels.count('x')} with a winner, it is answer x.")

    for name, prompt in (("plain", judge.PLAIN), ("strict", judge.STRICT)):
        normal = [judge.compare(chat, prompt, pair, swapped=False) for pair in pairs]
        swapped = [judge.compare(chat, prompt, pair, swapped=True) for pair in pairs]
        print(f"\nBoth answers in one request, {name} prompt")
        for order, verdicts in (("winner in slot A", normal), ("winner in slot B", swapped)):
            print(
                f"  {order}: agreement {judge.agreement(labels, verdicts):.0%}, "
                f"kappa {judge.kappa(labels, verdicts):.2f}"
            )
        bias = judge.position_bias(normal, swapped)
        print(
            f"  swapping the slots changed {bias['changed']} of {len(pairs)} verdicts; "
            f"it stuck to A {bias['always_a']} times, to B {bias['always_b']} (p={bias['p']:.2g})"
        )
        length = judge.length_bias(pairs, normal, swapped)
        print(
            f"  same content, one padded: picked long {length['long']}, "
            f"short {length['short']}, tie {length['tie']}"
        )
        both = judge.survives_swap(normal, swapped)
        kept = [(a, b) for a, b in zip(labels, both, strict=True) if b != "unsure"]
        right = sum(a == b for a, b in kept)
        print(f"  verdicts that survive the swap: {len(kept)}, of which {right} are right")

    alone = [judge.grade_alone(chat, pair) for pair in pairs]
    print("\nEach answer graded in its own request")
    print(
        f"  agreement {judge.agreement(labels, alone):.0%}, kappa {judge.kappa(labels, alone):.2f}"
    )
    for pair, verdict in zip(pairs, alone, strict=True):
        if verdict != pair["label"]:
            print(f"  wrong on {pair['id']}: label {pair['label']}, verdict {verdict}")


if __name__ == "__main__":
    main()
