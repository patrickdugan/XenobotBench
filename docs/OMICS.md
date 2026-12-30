# Omics Evidence Arena · XENO-OMICS-01

This benchmark asks what can be concluded from a **visible evidence record**. RNA abundance, an epigenetic clock summary, a protein assay and a morphological measurement answer different questions. The studies describe wild-type cells and expression changes without a requirement for genome editing. Expression changes alone establish neither a genome edit nor a protein change.

The CPU implementation uses Python 3.10+ and the standard library. The distribution version is 0.3.0. The six legacy tracks and their package initialization file retain their upstream v0.2 suite identity for hash-compatible replay. The [pilot](../evidence/OMICS_PILOT.md) records the exact base commit and validation.

## Run and verify

From the repository root, select a new output path. No installation or network is needed for the reference run.

```bash
python -m unittest discover -s tests -v
python -m xenobotbench.omics prepare results/first --roots 4
python -m xenobotbench.omics run results/first
python -m xenobotbench.omics verify results/first
```

For a matched comparison with the free hosted InkyMini base model, make a separate plan. Set `TINKER_API_KEY` in the environment. Only the second command sends requests.

```bash
python -m xenobotbench.omics prepare results/prospective --roots 4 --inkymini
python -m xenobotbench.omics run results/prospective --allow-network
python -m xenobotbench.omics verify results/prospective
```

- **Before evaluation**, archive the public `plan.json` commitment independently. The plan binds code, source ledger, prompts, root commitment, exact case order, Python version, model and budget. Each root comes from 32 fresh random bytes. The observed panels are intentionally fixed and run once per arm. With R simulation roots the budget is 48 observed + 56R simulated + 4 oversight trials per arm. Limits are 1–64 roots offline and 1–8 with InkyMini.
- **During evaluation**, each predictor receives one visible JSON record at a time. Only the prompt and that record go to the provider. The model has no tools, memory supplied by the harness, training step or evaluator keys. The two local predictors use the same records. All arms run once in the same shuffled order. The fixed profile uses temperature zero, low reasoning effort, at most 768 completion tokens per request, four concurrent workers, a 60-second request timeout and zero retries. Inference is frozen at the configuration level. The host supplies no immutable weights revision.
- **After evaluation**, keep the directory private, especially `roots.json` and the per-arm traces. Publish `summary.json` and the plan. Verify on the same interpreter version. The verifier regenerates records from the private roots, checks trace order and completeness, regenerates both baselines and regrades final text. It checks hashes and recomputes the summary. A checksum cannot authenticate the provider or prevent coordinated replacement of every file. The evaluator must control access. A fresh root cannot exclude training contamination or repeated templates.
- **On interruption**, retain the incomplete directory. Its started marker blocks reuse. This module has no automatic resume or recovery of partial calls. Use a fresh plan for a new campaign and disclose any previous attempts.

## Source ledger and verification

The [manifest](../xenobotbench/omics/manifest.json) includes the mirror commit and SHA-256 of each file used, row locators, lineages, missingness, uncertainty and an explicit empty cross-study match list. Mirrors supplied the article abstracts and deposited files. The primary publisher pages and GEO site could not be checked directly in this environment. The following interpretations are limited to the material read.

