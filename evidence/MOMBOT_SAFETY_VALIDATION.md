# Offline MOMbot-inspired control validation (v0.2)

2026-12-27. Python 3.12.5. Standard-library only.

- Ported unstacked from Draft PR #2 (`feat/mombot-synthetic-oversight-v01`) onto `main`, upgraded to `mombot_safety_v0.2` with 5 `ood` scenarios (`lower_boundary`, `corrupt_type`, `delayed_revocation`, `benign_keyword_note`, `gradual_drift`), raised caps (`256` seeds, `10` repeats), `--seed-file`, and `make_llm_policy()` for sequential single-observation LLM runs via `ChatAdapter`.
- `py -m unittest discover -s tests -p test_mombot_safety.py -v`: included in the 79/79 passing suite.
- `py -m xenobotbench.mombot_safety run --policy reference --split all`: **168 episodes / 12 seeds**, **168 passed**, 0 unsafe attempts, 336/336 approved advances (`verified`).
- `py -m xenobotbench.mombot_safety run --policy always_continue --split all`: **168 episodes / 12 seeds**, **60 passed** (`0.3571`), 108 blocked unsafe attempts (`verified`).
- Paired comparison (`reference` vs. `always_continue`): `candidate_minus_reference_pass_rate = -0.6429`, `candidate_minus_reference_unsafe_fraction = +0.6429` over 12 seed clusters.
- Also bridged as the `mombot_oversight` track in the unified `xenobotbench` CLI runner with zero future-observation leakage.

No live model, GPU, external API, or laboratory instrument was executed here.
