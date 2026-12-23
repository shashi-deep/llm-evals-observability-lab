"""Turn token usage records into cost per tenant and per feature.

python cost.py usage.jsonl prices.toml     exits 1 if a budget is spent, 2 if a model has no price

One record per attempt: request_id, attempt, time (ISO 8601, UTC), tenant, feature, model,
input_tokens, cache_read_tokens, cache_write_tokens, output_tokens, ok.
"""

from __future__ import annotations

import json
import sys
import tomllib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path

MILLION = Decimal(1_000_000)
ALERT_AT = (Decimal("0.8"), Decimal("1"))


@dataclass
class Report:
    total: Decimal = Decimal(0)
    tenant: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    feature: dict[str, Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    pair: dict[tuple[str, str], Decimal] = field(default_factory=lambda: defaultdict(Decimal))
    failed_attempts: Decimal = Decimal(0)
    duplicates: int = 0
    unpriced: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    alerts: list[str] = field(default_factory=list)
    over_budget: list[str] = field(default_factory=list)


def load_config(path: Path) -> dict:
    with path.open("rb") as file:
        return tomllib.load(file, parse_float=Decimal)


def uncached_input(record: dict, price: dict) -> int:
    cached = record["cache_read_tokens"] + record["cache_write_tokens"]
    if price["input_counts"] == "uncached":
        return record["input_tokens"]
    if price["input_counts"] != "all":
        raise ValueError(f'input_counts must be "all" or "uncached", not {price["input_counts"]!r}')
    if cached > record["input_tokens"]:
        raise ValueError(
            f"{record['request_id']}: more cached than input tokens, so this provider's count "
            'probably leaves cached tokens out. Set input_counts = "uncached"'
        )
    return record["input_tokens"] - cached


def cost_of(record: dict, price: dict) -> Decimal:
    """Every input token is billed once: at the input, cache read or cache write price."""
    return (
        uncached_input(record, price) * price["input"]
        + record["cache_read_tokens"] * price["cache_read"]
        + record["cache_write_tokens"] * price["cache_write"]
        + record["output_tokens"] * price["output"]
    ) / MILLION


def reached(before: Decimal, after: Decimal, level: Decimal) -> bool:
    """True for the one record that takes the spending to `level`. Any cost reaches a level of 0."""
    return before < level <= after or before == level == 0 < after


def attribute(records: list[dict], config: dict) -> Report:
    report = Report()
    seen = set()
    for record in sorted(records, key=lambda r: r["time"]):
        key = (record["request_id"], record["attempt"])
        if key in seen:  # log pipelines deliver some records twice
            report.duplicates += 1
            continue
        seen.add(key)
        if record["model"] not in config["models"]:
            report.unpriced[record["model"]] += 1
            continue
        cost = cost_of(record, config["models"][record["model"]])
        tenant = record.get("tenant") or "(no tenant)"
        feature = record.get("feature") or "(no feature)"
        report.total += cost
        report.pair[tenant, feature] += cost
        if not record["ok"]:
            report.failed_attempts += cost
        for scope, name in (("tenant", tenant), ("feature", feature)):
            spent = getattr(report, scope)
            before = spent[name]
            spent[name] += cost
            limit = config.get("budgets", {}).get(scope, {}).get(name)
            if limit is None:
                continue
            for level in ALERT_AT:
                if reached(before, spent[name], level * limit):
                    day = record["time"][:10]
                    report.alerts.append(
                        f"{day} {scope} {name}: {level:.0%} of the {limit} budget used"
                    )
            if reached(before, spent[name], limit):
                report.over_budget.append(f"{scope} {name}")
    return report


def month_end_forecast(spent: Decimal, today: date, days_in_month: int) -> Decimal:
    """Straight line from the month so far. A rough warning that ignores changes in traffic."""
    return spent / today.day * days_in_month


def table(title: str, costs: dict[str, Decimal]) -> str:
    rows = sorted(costs.items(), key=lambda item: -item[1])
    return "\n".join([title, *(f"  {name:<14}{cost:>9.2f}" for name, cost in rows)])


def main() -> int:
    usage, prices = map(Path, sys.argv[1:3])
    records = [json.loads(line) for line in usage.read_text("utf-8").splitlines()]
    config = load_config(prices)
    report = attribute(records, config)
    print(table("By tenant", report.tenant))
    print(table("By feature", report.feature))
    print(f"Total {report.total:.2f}, of which failed attempts {report.failed_attempts:.2f}")
    for alert in report.alerts:
        print(alert)
    if report.unpriced:
        print(f"NOT COUNTED, no price for: {dict(report.unpriced)}", file=sys.stderr)
        return 2
    return int(bool(report.over_budget))


if __name__ == "__main__":
    sys.exit(main())
