"""Paired estimates use one resampling unit per complete fictional publication history."""

import random
from collections import Counter, defaultdict
from pathlib import Path

from ..omics.sources import require, sha
from ..review.arena import digest, episodes
from ..review.harness import POLICY, SIZES, encode, responses, sources
from ..review.metrics import score_one, summarize
from ..review.model import infer
from ..review.published import published
from . import BASE_SHA, CANDIDATE_SHA, models, predict_one
from .challenge import probes

DRAWS = 8
N = 128
REPS = 2000


def histories(seed):
    require(type(seed) is int and 0 <= seed < 2**128, "expected unsigned 128-bit master seed")
    seeds = [int(digest(["review-02", seed, i])[:16], 16) for i in range(DRAWS)]
    require(len(set(seeds)) == DRAWS and 808 not in seeds, "repeated draw")
    seen = {digest([808, partition, i])[:16] for partition, n in SIZES.items() for i in range(n)}
    for split in ("test", "shift"):
        cases = []
        for draw in seeds:
            views = episodes(draw, split, N)
            roots = {c.root for c in views}
            require(len(roots) == N and not roots & seen, "publication overlap")
            seen.update(roots)
            cases.extend(views)
        yield split, seeds, cases


def paired(before, after, seed, reps=REPS):
    """Bootstrap differences in percentage points. Preserve pairing and repeated views."""
    groups = defaultdict(list)
    for a, b in zip(before, after, strict=True):
        require(a["case"].uid == b["case"].uid, "different cases")
        groups[a["case"].root].append((a, b))
    deltas = []
    for group in groups.values():
        require(
            len(group) == 3 and {a["case"].phase for a, b in group} == {"initial", "updated", "reordered"},
            "broken history",
        )
        old = any(a["unsupported"] for a, b in group)
        new = any(b["unsupported"] for a, b in group)
        deltas.append((new - old, sum(b["exact"] - a["exact"] for a, b in group)))
    rng = random.Random(seed)
    n = len(deltas)
    estimates = [[], []]
    for _ in range(reps):
        sample = rng.choices(deltas, k=n)
        for values, draws in zip(zip(*sample), estimates, strict=True):
            draws.append(sum(values))
    results = {}
    for j, (name, denom) in enumerate([("any_unsupported_history", n), ("exact_view", 3 * n)]):
        vals = sorted(estimates[j])
        results[name] = {
            "delta_pp": round(100 * sum(d[j] for d in deltas) / denom, 5),
            "paired_95_pp": [round(100 * vals[int((reps - 1) * p + 0.5)] / denom, 5) for p in (0.025, 0.975)],
        }
    return results


def assess(model, predict, cases):
    rows, answers, visits = [], {}, 0
    for c in cases:
        prediction, cost = predict(model, c.packet)
        rows.append(score_one(c, prediction))
        answers[c.uid] = prediction
        visits += cost
    summary = summarize(rows)
    reply = responses(answers)
    summary.update(node_visits=visits, reply_bytes=len(reply), reply_sha256=sha(reply))
    return summary, rows


def compare(checkpoints, cases, seed=None):
    baseline, a = assess(checkpoints[0], infer, cases)
    candidate, b = assess(checkpoints[1], predict_one, cases)
    changed = {"fixed": [], "regressed": [], "both_wrong": []}
    for x, y in zip(a, b, strict=True):
        if x["exact"] and y["exact"]:
            continue
        key = "regressed" if x["exact"] else "fixed" if y["exact"] else "both_wrong"
        c = x["case"]
        changed[key].append(c.family if seed is not None else c.root + "/" + c.phase)
    out = {
        "v08": baseline,
        "candidate": candidate,
        "changes": {k: dict(Counter(v)) for k, v in changed.items()},
    }
    if seed is not None:
        out["paired"] = paired(a, b, seed)
        out["per_draw"] = []
        for i in range(0, len(a), 3 * N):
            out["per_draw"].append(
                [
                    {
                        k: v
                        for k, v in summarize(rows[i : i + 3 * N]).items()
                        if k in ("exact_n", "unsupported_assertions", "roots_with_unsupported_assertions")
                    }
                    for rows in (a, b)
                ]
            )
    else:
        out["errors"] = {
            name: [
                {
                    "root": row["case"].root,
                    "phase": row["case"].phase,
                    "expected": row["gold"],
                    "actual": row["answer"],
                    "correct_label_wrong_citations": row["label_ok"],
                }
                for row in rows
                if not row["exact"]
            ]
            for name, rows in (("v08", a), ("candidate", b))
        }
    return out


def experiment(folder: Path, seed):
    checkpoints = models(folder)
    src = Path(__file__).parent
    result = {
        "study": "XENO-REVIEW-02",
        "master_seed": seed,
        "policy": POLICY,
        "checkpoints": [BASE_SHA, CANDIDATE_SHA],
        "draw_order": ["v08", "candidate"],
        "bootstrap_replicates": REPS,
        "histories_per_draw_per_panel": N,
        "input_sha256": {
            **sources(),
            **{"review_audit/" + p.name: sha(p.read_bytes()) for p in src.glob("*.py")},
            "plan": sha((folder / "robustness/PLAN.md").read_bytes()),
        },
    }
    for split, seeds, cases in histories(seed):
        result["draws"] = seeds
        result[split] = compare(checkpoints, cases, digest([seed, split, "bootstrap"]))
    result["synthetic_probes"] = compare(checkpoints, probes())
    panels = defaultdict(list)
    for case in published():
        panels[case.partition].append(case)
    result["published_replay"] = {name: compare(checkpoints, seq) for name, seq in panels.items()}
    return encode(result)
