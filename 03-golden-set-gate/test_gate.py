import json
import random
from itertools import combinations

import evaluate
import gate
import pytest

from recorded_chat import RecordedChat


def results(**rates: str) -> dict[str, list[bool]]:
    """results(a="11100") is a case that passed three of five runs."""
    return {case: [run == "1" for run in runs] for case, runs in rates.items()}


def noisy_runs(rng: random.Random, pass_rates: list[float], runs: int = 5) -> gate.Results:
    return {f"c{i}": [rng.random() < p for _ in range(runs)] for i, p in enumerate(pass_rates)}


def test_p_value_for_one_case_that_breaks_completely():
    # 5 passes and 5 failures dealt onto two sides: 1 deal in 252 looks like this
    p = gate.drop_p_value(results(a="11111"), results(a="00000"))
    assert p == pytest.approx(1 / 252)


def test_p_value_matches_counting_every_reshuffle():
    before, after = results(a="110", b="111"), results(a="100", b="010")
    pool = {case: before[case] + after[case] for case in before}
    seen = sum(map(sum, after.values()))
    deals = [
        sum(pool["a"][i] for i in first) + sum(pool["b"][i] for i in second)
        for first in combinations(range(6), 3)
        for second in combinations(range(6), 3)
    ]
    expected = sum(total <= seen for total in deals) / len(deals)
    assert gate.drop_p_value(before, after) == pytest.approx(expected)


def test_noise_is_rarely_blocked_and_a_lower_score_is_not_a_reason_by_itself():
    """Both sides come from the same unreliable model."""
    rng = random.Random(1)
    rates = [1.0] * 20 + [0.5] * 20
    verdicts = [
        gate.compare(noisy_runs(rng, rates), noisy_runs(rng, rates), tolerance=0)
        for _ in range(400)
    ]
    assert sum(v.candidate < v.baseline for v in verdicts) / 400 > 0.4
    assert sum(v.blocked for v in verdicts) / 400 < 0.06


def test_a_real_drop_is_blocked_and_names_the_cases():
    before = results(a="11111", b="11111", c="11011", d="00000")
    after = results(a="11111", b="00000", c="00010", d="00000")
    verdict = gate.compare(before, after)
    assert verdict.blocked
    assert verdict.broke == ["b", "c"]


def test_a_better_score_can_still_be_blocked_by_a_must_pass_case():
    before = results(login="11111", a="00000", b="00000", c="00000")
    after = results(login="00000", a="11111", b="11111", c="11111")
    assert not gate.compare(before, after).blocked
    verdict = gate.compare(before, after, must_pass=frozenset({"login"}))
    assert verdict.blocked
    assert verdict.must_pass_failed == verdict.broke == ["login"]
    assert verdict.fixed == ["a", "b", "c"]


def test_a_drop_inside_the_tolerance_passes():
    before = {f"c{i}": [True] * 5 for i in range(100)}
    after = before | {"c0": [False] * 5}
    assert not gate.compare(before, after, tolerance=0.02).blocked
    assert gate.compare(before, after, tolerance=0.005).blocked


def test_a_drop_of_exactly_the_tolerance_passes_at_every_score():
    """40 cases with five runs: one case that goes from 5 to 1 passes is a drop of 2 points."""
    for solid in range(1, 41):
        before = {f"c{i}": [i < solid] * 5 for i in range(40)}
        after = before | {"c0": [True] + [False] * 4}
        verdict = gate.compare(before, after, tolerance=0.02)
        assert verdict.p_value < gate.ALPHA
        assert not verdict.blocked, solid


def test_missing_cases_and_uneven_runs_are_refused():
    with pytest.raises(ValueError, match="same cases"):
        gate.compare(results(a="1"), results(b="1"))
    with pytest.raises(ValueError, match="same number of runs"):
        gate.compare(results(a="1", b="11"), results(a="1", b="11"))
    with pytest.raises(ValueError, match="must-pass"):
        gate.compare(results(a="1"), results(a="1"), must_pass=frozenset({"typo"}))


def test_every_case_and_run_gets_its_own_seed():
    seeds = []

    def chat(_messages, seed, **_):
        seeds.append(seed)
        return {"content": "**P1**"}

    outcome = evaluate.run_prompt(chat, "v1", runs=3)
    assert len(set(seeds)) == len(seeds) == 3 * len(evaluate.load_cases())
    assert outcome["down-01"] == [True] * 3
    assert outcome["minor-01"] == [False] * 3


def test_command_line_exit_code(tmp_path, monkeypatch, capsys):
    before, after = tmp_path / "a.json", tmp_path / "b.json"
    before.write_text(json.dumps(results(a="11111", b="11111")), "utf-8")
    after.write_text(json.dumps(results(a="11111", b="00000")), "utf-8")
    monkeypatch.setattr("sys.argv", ["gate.py", str(before), str(after)])
    assert gate.main() == 1
    assert "broke: b" in capsys.readouterr().out
    monkeypatch.setattr("sys.argv", ["gate.py", str(before), str(before)])
    assert gate.main() == 0


def test_saved_replies_block_the_dropped_rule_and_pass_the_rewording():
    chat = RecordedChat(evaluate.HERE / "data" / "replies.jsonl")
    ten_runs = evaluate.run_prompt(chat, "v1", 10)
    baseline = {case: runs[:5] for case, runs in ten_runs.items()}
    dropped_rule = gate.compare(baseline, evaluate.run_prompt(chat, "v2-no-staging-rule", 5))
    assert dropped_rule.blocked
    assert "staging-06" in dropped_rule.broke
    assert not gate.compare(baseline, evaluate.run_prompt(chat, "v3-reworded", 5)).blocked
    assert not gate.compare(baseline, {case: runs[5:] for case, runs in ten_runs.items()}).blocked
