"""Invented order emails, generated together with the JSON that a correct reader would extract."""

from __future__ import annotations

import random
from datetime import date, timedelta

NAMES = ["Ada Park", "Ben Osei", "Chloe Marsh", "Dev Iyer", "Elif Kaya", "Finn Holt"]
PRODUCTS = ["desk lamp", "notebook", "usb cable", "water bottle", "backpack", "headphones"]
WORDS = {2: "two", 3: "three", 6: "half a dozen", 12: "a dozen"}
CURRENCIES = {"EUR": "euros", "GBP": "pounds", "USD": "dollars"}

SCHEMA = {
    "type": "object",
    "properties": {
        "customer": {"type": "string"},
        "order_date": {"type": "string", "pattern": r"^\d{4}-\d{2}-\d{2}$"},
        "currency": {"enum": list(CURRENCIES)},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "product": {"type": "string"},
                    "quantity": {"type": "integer", "minimum": 1},
                    "unit_price": {"type": "number"},
                },
                "required": ["product", "quantity", "unit_price"],
                "additionalProperties": False,
            },
        },
        "total": {"type": "number"},
    },
    "required": ["customer", "order_date", "currency", "items", "total"],
    "additionalProperties": False,
}


def make_order(rng: random.Random, lines: int) -> dict:
    customer, currency = rng.choice(NAMES), rng.choice(list(CURRENCIES))
    placed = date(2026, 1, 5) + timedelta(days=rng.randrange(300))
    items, text = [], []
    for _ in range(lines):
        quantity = rng.choice([1, 2, 3, 6, 12])
        item = {
            "product": rng.choice(PRODUCTS),
            "quantity": quantity,
            "unit_price": rng.randrange(300, 9000, 25) / 100,
        }
        amount = WORDS.get(quantity, str(quantity)) if rng.random() < 0.5 else str(quantity)
        line = f"- {amount} x {item['product']} at {item['unit_price']:.2f} each"
        if lines > 2 and not any("cancel" in t for t in text) and rng.random() < 0.3:
            text.append(line + " (please cancel this one)")
        else:
            text.append(line)
            items.append(item)
    total = round(sum(item["quantity"] * item["unit_price"] for item in items), 2)
    email = (
        f"Hello,\nI placed this order on {placed.day} {placed:%B %Y}, prices are in "
        f"{CURRENCIES[currency]}:\n"
        + "\n".join(text)
        + f"\nI expect to pay {total:.2f} in total.\nThanks,\n{customer}"
    )
    truth = {
        "customer": customer,
        "order_date": placed.isoformat(),
        "currency": currency,
        "items": items,
        "total": total,
    }
    return {"email": email, "truth": truth}


def make_orders(seed: int = 11, small: int = 16, large: int = 4) -> list[dict]:
    rng = random.Random(seed)
    sizes = [rng.randint(1, 4) for _ in range(small)] + [14] * large
    return [make_order(rng, lines) for lines in sizes]
