# 05 LLM cost attribution

A calculator that turns token usage records into cost per tenant and per feature, with budget alerts.
The provider sends one bill, and the usage records are easy to misread: cached tokens have their own
price, providers count them differently, failed attempts cost money too, and log pipelines deliver
some records twice.

The prices in `prices.example.toml` are example values and not from any provider. The month of usage
is synthetic.

## Run it

```
uv run python 05-llm-cost-attribution/demo.py
uv run python 05-llm-cost-attribution/cost.py usage.jsonl prices.toml   # your own records
uv run pytest 05-llm-cost-attribution
```

`cost.py` exits 1 if a budget is spent and 2 if a model has no price. The record format is described
at the top of the file.

## Result

```text
By tenant
  acme              62.23
  birch             39.34
  cedar             25.58
By feature
  chat              70.23
  summaries         52.42
  search             3.42
  (no feature)       1.08
  total            127.15
```

The same records, with one common shortcut taken at a time:

```text
The same month with one shortcut taken
  no discount for cached tokens             202.18   +59.0%
  cached tokens billed on top of input      219.53   +72.7%
  only the last attempt of each request     119.95    -5.7%
  records delivered twice, counted twice    129.22    +1.6%
```

The sizes depend on the synthetic traffic: a chat feature with 80% cached input, 6% retries and 2%
duplicates. With other traffic a different shortcut may matter most.

## Budget alerts

```text
Budget alerts, on the day they would have fired
  2026-11-15 feature summaries: 80% of the 30 budget used
  2026-11-18 feature summaries: 100% of the 30 budget used
  2026-11-24 tenant acme: 80% of the 60 budget used
```

Each level fires once, at the record that crosses it. The demo also prints a forecast from the first
week. It is close to the final figures because the synthetic traffic is steady.

## How it works

- The meaning of "input tokens" is set per model. OpenAI counts cached tokens inside `input_tokens`,
  Anthropic reports them next to it. The wrong rule bills cached tokens twice or not at all. If a
  record has more cached than input tokens under the "inside" rule, the code stops and names the
  setting to change.
- Every attempt is billed. Records are unique by request id and attempt, so a retry counts and a
  record delivered twice does not.
- Missing tenants and features get their own row. A model without a price is reported and never
  billed as zero.
- Money is `Decimal`. A test checks that tenant and feature sums equal the total exactly.

## Limits

- One price per model for the whole period. Price changes, batch discounts and the different cache
  lifetimes some providers charge for are not modelled.
- The usage records are taken as correct. Compare the total with the invoice before charging anyone.
- A request that failed without a usage record cannot be counted.
- Alerts are computed when the program runs. It does not limit live traffic.

## Sources

- OpenAI, [Prompt caching](https://developers.openai.com/api/docs/guides/prompt-caching): cached
  and cache write tokens are part of `input_tokens`.
- Anthropic, [Prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching):
  `input_tokens` leaves out cache reads and writes.
- OpenTelemetry GenAI conventions v0.1.0,
  [inference spans](https://github.com/open-telemetry/semantic-conventions-genai/blob/v0.1.0/docs/gen-ai/client-inference.md):
  cached tokens should be included in `gen_ai.usage.input_tokens`.
