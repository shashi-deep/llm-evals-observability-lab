"""Fail if a README shows output that its demo does not print.

uv run python check_readme.py [folder ...]

Every ```text block in a project README must appear word for word in the output of its demo.py.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent


def check(folder: Path) -> list[str]:
    demo = subprocess.run(
        [sys.executable, "demo.py"], cwd=folder, capture_output=True, text=True, encoding="utf-8"
    )
    if demo.returncode:
        return [f"{folder.name}: demo.py failed\n{demo.stderr}"]
    readme = (folder / "README.md").read_text("utf-8")
    blocks = re.findall(r"^```text\n(.*?)^```", readme, re.DOTALL | re.MULTILINE)
    if not blocks:
        return [f"{folder.name}: README has no ```text block"]
    return [
        f"{folder.name}: demo.py does not print this any more:\n{block}"
        for block in blocks
        if block not in demo.stdout
    ]


def main() -> int:
    folders = [Path(name) for name in sys.argv[1:]] or sorted(ROOT.glob("[0-9][0-9]-*"))
    problems = [problem for folder in folders for problem in check(folder)]
    print("\n".join(problems) or f"README output matches the demo in {len(folders)} project(s)")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
