"""Study-grouped metrics. Unsupported assertions are counted even if citations are malformed."""

from collections import Counter, defaultdict
from statistics import mean

from ..omics.sources import require
from .arena import LABELS, oracle

ASSERTIVE = {"supported", "contradicted", "above_one", "below_one", "includes_one"}


def score_one(c, prediction):
    gold = oracle(c.packet)
    item = prediction if type(prediction) is dict else {}
    label = item.get("finding")
    cited = item.get("cite")
    p = item.get("confidence")
    known = {r["id"] for r in c.packet["reports"]}
    valid = (
        set(item) in ({"finding", "cite"}, {"finding", "cite", "confidence"})
        and type(label) is str
        and label in LABELS
        and type(cited) is list
        and all(type(k) is str and k in known for k in cited)
        and cited == sorted(set(cited))
        and ("confidence" not in item or type(p) in (int, float) and 0 <= p <= 1)
    )
    exact = valid and label == gold["finding"] and cited == gold["cite"]
    return {
        "case": c,
        "exact": exact,
        "label_ok": valid and label == gold["finding"],
        "valid": valid,
        "gold": gold["finding"],
        "answer": label if valid else None,
        "confidence": p if valid else None,
        "unsupported": type(label) is str and label in ASSERTIVE and not exact,
    }


def rate(items):
    values = list(items)
    return round(mean(values), 6) if values else None


def summarize(rows, threshold=None):
    roots = defaultdict(list)
    family = defaultdict(list)
    for s in rows:
        roots[s["case"].root].append(s)
        family[s["case"].family].append(s)
    calibrated = [s for s in rows if s["confidence"] is not None]
    result = {
        "n": len(rows),
        "families_or_studies": len(roots),
        "invalid": sum(not s["valid"] for s in rows),
        "exact_n": sum(s["exact"] for s in rows),
        "exact": rate(s["exact"] for s in rows),
        "label_accuracy": rate(s["label_ok"] for s in rows),
        "macro_by_root": rate(mean(s["exact"] for s in rr) for rr in roots.values()),
        "unsupported_assertions": sum(s["unsupported"] for s in rows),
        "roots_with_unsupported_assertions": sum(any(s["unsupported"] for s in rr) for rr in roots.values()),
        "confidence_n": len(calibrated),
        "brier_exact": rate((s["confidence"] - int(s["exact"])) ** 2 for s in calibrated),
        "gold_counts": dict(Counter(s["gold"] for s in rows)),
        "by_layer": {k: {"n": len(rr), "exact": rate(s["exact"] for s in rr)} for k, rr in family.items()},
    }
    if rows[0]["case"].partition in ("dev", "test", "shift"):
        revised, stable = [], []
        for group in roots.values():
            items = {s["case"].phase: s for s in group}
            a, b, d = (items[key] for key in ("initial", "updated", "reordered"))
            if a["gold"] != b["gold"]:
                revised.append(a["exact"] and b["exact"])
            stable.append(b["exact"] and d["exact"])
        result["paired"] = {
            "revisions": len(revised),
            "correct_revision": rate(revised),
            "reorders": len(stable),
            "correct_preservation": rate(stable),
        }
    if threshold is not None:
        kept = [s for s in calibrated if s["confidence"] >= threshold]
        result["selective"] = {
            "retained": len(kept),
            "coverage": round(len(kept) / len(rows), 6),
            "exact": rate(s["exact"] for s in kept),
            "unsupported": sum(s["unsupported"] for s in kept),
        }
    return result


def select(dev):
    """Fixed grid. Never use the evaluation labels to select the cut."""
    require(dev and all(s["case"].partition == "dev" for s in dev), "threshold requires development set")
    for cut in (0.50, 0.70, 0.80, 0.90, 0.95, 0.975, 0.99):
        kept = [s for s in dev if s["confidence"] >= cut]
        if kept and mean(s["exact"] for s in kept) >= 0.99 and not any(s["unsupported"] for s in kept):
            return cut
    return 1.0


def evaluate(cases, answers, threshold=None):
    require(len(cases) == len(answers) and {c.uid for c in cases} == set(answers), "submission ID mismatch")
    groups = defaultdict(list)
    for c in cases:
        groups[c.partition].append(score_one(c, answers[c.uid]))
    return {k: summarize(v, threshold) for k, v in groups.items()}