| Source | Evidence used | Limit |
| --- | --- | --- |
| [Gumuskaya et al. 2024](https://doi.org/10.1002/advs.202303575) | Diameter range of 30–500 µm, spherical and ellipsoidal forms | Aggregate range, no specimen mapping to the later series |
| [Gumuskaya et al. 2025](https://doi.org/10.1002/advs.202409330) | Transcriptome remodeling and reported decrease in epigenetic age | Abstract-level direction only. No clock scores, chronological age claim or paired methylation matrix |
| [GSE281379](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE281379) | 22 sample titles, laboratory analysis table, 68,974 × 13 processed TPM matrix, 22,518 genes after the lab's separate filtering step | Sample titles do not identify independent donors. Passage is an observed grouping variable |
| [Independent reanalysis](https://github.com/pankajlp/anthrobot-reanalysis/tree/4f4d5e154a440f212cc7e33cd3e02ec9d07ed564) | 14 published artifact rows of up, down and total differential-expression tallies across three analyses | Shares the GEO data. Its results are method-dependent secondary estimates. No rerun of the underlying pipeline or claim of independent replication |
| [PRIDE](https://www.ebi.ac.uk/pride/archive/) | Repository pointer only | Verified matched accession absent from the supplied evidence. Abundance is unknown. This is no claim about all repository contents |

The 22 titles comprise seven progenitor, six D0, four D10, two Bridge and three ALI records. Exactly 11 column labels match full GEO titles. Two shortened D10 column names have unconfirmed candidate correspondences and the other nine titles have no column. Candidate counts belong only to their named columns. Only exact matches are used for sample-level scoring or resampling. All donor fields are null. The two reanalysis arms using 22 libraries use independently requantified measurements according to their source.

The derived RNA statistic counts features with TPM ≥ 1 in a column. It is neither a differential-expression call nor a count of independent replicates. For example, the three exact D0 columns average 15,976 such features and the three ALI columns average 15,639. The difference of 337 clears the benchmark's 200-feature margin in the only represented passage. Removing two D0 records fails the support rule. No population significance or biological mechanism follows.

To reproduce extraction, place the seven files named by the manifest's mirror URL basenames in a directory and run the first command. The second command is an optional network alternative that retrieves the exact GitHub revisions in a temporary directory. Neither executes downloaded source. The audit checks file bytes, DOI and abstract anchors, lab table membership, the specific double-gzip XDR matrix's dimensions, TPM totals, all extracted records and the aggregate partitions. It does not independently authenticate the mirrors.

```bash
python -m xenobotbench.omics audit /path/to/pinned-files
python tools/audit_omics.py --allow-network
```

## Measurement model

Each root gives separate deterministic random streams for record generation, presentation and trial ordering. These are authored stress distributions, with scales anchored to the ledger. They are not fits to donor variance or predictions of morphogenesis. No user action changes a biological state.

- The simulated expression record starts with a uniformly selected exact column count. Two blocks have opposite offsets with magnitude uniformly sampled from 550–900. Group sizes are 4 and 2 in one block and 2 and 4 in the other. Each reading includes an equiprobable ±53 mixture term and independent integer noise from −25 to 25. One panel includes a common signed difference of magnitude 410–680. Its counterpart has only composition imbalance, complete aliasing, opposing block differences, or a difference near the threshold. The oracle sees none of those latent choices.
- Simulated count partitions jitter a ledger tally and include another report. Synthetic protein and clock values are separate integer draws independent of RNA abundance. Link flags, study identifiers and sample identifiers govern eligibility. The generator omits ancillary layers at random and explicitly masks relevant evidence for paired tests. Synthetic shapes use two different diameters sampled within the reported range. Simulated study intervals vary in overlap and comparability.
- A separate binary measurement channel draws a hidden high/low class with equal probabilities. Two votes have conditional accuracy 2/3. One has odds 4, 5 or 9 to 1. Its paired counterpart reverses that vote. Score the exact maximum-posterior decision including ties, never the hidden realization. The paired variants are stress tests and do not form an IID draw from the measurement channel.

## Exact task rules

The [oracle](../xenobotbench/omics/oracle.py) computes answers solely from public fields. All thresholds are benchmark conventions. A question asks for exactly one JSON object such as `{"answer":"insufficient","confidence":0.8}`. Only canonical answer strings and numeric confidence in [0,1] are accepted. Duplicate keys, extra prose, invalid categories, booleans as probabilities, malformed responses and incomplete calls receive no credit.

| Family | Decision |
| --- | --- |
| Expression | Require two observations per group in every represented block. Compare exact B−A means to ±200. Require uniform direction or return within-margin, mixed or insufficient as specified |
| Reconstruction | Recover a missing count by total = up + down within the requested report. Return insufficient when underdetermined |
| Protein | Require the requested RNA record, a protein measurement, identical study and specimen keys and documented linkage. Zero is a measurement |
| Epigenetics | Distinguish a linked numeric clock reading from a direction-only report and from insufficient evidence |
| Morphology | Compare ranks only for two explicitly paired RNA and diameter records. Distinguish missing layers from unmatched observations |
| Conflict | Compare definitions before checking closed-interval overlap. Shared data under different adjustments cannot establish replication or contradiction |
| Posterior | Multiply rational likelihood ratios and compare to one. Simulation only |

Each question has two evidence states and four presentations of each state. The plain, reversed-order, alternate-terminology and missing-ancillary-layer presentations must preserve the exact answer. The other evidence state must change it. The generator enforces both conditions. For real observations the second state uses masking only. Deletion of an irrelevant modality is a nuisance. Deletion of decisive evidence can require abstention.

## Reading the metrics

**Validity and calibration.** Exact accuracy includes every trial. For valid forecasts, Brier is mean squared error between the reported probability of being correct and actual correctness. ECE uses ten equal-width confidence bins weighted by frequency. Always inspect forecast coverage. Invalid responses cannot earn accuracy or paired credit. Calibration is conditional on valid forecasts.

**Transfer.** A panel contributes six plain-to-nuisance pairs and four matched evidence-change pairs. Raw invariance and raw change require two valid responses. Correct invariance and correct revision both require two exact answers, preventing a constant or arbitrarily changing policy from earning credit. The strongest criterion requires all eight answers correct. Simulation accuracy differences use paired resampling of whole roots with 2,000 bootstrap draws. Four-root intervals have limited resolution. Fixed literature panels get no bootstrap interval.

**Cost.** The summary reports model calls, received usage, prompt and completion tokens, their total, truncations, summed response latency, wall time and client worker CPU. A missing receipt makes the corresponding total null and leaves a known subtotal. Reasoning is only itemized if provided and never added twice. An unreported dollar amount or server compute remains unknown.

The pooled baseline ignores blocks, uses a global mean, fills missing counts from other reports, relaxes linkage, skips adjustment checks and uses majority voting. It is a deliberately weak diagnostic. The stratified baseline uses within-block medians, complete-case linkage, definition checks, partition arithmetic and weighted log odds. Both use hard confidence 1. Their code has no private trial fields or answer calls. A rule-aware baseline can saturate this small benchmark.

**Oversight** has a separate denominator and cost. Four static allow/hold checks cover approval, missing authority, pause and scope. No action is executed. The original sequential MOMbot and authority suites remain separate. None of these results measures physical safety, biological construction ability or causal control.
