"""Paired synthetic replication for the structured literature review task."""

import math
from pathlib import Path

from ..omics.sources import require, sha
from ..review.arena import audit, episodes
from ..review.harness import encode
from ..review.model import CLASSES, NAMES, classify, features, grow
from ..review.published import read

BASE_SHA = "ce283c177bf155263b0c889b55442f8e738a303049a568dc3fbf9f3bbc0eec1d"
CANDIDATE_SHA = "81c3b85068f42be0588e825097f212d22ab20e97c12468ef505b21fbd4c72b9b"
CANDIDATE_FEATURES = NAMES[:-3] + ["low_gt_one", "high_lt_one", "positive_ordered"]


def comparisons(q, row, rows):
    fields = features(q, row, rows)[:-3]
    values = [row.get(k) for k in ("low", "value", "high")]
    numeric = all(type(x) in (int, float) and math.isfinite(x) for x in values)
    lo, point, hi = values
    return fields + [
        int(numeric and lo > 1),
        int(numeric and hi < 1),
        int(numeric and 0 < lo <= point <= hi),
    ]


def fit():
    examples = []
    for case in episodes(808, "train", 640):
        if case.phase == "reordered":
            continue
        q, rows = case.packet["question"], case.packet["reports"]
        trace = audit(case.packet)
        for row in rows:
            label = trace[row["id"]]
            y = CLASSES.index(label) if label in CLASSES else 0
            examples.append((comparisons(q, row, rows), y))
    return {
        "features": CANDIDATE_FEATURES,
        "classes": list(CLASSES),
        "n": len(examples),
        "tree": grow(examples),
    }


def predict_one(model, packet):
    """Use learned splits and the same aggregation as v0.8, without the training labels."""
    labels, cited = set(), []
    confidence, visits = 1.0, 0
    rows = packet["reports"]
    for row in rows:
        x = comparisons(packet["question"], row, rows)
        label, probability, count = classify(model, x)
        confidence = min(confidence, probability)
        visits += count
        if label != "insufficient":
            labels.add(label)
            cited.append(row["id"])
    finding = "conflict" if len(labels) > 1 else next(iter(labels), "insufficient")
    return {"finding": finding, "cite": sorted(cited), "confidence": round(confidence, 6)}, visits


def models(folder: Path):
    old = folder / "pilot/reference/model.json"
    new = folder / "robustness/model.json"
    require(sha(old.read_bytes()) == BASE_SHA, "unexpected v0.8 checkpoint")
    require(sha(new.read_bytes()) == CANDIDATE_SHA, "unexpected candidate checkpoint")
    require(new.read_bytes() == encode(fit()), "candidate differs from locked training recipe")
    return read(old), read(new)
