"""How often is "prompt B is better" wrong, and how many cases does it take to know?"""

import json
from pathlib import Path

import simulate
from paired import cases_needed, summary

HERE = Path(__file__).parent


def table(title: str, gain: float, sizes: tuple[int, ...]) -> None:
    print(f"\n{title}")
    rates = {n: simulate.call_rates(n, gain) for n in sizes}
    print(f"  {'cases':<18}" + "".join(f"{n:>7}" for n in sizes))
    for rule in simulate.RULES:
        print(f"  {rule:<18}" + "".join(f"{rates[n][rule]:>7.1%}" for n in sizes))


def main() -> None:
    print("Simulated: A passes 80% of cases, A and B disagree on 20% of them, 4000 evals per cell.")
    table("B is NOT better. How often each rule says it is:", 0.0, (25, 50, 100, 200))
    table("B is 5 points better. How often each rule notices:", 0.05, (25, 50, 100, 200))

    print("\nCases needed for an 80% chance to notice (alpha 0.05, McNemar):")
    print(f"  {'real gain':<18}" + "".join(f"{g:>7.0%}" for g in (0.02, 0.03, 0.05, 0.10)))
    for share in (0.1, 0.2, 0.3):
        needs = "".join(f"{cases_needed(g, share):>7}" for g in (0.02, 0.03, 0.05, 0.10))
        print(f"  {f'{share:.0%} disagree':<18}{needs}")

    print("\nTry several prompts, none better than A, 200 cases. One of them 'wins' (McNemar):")
    for prompts in (1, 5, 20):
        rate = simulate.best_of_many(prompts)
        print(
            f"  {prompts:>2} prompts: {rate['plain']:.1%}, "
            f"with alpha divided by {prompts}: {rate['corrected']:.1%}"
        )

    print(
        "\nRecorded results: a local model used as a judge in two ways (01-llm-judge-calibration)"
    )
    names = ("judge_both_answers.json", "judge_one_answer.json")
    results = [json.loads((HERE / "data" / name).read_text("utf-8")) for name in names]
    print("  " + summary(*results).replace("\n", "\n  "))


if __name__ == "__main__":
    main()
