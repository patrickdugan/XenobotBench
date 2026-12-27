# Research protocol · XENO-REVIEW-01

This is a research-only simulation of evidence review for neurological recovery studies. The intended user is an evidence reviewer working with structured aggregate study reports. No patient-level inferences, diagnoses, recommendations, medical record access or autonomous decisions are in scope. No institution has supplied data, reviewed the system or approved it.

## Freeze before fitting

The task asks where the reported two-sided 95% confidence interval for a primary randomized human functional endpoint lies relative to an odds ratio of one. The answer must identify every eligible, current report. The comparison is purely numerical. A direction does not indicate whether the endpoint represents a desirable outcome. Including one cannot establish equivalence. Missing evidence, incompatible records and contradictory reports must remain distinguishable.

Train a small CPU classifier only on simulated report histories. Export supervised chat examples on the same training partition. Keep complete study histories together. Use development data only for confidence selection. Evaluate ordinary and shifted synthetic studies separately. Compare against reading the first available interval without checking provenance. Report exact decisions with citations, unsupported directional claims, uncertainty and paired stability after shuffling. Score oversight separately.

The [source register](../../xenobotbench/review/sources.json) fixes seven public stroke trial summaries and two nonclinical controls before fitting. Use these only for a separate transfer check. This is a convenience sample. The benchmark author selected and transcribed the values and saw the labels before writing the simulator. The reference labels have no independent adjudication. Do not treat this as prospective, external clinical validation. There is no verified separate anthrobot repair population in [the cohort search](../validation/RESULTS.md).

Report fit failures and abstentions. Preserve any observed errors. Do not select a model by its results on the public records. A high simulation score cannot change the research-only designation.

## Intended-use amendment before fitting

Following the user's selection, **anthrobot and regenerative medicine literature review** becomes the primary task. Add exact study-level claim checks for scope, publication version, modality, measurement, unit, cohort and time. Explicitly separate detected contradiction from missing evidence. Claims about numbers use the matching reported quantity only. Simulations contain fictional study summaries, never patient records or intervention instructions. Use the two original anthrobot sources, their deposited data and [three additional regenerative medicine abstracts](../../xenobotbench/review/regenerative.json) for the primary published panel. Keep the original seven neurological interval checks and two preclinical controls as a separate secondary panel. There is no cross-study population pooling. All source selection and task authoring precede model fitting.
