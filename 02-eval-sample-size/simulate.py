"""Simulated evals where the truth is known, to see how often each decision rule is wrong."""

from __future__ import annotations

import math
import random
from functools import cache
from statistics import NormalDist

from paired import ALPHA, bootstrap_interval, mcnemar


def draw(rng: random.Random, n: int, share: float) -> int:
    return sum(rng.random() < share for _ in range(n))


def run_eval(
    rng: random.Random, cases: int, score: float, gain: float, disagreement: float
) -> tuple[int, int, int]:
    """One eval. Returns (cases only B passed, cases only A passed, cases A passed)."""
    a_passed = draw(rng, cases, score)
    lost = draw(rng, a_passed, (disagreement - gain) / 2 / score)
    gained = draw(rng, cases - a_passed, (disagreement + gain) / 2 / (1 - score))
    return gained, lost, a_passed


# Each rule answers one question: would you now say that B is better?


def scored_higher(gained: int, lost: int, a_passed: int, cases: int) -> bool:
    return gained > lost


def five_points_up(gained: int, lost: int, a_passed: int, cases: int) -> bool:
    return (gained - lost) / cases >= 0.05


def unpaired_test(gained: int, lost: int, a_passed: int, cases: int) -> bool:
    """Two-proportion z test: treats the two runs as if they used different cases."""
    b_passed = a_passed + gained - lost
    pooled = (a_passed + b_passed) / (2 * cases)
    error = math.sqrt(2 * pooled * (1 - pooled) / cases)
    return error > 0 and (gained - lost) / cases / error > NormalDist().inv_cdf(1 - ALPHA / 2)


def mcnemar_test(gained: int, lost: int, a_passed: int, cases: int) -> bool:
    return gained > lost and mcnemar(gained, lost) < ALPHA


@cache
def paired_bootstrap(gained: int, lost: int, a_passed: None, cases: int) -> bool:
    rng = random.Random(f"{gained}-{lost}-{cases}")
    return bootstrap_interval(gained, lost, cases, rng)[0] > 0


RULES = {
    "B scored higher": scored_higher,
    "B is 5+ points up": five_points_up,
    "unpaired z test": unpaired_test,
    "McNemar exact": mcnemar_test,
    "paired bootstrap": lambda g, lo, a, n: g > lo and paired_bootstrap(g, lo, None, n),
}


def call_rates(
    cases: int, gain: float, score: float = 0.8, disagreement: float = 0.2, runs: int = 4000
) -> dict[str, float]:
    """Share of simulated evals in which each rule says that B is better."""
    rng = random.Random(f"{cases}/{gain}/{score}/{disagreement}")
    evals = [run_eval(rng, cases, score, gain, disagreement) for _ in range(runs)]
    return {name: sum(rule(*e, cases) for e in evals) / runs for name, rule in RULES.items()}


def best_of_many(prompts: int, cases: int = 200, runs: int = 1000) -> dict[str, float]:
    """Try many prompts that are all exactly as good as A. How often does one look better?"""
    rng = random.Random(prompts)
    score, half = 0.8, 0.1  # each prompt disagrees with A on 20% of cases, half each way
    plain = corrected = 0
    for _ in range(runs):
        a_passed = draw(rng, cases, score)
        p_values = []
        for _ in range(prompts):
            lost = draw(rng, a_passed, half / score)
            gained = draw(rng, cases - a_passed, half / (1 - score))
            p_values.append(mcnemar(gained, lost) if gained > lost else 1.0)
        plain += min(p_values) < ALPHA
        corrected += min(p_values) < ALPHA / prompts
    return {"plain": plain / runs, "corrected": corrected / runs}
