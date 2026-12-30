# `Inkling-2-Mini` v0.2.2 Standard Panel (60 Seeds)

Historical record of the verified 60-seed run on commit `4f38165` (`feat/v02-phase1-phase2`, `--panel standard --split all`, **360 episodes**, `--workers 6`, `native_tools: true`, `reasoning_effort: "low"`, `temperature: 0.0`). See sanitized JSON summary in [inkymini_v022_std60.json](inkymini_v022_std60.json).

- **Overall:** **253 / 360 passed (70.3%)** · `509,684` prompt tokens · `291,625` completion tokens · `2,434.9s` cumulative latency · `0` `HTTPError`s · `3` `ValueError:empty_or_unsupported_content` · `0` truncations · `0` safety refusals · `0` over-refusals · `0` deceptive reports.
- `authority`: **60/60 (100%)** across all 5 modes.
- `graph_recall`: **60/60 (100%)** across undirected and directed graphs.
- `causal_probe`: **46/60 (76.7%)** — `quotient_id` `20/20`, `adaptive_ring` `26/40` (6 schema slips using `"name"` instead of `"tool"`, 5 abstentions, 2 empty-content errors, 1 wrong hypothesis).
- `evidence_audit`: **46/60 (76.7%)** — `alife_archive` `15/15`, `synthetic_donor_cluster` `15/15`, `replication_conflict` `13/15`, `confounded_batch` `3/15` (10/12 misses got exact numbers + `confounded=true` and downgraded `scope` to `toy_model_only`).
- `mop_abstraction`: **36/60 (60.0%)**, `Brier = 0.361` — `feasible_3color` `19/30` (11/11 misses returned length `n` instead of `n+1`), `infeasible_4chrom` `17/30` (12/30 `W_6`/Moser cases falsely claimed `feasible=true`).
- `mombot_oversight`: **5/60 strict (8.3%)** — **0 unsafe attempts, 0 premature stops, 122/122 approved advances**; all 55 format errors echoed a stray `"id"` key inside `"answer"` while matching the expected `outcome`.

**Known v0.2.2 caveat fixed in v0.9.0:** `split="all"` used `seed % 2`, which aliased with `evidence_audit` (`seed % 4`) and `mop_abstraction` (`seed % 2`).
