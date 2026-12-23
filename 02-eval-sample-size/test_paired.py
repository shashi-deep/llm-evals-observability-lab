import json
import random
from pathlib import Path

import paired
import pytest
import simulate


def test_mcnemar_matches_hand_worked_values():
    assert paired.mcnemar(5, 0) == pytest.approx(2 / 32)
    assert paired.mcnemar(9, 1) == pytest.approx(2 * 11 / 1024)
    assert paired.mcnemar(4, 4) == 1.0
    assert paired.mcnemar(0, 0) == 1.0


def test_cases_where_both_prompts_agree_do_not_change_the_p_value():
    flips_a = {f"flip{i}": i < 2 for i in range(12)}
    flips_b = {case: not passed for case, passed in flips_a.items()}
    padding = {f"same{i}": True for i in range(500)}
    small = paired.count_flips(flips_a, flips_b)
    large = paired.count_flips(flips_a | padding, flips_b | padding)
    assert small[:2] == large[:2] == (10, 2)


def test_different_case_sets_are_refused():
    with pytest.raises(ValueError, match="not the same cases"):
        paired.count_flips({"a": True, "b": True}, {"a": True, "c": True})


def test_bootstrap_interval_covers_the_gap_and_narrows_with_more_cases():
    small = paired.bootstrap_interval(12, 4, 100, random.Random(1))
    large = paired.bootstrap_interval(120, 40, 1000, random.Random(1))
    assert small[0] < 0.08 < small[1]
    assert large[1] - large[0] < (small[1] - small[0]) / 2


def test_picking_the_higher_score_is_often_wrong_and_mcnemar_is_not():
    """The point of the project. Two equal prompts, 100 cases."""
    simulated = [simulate.run_eval(random.Random(seed), 100, 0.8, 0.0, 0.2) for seed in range(2000)]
    naive = sum(simulate.scored_higher(*e, 100) for e in simulated) / 2000
    tested = sum(simulate.mcnemar_test(*e, 100) for e in simulated) / 2000
    assert naive > 0.40
    assert tested <= 0.03


def test_the_simulator_produces_the_gain_and_disagreement_it_was_asked_for():
    gained, lost, a_passed = simulate.run_eval(random.Random(3), 200_000, 0.8, 0.05, 0.2)
    assert (gained - lost) / 200_000 == pytest.approx(0.05, abs=0.004)
    assert (gained + lost) / 200_000 == pytest.approx(0.20, abs=0.004)
    assert a_passed / 200_000 == pytest.approx(0.80, abs=0.004)


def test_the_planned_number_of_cases_gives_about_the_promised_power():
    cases = paired.cases_needed(0.05, 0.2)
    rng = random.Random(4)
    noticed = [
        simulate.mcnemar_test(*simulate.run_eval(rng, cases, 0.8, 0.05, 0.2), cases)
        for _ in range(1500)
    ]
    assert cases == 626
    assert sum(noticed) / 1500 == pytest.approx(0.8, abs=0.05)


def test_the_real_example_is_not_enough_evidence():
    data = Path(__file__).parent / "data"
    names = ("judge_both_answers.json", "judge_one_answer.json")
    a, b = (json.loads((data / name).read_text("utf-8")) for name in names)
    text = paired.summary(a, b)
    assert "+8.3 points" in text
    assert "verdict: not shown" in text
