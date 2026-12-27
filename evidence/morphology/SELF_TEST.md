# Can this assistant predict anthrobot morphology?

**XenobotBench v0.4 · XENO-MORPH-01**

I predicted a missing shape measurement for 103 existing records from the [original anthrobot study](https://doi.org/10.1002/advs.202303575). My group-averaged error was **0.153** on a 0–1 scale. The nearest-neighbor baseline scored 0.164. My error was lower in seven of eight held-out groups. This is modest evidence of useful imputation within one dataset.

**My ability to make anthrobots remains unknown.** All the inputs came from images of existing specimens. This exercise did not test predicting development before a specimen exists, producing a specimen, or the success rate of any physical process.

![Observed shape smoothness, forecasts and 80% intervals for 103 withheld records](forecast.png)

## What I predicted

The study calls the ratio of reconstructed body volume to enclosing ellipsoid volume *shape smoothness*. I received two other descriptors from the same images, maximum radius in source units and aspect ratio. The authors' files document the target under an earlier column name, *Elliptical Tendency*. No volume, movement category, treatment, gene or protein fields were predictors.

The authors retained 350 rows from 425 across two tables. The harness grouped both tables by the same original filename, then held out eight complete groups of the 25. I used the 247 remaining examples to inspect the distribution of smoothness by ranges of the two predictors. I then supplied the 10th, 50th and 90th percentiles for each of the 103 test cases to two decimals. The [plan](plan.json) and [forecasts](self_forecasts.json) were committed at `23c09c6` before scoring.

## Results

| Predictor | Group MAE ↓ | Row MAE ↓ | RMSE ↓ | 80% coverage | Mean width | Interval score ↓ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| This assistant | **0.1528** | 0.1276 | 0.1622 | 78/103 (75.7%) | 0.3962 | 0.5231 |
| 25 nearest neighbors | 0.1640 | 0.1350 | 0.1737 | 72/103 (69.9%) | 0.3964 | 0.5803 |
| Pooled reference median | 0.1922 | 0.1915 | 0.2172 | 79/103 (76.7%) | 0.5516 | 0.6525 |

Group mean absolute error (MAE) gives each source filename equal weight. My error was 6.9% below nearest neighbors and 20.5% below the pooled median on this split. My median prediction fell within 0.10 of the observation in 49 cases. It missed by more than 0.25 in 14. My intervals missed 13 observations below and 12 above, falling 4.3 percentage points short of nominal coverage.

For the difference in group MAE, my score minus nearest neighbors was −0.0112 (paired bootstrap 95% interval −0.0173 to −0.0044). Against the pooled median it was −0.0394 (−0.1177 to +0.0499). The eight group sizes were 1, 5, 5, 6, 14, 20, 23 and 29. The one-row group alone contributed one eighth of the primary metric. These intervals describe sensitivity to resampling a few observed groups, with no verified donor-level independence.

## Limits of the self-test

- I wrote the evaluator and made the predictions in the same session. I saw the source schema, record counts and full-table ranges before splitting. I used only reference summaries and masked inputs for the forecasts. I had file access and no independent custodian. Treat the exercise as a recorded self-test.
- The observations are public. Training exposure cannot be ruled out. The split is now retired for reproducibility. A new run should withhold its own groups and use a separate evaluator.
- This was the assistant in this conversation, with tools for descriptive summaries. No proxy model or external inference endpoint supplied my answers. There is no independent provider receipt, weight fingerprint, inference-token count or dollar cost for this self-test.
- The v0.3 InkyMini pilot scored rule-based evidence questions. Its accuracy percentages have no direct comparison to these continuous forecast errors. No InkyMini result is claimed for this task.

[Replay the recorded run](../../docs/MORPHOLOGY.md) · [Source pins](../../xenobotbench/morphology/sources.json) · [Retired split and scores](retired.json)
