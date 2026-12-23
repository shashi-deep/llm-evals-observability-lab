# LLM evals and observability lab

Seven small projects on measuring and watching systems that use a language model: is the judge fair,
is the new prompt really better, what did it cost, and which prompt produced that answer.

Each folder solves one problem with a few hundred lines of Python, a demo and tests. Where a model
is involved, its replies were recorded from a small local model (Ministral 3 3B in LM Studio), so
everything replays without a model or an API key.

| Project | Problem | Result from a run |
| --- | --- | --- |
| [01-llm-judge-calibration](01-llm-judge-calibration) | A model that grades answers may have habits instead of judgement | Same judge, same 48 pairs: 10% or 60% agreement with the labels, depending on which slot the good answer was in. Grading one answer at a time: 85% |
| [02-eval-sample-size](02-eval-sample-size) | "Prompt B scored higher" is often luck | Simulated, two equal prompts, 100 cases: B "wins" 46% of the time. With McNemar's test: 1.7% |
| [03-golden-set-gate](03-golden-set-gate) | A gate on eval scores blocks harmless changes, because the model is noisy | Local model, same prompt twice: "block if the score is lower" fires 40% of the time, this gate 0%. A dropped rule was blocked (79.5% to 74.0%) with the flipped cases listed |
| [04-genai-tracing](04-genai-tracing) | Customer text reaches the tracing backend with content capture off | A failing tool wrote the customer's email into its span 3 times with SDK defaults, and 0 times here |
| [05-llm-cost-attribution](05-llm-cost-attribution) | One bill, many tenants and features | Synthetic month, example prices: ignoring the cached token price overstates the bill by 59% |
| [06-structured-output-checker](06-structured-output-checker) | A model's JSON can be broken, cut off, or valid and wrong | Local model, 20 orders: 10 correct on the first try and still 10 after 15 repair calls. One visible error became an invisible one |
| [07-prompt-registry](07-prompt-registry) | "It came from prompt v2" means little if v2 was edited since | An id from an old trace returns the exact text, also after a rollback |

## Run it

You need [uv](https://docs.astral.sh/uv/).

```
uv sync
uv run python 01-llm-judge-calibration/demo.py    # every project has a demo.py
uv run pytest                                     # all tests
uv run python check_readme.py                     # demo output still matches the READMEs
```

`check_readme.py` runs in CI. It fails if a project README shows output that its demo no longer
prints.

To try your own model, start any OpenAI-compatible server, set `LAB_CHAT_URL` and `LAB_CHAT_MODEL`,
and add `--live` to the demo in 01, 03, 04 or 06. It asks only for replies that are not saved yet.

## What to keep in mind

- The test data, tickets, orders and usage records are invented. The data and its labels were written
  with Claude, not by independent annotators.
- One small model was measured. The numbers describe that model on this data. The methods carry
  over, the numbers do not.
- Simulated results are called simulated in every README.

The projects fit together: 07 creates the prompt ids that 04 puts on traces, and 02 checks a
comparison made in 01.
