# 06 Structured output checker

You ask a model for JSON and parse the answer. It can be broken, cut off at the token limit, or
valid JSON with a wrong number in it. The usual answer is a repair loop: send the error back and
ask again. This project counts each kind of failure with a real local model, and checks what the
loop really fixes. Here it fixed nothing.

## Run it

```
uv run python 06-structured-output-checker/demo.py          # replays saved replies
uv run python 06-structured-output-checker/demo.py --live   # asks your own model for missing ones
uv run pytest 06-structured-output-checker
```

## What a real model did

The model is Ministral 3 3B in LM Studio at temperature 0. It reads 20 generated order emails, 16
short ones and 4 with 14 lines. The right answer is known, because each email is generated from it.

```text
                         first try     after repair  schema enforced
correct                         10               10               11
wrong value                      2                3                2
totals disagree                  4                2                3
wrong shape                      0                0                0
not json                         1                2                0
truncated                        3                3                4
```

"Wrong value" is the dangerous row. The JSON is valid, the shape is right and the total adds up, so
nothing in the program can notice. The loop made that row bigger.

```text
What happened to each bad answer in the repair loop (15 extra calls)
  1 x not json -> totals disagree -> truncated
  2 x totals disagree -> totals disagree -> totals disagree
  1 x totals disagree -> totals disagree -> truncated
  1 x totals disagree -> wrong value
  2 x truncated -> totals disagree -> not json
  1 x truncated -> totals disagree -> truncated
```

Raising the token limit did cure truncation: all three cut-off answers came back complete. They
then failed the totals check, and arguing with the model about it made things worse. It put
calculations and comments into the JSON, and once wrote that it had adjusted the total to match.

## An enforced schema that was not enforced

```text
Replies wrapped in a ```json fence, which an enforced schema cannot produce
  no schema sent:                 20
  schema sent, date uses \d:      20
  schema sent, date uses [0-9]:   0
```

LM Studio 0.4.2 (llama.cpp engine 2.14.0) accepted a strict schema with `^\d{4}-\d{2}-\d{2}$` and
enforced none of it, without an error. With `[0-9]` instead of `\d` it worked. So test once that
your server really applies the schema you send. Enforcement fixes the shape. It cannot fix a wrong
number or an answer that is too long.

## How it works

- `inspect` finds what can be seen without the right answer: cut off, not JSON, wrong shape
  (`jsonschema`), or items that do not add up to the total stated in the email.
- `classify` then compares with the known answer, to split "correct" from "wrong value".
- `repair` tries twice at most. A cut-off answer gets four times the token limit. Every other
  problem is sent back with the exact error.
- Code fences are removed before parsing. All 20 first answers had one.

If the higher token limit is taken out of the loop, a test fails.

## Limits

- 20 orders and one 3B model. A larger model may well repair its own mistakes. Measure yours.
- The emails come from one template, and the traps are simple: "half a dozen", a cancelled line,
  many lines.
- "Wrong value" is strict. `water bottle (dozen)` instead of `water bottle` counts as wrong.
- The totals check exists only because orders have a total. Look for a similar rule in your data.

## Sources

- LM Studio, [Structured output](https://lmstudio.ai/docs/developer/openai-compat/structured-output)
- JSON Schema 2020-12,
  [section 6.4](https://json-schema.org/draft/2020-12/json-schema-core#section-6.4): authors should
  limit themselves to a short list of regex tokens. `[0-9]` is on it and `\d` is not.
