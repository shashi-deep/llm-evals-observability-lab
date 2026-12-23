"""Check exported spans against the attribute lists of the conventions (semconv.json)."""

from __future__ import annotations

import json
from pathlib import Path

SPEC = json.loads((Path(__file__).parent / "semconv.json").read_text("utf-8"))["spans"]
SPAN_TYPES = {
    "invoke_agent": ("gen_ai.invoke_agent.internal", "gen_ai.agent.name", "INTERNAL"),
    "chat": ("gen_ai.client.inference", "gen_ai.request.model", "CLIENT"),
    "execute_tool": ("gen_ai.execute_tool", "gen_ai.tool.name", "INTERNAL"),
}
PYTHON_TYPES = {
    "string": str,
    "int": int,
    "double": (int, float),
    "boolean": bool,
    "string[]": (list, tuple),
    "any": object,
}


def problems(span: dict) -> list[str]:
    """`span` is one exported span as JSON. Returns what does not match the conventions."""
    attributes = span["attributes"]
    operation = attributes.get("gen_ai.operation.name")
    if operation not in SPAN_TYPES:
        return [f"{span['name']}: unknown gen_ai.operation.name {operation!r}"]
    span_type, subject, kind = SPAN_TYPES[operation]
    spec = SPEC[span_type]
    found = []
    if span["name"] != f"{operation} {attributes.get(subject)}":
        found.append(f"name should be '{operation} {{{subject}}}'")
    if span["kind"] != f"SpanKind.{kind}":
        found.append(f"kind should be {kind}")
    for key, value in attributes.items():
        if key not in spec:
            found.append(f"{key} is not defined for {span_type}")
        elif not isinstance(value, PYTHON_TYPES[spec[key]["type"]]):
            found.append(f"{key} should be {spec[key]['type']}")
    found += [
        f"{key} is required"
        for key, rule in spec.items()
        if rule["level"] == "Required" and key not in attributes
    ]
    if span["status"]["status_code"] == "ERROR" and "error.type" not in attributes:
        found.append("error.type is required on a failed span")
    return [f"{span['name']}: {text}" for text in found]
