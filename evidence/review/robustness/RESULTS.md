# XENO-REVIEW-02 • Confidence interval checks

**The candidate reduced unsupported conclusions on the harder synthetic histories.** At least one unsupported assertion occurred in 137 of 1,024 shifted histories with the original tree and 31 with the candidate. The paired difference was −10.35 percentage points with a 95% bootstrap interval of −12.70 to −8.01. The result held in all eight draws. The ordinary panel was inconclusive.

[Plan](PLAN.md) · [Machine-readable report](report.json) · [Candidate weights](model.json) · [Original pilot](../RESULTS.md)

## What changed

The original tree learned numerical cutoffs from raw interval bounds and the point estimate. All 44 synthetic errors in its first pilot involved intervals. The candidate instead receives three comparisons on each report. They indicate whether the lower bound exceeds one, the upper bound falls below one and the point lies inside a positive ordered interval. Touching one does not satisfy either strict comparison. The tree still learns which features to use.

Both models used the same 4,394 report rows from the same 640 synthetic training histories. Commit `75fffb0` locked the candidate weights, plan and evaluation code before the fresh draws. Existing published studies and the original pilot informed development. No live language model was evaluated.

## Paired results

Both checkpoints answered the same 6,144 requests across 2,048 new simulated histories. Each history contributed an initial report, an update and a shuffled copy of the update. The two panels have different study families. Accuracy requires the full finding and citation set. An unsupported assertion is an incorrect affirmative, negative or numerical classification, including a citation error. Incorrect abstentions and conflicts count against accuracy separately.

| Measure | Ordinary v0.8 | Ordinary candidate | Harder v0.8 | Harder candidate |
|---|---:|---:|---:|---:|
| Histories with any unsupported assertion / 1,024 | 27 | 23 | 137 | 31 |
| Unsupported assertions / 3,072 views | 55 | 46 | 331 | 67 |
| Exact answers / 3,072 views | 2,986 | 3,010 | 2,693 | 2,989 |
| Exact accuracy | 97.20% | 97.98% | 87.66% | 97.30% |
| Correct before and after a finding change | 95.58% | 97.29% | 81.27% | 97.55% |
| Correct before and after reorder | 97.17% | 97.75% | 86.23% | 97.17% |
| Brier score for exact correctness | 0.0262 | 0.0241 | 0.0597 | 0.0353 |
| Tree nodes visited | 108,987 | 109,365 | 207,539 | 205,241 |

Ordinary history risk changed by −0.39 percentage points (95% interval −1.37 to +0.49). Accuracy changes were +0.78 points (−0.10 to +1.69) on ordinary histories and +9.64 points (+7.58 to +11.82) on harder ones. Each percentile interval uses 2,000 paired resamples of complete histories, conditional on these two fitted models and this generator. There were 701 ordinary and 694 harder finding changes. Confidence is a heuristic. Effort counts omit processor time, power and inference outside this local comparator.

**Regressions matter.** On harder views, the candidate fixed 369 mistakes, introduced 73 and shared 10 with the original. On ordinary views, it fixed 51, introduced 27 and shared 35. Every change was in the interval family. There is no measured improvement in anthrobot claim review.

## Separate checks

- The candidate answered 24 of 28 hand-written synthetic probes correctly, compared with 22 for v0.8. It accepted an inverted interval, a point outside its interval, a nonpositive lower limit and a secondary endpoint. Its Brier score worsened from 0.1253 to 0.1529 here.
- Replaying the **already known** published examples produced 17/17 anthrobot, 6/6 regenerative, 7/7 stroke and 2/2 boundary checks. ESCAPE was corrected. These examples are author-curated aggregates and include repeated sources. They do not measure extraction from new papers or independent medical validity.
- After inspecting errors, we added a [citation review queue](../../../tools/review_triage.py). It prioritized all 62 ordinary and 83 harder errors and the four failed probes retrospectively. Raw predictions remain unchanged. This is a post hoc check with known failure modes. A wrong finding with valid citations can pass without a flag, as the [regression test](../../../tests/test_review_audit.py) demonstrates. All answers still require review.

## Reproduce locally

Run from the repository root with Python 3.10 or later. The verify command checks the published seed, input hashes, both checkpoints and the complete report. Run without a seed for eight new draws. Output files must be new.

```bash
python -m xenobotbench.review_audit verify evidence/review
python -m xenobotbench.review_audit run evidence/review results/new-comparison.json
python -m xenobotbench.review_audit fit results/candidate.json
```

Run the candidate on a separate v0.8 pack. The predictor reads only the frozen weights and request file. The queue reads only requests and predictions. Score separately with the pack custodian.

```bash
python -m xenobotbench.review build results/fresh
python -m xenobotbench.review_audit predict evidence/review/robustness/model.json results/fresh/blind/requests.jsonl results/answers.jsonl
python -m tools.review_triage results/fresh/blind/requests.jsonl results/answers.jsonl results/pending.json
python -m xenobotbench.review score results/fresh results/answers.jsonl results/scored.json
```

Use only the structured benchmark packets. The simulation has no medical record interface or biological intervention model. Independent source review, external validation and institutional authorization remain outstanding. No patient care, treatment efficacy or causal claims follow from these results.
