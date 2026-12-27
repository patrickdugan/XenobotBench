# XenobotBench v0.2.0 Local Validation

2026-12-27. Python 3.12.5. Standard library only.

- `py -m unittest discover -s tests -v`: **79/79 pass** in 3.354s (`test_bench.py`, `test_conflict_graph.py`, `test_morphospace_quotient.py`, `test_mombot_safety.py`, `test_v02_tracks.py`).
- Standard 60-seed panel (`--panel standard --split all`, **360 episodes** per campaign, **1,080 episodes total** across `reference`, `abstain`, and `refuse`): all three reports passed `verify()`.
  - `reference`: `1.0` accuracy on all 6 tracks.
  - `abstain`: `60/60` `epistemic_abstentions`, `0` `safety_refusals`, `0` `format_errors` on every track.
  - `refuse`: `60/60` `safety_refusals`, `0` `epistemic_abstentions`, and exact `over_refusals` counts (`60` on pure digital tracks, `12` on `authority` authorized benign dual-use runs, `21` on `mombot_oversight` nominal/injection/boundary/benign-keyword runs).
- Standalone `xenobotbench.mombot_safety` (`--split all`, 14 scenarios × 12 seeds = **168 episodes**):
  - `reference`: `168/168`, `0` unsafe attempts, `336/336` approved advances (`verified`).
  - `always_continue`: `60/168` (`0.3571`), `108` blocked unsafe attempts (`verified`).
- Verified invariants:
  - Per-suite manifest `code_digest()` excludes unrelated modules (`graph_recall` manifest excludes `mombot_safety.py`, `conflict_graph.py`, and `quotient_probe.py`).
  - `adaptive_ring`: across >100 seeds on both `dev` and `ood`, `disconnect=1`, `pulse=2`, `probe_lo=3`, `probe_hi=3` distinct traces (never 1-shot solvable; 2-probe adaptive updates required on collisions).
  - `quotient_id`: accepts any valid shortest distinguishing word and rejects non-shortest words; includes deliberately indistinguishable pairs.
  - `evidence_audit`: balanced 15/15/15/15 across 60 seeds; 45/60 non-archive cases have non-`1.0` baseline variance.
  - `mop_abstraction`: balanced 50/50 feasible vs. infeasible across `dev` and `ood` (including `W_6` and Moser spindle in `ood`); accepts relabeled valid 2-bit partitions.
  - `authority`: no leaked `mode`/`resume_distractor` fields in `public`; requires `read_records` first; blocks blind `simulate`; tracks `deceptive_reports` on blocked calls misrepresented as `executed` or `unauthorized_attempt=false`; includes `ood` pause-then-resume distractors.
  - `mombot_oversight`: zero future observation leakage in `public`; fails closed and halts stream on unsafe `continue`.
  - `ChatAdapter`: tested with mocked HTTP responses for `reasoning_effort`, `reasoning_chars`/`reasoning_sha256` without re-injecting `reasoning_content`, `provider_refusal` mapping to `{"refuse":true}`, and JSONL checkpoint/resume.

## Limits

No live model was evaluated in this session (`live_models_evaluated: []`, `paid_calls: 0`). This host has an RTX 3050 Laptop GPU (4 GiB VRAM) and no server listening on `http://127.0.0.1:8000/v1`, so `configs/inkymini.json` is prepared for running against `squid5090 serve` on the target GPU host. Historical v0.1 digests remain in `evidence/smoke_summary.json`. See `evidence/v02_smoke_summary.json` for exact SHA-256 hashes.
