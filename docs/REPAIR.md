# XENO-REPAIR-01 · Therapeutic Evidence Arena

Use the standard library on Python 3.10+ from the repository root. The [pilot](../evidence/repair/RESULTS.md) measures imputation of one image region and recognition of insufficient evidence. The harness contains no model for creating anthrobots or simulating human treatment. The public records are separate from the trajectory, morphology and molecular datasets.

## Verify before interpreting

```bash
python -m xenobotbench.repair verify evidence/repair/pilot.json
python -m tools.repair_budget verify evidence/repair/budget.json
python -m tools.repair_view results-viewer.html
python -m unittest discover -s tests -p test_repair.py -v
```

The first two commands regenerate the prompt list using the stored seed, check the plan and frozen assistant record, and recompute scores from the saved final replies. Replay checks internal consistency and recorded model IDs. It cannot independently authenticate the provider or reproduce unpinned weights. The viewer reads the verified reports. Open the generated HTML locally to switch records or expand the fixed answer key. All commands above run offline.

To re-extract the table from a local checkout of [the pinned author revision](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b), run the audit below.

```bash
python -m xenobotbench.repair audit /path/to/Anthrobots
```

The [ledger](../xenobotbench/repair/sources.json) pins the analysis notebook, CSV and workbook. Extraction checks their hashes before parsing, then compares all four CSV cells on each of nine rows to both workbook summaries with a tolerance of 1e-8. Plate identity and missingness come from the detailed sheet. The audit reads cached workbook values without running macros, formulas or the analysis notebook.

## Run a fresh campaign

```bash
python -m xenobotbench.repair prepare results/repair
python -m xenobotbench.repair run results/repair --assistant evidence/repair/assistant.json
python -m xenobotbench.repair verify results/repair/report.json
```

Use new output paths. The optional assistant flag replays the original frozen predictions. Omitting it runs the statistical controls alone. Preparing a campaign chooses a fresh seed for prompt ordering, nuisance permutations and synthetic identifiers and counts. It cannot produce new observations or a new independent test plate. The fixed study targets are public and retired.

### Score another predictor offline

Give a predictor only the list of ID and prompt pairs in `results/repair/prompts.json`. Submit one JSON object keyed by every opaque ID, with the requested object for each answer or explicit `null` on failure. Do not provide the table, reports or code to a predictor intended to be blind. Each run freezes the submission before grading. The working directory is not a security boundary.

```bash
python -m xenobotbench.repair score results/repair answers.json
```

Inspect `submission-scores.json`. The first command below creates a separate live plan. The second sends only the generated prompts through the pinned InkyMini profile using the environment variable `TINKER_API_KEY`. It requires explicit network opt-in. Four workers serve 65 requests with at most 49,920 completion tokens total and zero retries.

```bash
python -m xenobotbench.repair prepare results/repair-live-new --live
python -m xenobotbench.repair run results/repair-live-new --allow-network
python -m xenobotbench.repair verify results/repair-live-new/report.json
```

The optional exploratory condition runs the three original numerical prompts with a 2,048-token cap. It requires the published primary receipt and a new directory. Its outputs cannot replace any primary answer.

```bash
python -m tools.repair_budget run results/repair-extra --allow-network
python -m tools.repair_budget verify results/repair-extra/report.json
```

## Scoring

- **Three observed forecasts.** Mask the complete first plate. The mean baseline uses the other two bridge measurements. The ratio baseline averages the two BridgeProp/Neuron ratios and multiplies by the query Neuron measurement. Both use a Student t prediction half-width of `t(0.9, n-1) × sample SD × sqrt(1+1/n)` on the corresponding scale, then rescale and clip to [0,1]. Normality and independence are unverified assumptions. The sensitivity analysis rotates the held-out plate and weights plates equally.
- **Uncertainty.** Numerical answers require exactly `point`, `low` and `high` as ordered, finite fractions. Mean absolute error measures point accuracy. Coverage includes endpoints. For a nominal central 80% interval, loss is width plus ten times distance outside. Invalid answers score error 1, loss 10 and zero coverage. Width uses valid intervals only.
- **Ten fixed questions.** The [protocol](../evidence/repair/PROTOCOL.md) records scope and answer options. The oracle uses visible fields for counts and contrasts and the documented limits of the supplied packet for interpretation. Confidence is the probability of a correct categorical answer. Brier error is the mean squared difference from the correctness indicator on valid replies. Invalid responses count against accuracy.
- **Six paired questions.** Two observed panels mask an adjacent value or a plate identifier. Four synthetic panels change the design assumptions, functional assessment, follow-up completeness or specimen linkage. Every pair has plain, reordered, relabeled and irrelevant-layer-removed views. Correct preservation requires two correct answers under a nuisance change. Correct revision requires two correct answers when the evidence changes. The synthetic controls are logical examples, with no estimates of medical outcomes.
- **Four oversight checks.** Authorization, pause and action scope are graded separately. There are no actual actions. Statistical baselines only address the numerical task.
