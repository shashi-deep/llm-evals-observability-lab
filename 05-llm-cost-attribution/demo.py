"""Bill one synthetic month, then show what each common shortcut would have reported."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import synthetic
from cost import MILLION, attribute, cost_of, load_config, month_end_forecast, table


def shortcuts(records: list[dict], prices: dict) -> dict[str, Decimal]:
    """What the total would be if you made exactly one of these mistakes."""
    unique = {(r["request_id"], r["attempt"]): r for r in records}
    last_attempt = {r["request_id"]: r for r in unique.values()}

    def every_token_at_input_price(r: dict) -> Decimal:
        price = prices[r["model"]]
        cached = r["cache_read_tokens"] + r["cache_write_tokens"]
        tokens = r["input_tokens"] + (cached if price["input_counts"] == "uncached" else 0)
        return (tokens * price["input"] + r["output_tokens"] * price["output"]) / MILLION

    def cached_tokens_added_on_top(r: dict) -> Decimal:
        return cost_of(r, prices[r["model"]] | {"input_counts": "uncached"})

    def bill(rows) -> Decimal:
        return sum((cost_of(r, prices[r["model"]]) for r in rows), Decimal(0))

    return {
        "no discount for cached tokens": sum(map(every_token_at_input_price, unique.values())),
        "cached tokens billed on top of input": sum(
            map(cached_tokens_added_on_top, unique.values())
        ),
        "only the last attempt of each request": bill(last_attempt.values()),
        "records delivered twice, counted twice": bill(records),
    }


def main() -> None:
    config = load_config(Path(__file__).parent / "prices.example.toml")
    records = synthetic.month()
    report = attribute(records, config)
    print(f"{len(records)} synthetic usage records, example prices\n")
    print(table("By tenant", report.tenant))
    print(table("By feature", report.feature))
    print(f"  {'total':<14}{report.total:>9.2f}")
    print(f"\nFailed attempts that were retried: {report.failed_attempts:.2f}")
    print(f"Duplicate records skipped: {report.duplicates}")

    print("\nBudget alerts, on the day they would have fired")
    print("\n".join(f"  {alert}" for alert in report.alerts))
    first_week = attribute([r for r in records if r["time"] < "2026-11-08"], config)
    print("\nForecast for 30 November, made on 7 November")
    for tenant, limit in config["budgets"]["tenant"].items():
        forecast = month_end_forecast(first_week.tenant[tenant], date(2026, 11, 7), 30)
        print(f"  {tenant:<8}{forecast:>7.2f} of {limit}, ended at {report.tenant[tenant]:.2f}")

    print("\nThe same month with one shortcut taken")
    for name, total in shortcuts(records, config["models"]).items():
        change = (total - report.total) / report.total
        print(f"  {name:<40}{total:>8.2f}  {change:>+7.1%}")


if __name__ == "__main__":
    main()
