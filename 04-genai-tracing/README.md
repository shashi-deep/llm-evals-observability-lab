# 04 GenAI tracing without leaking the conversation

OpenTelemetry tracing for an LLM agent that keeps customer text out of the exported spans. With the
SDK defaults, text can reach the tracing backend even when content capture is turned off, because
error messages are copied into the span. The attribute names also change between releases of the
GenAI conventions, so every span is checked against the published attribute lists.

## Run it

```
uv run python 04-genai-tracing/demo.py          # replays saved model replies
uv run python 04-genai-tracing/demo.py --live   # uses your own local model for missing replies
uv run pytest 04-genai-tracing
```

The agent has one tool, `find_order`. The customers and orders are invented. The model replies come
from Ministral 3 3B in LM Studio.

```text
Two runs of the agent. The second customer has no order, so the tool raises.

  invoke_agent order-helper         278 in, 42 out
    chat lab-chat                   119 in, 13 out, tool_calls
    execute_tool find_order
    chat lab-chat                   159 in, 29 out, stop
  invoke_agent order-helper         265 in, 41 out
    chat lab-chat                   120 in, 14 out, tool_calls
    execute_tool find_order         error.type=LookupError
    chat lab-chat                   145 in, 27 out, stop
```

## The leak

The tool raises `LookupError("no order for tomas@example.com")`. Quoting the input in an error is
common. The Python SDK's `start_as_current_span` copies that message into the span status, the
exception event and the stack trace, whatever the content setting says.

```text
How often does '@example.com' appear in the exported spans?
  one failing tool, SDK default:       3
  all 8 spans, content off (default): 0
  all 8 spans, OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=SPAN_ONLY: 14
```

`AgentTracer._span` turns the SDK's exception recording off, sets `error.type` to the exception
class, and copies the message only when content is allowed. The failure stays visible.

The agent span carries the sum of its model calls, so adding up input tokens over every span counts
them twice: 1086 instead of 543. The conventions warn about this.

## How it works

- `tracing.py` creates the three spans: `invoke_agent`, `chat` and `execute_tool`. The demo exports
  JSON lines and the tests use the in-memory exporter. An OTLP exporter plugs in the same way.
- Content is off unless `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` is `SPAN_ONLY` or
  `SPAN_AND_EVENT`. Unknown values count as off, as the conventions ask.
- `check.py` compares each span with `semconv.json`: names, kinds, types, required attributes, and
  attributes the span type does not define. `fetch_semconv.py` rebuilds that file from the docs.
- `gen_ai.prompt.name` and `gen_ai.prompt.version` are set, so a trace can point to an exact
  prompt. See [07-prompt-registry](../07-prompt-registry).

## Status of the conventions (checked 23 December 2026)

- They moved out of the main repository into
  [semantic-conventions-genai](https://github.com/open-telemetry/semantic-conventions-genai). The
  first release there is
  [v0.1.0](https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0), from
  21 November 2026. Everything is still marked "Development", so names can change again.
- v0.1.0 renamed attributes that dashboards rely on. For example,
  `gen_ai.usage.cache_creation.input_tokens` is now `gen_ai.usage.cache_write.input_tokens`, and
  the `gen_ai.client.token.usage` metric was replaced.
- It also requires messages to be structured values instead of JSON strings. The Python SDK 1.46
  used here accepts nested values on spans.

## Limits

- Spans only. The metrics and the exception log events from the conventions are not implemented.
- `lm_studio` is a custom value for `gen_ai.provider.name`. The list has no entry for LM Studio.
- With content off, names are still exported: tool names, the conversation id and the exception
  class.
- Logs and HTTP client spans can leak text too. Only the spans created here are covered.

## Sources

- [Inference](https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/client-inference.md),
  [agent](https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/gen-ai-agent-spans.md) and
  [tool](https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/execute-tool.md) spans
- [Content capture configuration](https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/gen-ai-spans.md#content-capture-configuration)
