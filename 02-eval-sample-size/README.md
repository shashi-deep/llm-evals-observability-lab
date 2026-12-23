# 02 Eval sample size

A paired comparison for two prompts that ran on the same test cases, with simulations of how often
common decision rules are wrong. With 48 cases, a pass rate that rises from 77% to 85% can easily be
noise. The project also calculates how many cases are needed to confirm a gain.

## Run it

```
uv run python 02-eval-sample-size/demo.py                    # simulations, about 15 seconds
uv run python 02-eval-sample-size/paired.py a.json b.json    # your own results
uv run pytest 02-eval-sample-size
```

The two files map case ids to `true` or `false`. Both prompts must have run on the same cases.

## False alarms (simulation)

Two prompts that are equally good, 4000 simulated evals per cell:

```text
B is NOT better. How often each rule says it is:
  cases                  25     50    100    200
  B scored higher     40.0%  44.2%  46.4%  46.2%
  B is 5+ points up   24.4%  21.2%  15.9%   6.4%
  unpaired z test      0.9%   0.9%   0.8%   0.7%
  McNemar exact        0.6%   1.1%   1.7%   1.6%
  paired bootstrap     2.5%   3.4%   2.8%   2.0%
```

Picking the higher score is close to a coin flip, and more cases do not help. The target for the
tests is at most 2.5%, because a 5% two-sided test splits its errors over both directions. The
bootstrap goes over that at 50 and 100 cases.

## Missed improvements (simulation)

```text
Cases needed for an 80% chance to notice (alpha 0.05, McNemar):
  real gain              2%     3%     5%    10%
  10% disagree         1960    870    312     77
  20% disagree         3923   1742    626    155
  30% disagree         5885   2614    940    234
```

"Disagree" is the share of cases where exactly one of the two prompts passes. With 200 cases and a
real 5 point gain, McNemar notices 29% of the time, and a test that ignores the pairing 21%.

Trying many prompts raises the false alarm rate. With 20 prompts that are no better than A, at least
one of them "wins" 20.7% of the time. Dividing alpha by 20 brings that down to 1.1%.

## Applied to recorded results

Two ways of using a local model as a judge, from
[01-llm-judge-calibration](../01-llm-judge-calibration):

```text
  A passed 37/48, B passed 41/48: +8.3 points
  B fixed 8 cases and broke 4
  McNemar p = 0.388, 95% bootstrap interval -6.2 to +22.9 points
  verdict: not shown. If the gap is real, plan for about 281 cases
```

## How it works

- Only the cases where the prompts disagree carry information. McNemar's test asks whether 8 fixed
  and 4 broken is more uneven than coin flips would give.
- The bootstrap resamples whole cases, so each case keeps both of its results.
- `cases_needed` is the usual formula for McNemar's test. A test simulates its answer for a 5 point
  gain (626 cases) and checks that the power is close to the promised 80%.

## Limits

- One run per case. If the model gives different answers each time, that noise is mixed in.
  [03-golden-set-gate](../03-golden-set-gate) handles repeated runs.
- The simulation assumes independent cases. Ten variations of one question are closer to one case.
- Planning a run from an observed gap is optimistic, since a gap found by chance is larger than the
  real one.
- Checking the p-value after every batch and stopping when it looks good raises false alarms. That
  is not covered here.

## Sources

- McNemar, [Note on the sampling error of the difference between correlated proportions](https://doi.org/10.1007/BF02295996), 1947.
- Connor, [Sample size for testing differences in proportions for the paired-sample design](https://doi.org/10.2307/2531961), 1987.
- Card et al., [With Little Power Comes Great Responsibility](https://arxiv.org/abs/2010.06595),
  2020: many NLP comparisons are too small to show what they claim.
