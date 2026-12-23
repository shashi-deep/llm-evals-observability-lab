"""One invented month of usage records. Nothing here was measured on a real system."""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

TENANTS = {"acme": 5, "birch": 3, "cedar": 2}
FEATURES = {
    # feature: (share of traffic, model, input tokens, share of input cached, output tokens)
    "chat": (5, "example-large", 6000, 0.8, 300),
    "search": (4, "example-small", 2500, 0.5, 80),
    "summaries": (1, "example-large", 9000, 0.0, 900),
}
RETRY_SHARE = 0.06
DUPLICATE_SHARE = 0.02


def month(requests: int = 9000, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    start = datetime(2026, 11, 1, tzinfo=UTC)
    records = []
    for number in range(requests):
        tenant = rng.choices(list(TENANTS), list(TENANTS.values()))[0]
        feature = rng.choices(list(FEATURES), [f[0] for f in FEATURES.values()])[0]
        _, model, size, cached_share, output = FEATURES[feature]
        when = start + timedelta(minutes=30 * 24 * 60 * number / requests)
        attempts = 1
        while rng.random() < RETRY_SHARE and attempts < 3:
            attempts += 1
        total = int(size * rng.uniform(0.6, 1.4))
        cached = int(total * cached_share)
        first_use = rng.random() < 0.1  # the cache is cold, so these tokens are written instead
        for attempt in range(1, attempts + 1):
            record = {
                "request_id": f"req-{number:05d}",
                "attempt": attempt,
                "time": (when + timedelta(seconds=20 * attempt)).isoformat(),
                "tenant": tenant,
                "feature": feature if rng.random() > 0.01 else None,
                "model": model,
                "input_tokens": total - cached if model == "example-small" else total,
                "cache_read_tokens": 0 if first_use else cached,
                "cache_write_tokens": cached if first_use else 0,
                "output_tokens": int(output * rng.uniform(0.5, 1.5)),
                "ok": attempt == attempts,
            }
            records.append(record)
            if rng.random() < DUPLICATE_SHARE:
                records.append(dict(record))
    return records
