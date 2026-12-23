# 06 Structured output checker

A checker that sorts a model's JSON answers by what is wrong with them, and a measurement of what a
repair loop changes. An answer can be broken, cut off at the token limit, or valid JSON with a wrong
number in it. The usual remedy is to send the error back and ask again. In this measurement the loop
added no correct answers.

## Run it

```
uv run python 06-structured-output-checker/demo.py          # replays saved replies
uv run python 06-structured-output-checker/demo.py --live   # asks your own model for missing ones
uv run pytest 06-structured-output-checker
```

## Result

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

"Wrong value" is the most serious row. The JSON is valid, the shape is right and the total adds up,
so the program cannot notice the error. The loop moved one more answer into that row.

```text
What happened to each bad answer in the repair loop (15 extra calls)
  1 x not json -> totals disagree -> truncated
  2 x totals disagree -> totals disagree -> totals disagree
  1 x totals disagree -> totals disagree -> truncated
  1 x totals disagree -> wrong value
  2 x truncated -> totals disagree -> not json
  1 x truncated -> totals disagree -> truncated
```

Raising the token limit did cure truncation: all three cut-off answers came back complete. They then
failed the totals check, and sending that error back made the answers worse. The model put
calculations and comments into the JSON, and in one reply it stated that it had adjusted the total to
match.

## A strict schema that was not enforced

```text
Replies wrapped in a ```json fence, which an enforced schema cannot produce
  no schema sent:                 20
  schema sent, date uses \d:      20
  schema sent, date uses [0-9]:   0
```

LM Studio 0.4.2 (llama.cpp engine 2.14.0) accepted a strict schema with `^\d{4}-\d{2}-\d{2}$` and
enforced none of it, without an error. With `[0-9]` instead of `\d` the schema was enforced. It is
worth testing once that a server applies the schema it receives. Enforcement fixes the shape. It
cannot fix a wrong number or an answer that is too long.

## How it works

- `inspect` finds what can be seen without the right answer: cut off, not JSON, wrong shape
  (`jsonschema`), or items that do not add up to the total stated in the email.
- `classify` then compares with the known answer, to split "correct" from "wrong value".
- `repair` tries twice at most. A cut-off answer gets four times the token limit. Every other
  problem is sent back with the exact error.
- Code fences are removed before parsing. All 20 first answers had one.

## Limits

- 20 orders and one 3B model. A larger model may repair its own mistakes better.
- The emails come from one template, and the difficulties are simple: "half a dozen", a cancelled
  line, many lines.
- "Wrong value" is strict. `water bottle (dozen)` instead of `water bottle` counts as wrong.
- The totals check is possible because orders have a total. Other data needs a rule of its own.

## Sources

- LM Studio, [Structured output](https://lmstudio.ai/docs/developer/openai-compat/structured-output)
- JSON Schema 2020-12,
  [section 6.4](https://json-schema.org/draft/2020-12/json-schema-core#section-6.4): authors should
  limit themselves to a short list of regex tokens. `[0-9]` is on it and `\d` is not.
