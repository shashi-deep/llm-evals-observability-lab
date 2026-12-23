"""A prompt registry in a folder: hashed versions, diffs, gradual rollout, rollback.

python registry.py STORE publish  NAME FILE        save a version, print its id
python registry.py STORE rollout  NAME ID PERCENT  give it to a share of users (100 = everyone)
python registry.py STORE rollback NAME             undo the last rollout
python registry.py STORE diff     NAME ID ID
python registry.py STORE show     NAME ID          the exact text behind an id from a trace
python registry.py STORE log      NAME
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from string import Template


class RegistryError(Exception):
    pass


@dataclass(frozen=True)
class Prompt:
    name: str
    version: str  # "2-1f0c6d2a9b3e": a readable number and the start of the content hash
    template: str
    settings: dict

    def render(self, **values: str) -> str:
        return Template(self.template).substitute(values)

    def trace_attributes(self) -> dict[str, str]:
        """Standard OpenTelemetry GenAI attributes. The version alone pins the text."""
        return {"gen_ai.prompt.name": self.name, "gen_ai.prompt.version": self.version}


def content_hash(template: str, settings: dict) -> str:
    body = json.dumps({"settings": settings, "template": template}, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()[:12]


class Registry:
    def __init__(self, folder: str | Path):
        self.folder = Path(folder)

    # --- versions: written once, never changed ---

    def publish(self, name: str, template: str, settings: dict | None = None) -> str:
        """Save a version. Publishing the same content again returns the version it already has."""
        settings = settings or {}
        template = template.replace("\r\n", "\n")  # Git may check files out with either ending
        digest = content_hash(template, settings)
        versions = self.versions(name)
        for version in versions:
            if version.endswith(f"-{digest}"):
                return version
        number = int(versions[-1].split("-")[0]) + 1 if versions else 1
        version = f"{number}-{digest}"
        path = self.folder / name / f"{version}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps({"template": template, "settings": settings}, indent=2)
        with path.open("x", encoding="utf-8", newline="\n") as file:  # "x" refuses to overwrite
            file.write(text + "\n")
        return version

    def versions(self, name: str) -> list[str]:
        found = [path.stem for path in (self.folder / name).glob("*-*.json")]
        return sorted(found, key=lambda version: int(version.split("-")[0]))

    def get(self, name: str, version: str) -> Prompt:
        path = self.folder / name / f"{version}.json"
        if version not in self.versions(name):
            raise RegistryError(f"{name} has no version {version}")
        saved = json.loads(path.read_text("utf-8"))
        if content_hash(saved["template"], saved["settings"]) != version.split("-")[1]:
            raise RegistryError(f"{path.name} was edited after it was published")
        return Prompt(name, version, saved["template"], saved["settings"])

    def diff(self, name: str, old: str, new: str) -> str:
        def lines(version: str) -> list[str]:
            prompt = self.get(name, version)
            settings = [f"{key} = {value}" for key, value in sorted(prompt.settings.items())]
            return settings + prompt.template.split("\n")  # keeps a final newline visible

        return "\n".join(difflib.unified_diff(lines(old), lines(new), old, new, "", "", 1, ""))

    # --- rollout: an append-only log, and the state you get by replaying it ---

    def log(self, name: str) -> list[dict]:
        path = self.folder / name / "log.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text("utf-8").splitlines()]

    def _append(self, name: str, **event) -> None:
        event["at"] = datetime.now(UTC).isoformat(timespec="seconds")
        with (self.folder / name / "log.jsonl").open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(event) + "\n")

    def state(self, name: str) -> tuple[list[str], tuple[str, float] | None]:
        """Return (versions that were live for everyone, newest last; current canary or None)."""
        live: list[str] = []
        canary = None
        for event in self.log(name):
            if event["action"] == "rollout" and event["percent"] < 100:
                canary = (event["version"], event["percent"])
            elif event["action"] == "rollout":
                if event["version"] not in live[-1:]:
                    live.append(event["version"])
                canary = None
            elif canary:
                canary = None
            else:
                live.pop()
        return live, canary

    def rollout(self, name: str, version: str, percent: float) -> None:
        self.get(name, version)
        live, _ = self.state(name)
        if not 0 < percent <= 100:
            raise RegistryError("percent must be above 0 and at most 100")
        if not live and percent < 100:
            raise RegistryError(f"{name} has no live version yet, so start with 100 percent")
        self._append(name, action="rollout", version=version, percent=percent)

    def rollback(self, name: str) -> str:
        """Drop the canary, or if there is none, go back to the version that was live before."""
        live, canary = self.state(name)
        if not canary and len(live) < 2:
            raise RegistryError(f"{name} has nothing to roll back to")
        self._append(name, action="rollback")
        return self.state(name)[0][-1]

    def resolve(self, name: str, user: str) -> Prompt:
        """The prompt this user gets now. The same user keeps the same answer as percent grows."""
        live, canary = self.state(name)
        if not live:
            raise RegistryError(f"{name} has no live version")
        if canary and bucket(canary[0], user) < canary[1]:
            return self.get(name, canary[0])
        return self.get(name, live[-1])


def bucket(version: str, user: str) -> float:
    """A stable number from 0 to 99.99. It depends on the version, so canaries hit new users."""
    digest = hashlib.sha256(f"{version}/{user}".encode()).digest()
    return int.from_bytes(digest[:8], "big") % 10_000 / 100


def main() -> int:
    parser = argparse.ArgumentParser(usage=__doc__)
    parser.add_argument("store")
    parser.add_argument("action", choices=["publish", "rollout", "rollback", "diff", "show", "log"])
    parser.add_argument("name")
    parser.add_argument("rest", nargs="*")
    args = parser.parse_args()
    registry = Registry(args.store)
    try:
        if args.action == "publish":
            print(registry.publish(args.name, Path(args.rest[0]).read_text("utf-8")))
        elif args.action == "rollout":
            registry.rollout(args.name, args.rest[0], float(args.rest[1]))
        elif args.action == "rollback":
            print(f"live again: {registry.rollback(args.name)}")
        elif args.action == "diff":
            print(registry.diff(args.name, *args.rest))
        elif args.action == "show":
            print(registry.get(args.name, args.rest[0]).template)
        else:
            print("\n".join(json.dumps(event) for event in registry.log(args.name)))
    except RegistryError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
