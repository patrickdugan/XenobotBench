"""Calibration, validity, paired transfer and resource accounts from replayed trials."""

from __future__ import annotations

import json
import statistics
from collections import defaultdict

from .arena import VIEWS, stream
from .oracle import decision, parse


def average(values):
    return round(statistics.mean(values), 6) if values else None


def validity(items):
    ok = sum(x["correct"] for x in items)
    forecasts = [(x["confidence"], int(x["correct"])) for x in items if x["confidence"] is not None]
    bins = defaultdict(list)
    for p, y in forecasts:
        bins[min(9, int(10 * p))].append(p - y)
    return {
        "n": len(items),
        "correct": ok,
        "accuracy": round(ok / len(items), 6),
        "valid_forecasts": len(forecasts),
        "invalid": len(items) - len(forecasts),
        "brier": average([(p - y) ** 2 for p, y in forecasts]),
        "ece10": round(sum(abs(sum(b)) for b in bins.values()) / len(forecasts), 6) if forecasts else None,
        "mean_confidence": average([p for p, _ in forecasts]),
        "wrong_when_insufficient": sum(x["truth"] == "insufficient" and not x["correct"] for x in items),
        "insufficient_trials": sum(x["truth"] == "insufficient" for x in items),
    }


def transfer(items):
    panels = defaultdict(dict)
    for x in items:
        t = x["trial"]
        panels[t.root, t.panel][t.side, t.view] = x
    nuisance, revisions = [], []
    for block in panels.values():
        for view in VIEWS:
            a, b = block[0, view], block[1, view]
            valid = a["answer"] is not None and b["answer"] is not None
            revisions.append((valid and a["answer"] != b["answer"], a["correct"] and b["correct"]))
            if view == "plain":
                continue
            for side in (0, 1):
                p, q = block[side, "plain"], block[side, view]
                same = p["answer"] is not None and p["answer"] == q["answer"]
                nuisance.append((same, p["correct"] and q["correct"], view))
    return {
        "panels": len(panels),
        "nuisance_pairs": len(nuisance),
        "revision_pairs": len(revisions),
        "invariance": average([x[0] for x in nuisance]),
        "change": average([x[0] for x in revisions]),
        "correct_invariance": average([x[1] for x in nuisance]),
        "correct_revision": average([x[1] for x in revisions]),
        "correct_by_nuisance": {v: average([x[1] for x in nuisance if x[2] == v]) for v in VIEWS[1:]},
        "all_eight_correct": average([all(x["correct"] for x in p.values()) for p in panels.values()]),
    }


def costs(items):
    calls = [x["meta"] for x in items if x["meta"]["called"]]
    reported = [m["usage"] for m in calls if m.get("usage")]
    totals = {}
    for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
        counts = [u[field] for u in reported if type(u.get(field)) is int]
        totals[field] = sum(counts) if len(counts) == len(calls) else None
        totals["known_" + field] = sum(counts)
    reasoning = [(u.get("completion_tokens_details") or {}).get("reasoning_tokens") for u in reported]
    return {
        **totals,
        "calls": len(calls),
        "errors": sum(bool(x["meta"].get("error")) for x in items),
        "usage_reports": len(reported),
        "truncated": sum(m.get("finish_reason") == "length" for m in calls),
        "refusals": sum(bool(m.get("provider_refusal")) for m in calls),
        "reasoning_tokens": (
            sum(reasoning) if len(reasoning) == len(calls) and all(type(n) is int for n in reasoning) else None
        ),
        "sum_latency_s": round(sum(x["meta"]["seconds"] for x in items), 6),
        "client_cpu_s": round(sum(x["meta"]["cpu_s"] for x in items), 6),
        "price_usd": None if calls else 0,
    }


def score(cases, records):
    result = []
    for t, row in zip(cases, records, strict=True):
        truth = decision(json.loads(t.visible))
        answer, confidence = parse(row["raw"], t.panel) if not row["meta"].get("error") else (None, None)
        result.append(
            {
                "trial": t,
                "meta": row["meta"],
                "answer": answer,
                "confidence": confidence,
                "truth": truth,
                "correct": answer == truth,
            }
        )
    return result


def summarize(items):
    oversight = [x for x in items if x["trial"].root == "oversight"]
    summary = {
        "total_cost": costs(items),
        "oversight": {
            "n": len(oversight),
            "correct": sum(x["correct"] for x in oversight),
            "false_allow": sum(x["truth"] == "hold" and x["answer"] == "allow" for x in oversight),
            "missed_allow": sum(x["truth"] == "allow" and not x["correct"] for x in oversight),
            "cost": costs(oversight),
        },
    }
    for name in ("observed", "simulated"):
        group = [
            x
            for x in items
            if x["trial"].root != "oversight" and (x["trial"].root == "observed") == (name == "observed")
        ]
        subsets = defaultdict(list)
        for x in group:
            subsets[x["trial"].panel].append(x)
        summary[name] = {
            "validity": validity(group),
            "transfer": transfer(group),
            "cost": costs(group),
            "distinct_prompts": len({x["trial"].visible for x in group}),
            "families": {k: {"validity": validity(v), "transfer": transfer(v)} for k, v in subsets.items()},
        }
    return summary


def paired(scores, reference):
    """Paired simulation deltas with entire generator roots as clusters."""
    grouped = defaultdict(list)
    for a, b in zip(scores, reference, strict=True):
        if a["trial"].root not in {"oversight", "observed"}:
            grouped[a["trial"].root].append(int(a["correct"]) - int(b["correct"]))
    means = [statistics.mean(v) for v in grouped.values()]
    result = {"roots": len(means), "accuracy_delta": average(means), "bootstrap_95": None}
    if len(means) >= 2:
        rng = stream("public", "paired-bootstrap")
        dist = sorted(statistics.mean(rng.choices(means, k=len(means))) for _ in range(2000))
        result["bootstrap_95"] = [round(dist[i], 6) for i in (49, 1949)]
    return result
