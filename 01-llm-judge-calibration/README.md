# 01 LLM judge calibration

A set of checks that compare an LLM judge with labels before its scores are used. A judge that
prefers whichever answer is shown second measures that habit and not quality. The checks cover
agreement, Cohen's kappa, position bias and length bias, and three ways of asking the same judge are
compared.

## Run it

```
uv run python 01-llm-judge-calibration/demo.py          # replays saved replies, about a second
uv run python 01-llm-judge-calibration/demo.py --live   # asks your own model for missing replies
uv run pytest 01-llm-judge-calibration
```

## Result

The judge is Ministral 3 3B in LM Studio at temperature 0. There are 48 question and answer pairs. In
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

The agreement is 10% or 60%, depending only on the slot of the good answer. A test that always puts
the good answer second would not notice the bias. The padded pairs show no clear length bias, but a
position effect of this size could hide a weaker one.

A stricter prompt reached 77% with the good answer in slot B, but only 40% with it in slot A.

```text
Each answer graded in its own request
  agreement 85%, kappa 0.71
```

Asking "is this answer correct?" once per answer removes the slot altogether. With the same model and
the same pairs, the agreement is 85%. The demo lists the seven misses.

## How it works

- `compare` shows both answers and maps the reply back from A or B to the real answer. Each pair
  runs in both orders.
- `position_bias` counts pairs where the judge named the same slot twice. An exact sign test gives
  the probability of a split this uneven without a bias.
- `kappa` is Cohen's kappa: agreement after removing what the two label mixes would give by chance.
  A judge that always gives the common label scores high agreement and zero kappa.
- `survives_swap` keeps a verdict only if both orders agree. With this judge it is accurate but
  discards 43 of 48 verdicts.
- `grade_alone` sends each answer in its own request.

The tests include a fake judge that always answers "B", to confirm that the bias is found.

## Limits

- The questions, answers and labels were generated with a language model and not checked by
  independent annotators. The errors are plain ones. On subtle errors expect lower agreement.
- With 48 pairs, the gap between 77% and 85% is not significant, as
  [02-eval-sample-size](../02-eval-sample-size) shows with this data. The effect of the swap is.
- Grading alone works because these questions have a right answer. It cannot rank two answers that
  are both correct, for example on style.
- One 3B model was measured. Other models may lean the other way or not at all.
- Even at temperature 0 the server is not fully repeatable. An earlier recording of `grade_alone`
  agreed on 40 of 48 pairs, this one on 41.

## Sources

- Zheng et al., [Judging LLM-as-a-Judge](https://arxiv.org/abs/2306.05685), 2023: position and
  verbosity bias, and swapping the order as a check.
- Wang et al., [Large Language Models are not Fair Evaluators](https://arxiv.org/abs/2305.17926),
  2023.
- Cohen, [A Coefficient of Agreement for Nominal Scales](https://doi.org/10.1177/001316446002000104),
  1960.
