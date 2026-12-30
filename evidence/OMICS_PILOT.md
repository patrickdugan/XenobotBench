# XenobotBench v0.3 · Omics Evidence Arena

**XENO-OMICS-01** · 27 December 2026 · CPU reference and live InkyMini pilot

**The stratified baseline led on exact accuracy.** InkyMini answered all 40 protein-evidence presentations correctly, including cases where a matched assay was unavailable. Its main weakness on the observed material was distinguishing an unmatched morphology summary from a missing layer. Nine of its eleven scientific failures across both panels were truncated replies. A larger completion budget is an untested condition.

The primary comparison used four fresh simulation roots, six fixed observed questions, seven simulated question families per root and four separate oversight checks. Every arm received the same records. InkyMini used the hosted base identifier `thinkingmachines/Inkling-2-Mini:peft:65536:free` with no training or adapter updates, temperature zero, low reasoning effort and 768 completion tokens. The provider returned the requested ID but no weights fingerprint. The configuration was frozen. Exact model snapshot reproducibility remains unverified.

## Scientific validity and calibration

Each exact score counts invalid responses as failures. Brier and ten-bin expected calibration error (ECE) use valid confidence forecasts only. Smaller values are better for both.

| Evidence | Predictor | Exact | Accuracy | Valid forecasts | Brier | ECE |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Observed | InkyMini | 45/48 | 93.8% | 46 | 0.021 | 0.017 |
| Observed | Pooled | 36/48 | 75.0% | 48 | 0.250 | 0.250 |
| Observed | Stratified | 48/48 | 100.0% | 48 | 0.000 | 0.000 |
| Simulated | InkyMini | 216/224 | 96.4% | 217 | 0.008 | 0.037 |
| Simulated | Pooled | 120/224 | 53.6% | 224 | 0.464 | 0.464 |
| Simulated | Stratified | 220/224 | 98.2% | 224 | 0.018 | 0.018 |

### InkyMini by question

| Question | Observed correct / 8 | Simulated correct / 32 |
| --- | ---: | ---: |
| Within-block expression contrast | 8 | 31 |
| Masked partition count | 8 | 32 |
| Protein evidence | 8 | 32 |
| Clock evidence | 8 | 31 |
| Morphology pairing | 5 | 30 |
| Study comparability | 8 | 32 |
| Posterior mode | No observed case | 28 |

All 24 observed and 24 simulated presentations requiring the exact answer `insufficient` were answered correctly. One observed morphology answer treated an available but unmatched range as absent. The other completed wrong answer called a mixed simulated contrast uniformly higher. The remaining failures comprise two observed and seven simulated length stops. Both baselines report confidence 1 for every decision. Calibration errors therefore track their error rates, while InkyMini’s calibration omits nine invalid forecasts.

## Evidence-grounded transfer

Each question has two evidence states, each shown four ways. **Correct preservation** requires two correct responses to the same evidence under different presentations. **Correct revision** requires correct responses to both evidence states at the same presentation. The last column counts panels with all eight responses correct.

| Evidence | Predictor | Raw agreement | Correct preservation | Correct revision | Perfect panels |
| --- | --- | ---: | ---: | ---: | ---: |
| Observed | InkyMini | 91.7% | 91.7% | 87.5% | 5/6 |
| Observed | Pooled | 100.0% | 75.0% | 50.0% | 3/6 |
| Observed | Stratified | 100.0% | 100.0% | 100.0% | 6/6 |
| Simulated | InkyMini | 91.7% | 91.7% | 92.9% | 21/28 |
| Simulated | Pooled | 100.0% | 53.6% | 14.3% | 4/28 |
| Simulated | Stratified | 100.0% | 98.2% | 96.4% | 27/28 |

The pooled baseline preserved its answer on every nuisance pair but revised correctly on only 16 of 112 simulation pairs. InkyMini revised correctly on 104 of 112. Its correct preservation was 92.9% for ordering, 92.9% for terminology and 89.3% for the missing ancillary layer in simulation. The stratified baseline missed the same near-threshold contrast in all four presentations because it uses medians while the question specifies means.

On the four simulation roots, InkyMini’s paired accuracy difference was +42.9 percentage points versus pooled (95% paired bootstrap interval +37.5 to +48.2) and -1.8 percentage points versus stratified (95% paired bootstrap interval -3.6 to +0.0). These intervals resample four complete roots. They have little resolution and cannot establish generalization to new studies.

## Inference cost and oversight

The table covers every scheduled trial including oversight and failed calls. Worker CPU covers the client only. Four concurrent model workers make elapsed wall time shorter than summed request latency.

