"""Rebuild semconv.json from the tagged GenAI semantic conventions docs (needs the network)."""

import json
import re
import urllib.request
from pathlib import Path

TAG = "v0.1.0"
REPO = "open-telemetry/semantic-conventions-genai"
DOCS = f"https://raw.githubusercontent.com/{REPO}/{TAG}/docs/gen-ai"
SPANS = {
    "gen_ai.invoke_agent.internal": "gen-ai-agent-spans.md",
    "gen_ai.client.inference": "client-inference.md",
    "gen_ai.execute_tool": "execute-tool.md",
}
ROW = re.compile(r"^\| \[`([^`]+)`\].*?\| `([^`]+)`[^|]* \| ([a-z\[\]]+) \|", re.MULTILINE)


def attributes(page: str, span_type: str) -> dict[str, dict]:
    marker = f'select(.type == "{span_type}")'
    section = page.split(marker, 1)[1].split("\n---\n", 1)[0].split("**[1]", 1)[0]
    return {key: {"level": level, "type": kind} for key, level, kind in ROW.findall(section)}


def main() -> None:
    found = {}
    for span_type, name in SPANS.items():
        with urllib.request.urlopen(f"{DOCS}/{name}", timeout=30) as response:
            found[span_type] = attributes(response.read().decode("utf-8"), span_type)
    out = {"source": f"https://github.com/{REPO}/tree/{TAG}/docs/gen-ai", "spans": found}
    path = Path(__file__).parent / "semconv.json"
    path.write_text(json.dumps(out, indent=1) + "\n", "utf-8", newline="\n")
    print({span: len(keys) for span, keys in found.items()})


if __name__ == "__main__":
    main()
