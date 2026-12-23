# LLM evals and observability lab

Tools and measurements for running applications that use a language model: calibrating an LLM judge,
deciding whether a prompt change is a real improvement, tracing without leaking customer text,
attributing cost, and finding the exact prompt behind an answer.

| Project | Problem | Result |
| --- | --- | --- |
| [01-llm-judge-calibration](01-llm-judge-calibration) | A model that grades answers can favour a position over content | Agreement with the labels was 10% or 60%, depending only on the slot of the good answer. Grading one answer per request removed the effect |
| [02-eval-sample-size](02-eval-sample-size) | "Prompt B scored higher" is often noise | In simulation, one of two equal prompts "wins" 46% of the time with 100 cases. A paired test keeps false alarms below 2% |
| [03-golden-set-gate](03-golden-set-gate) | A gate on eval scores blocks harmless changes, because the model is noisy | An exact test over repeated runs blocked a dropped rule and let a rewording pass |
| [04-genai-tracing](04-genai-tracing) | Customer text reaches the tracing backend with content capture off | A failing tool leaks the customer's email with SDK defaults, and not with this tracer |
| [05-llm-cost-attribution](05-llm-cost-attribution) | One bill, many tenants and features | Cost per tenant and feature with budget alerts. Ignoring the cached token price overstates the synthetic bill by 59% |
| [06-structured-output-checker](06-structured-output-checker) | A model's JSON can be broken, cut off, or valid and wrong | A repair loop added no correct answers in 20 orders, and turned one visible error into an invisible one |
| [07-prompt-registry](07-prompt-registry) | A label such as "prompt v2" does not identify the text if v2 was edited since | The version id contains a content hash, so an old trace leads to the exact text, also after a rollback |

## Run it

You need [uv](https://docs.astral.sh/uv/). No model or API key is required.

```
uv sync
uv run python 01-llm-judge-calibration/demo.py    # every project has a demo.py
uv run pytest                                     # all tests
uv run python check_readme.py                     # demo output still matches the READMEs
```

The replies of the model were recorded and are stored in the repository. To try another model, start
any OpenAI-compatible server, set `LAB_CHAT_URL` and `LAB_CHAT_MODEL`, and add `--live` to the demo
in 01, 03, 04 or 06. It asks only for replies that are not saved yet.

## Layout

| Path | Content |
| --- | --- |
| `01-llm-judge-calibration/` to `07-prompt-registry/` | One project each: README, code, `demo.py`, tests and recorded data |
| `src/recorded_chat/` | Client that records model replies and replays them by a hash of the request |
| `check_readme.py` | Fails if a project README shows output that its demo no longer prints. Runs in CI |

Two projects build on others: 02 checks a comparison made in 01, and 07 produces version ids for the
`gen_ai.prompt.version` attribute that 04 sets on traces.

## Scope and limits

- All model results come from one 3B model (Ministral 3 3B in LM Studio) on small synthetic sets.
  They describe that model on this data and should not be read as general rates.
- The test data, tickets, orders and usage records are synthetic. The data and its labels were
  generated with a language model and not checked by independent annotators.
- Simulated results are marked as simulated in every README.
- The prices in 05 are example values.

## Licence

MIT
