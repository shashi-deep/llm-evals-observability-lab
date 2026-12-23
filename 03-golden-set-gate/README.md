# 03 Golden set gate

A CI gate for prompt and model changes that blocks a drop on a golden set only when noise does not
explain it, and lists the cases that flipped. A model does not answer the same way every time, so a
score moves even when nothing changed. A gate that blocks every lower score raises so many false
alarms that people learn to re-run it, and a real drop gets through.

## Run it

```
uv run python 03-golden-set-gate/demo.py          # replays 1000 saved replies
uv run python 03-golden-set-gate/demo.py --live   # asks your own model for missing replies
uv run pytest 03-golden-set-gate

uv run python 03-golden-set-gate/gate.py baseline.json candidate.json --must-pass login-01
```

The files map a case id to a list of `true` or `false`, one per run. The command exits 1 when the
change is blocked, so it works as a CI step.

## Result

The task is sorting support tickets into P1, P2 and P3. There are 40 synthetic tickets, and the model
is Ministral 3 3B at temperature 0.7. Version 2 of the prompt drops the rule "staging problems are
always P3". Version 3 says the same as version 1 in other words.

```text
--- v1 -> v2-no-staging-rule
score 79.5% -> 74.0%, chance of a drop like this from noise: 0.029
broke: pay-04, broken-07, staging-06
BLOCKED

--- v1 -> v3-reworded
score 79.5% -> 86.5%, chance of a drop like this from noise: 1
fixed: staging-03
ok to merge
```

The list of flips shows side effects. `pay-04` is a payment ticket that went from 5 of 5 to 0 of 5,
although the payment rule was not touched.

The same prompt was also compared with itself, where every block is a false alarm:

```text
  block if the score of one run is lower:    40%
  block if the score of five runs is lower:  41%
  this gate:                                 0%
```

## Seeds

```text
  a seed for every case and run:  85 78 78 80 78 80 88 75 80 80
  one seed for all cases of a run: 85 57 75 75 75
```

If all cases of a run use the same seed, the sampler draws the same random numbers for each of them,
so the cases go wrong together. One run fell to 57%. Averaging over cases does not remove that kind
of noise, and the test below assumes that it is absent. Every case and run therefore has its own
seed.

## How it works

- Each case runs five times on both sides. If the change did nothing, those ten results are
  interchangeable, and the chance of each split is known exactly (hypergeometric). Adding up the
  cases gives an exact p-value without any resampling. This is the one-sided exact
  Cochran-Mantel-Haenszel test with one group per case.
- A change is blocked if the drop is above the tolerance (2 points) and p is below 0.05.
- A must-pass case blocks on its own when it fails most of its runs, even if the score went up.
- "Broke" means from at least 80% of runs passing to at most 20%. "Fixed" is the reverse.

## Limits

- The 0% comes from 252 overlapping splits of the same ten runs. It is a consistency check and not an
  estimate of the false alarm rate. A test with simulated noise allows up to 6%.
- The gate answers whether behaviour on these cases got worse. Whether a prompt is worse in general
  needs more cases, see [02-eval-sample-size](../02-eval-sample-size).
- Small drops pass. With 40 cases and five runs, a loss of one or two cases may not be blocked. Cases
  that must not be lost belong on the must-pass list.
- Many merged changes that each lose a little add up. Compare with a fixed baseline from time to time.
- The tickets and their expected labels were generated with a language model and not checked by
  independent annotators.
- The baseline is only 79.5% right, so this prompt and model are not good at the task.

## Sources

- Agresti, [A Survey of Exact Inference for Contingency Tables](https://doi.org/10.1214/ss/1177011454),
  1992, for exact conditional tests across groups.
