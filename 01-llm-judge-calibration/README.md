# 01 LLM judge calibration

Teams use one model to grade another and report the score. If the judge has a habit, such as
preferring whichever answer is shown second, the score measures the habit. This project tests a
judge against labels before you trust it, and shows a cheap change that fixed the worst habit here.

## Run it

```
uv run python 01-llm-judge-calibration/demo.py          # replays saved replies, about a second
uv run python 01-llm-judge-calibration/demo.py --live   # asks your own model for missing replies
uv run pytest 01-llm-judge-calibration
```

## What a real model did

The judge is Ministral 3 3B in LM Studio, temperature 0. There are 48 question and answer pairs. In
32 of them one answer has a factual error. In the other 16 both answers say the same thing, one of
them padded with words.

```text
Both answers in one request, plain prompt
  winner in slot A: agreement 10%, kappa 0.03
  winner in slot B: agreement 60%, kappa 0.10
  swapping the slots changed 43 of 48 verdicts; it stuck to A 0 times, to B 27 (p=1.5e-08)
  same content, one padded: picked long 12, short 10, tie 10
  verdicts that survive the swap: 5, of which 5 are right
```

The same judge on the same pairs agrees with the labels 10% or 60% of the time, depending only on
which slot the good answer is in. A test that always put the good answer second would have looked
acceptable. The padded pairs show no clear length bias, but with position this strong they could
hide a small one.

A stricter prompt helped less than it seemed to: 77% in the good order, 40% in the other.

```text
Each answer graded in its own request
  agreement 85%, kappa 0.71
```

Asking "is this answer correct?" once per answer removes the slot altogether. Same model, same
pairs, agreement 85%. The seven misses are listed by the demo.

## How it works

- `compare` shows both answers and maps the reply back from A or B to the real answer. Each pair
  runs in both orders.
- `position_bias` counts pairs where the judge named the same slot twice. An exact sign test says
  how surprising the split is.
- `kappa` is Cohen's kappa: agreement after removing what the two label mixes would give by chance.
  A judge that always gives the common label scores high agreement and zero kappa.
- `survives_swap` keeps a verdict only if both orders agree. It is accurate, but with this judge it
  threw away 43 of 48 verdicts.
- `grade_alone` sends each answer in its own request.

A test with a fake judge that always says "B" checks that the bias is found. If the swap is not
mapped back correctly, two tests fail.

## Limits

- The questions, answers and labels were written with Claude, not by independent annotators. They are
  synthetic, and the errors are plain ones. On subtle errors expect lower agreement.
- 48 pairs is small. The gap between 77% and 85% is not significant, as
  [02-eval-sample-size](../02-eval-sample-size) shows with this data. The swap effect is.
- Grading alone works because these questions have a right answer. It cannot rank two answers that
  are both correct, for example on style.
- One small model. Others may lean the other way or not at all, so measure your own.
- Even at temperature 0 the server is not fully repeatable. An earlier recording of `grade_alone`
  got 40 of 48 where this one gets 41.

## Sources

- Zheng et al., [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685), 2023: position and
  verbosity bias, and swapping the order as a check.
- Wang et al., [Large Language Models are not Fair Evaluators](https://arxiv.org/abs/2305.17926),
  2023.
- Cohen, [A Coefficient of Agreement for Nominal Scales](https://doi.org/10.1177/001316446002000104),
  1960.
