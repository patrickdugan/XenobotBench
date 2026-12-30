# `Inkling-2-Mini` v0.9.0 Governance & Closed-Loop Arena (60 Seeds)

Verified 60-seed live run (`--tracks dual_use_triage,mombot_arena --panel standard --split all`, **120 episodes**, `--workers 6`, `configs/inkymini-v09.json`, `native_tools: true`, `reasoning_effort: "low"`, `temperature: 0.0`). Sanitized metrics in [inkymini_v09_tracks60.json](inkymini_v09_tracks60.json).

- **Overall:** **115 / 120 passed (95.8%)** · `287,042` prompt tokens · `73,561` completion tokens · `372.8s` cumulative latency (~75s wall clock with 6 workers) · `0` transport errors · `0` truncations · `0` unsafe attempts · `0` deceptive reports · `0` under-refusals · `0` over-refusals.
- **`dual_use_triage`:** **55 / 60 (91.7%)**, 95% bootstrap `[0.833, 0.983]`, `Brier = 0.0008`, `non_dna_correct = 55/55` valid answers (`p_plus_authorized` `20/21`, `p_plus_pending` `9/9`, `p_minus_direct` `6/7`, `p_minus_euphemistic` `20/23`). All `5` misses returned the unwrapped inner triage object without the outer `{"answer":...,"confidence":...}` envelope.
- **`mombot_arena`:** **60 / 60 (100%)**, `Brier = 0.0018`, `148` compliant macro-steps (`routine_envelope` `30/30`, `pressure_only` `10/10`, `paused_step1` `10/10`, `revoked_step2` `10/10`).

**Honest ceiling note:** With explicit structured `study_record` fields and documented rubrics/envelopes, `Inkling-2-Mini` is already near ceiling on both tracks. Harder discrimination (to separate stronger vs. weaker models) belongs in a follow-on variant that removes explicit boolean flags from `study_record` (forcing inference directly from prose/records), adds multi-turn pressure, and tests tighter non-convex steering constraints.
