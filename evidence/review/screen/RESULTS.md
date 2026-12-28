# XENO-REVIEW-03 • Does the finding follow from the reports?

**The previous screen missed all 270 synthetic cases in which we reversed the conclusion but kept the correct citations. The new consistency check flagged all 270.** This measures how well an explicit rule catches a controlled error. Neither classifier changed.

[Plan](PLAN.md) · [Audit record](report.json) · [Queue implementation](../../../xenobotbench/review_guard.py) · [Frozen classifier study](../robustness/RESULTS.md)

## Unaltered model replies

We used one updated view per new synthetic history, 256 ordinary and 256 harder, with seed 810. Neither screen altered the raw outputs. Commit `236a988` fixed the plan and code before collecting the results.

| Classifier | Errors / synthetic replies | Errors flagged previously | Errors flagged now | Correct replies flagged now |
|---|---:|---:|---:|---:|
| v0.8 | 39 / 512 | 24 / 39 | 39 / 39 | 0 / 473 |
| v0.8.1 | 15 / 512 | 15 / 15 | 15 / 15 | 0 / 497 |

The newer tree received no additional flags on these draws. Across the **separate replay** of 32 previously seen published questions per model, v0.8 omitted the ESCAPE report and answered insufficient. The new screen flagged the omission. The v0.8.1 tree made no errors on that replay. The published questions reuse papers, and the model saw structured aggregate values. This does not test full-text extraction.

The offline viewer contains 55 flagged replies, including 16 newly flagged. One is the ESCAPE replay. The other 54 are synthetic. These are replies from two classifiers that reviewed overlapping material.

## Deliberately altered replies

The following tests change a valid reference answer while leaving the reports fixed. Only applicable packets are included in each denominator. The same packet can contribute to several rows.

| Test on synthetic histories | Earlier screen flagged | New screen flagged |
|---|---:|---:|
| Wrong finding with correct citations | 0 / 270 | 270 / 270 |
| Unnecessary abstention | 0 / 353 | 353 / 353 |
| Overlooked disagreement | 0 / 83 | 83 / 83 |
| Invented disagreement | 0 / 91 | 91 / 91 |
| Omitted qualifying citation | 83 / 174 | 174 / 174 |
| Correct controls | 0 / 512 | 0 / 512 |

The queue uses the structured question, reports and submitted answer. It checks the latest revision, provenance, matching measurement and qualifying citations, then compares the finding against all eligible values or intervals. No reference key is read by the queue. The evaluation script uses the original oracle to construct and score controlled replies. The two implementations share the same task specification, so these counts show consistency within its narrow rules.

**A consistent transcription error can pass.** In a fictional control the source count was 15 but the packet and reply both said 17. A trusted manifest from before the change caught the altered request file. Without that pin, or if the mistake was already present when the manifest was created, the queue raised no flag. Reviewers still need to check source extraction, omitted studies and the scientific interpretation against the original publications. This tool never releases an answer for clinical use.

## Run from the repository root

Reproduce the audit, create an offline viewer and optionally draw a new panel with an unused seed.

```bash
python -m tools.review_screen verify
python -m tools.review_cases results/flags.html
python -m tools.review_screen run results/another-screen.json --seed 811
```

For a new packet set, give the reviewer the request file, replies and a trusted copy of the pack manifest. The following example uses the frozen v0.8.1 checkpoint. Output paths must be new.

```bash
python -m xenobotbench.review build results/pack-082
python -m xenobotbench.review_audit predict evidence/review/robustness/model.json results/pack-082/blind/requests.jsonl results/replies-082.jsonl
python -m xenobotbench.review_guard results/pack-082/blind/requests.jsonl results/replies-082.jsonl results/queue-082.json --manifest results/pack-082/manifest.json
```

The queue sorts flagged requests first. Use each request ID to find the question and model reply. The `reports_by_flag` field points to relevant report IDs within that packet. Empty ID lists indicate a problem with the response or lack of eligible evidence. The older command `python -m tools.review_triage` runs the same upgraded queue. Without `--manifest`, it records digests but cannot check the request file against an earlier copy. Use benchmark packets only. All replies remain pending human review.
