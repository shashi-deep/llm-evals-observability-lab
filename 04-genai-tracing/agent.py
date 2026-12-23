"""A support agent with one tool, traced. The customers and orders are invented."""

from __future__ import annotations

import json

from tracing import AgentTracer

ORDERS = {"mira@example.com": {"order": "A-1007", "status": "shipped", "arrives": "Friday"}}
PROMPT = (
    "You help customers of a small shop. Use find_order to look up an order by email. "
    "If the tool reports an error, say that you could not find the order. Answer in one sentence."
)
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "find_order",
            "description": "Find the latest order for a customer email address.",
            "parameters": {
                "type": "object",
                "properties": {"email": {"type": "string"}},
                "required": ["email"],
            },
        },
    }
]
OPTIONS = {"temperature": 0, "seed": 0, "max_tokens": 120}


def find_order(email: str) -> dict:
    if email not in ORDERS:
        raise LookupError(f"no order for {email}")  # quoting the input is common, and it leaks
    return ORDERS[email]


HANDLERS = {"find_order": find_order}


def call_tool(tracer: AgentTracer, call: dict) -> str:
    name, arguments = call["function"]["name"], json.loads(call["function"]["arguments"])
    try:
        with tracer.tool(name, call["id"], arguments) as span:
            if name not in HANDLERS:
                raise LookupError(f"no tool called {name}")
            result = HANDLERS[name](**arguments)
            tracer.tool_done(span, result)
            return json.dumps(result)
    except LookupError as error:
        return f"error: {error}"


def answer(chat, tracer: AgentTracer, question: str, max_turns: int = 4) -> str:
    messages: list[dict] = [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": question},
    ]
    tokens = {"input_tokens": 0, "output_tokens": 0}
    with tracer.run(question) as run:
        for _ in range(max_turns):
            with tracer.chat(messages, OPTIONS, "order-helper", "1") as span:
                reply = chat(messages, tools=TOOLS, **OPTIONS)
                tracer.chat_done(span, reply)
            tokens["input_tokens"] += reply["usage"]["prompt_tokens"]
            tokens["output_tokens"] += reply["usage"]["completion_tokens"]
            run.set_attributes({f"gen_ai.usage.{name}": count for name, count in tokens.items()})
            if not reply["tool_calls"]:
                return reply["content"]
            messages.append(
                {
                    "role": "assistant",
                    "content": reply["content"],
                    "tool_calls": reply["tool_calls"],
                }
            )
            for call in reply["tool_calls"]:
                messages.append(
                    {"role": "tool", "tool_call_id": call["id"], "content": call_tool(tracer, call)}
                )
    return "Sorry, I could not finish that."
