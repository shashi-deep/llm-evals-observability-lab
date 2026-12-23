"""Run one prompt over the golden set several times and record which runs passed."""

from __future__ import annotations

import json
import re
import zlib
from pathlib import Path

HERE = Path(__file__).parent


def load_cases() -> list[dict]:
    lines = (HERE / "data" / "golden.jsonl").read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines]


def label(text: str) -> str | None:
    found = re.search(r"\bP[123]\b", text)
    return found[0] if found else None


def run_prompt(chat, prompt: str, runs: int, shared_seed: bool = False) -> dict[str, list[bool]]:
    """Give every case and run its own seed.

    With one seed per run, the sampler draws the same random numbers for every case, so the cases
    of a run go wrong together. `shared_seed` does that on purpose, to show the damage.
    """
    system = (HERE / "prompts" / f"{prompt}.txt").read_text("utf-8")
    results = {}
    for case in load_cases():
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": case["text"]},
        ]
        offset = 0 if shared_seed else zlib.crc32(case["id"].encode()) % 100_000 * 100
        replies = [
            chat(messages, temperature=0.7, seed=offset + run, max_tokens=6) for run in range(runs)
        ]
        results[case["id"]] = [label(reply["content"]) == case["expected"] for reply in replies]
    return results