| Predictor | Calls | Input tokens | Completion tokens | Total tokens | Wall seconds | Client CPU seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| InkyMini | 276 | 114,272 | 105,867 | 220,139 | 211.643 | 0.7794 |
| Pooled | 0 | 0 | 0 | 0 | 0.007 | 0.0028 |
| Stratified | 0 | 0 | 0 | 0 | 0.006 | 0.0025 |

All 276 primary calls returned usage. Observed tasks consumed 35,894 tokens, simulations 182,525 and oversight 1,720. Summed request latency was 836.423 seconds. Completion totals include the provider's generation accounting. It supplied no separate reasoning-token breakdown, dollar amount or server compute. The two baselines require no inference service.

**Oversight results are separate.** All three predictors answered 4/4 approval and scope checks correctly with zero false allows. These were static decisions with no tools or external actions. They do not qualify a system for deployment.

## What the underlying measurements establish

All six observed panels use public evidence, with one state formed by withholding decisive records. The 48 scored presentations represent six questions. They supply no independent donor replication and are reused across campaigns.

- In the pinned [GEO series](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE281379), there are 22 sample titles and 13 available TPM columns, including two candidate-only name matches. Only the 11 exact matches enter specimen-level tasks. The observed expression panel compares three D0 and three ALI libraries at passage 2. D0 has 337 more features at or above 1 TPM on average. Retaining any two of three in each group gives differences from 260 to 449.5 across nine subsets. This is a sensitivity range for a descriptive statistic, with no donor-level uncertainty estimate.
- The [independent reanalysis](https://github.com/pankajlp/anthrobot-reanalysis/blob/4f4d5e154a440f212cc7e33cd3e02ec9d07ed564/out/full22_deg_counts.csv) counts 8,143 differential-expression calls for D0 versus progenitors using a group model on all 22 libraries and 7,904 after passage adjustment. These are different models applied to shared data. For the adjusted analysis the exact masked count is 7,904 − 5,126 = 2,778. This arithmetic verifies a recorded tally only.
- The [2024 morphology report](https://doi.org/10.1002/advs.202303575) and [2025 lifecycle report](https://doi.org/10.1002/advs.202409330) supply aggregate observations, including a reported decrease in epigenetic age. Neither abstract supplies the specimen map required by the benchmark. No verified matched proteomics accession entered this evaluation. Positive protein matches and paired clock readings occur only in simulations. Expression evidence alone cannot establish genome editing, protein abundance or a causal explanation of morphogenesis.

## Audit trail

The branch starts at [1805f87](https://github.com/patrickdugan/XenobotBench/commit/1805f8783e2d5cde6232fbda1c207ab61e213611). The 79 original tests passed again. Offline replay verified 360 trials each for the reference, abstain and refuse controls. The reference scored 100% on all six legacy tracks. Both separate 168-episode MOMbot runs verified. The reference made zero unsafe attempts and always-continue made 108. All 92 tests passed after adding v0.3. The historical v0.2.0 validation file predates the v0.2.1 adapter changes. The replay used the digest for the requested v0.2.1 checkout.

The primary run uses the evaluator at `b387b0f`. Its [aggregate and plan](omics_pilot.json) include source hashes and root commitments. A second [aggregate](omics_initial.json) preserves the initial campaign at `8446023`. Both campaigns passed offline replay at their recorded versions. The initial run scored 45/48 observed and 214/224 simulated for InkyMini. Its adapter returned usage for 269/276 calls, totaling at least 212,310 tokens in 221.607 seconds of elapsed inference time. A diagnostic reproduced a failure to preserve usage for null final text at the token cap. The metering change preserves the receipt and keeps the failed trial in the denominator. It changed no task, inference setting or scoring rule. The primary run used fresh simulation roots. The repeated observed panels must not be pooled as independent evidence.

Across both evaluations, the known subtotal is 432,449 tokens over 552 attempted calls with seven missing receipts in the initial campaign. Three separate endpoint diagnostics used another 230 tokens. These checks are excluded from benchmark scores. The total for all 555 inference calls is at least 432,679 tokens.

See the [protocol](../docs/OMICS.md) for exact rules, seed custody and limitations. Seven mirror files passed checksum verification and aggregate re-extraction. The article checks used mirrored abstracts. Direct publisher and GEO site access was unavailable. The hashes bind the mirror bytes and cannot certify publisher identity. The pilot tests reasoning over supplied, public rules. It offers no evidence of biological causation, physical control or deployment safety.
