# XENO-VALIDATION-01 · Independent image cohorts

Python 3.10+ and the standard library suffice. All commands run offline from the repository root. This module evaluates missing regional neuron pixel densities in existing image data. A biological intervention, treatment response, clinical outcome or donor count cannot be inferred from the score.

## Reproduce the closed review

```bash
python -m xenobotbench.validation review evidence/validation
python -m unittest discover -s tests -p test_validation.py -v
```

The review checks the stored inventory and manual decisions against the [report](../evidence/validation/report.json). It calculates all 20 published fractions again from the bundled integer counts. To check the integer counts, workbook sheets, original CSV, analysis notebook and traversal table against the [author archive](https://github.com/pranjal-srivas/Anthrobots/tree/e5ad2f45aa2d910737806173d43be008a714df8b), use that exact checkout.

```bash
python -m xenobotbench.validation review evidence/validation --repository /path/to/Anthrobots
```

## Admit a new study

A curator should document independence and endpoint comparability from a publication and its data. Keep the supporting evidence with the run. Different filenames, accessions, paper titles and plate labels alone cannot establish a separate sample. If correspondence remains unresolved, leave it unscored. The program checks declarations and hashes. It cannot independently authenticate them.

Prepare a UTF-8 CSV with the exact header below, one image per row and unique, deidentified image IDs. Each plate must have a stable group ID within the study. Use fractions in [0,1] in the same four regions and the same units as Figure 6. Leave a missing measurement blank and give its reason. Leave `reason` blank for complete rows. Incomplete records contribute to the missingness report only.

```text
id,plate,BridgeProp,Neuron,Adj,Far,reason
```

The JSON manifest contains exactly these nonempty string fields.

| Field | Required content |
| --- | --- |
| `study_doi` | Bare study DOI |
| `cohort` | Stable cohort or collection identifier |
| `source_url` | Public HTTPS locator for the data |
| `source_sha256` | Lowercase SHA-256 of the submitted CSV bytes. Keep the upstream file and conversion record if the table was normalized. |
| `endpoint` | `anthrobot_neural_scratch_regional_pixel_fraction` |
| `independence` | `documented_disjoint` only after checking provenance |
| `lineage_evidence` | Citation and locator documenting sample independence from v0.6 |
| `endpoint_evidence` | Citation and locator supporting the four regions, units and denominators |
| `curator` | Reviewer identifier |

The intake rejects the development study, known preprint and cover DOIs, known development file hashes, and complete records whose three visible fractions match a development row or another submitted row within 1e-8 in each field. These checks can flag accidental matches. They can miss differently rounded, resegmented or transformed copies. Review provenance across any external studies separately before combining results.

## Freeze and replay

```bash
python -m xenobotbench.validation prepare results/new-study manifest.json measurements.csv
python -m xenobotbench.validation freeze results/new-study --answers answers.json
```

Use a new directory per study. Save the plan digest returned by `prepare`. Give a predictor only `packet.json`. The private source table, random nonce and plan stay with the evaluator. The packet includes anonymized query and plate IDs and the two v0.6 reference rows. The query data omit every bridge density. Submit one JSON object keyed by all query IDs. Each value must have exactly `low`, `point` and `high`, ordered in [0,1] for a central 80% interval. Explicit nulls count as failed predictions. Use `--baselines-only` instead of `--answers` for the two locked statistical controls alone.

Record the digest returned by `freeze` outside the run directory **before scoring**. Use that same digest in both commands below. The evaluator can see the private files. Reproducible commitments detect changes relative to a preserved digest, but do not prove that a person or model was blind.

```bash
python -m xenobotbench.validation score results/new-study FROZEN_DIGEST
python -m xenobotbench.validation verify results/new-study FROZEN_DIGEST
```

Both statistical controls retain the v0.6 mean and ratio formulas and original plate 2 and 4 references. The primary error is mean absolute error averaged within each external plate, then equally across plates. Coverage and interval score use the same weighting. Each invalid forecast receives error 1, interval loss 10 and no coverage under the [original scoring rules](REPAIR.md). Report the number of eligible records, plates and excluded records alongside any results. No model service is contacted. The synthetic fixtures in the tests exercise the evaluator and supply no scientific evidence.
