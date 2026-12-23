"""Block a prompt or model change when the golden set got worse by more than noise explains.

python gate.py baseline.json candidate.json [--must-pass id ...] [--tolerance 0.02]

Each file maps a case id to a list of true/false, one per run. Exits 1 when the change is blocked.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import dataclass, field
from pathlib import Path

Results = dict[str, list[bool]]
ALPHA = 0.05


@dataclass
class Verdict:
    baseline: float
    candidate: float
    p_value: float
    broke: list[str] = field(default_factory=list)
    fixed: list[str] = field(default_factory=list)
    must_pass_failed: list[str] = field(default_factory=list)
    blocked: bool = False


def score(results: Results) -> float:
    return sum(map(sum, results.values())) / sum(map(len, results.values()))


def check_shape(baseline: Results, candidate: Results) -> None:
    if baseline.keys() != candidate.keys():
        odd = sorted(baseline.keys() ^ candidate.keys())
        raise ValueError(f"both sides need the same cases, these differ: {odd[:5]}")
    for name, results in (("baseline", baseline), ("candidate", candidate)):
        if len({len(runs) for runs in results.values()}) != 1:
            raise ValueError(f"every {name} case needs the same number of runs")


def drop_p_value(baseline: Results, candidate: Results) -> float:
    """Chance of a candidate total this low if the change did nothing.

    If nothing changed, the runs of a case are interchangeable, so its passes fall on the two sides
    like cards dealt from one deck (hypergeometric). Adding up the cases gives an exact answer.
    This is the one-sided exact Cochran-Mantel-Haenszel test with one stratum per case.
    """
    totals = {0: 1.0}
    for case, base_runs in baseline.items():
        runs = len(candidate[case])
        both = len(base_runs) + runs
        passes = sum(base_runs) + sum(candidate[case])
        deals = math.comb(both, runs)
        spread = {
            hits: math.comb(passes, hits) * math.comb(both - passes, runs - hits) / deals
            for hits in range(max(0, runs - (both - passes)), min(passes, runs) + 1)
        }
        merged: dict[int, float] = {}
        for total, chance in totals.items():
            for hits, share in spread.items():
                merged[total + hits] = merged.get(total + hits, 0.0) + chance * share
        totals = merged
    seen = sum(map(sum, candidate.values()))
    return min(1.0, sum(chance for total, chance in totals.items() if total <= seen))


def compare(
    baseline: Results,
    candidate: Results,
    must_pass: frozenset[str] = frozenset(),
    tolerance: float = 0.02,
) -> Verdict:
    """Block on a drop that is both larger than `tolerance` and unlikely to be noise."""
    check_shape(baseline, candidate)
    if missing := must_pass - baseline.keys():
        raise ValueError(f"must-pass cases without results: {sorted(missing)}")

    def rate(results: Results, case: str) -> float:
        return sum(results[case]) / len(results[case])

    verdict = Verdict(score(baseline), score(candidate), drop_p_value(baseline, candidate))
    for case in baseline:
        before, after = rate(baseline, case), rate(candidate, case)
        if before >= 0.8 and after <= 0.2:
            verdict.broke.append(case)
        if before <= 0.2 and after >= 0.8:
            verdict.fixed.append(case)
        if case in must_pass and after < 0.5:
            verdict.must_pass_failed.append(case)
    drop = verdict.baseline - verdict.candidate
    too_large = drop > tolerance + 1e-9  # in floats, 159/200 - 155/200 is slightly more than 0.02
    verdict.blocked = bool(verdict.must_pass_failed) or (too_large and verdict.p_value < ALPHA)
    return verdict


def describe(verdict: Verdict) -> str:
    lines = [
        f"score {verdict.baseline:.1%} -> {verdict.candidate:.1%}, "
        f"chance of a drop like this from noise: {verdict.p_value:.2g}"
    ]
    for title, cases in (
        ("broke", verdict.broke),
        ("fixed", verdict.fixed),
        ("must-pass cases failing", verdict.must_pass_failed),
    ):
        if cases:
            lines.append(f"{title}: {', '.join(cases)}")
    lines.append("BLOCKED" if verdict.blocked else "ok to merge")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--must-pass", nargs="*", default=[])
    parser.add_argument("--tolerance", type=float, default=0.02)
    args = parser.parse_args()
    baseline, candidate = (
        json.loads(path.read_text("utf-8")) for path in (args.baseline, args.candidate)
    )
    verdict = compare(baseline, candidate, frozenset(args.must_pass), args.tolerance)
    print(describe(verdict))
    return int(verdict.blocked)


if __name__ == "__main__":
    sys.exit(main())
