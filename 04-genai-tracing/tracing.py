"""OpenTelemetry spans for an agent run, using the GenAI semantic conventions v0.1.0.

Three spans: `invoke_agent` for the run, `chat` for each model call, `execute_tool` for each tool.
Message content is left out unless OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT asks for it.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, field

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor, SpanExporter
from opentelemetry.trace import Span, SpanKind, StatusCode, Tracer

CAPTURE_SETTING = "OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT"


def content_on_spans() -> bool:
    """Any unknown value means NO_CONTENT, as the conventions ask."""
    return os.environ.get(CAPTURE_SETTING, "").strip().upper() in ("SPAN_ONLY", "SPAN_AND_EVENT")


def make_tracer(exporter: SpanExporter) -> Tracer:
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return provider.get_tracer("genai-tracing-demo")


def file_exporter(stream) -> ConsoleSpanExporter:
    """One JSON object per line. Swap in an OTLP exporter to send the spans to a backend."""
    return ConsoleSpanExporter(out=stream, formatter=lambda span: span.to_json(indent=None) + "\n")


@dataclass
class AgentTracer:
    tracer: Tracer
    agent: str
    model: str
    provider_name: str
    server: tuple[str, int]
    conversation_id: str
    with_content: bool = field(default_factory=content_on_spans)

    @contextmanager
    def _span(self, name: str, kind: SpanKind, attributes: dict):
        """Like start_as_current_span, but a failure does not copy the exception text.

        The SDK default stores the message and the stack trace, and those often quote user data.
        """
        attributes["gen_ai.conversation.id"] = self.conversation_id
        with self.tracer.start_as_current_span(
            name,
            kind=kind,
            attributes=attributes,
            record_exception=False,
            set_status_on_exception=False,
        ) as span:
            try:
                yield span
            except Exception as error:
                span.set_attribute("error.type", type(error).__qualname__)
                span.set_status(StatusCode.ERROR, str(error) if self.with_content else None)
                raise

    def _content(self, span: Span, key: str, value) -> None:
        if self.with_content:
            span.set_attribute(key, value)

    @contextmanager
    def run(self, question: str):
        attributes = {
            "gen_ai.operation.name": "invoke_agent",
            "gen_ai.agent.name": self.agent,
            "gen_ai.request.model": self.model,
        }
        with self._span(f"invoke_agent {self.agent}", SpanKind.INTERNAL, attributes) as span:
            question_message = {"role": "user", "content": question}
            self._content(span, "gen_ai.input.messages", [as_parts(question_message)])
            yield span

    @contextmanager
    def chat(self, messages: list[dict], options: dict, prompt_name: str, prompt_version: str):
        """`options` holds the request settings. The caller passes the reply to `chat_done`."""
        attributes = {
            "gen_ai.operation.name": "chat",
            "gen_ai.provider.name": self.provider_name,
            "gen_ai.request.model": self.model,
            "gen_ai.prompt.name": prompt_name,
            "gen_ai.prompt.version": prompt_version,
            "server.address": self.server[0],
            "server.port": self.server[1],
        }
        for name in ("temperature", "seed", "max_tokens"):
            if name in options:
                attributes[f"gen_ai.request.{name}"] = options[name]
        with self._span(f"chat {self.model}", SpanKind.CLIENT, attributes) as span:
            system = [m["content"] for m in messages if m["role"] == "system"]
            history = [as_parts(m) for m in messages if m["role"] != "system"]
            instructions = [{"type": "text", "content": text} for text in system]
            self._content(span, "gen_ai.system_instructions", instructions)
            self._content(span, "gen_ai.input.messages", history)
            yield span

    def chat_done(self, span: Span, reply: dict) -> None:
        span.set_attributes(
            {
                "gen_ai.response.id": reply["id"],
                "gen_ai.response.model": reply["model"],
                "gen_ai.response.finish_reasons": [reply["finish_reason"]],
                "gen_ai.usage.input_tokens": reply["usage"]["prompt_tokens"],
                "gen_ai.usage.output_tokens": reply["usage"]["completion_tokens"],
            }
        )
        message = {"role": "assistant", **reply}
        self._content(span, "gen_ai.output.messages", [as_parts(message)])

    @contextmanager
    def tool(self, name: str, call_id: str, arguments: dict):
        attributes = {
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": name,
            "gen_ai.tool.type": "function",
            "gen_ai.tool.call.id": call_id,
            "gen_ai.agent.name": self.agent,
        }
        with self._span(f"execute_tool {name}", SpanKind.INTERNAL, attributes) as span:
            self._content(span, "gen_ai.tool.call.arguments", arguments)
            yield span

    def tool_done(self, span: Span, result: dict) -> None:
        self._content(span, "gen_ai.tool.call.result", result)


def as_parts(message: dict) -> dict:
    """Turn a chat-completions message into the role and parts shape the conventions define."""
    if message["role"] == "tool":
        part = {
            "type": "tool_call_response",
            "id": message["tool_call_id"],
            "response": message["content"],
        }
        return {"role": "tool", "parts": [part]}
    parts = [{"type": "text", "content": message["content"]}] if message.get("content") else []
    for call in message.get("tool_calls") or []:
        function = call["function"]
        parts.append(
            {
                "type": "tool_call",
                "id": call["id"],
                "name": function["name"],
                "arguments": json.loads(function["arguments"]),
            }
        )
    return {"role": message["role"], "parts": parts}
