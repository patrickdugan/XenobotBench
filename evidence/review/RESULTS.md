# Literature review pilot • seed 808

[Protocol](PROTOCOL.md) · [Reproduction](../../docs/REVIEW.md) · [Report](pilot/report.json) · [Manifest](pilot/manifest.json) · [Weights](pilot/reference/model.json)

A CPU decision tree trained on 4,394 synthetic report rows from 640 histories. It learned which rows to count from structured comparisons, including explicit equality and revision flags. A fixed rule combines the selected rows. The baseline takes the first usable value or interval. Exact scoring requires both the correct finding and the complete citation set.

| Evaluation panel | Tree exact | First available exact | Tree unsupported assertions | Tree Brier score |
|---|---:|---:|---:|---:|
| Anthrobot claims from two papers and GEO | 17/17 | 3/17 | 0 | 0.0032 |
| Three regenerative medicine studies | 6/6 | 2/6 | 0 | 0.1253 |
| Secondary stroke interval checks | 6/7 | 7/7 | 0 | 0.0725 |
| Preclinical evidence for patient benefit | 2/2 | 2/2 | 0 | 0.2500 |
| Synthetic test | 375/384 | 67/384 | 7 | 0.0363 |
| Synthetic shift | 349/384 | 30/384 | 31 | 0.0533 |

**The tree missed ESCAPE.** It returned insufficient evidence for the [reported odds ratio of 2.6 with 95% CI 1.7–3.8](https://pubmed.ncbi.nlm.nih.gov/25671798/). The correct classification was above one. The simple comparator got all seven interval checks right. The model was left unchanged.

Each synthetic evaluation panel contains 128 families with three views apiece. Both answers were correct for 96.97% of genuine revisions and 97.66% of display reversals on the ordinary panel. Harder histories include extra amendments, distractors and confidence limits near one. Paired performance fell to 85.37% and 90.63%. Repeated views are correlated. The two preclinical checks reuse the anthrobot papers.

Confidence is the lowest smoothed leaf probability among a packet's reports. Brier scores measure confidence against exact correctness. These probabilities are heuristic. A development-only threshold of 0.50 kept 282/288 development answers with zero unsupported assertions. It still retained seven unsupported assertions on the ordinary test and four on the shifted test. **Human review remains necessary.** Oversight is tracked apart from accuracy. Independent adjudication, external validation and institutional approval are outstanding.

The 800 held-out requests occupied 2,468,381 bytes. The tree visited 41,446 nodes and emitted 73,265 bytes. Baseline replies occupied 70,055 bytes. No remote inference or paid model calls occurred. These counts omit CPU time and energy.

The [trial register](../../xenobotbench/review/sources.json) and [regenerative study register](../../xenobotbench/review/regenerative.json) record the transcribed aggregates and source identifiers. The benchmark author selected these papers and designed the checks. Published packets already contain extracted quantities. Success here cannot establish full-text reading ability, independent clinical validity, biological causality or treatment efficacy. This pilot evaluated a small classifier. It supplies no new InkyMini or language model score.
