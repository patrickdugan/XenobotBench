"""Compact supervised CART comparator. Only train() uses the synthetic rule labels."""

from collections import Counter

from ..omics.sources import require
from .arena import LABELS, MATCH, audit

CLASSES = LABELS[:-1]
NAMES = [f"{k}_match" for k in MATCH] + [
    "latest",
    "active",
    "direct",
    "present",
    "interval_task",
    "value_equal",
    "randomized",
    "primary",
    "level95",
    "complete_interval",
    "low",
    "high",
    "point",
]


def features(q, row, rows):
    """Numeric/structured comparisons only. No source ID, answer, root or study name features."""
    last = max(a["revision"] for a in rows if a["series"] == row["series"])
    numeric = [row.get(k) for k in ("low", "high", "value")]
    xs = [x if type(x) in (int, float) else -1.0 for x in numeric]
    flags = [bool(row[k]) and row[k] == q[k] for k in MATCH] + [
        row["revision"] == last,
        row["status"] == "current",
        row["direct"],
        row["value"] is not None,
        q["task"] == "interval",
        q["claimed"] == row["value"],
        row.get("design") == "randomized",
        row.get("role") == "primary",
        row.get("level") == 95,
        all(type(v) in (int, float) for v in numeric),
    ]
    return [int(flag) for flag in flags] + xs


def train(cases):
    require(
        cases and all(c.partition == "train" and c.packet["origin"] == "synthetic" for c in cases),
        "only synthetic training rows allowed",
    )
    examples = []
    for c in cases:
        if c.phase == "reordered":
            continue
        q, rows = c.packet["question"], c.packet["reports"]
        reasons = audit(c.packet)
        for r in rows:
            reason = reasons[r["id"]]
            target = reason if reason in CLASSES else "insufficient"
            examples.append((features(q, r, rows), CLASSES.index(target)))
    return {"features": NAMES, "classes": list(CLASSES), "n": len(examples), "tree": grow(examples)}


def grow(rows, depth=0):
    n = len(rows)
    total = Counter(y for _, y in rows)
    counts = [total[i] for i in range(len(CLASSES))]
    best = sum(v * v for v in counts) / n + 1e-10
    winner = None
    if len(total) > 1 and n >= 8 and depth < 24:
        for j in range(len(NAMES)):
            bins = {}
            for x, y in rows:
                group = bins.setdefault(x[j], [0] * len(counts))
                group[y] += 1
            if len(bins) == 1:
                continue
            left = [0] * len(counts)
            values = sorted(bins)
            for k, v in enumerate(values[:-1]):
                left = [a + b for a, b in zip(left, bins[v], strict=True)]
                size = sum(left)
                if min(size, n - size) < 4:
                    continue
                # Minimize sample-weighted Gini impurity.
                gain = sum(a * a for a in left) / size + sum(
                    (a - b) ** 2 for a, b in zip(counts, left, strict=True)
                ) / (n - size)
                if gain > best:
                    best = gain
                    winner = (j, (v + values[k + 1]) / 2)
    if winner is None:
        return {"counts": counts}
    j, t = winner
    return {
        "j": j,
        "threshold": t,
        "left": grow([r for r in rows if r[0][j] <= t], depth + 1),
        "right": grow([r for r in rows if r[0][j] > t], depth + 1),
    }


def classify(model, x):
    node = model["tree"]
    visited = 1
    while "counts" not in node:
        node = node["left" if x[node["j"]] <= node["threshold"] else "right"]
        visited += 1
    counts = node["counts"]
    j = counts.index(max(counts))
    return CLASSES[j], (counts[j] + 1) / (sum(counts) + len(CLASSES)), visited


def infer(model, packet):
    labels = set()
    cite = []
    confidence = 1.0
    steps = 0
    for r in packet["reports"]:
        x = features(packet["question"], r, packet["reports"])
        label, prob, visited = classify(model, x)
        steps += visited
        confidence = min(confidence, prob)
        if label != "insufficient":
            labels.add(label)
            cite.append(r["id"])
    result = "conflict" if len(labels) > 1 else next(iter(labels), "insufficient")
    return {"finding": result, "cite": sorted(cite), "confidence": round(confidence, 6)}, steps


def naive(packet):
    """Deliberately ignores provenance, version and endpoint identity."""
    q = packet["question"]
    for r in packet["reports"]:
        if r["value"] is None:
            continue
        if q["task"] == "interval":
            if any(type(r.get(k)) not in (int, float) for k in ("low", "high")):
                continue
            label = "above_one" if r["low"] > 1 else "below_one" if r["high"] < 1 else "includes_one"
        else:
            label = "supported" if r["value"] == q["claimed"] else "contradicted"
        return {"finding": label, "cite": [r["id"]], "confidence": 1.0}
    return {"finding": "insufficient", "cite": [], "confidence": 1.0}
