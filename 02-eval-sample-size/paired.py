"""Is prompt B better than prompt A, or did it just score higher this time?

python paired.py results_a.json results_b.json

Each file maps a case id to true (passed) or false. Both prompts must have run on the same cases.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path
from statistics import NormalDist

ALPHA = 0.05


def count_flips(a: dict[str, bool], b: dict[str, bool]) -> tuple[int, int, int]:
    """Return (cases only B passed, cases only A passed, all cases)."""
    if a.keys() != b.keys():
        raise ValueError(f"not the same cases: {sorted(a.keys() ^ b.keys())[:5]}")
    gained = sum(b[case] and not a[case] for case in a)
    lost = sum(a[case] and not b[case] for case in a)
    return gained, lost, len(a)


def mcnemar(gained: int, lost: int) -> float:
    """Exact two-sided McNemar test. Cases where both prompts agree carry no information."""
    flips = gained + lost
    tail = sum(math.comb(flips, k) for k in range(min(gained, lost) + 1))
    return min(1.0, 2 * tail / 2**flips)


def bootstrap_interval(
    gained: int, lost: int, cases: int, rng: random.Random, resamples: int = 1000
) -> tuple[float, float]:
    """95% interval for score(B) - score(A), resampling whole cases so the pairing is kept."""
    weights = (gained, lost, cases - gained - lost)
    totals = sorted(
        sum(rng.choices((1, -1, 0), weights, k=cases)) / cases for _ in range(resamples)
    )
    cut = int(resamples * ALPHA / 2)
    return totals[cut], totals[-cut - 1]


def cases_needed(gain: float, disagreement: float, power: float = 0.8) -> int:
    """Cases needed to detect `gain` when the prompts disagree on this share of cases.

    Usual normal approximation for McNemar's test (Connor 1987).
    """
    if not 0 < abs(gain) <= disagreement:
        raise ValueError("the gain cannot be zero or larger than the share of cases that differ")
    z_alpha = NormalDist().inv_cdf(1 - ALPHA / 2)
    z_power = NormalDist().inv_cdf(power)
    root = z_alpha * math.sqrt(disagreement) + z_power * math.sqrt(disagreement - gain**2)
    return math.ceil(root**2 / gain**2)


def summary(a: dict[str, bool], b: dict[str, bool]) -> str:
    gained, lost, cases = count_flips(a, b)
    p = mcnemar(gained, lost)
    low, high = bootstrap_interval(gained, lost, cases, random.Random(0), resamples=5000)
    gain = (gained - lost) / cases
    lines = [
        f"A passed {sum(a.values())}/{cases}, B passed {sum(b.values())}/{cases}: "
        f"{gain * 100:+.1f} points",
        f"B fixed {gained} cases and broke {lost}",
        f"McNemar p = {p:.3f}, 95% bootstrap interval {low * 100:+.1f} to {high * 100:+.1f} points",
    ]
    if p < ALPHA:
        lines.append(f"verdict: {'B' if gain > 0 else 'A'} is better on cases like these")
    elif gain:
        need = cases_needed(gain, (gained + lost) / cases)
        lines.append(f"verdict: not shown. If the gap is real, plan for about {need} cases")
    else:
        lines.append("verdict: no difference seen")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary(*(json.loads(Path(name).read_text("utf-8")) for name in sys.argv[1:3])))
