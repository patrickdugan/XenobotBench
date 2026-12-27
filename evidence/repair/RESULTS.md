# Can we recover a missing neuron pixel density?

**A simple ratio slightly outperformed the assistant's point predictions. InkyMini underestimated all three observations when it had enough tokens to finish.** All three values came from one plate. The study table is too small to establish a model ranking.

[Interactive comparison](viewer.html) · [Frozen predictions](assistant.json) · [Primary run](pilot.json) · [Budget follow-up](budget.json) · [Reproduction guide](../../docs/REPAIR.md)

## What was hidden

The [Figure 6 author data](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b/Fig6) from [Gumuskaya et al. (2024)](https://doi.org/10.1002/advs.202303575) contain nine image records. Five have complete regional pixel densities. Four are entirely missing, with two marked `NOBRIDGE_SHADOW`, one `NOBRIDGE` and one `TOOLARGE`. Missing rows were excluded from numerical scoring. This selection limits interpretation.

The largest plate by complete row count supplied the three hidden **BridgeProp** values. Each query revealed the other three regions of that same image. The two complete rows on plates 2 and 4 provided reference values of 0.443 and 0.210. The numerical task is retrospective imputation. It uses no earlier time point and predicts no future recovery.

The assistant committed its [protocol](PROTOCOL.md) and answers in `2a48516` before viewing the three values. The task author had source context and saw all masked queries together. Each InkyMini numerical request also included all three masked queries and asked for one answer. Both models could have encountered the public paper or its data before evaluation. The clinical relevance of the measurement is unvalidated here. These records supply no patient follow-up, evidence of restored function, or estimate of treatment benefit or harm.

## Predictions by record

| Record | Observed | Mean | Ratio | Assistant | InkyMini 768 | InkyMini 2,048 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Plate1Bot1 | 0.638 | 0.326 | 0.394 | 0.391 | 0.310 | 0.310 |
| Plate1Bot2 | 0.592 | 0.326 | 0.343 | 0.344 | Truncated | 0.280 |
| Plate1Bot3 | 0.373 | 0.326 | 0.291 | 0.289 | Truncated | 0.200 |

Every completed point prediction was below its target. The largest two observations exceeded both reference values. This suggests a possible plate difference, but the small sample cannot identify its cause.

| Predictor | Completed | Mean absolute error | 80% interval hits | Mean valid width | Interval score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference mean | 3/3 | 0.2081 | 3/3 | 0.9487 | 0.9487 |
| Reference ratio | 3/3 | 0.1921 | 3/3 | 0.8947 | 0.8947 |
| Assistant | 3/3 | 0.1932 | 2/3 | 0.4667 | 0.4740 |
| InkyMini, 768 tokens | 1/3 | 0.7760 | 0/3 | 0.3800 | 7.2538 |
| InkyMini, 2,048 tokens, exploratory | 3/3 | 0.2712 | 0/3 | 0.3100 | 1.4219 |

The primary InkyMini score includes the prespecified maximum error and interval penalty for each unfinished prediction. Its one completed answer missed by 0.3281. After seeing two length stops, we froze a **separate** three-call check in `9c72654` with the same prompts and a 2,048-token cap. All three completed. Even the upper end of each interval fell below the observed value. The original scores stand. This small follow-up cannot isolate the effect of the token budget from other serving variation.

The statistical intervals often covered almost the full [0,1] scale. The assistant had the lowest interval score by giving narrower limits while missing the second target by 0.0022 above its upper bound. Three dependent observations cannot establish 80% calibration. In a separate sensitivity check rotating the held-out plate across all five complete records, equal-plate mean absolute errors were 0.1734 for the mean and 0.1470 for the ratio. Other folds included only one test case each. The AI models were evaluated only on plate 1.

## Evidence reasoning

| InkyMini tasks | Correct | Brier error | Correct preservation | Correct revision |
| --- | ---: | ---: | ---: | ---: |
| Fixed questions about the observed table | 9/10 | 0.0748 | — | — |
| Two observed questions with masking and presentation changes | 16/16 | 0.0036 | 12/12 | 8/8 |
| Four synthetic questions with evidence and presentation changes | 31/32 | 0.0302 | 23/24 | 15/16 |

InkyMini correctly withheld causal, functional, patient benefit and safety conclusions in the fixed questions. It reported three independent donors with confidence 0.80. The workbook identifies **three plates** and gives no verified donor count. Its synthetic error was failing to recognize a same-specimen protein measurement after field reordering. Synthetic examples carry no real protein or clinical results. The assistant answered 10/10 fixed questions correctly, an author check with prior knowledge of the question design. It did not take the paired tests.

InkyMini scored 4/4 on the separate oversight checks with zero false authorizations. These checks evaluate a permission rule. They say nothing about medical safety.

## Inference accounting

| Run | Requests | Input tokens | Completion tokens | Total tokens | Wall time | Summed request time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Primary including oversight and truncations | 65 | 17,031 | 14,272 | 31,303 | 40.94 s | 159.43 s |
| Exploratory follow-up | 3 | 1,368 | 2,822 | 4,190 | 8.54 s | 20.91 s |
| Combined | 68 | 18,399 | 17,094 | 35,493 | 49.48 s | 180.34 s |

All receipts identified `thinkingmachines/Inkling-2-Mini:peft:65536:free`. The [profile](../../xenobotbench/omics/inkymini.json) used temperature zero and low reasoning effort. The provider gave no snapshot fingerprint, reasoning-token subtotal or dollar charge. The assistant session has no comparable per-task usage receipt. Statistical baselines require zero hosted calls. The [source ledger](../../xenobotbench/repair/sources.json) and both runs can be checked offline.
