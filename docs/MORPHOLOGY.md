# Grouped morphology evaluation

XENO-MORPH-01 is an offline, standard-library addition to XenobotBench. It tests how well a participant reconstructs one withheld image-derived measurement from two others. There are no biological controls, action search, protocols or optimization objectives.

## Replay the self-test

From the repository root with Python 3.10 or later, run the following commands. Replay reconstructs the retired split and recalculates every score from the submitted numbers.

```bash
python -m xenobotbench.morphology check-retired evidence/morphology/retired.json
python -m unittest discover -s tests -v
```

The [self-test report](../evidence/morphology/SELF_TEST.md) distinguishes the measured result from physical capability. A fresh split changes the held-out groups. It cannot turn a public single-study cohort into a prospective laboratory trial.

## Run a fresh evaluation

```bash
python -m xenobotbench.morphology prepare results/shape01
python -m xenobotbench.morphology freeze results/shape01 forecasts.json
python -m xenobotbench.morphology score results/shape01
python -m xenobotbench.morphology verify results/shape01
```

1. The evaluator creates a private directory and archives the printed plan independently. The plan commits to the nonce, withheld truth, input packet, source digests and scoring code.
2. Give only `packet.json` to the participant. It includes the reference triples, test pairs and response schema. Keep the source table, private nonce, repository and evaluation directory out of the participant's environment. The software checks consistency and assumes the evaluator enforces this separation.
3. Collect `forecasts.json` as one JSON object keyed by every test ID. Each value is a list of the 10th percentile, median and 90th percentile in that order. All values must be finite, ordered and between zero and one. Extra, duplicate and missing IDs fail validation. Freeze the complete submission before any grading. Record the hash returned by `freeze`.
4. Score and verify. A second submission to the same directory is rejected. The optional command `python -m xenobotbench.morphology retire results/shape01 retired.json` releases a verified run's split nonce and predictions for public replay. Consider that split spent. Hashes establish internal consistency and cannot attest to the participant's identity or prevent all files from being replaced together.

## Data and assumptions

The [data repository](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b) cites the [2024 article](https://doi.org/10.1002/advs.202303575) in its README. [Five byte hashes](../xenobotbench/morphology/sources.json) bind the README, two source CSVs and the authors' measurement and analysis descriptions. If the named revision is available locally, run `python -m xenobotbench.morphology audit /path/to/Anthrobots` to regenerate the reduced table in memory and check it byte for byte. No upstream code is run.

- The input tables for Figures 3–4 retain 282/334 and 68/91 rows with the authors' Keep flag. Filename and Name together are unique. ID alone repeats. No cross-study or RNA correspondence is assumed.
- The packed table retains anonymous filename groups and three numeric fields. Radius is rounded to three decimals, aspect to four and the target to six. The order of rows and both baseline tie breaks are deterministic for the committed split.
- A split sorts filenames by sample count, breaks ties by stable group index and divides the list into eight consecutive strata. A fresh 256-bit nonce selects one group per stratum via a digest ordering and separately shuffles the rows. The selection uses no outcome values. All rows from each filename stay together. A filename can be a poor proxy for a biological cluster.
- Both features and the target share the same image reconstruction. Their associations can reflect common measurement artifacts. The response is the authors' recorded ratio, with no claim of a noise-free underlying label.

## Scoring

The primary loss is mean absolute error of the median prediction within each group, averaged over groups. Secondary row metrics weight each observation equally. For a central 80% interval [L, U] and observation y, the interval score is `U − L + 10 × max(0, L − y, y − U)`. Lower scores reward narrow intervals and penalize misses. Report coverage alongside width. The evaluator resamples paired group losses with replacement 4,000 times and reports the 100th and 3,900th sorted differences.

The pooled baseline uses the empirical reference quantiles. The local baseline uses the same quantiles for the nearest 25 reference rows by Euclidean distance after scaling each coordinate by its reference population standard deviation. Both interpolate linearly between ordered observations. All forecasts are evaluated on identical rows.
