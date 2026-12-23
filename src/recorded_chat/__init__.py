"""Call a local chat model, save each reply, and replay it later without a model.

    chat = RecordedChat("replies.jsonl", live="--live" in sys.argv)
    reply = chat([{"role": "user", "content": "hi"}], temperature=0)

Replies are keyed by a hash of the whole request, so changing a prompt, a seed or a token limit
asks for a new recording instead of silently replaying an old one. `live` only fills the gaps.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from pathlib import Path

URL = os.environ.get("LAB_CHAT_URL", "http://127.0.0.1:1234/v1")
MODEL = os.environ.get("LAB_CHAT_MODEL", "lab-chat")


class NotRecorded(LookupError):
    pass


class RecordedChat:
    def __init__(self, path: str | Path, live: bool = False):
        self.path = Path(path)
        self.live = live
        self.replies: dict[str, dict] = {}
        if self.path.exists():
            for line in self.path.read_text("utf-8").splitlines():
                entry = json.loads(line)
                self.replies[entry["key"]] = entry["reply"]

    def __call__(self, messages: list[dict], **options) -> dict:
        """Return the reply as {content, tool_calls, finish_reason, usage, id, model}."""
        body = {"model": MODEL, "messages": messages, **options}
        key = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:20]
        if key not in self.replies:
            if not self.live:
                raise NotRecorded(
                    f"no saved reply for this request in {self.path.name}; use --live"
                )
            self.replies[key] = self._ask(body)
            with self.path.open("a", encoding="utf-8", newline="\n") as file:
                file.write(json.dumps({"key": key, "reply": self.replies[key]}) + "\n")
        return self.replies[key]

    def _ask(self, body: dict) -> dict:
        request = urllib.request.Request(
            f"{URL}/chat/completions",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request, timeout=180) as response:
            answer = json.load(response)
        choice = answer["choices"][0]
        return {
            "id": answer["id"],
            "model": answer["model"],
            "content": choice["message"].get("content") or "",
            "tool_calls": choice["message"].get("tool_calls") or [],
            "finish_reason": choice["finish_reason"],
            "usage": answer["usage"],
        }
