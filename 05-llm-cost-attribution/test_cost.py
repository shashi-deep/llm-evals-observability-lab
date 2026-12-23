import json
import sys
from decimal import Decimal
from pathlib import Path

import cost
import pytest
import synthetic

CONFIG = cost.load_config(Path(__file__).parent / "prices.example.toml")
LARGE = CONFIG["models"]["example-large"]


def record(**changes) -> dict:
    base = {
        "request_id": "r1",
        "attempt": 1,
        "time": "2026-11-01T00:00:00+00:00",
        "tenant": "acme",
        "feature": "chat",
        "model": "example-large",
        "input_tokens": 1_000_000,
        "cache_read_tokens": 0,
        "cache_write_tokens": 0,
        "output_tokens": 0,
        "ok": True,
    }
    return base | changes


def test_hand_worked_bill():
    # 100k new input at 4, 800k read at 0.40, 100k written at 5, 50k output at 20, per million
    row = record(cache_read_tokens=800_000, cache_write_tokens=100_000, output_tokens=50_000)
    assert cost.cost_of(row, LARGE) == Decimal("0.4") + Decimal("0.32") + Decimal("0.5") + 1


def test_both_ways_of_counting_cached_tokens_give_the_same_bill():
    inside = record(cache_read_tokens=800_000)
    beside = record(cache_read_tokens=800_000, input_tokens=200_000)
    assert cost.cost_of(inside, LARGE) == cost.cost_of(beside, LARGE | {"input_counts": "uncached"})


def test_a_wrong_input_counts_setting_is_noticed():
    with pytest.raises(ValueError, match="input_counts"):
        cost.cost_of(record(input_tokens=10, cache_read_tokens=500), LARGE)


def test_a_misspelled_input_counts_setting_is_refused():
    with pytest.raises(ValueError, match="input_counts must be"):
        cost.cost_of(record(), LARGE | {"input_counts": "uncache"})


def test_every_attempt_is_billed_but_a_redelivered_record_is_not():
    failed = record(ok=False)
    retry = record(attempt=2, time="2026-11-01T00:00:20+00:00")
    report = cost.attribute([failed, retry, dict(retry)], CONFIG)
    assert report.total == 8
    assert report.failed_attempts == 4
    assert report.duplicates == 1


def test_tenants_and_features_add_up_to_the_same_total_exactly():
    report = cost.attribute(synthetic.month(requests=1500), CONFIG)
    assert sum(report.tenant.values()) == sum(report.feature.values()) == report.total
    assert sum(report.pair.values()) == report.total
    assert report.feature["(no feature)"] > 0


def test_a_model_without_a_price_is_reported_and_not_billed_as_zero(tmp_path, monkeypatch, capsys):
    usage = tmp_path / "usage.jsonl"
    usage.write_text(json.dumps(record(model="brand-new")) + "\n", "utf-8")
    prices = str(Path(__file__).parent / "prices.example.toml")
    monkeypatch.setattr(sys, "argv", ["cost.py", str(usage), prices])
    assert cost.main() == 2
    assert "brand-new" in capsys.readouterr().err


def test_each_budget_level_alerts_once_on_the_day_it_is_crossed():
    # 4.00 a day against a budget of 60: 80% is reached on day 12 and 100% on day 15
    rows = [
        record(request_id=f"r{day}", time=f"2026-11-{day:02d}T12:00:00+00:00")
        for day in range(1, 21)
    ]
    report = cost.attribute(rows, CONFIG)
    assert report.alerts == [
        "2026-11-12 tenant acme: 80% of the 60 budget used",
        "2026-11-15 tenant acme: 100% of the 60 budget used",
    ]
    assert report.over_budget == ["tenant acme"]


def test_a_budget_of_zero_is_spent_by_the_first_cost():
    config = CONFIG | {"budgets": {"tenant": {"trial": 0}}}
    free = record(request_id="r0", tenant="trial", input_tokens=0)
    rows = [free, *(record(request_id=f"r{n}", tenant="trial") for n in (1, 2))]
    assert cost.attribute([free], config).over_budget == []
    assert cost.attribute(rows, config).over_budget == ["tenant trial"]
