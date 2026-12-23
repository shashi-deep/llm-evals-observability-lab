"""Gate three prompt changes with a real local model, then measure false alarms of the gate.

python demo.py          replay the saved replies
python demo.py --live   ask the local model for anything not saved yet
"""

import sys
from itertools import combinations, permutations

import evaluate
from gate import compare, describe, score

from recorded_chat import RecordedChat

RUNS = 5


def take(results: dict, runs) -> dict:
    return {case: [outcomes[run] for run in runs] for case, outcomes in results.items()}


def false_alarms(same_prompt: dict) -> tuple[float, float, float]:
    """The same prompt against itself: every way to call some of its runs 'the candidate'."""
    count = len(next(iter(same_prompt.values())))
    single = [score(take(same_prompt, [run])) for run in range(count)]
    pairs = list(permutations(single, 2))
    one_run = sum(after < before for before, after in pairs) / len(pairs)
    lower = blocked = splits = 0
    for first in combinations(range(count), RUNS):
        rest = [run for run in range(count) if run not in first]
        verdict = compare(take(same_prompt, first), take(same_prompt, rest))
        lower += verdict.candidate < verdict.baseline
        blocked += verdict.blocked
        splits += 1
    return one_run, lower / splits, blocked / splits


def main() -> None:
    chat = RecordedChat(
        evaluate.HERE / "data" / "replies.jsonl",
        live="--live" in sys.argv,
    )
    cases = evaluate.load_cases()
    must_pass = frozenset(case["id"] for case in cases if case.get("must_pass"))
    ten_runs = evaluate.run_prompt(chat, "v1", 2 * RUNS)
    baseline = take(ten_runs, range(RUNS))
    print(f"{len(cases)} cases, {RUNS} runs each, temperature 0.7, baseline prompt v1")
    for name in ("v4-no-staging-rule", "v2-shorter", "v3-reworded"):
        print(f"\n--- v1 -> {name}")
        print(describe(compare(baseline, evaluate.run_prompt(chat, name, RUNS), must_pass)))

    print("\n--- v1 against itself: how often would each rule block a change that does nothing?")
    one_run, lower, blocked = false_alarms(ten_runs)
    print(f"  block if the score of one run is lower:    {one_run:.0%}")
    print(f"  block if the score of five runs is lower:  {lower:.0%}")
    print(f"  this gate:                                 {blocked:.0%}")
    shared = evaluate.run_prompt(chat, "v1", 2 * RUNS, shared_seed=True)
    _, _, blocked = false_alarms(shared)
    print(f"  this gate, one seed shared by all cases:   {blocked:.0%}")
    print("  scores of ten runs, own seeds:   " + spread(ten_runs))
    print("  scores of ten runs, shared seed: " + spread(shared))


def spread(results: dict) -> str:
    runs = range(len(next(iter(results.values()))))
    return " ".join(f"{score(take(results, [run])) * 100:.0f}" for run in runs)


if __name__ == "__main__":
    main()
