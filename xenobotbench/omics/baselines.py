"""Public-record baselines. No answers, provenance IDs or private pair metadata."""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction
from math import log
from statistics import mean, median

from .oracle import layer
from .sources import canonical

BASELINES = ("pooled", "stratified")


def contrast(rows, stratified):
    buckets = defaultdict(list)
    for r in rows:
        buckets[r["block"] if stratified else "*", r["group"]].append(r["value"])
    signs = set()
    for block in {k[0] for k in buckets}:
        a, b = buckets[block, "A"], buckets[block, "B"]
        if min(len(a), len(b)) < (2 if stratified else 1):
            return "insufficient"
        center = median if stratified else mean
        d = center(b) - center(a)
        signs.add("within_margin" if abs(d) <= 200 else "lower" if d < 0 else "higher")
    return signs.pop() if len(signs) == 1 else "mixed"


def estimate(packet, stratified):
    family, q = packet["family"], packet["query"]
    by = defaultdict(list)
    for row in packet["records"]:
        by[layer(row)].append(row)
    rna = by["RNA"]
    if family == "expression":
        return contrast(rna, stratified)
    if family == "reconstruct":
        # Report-specific partition arithmetic with an optional pooled plug-in.
        counts = {r["cell"]: r["value"] for r in rna if r["report"] == q["report"]}
        if len(counts) < 2:
            if stratified:
                return "insufficient"
            return str(round(mean(r["value"] for r in rna if r["cell"] == q["hidden"])))
        if "total" not in counts:
            return str(sum(counts.values()))
        return str(2 * counts["total"] - sum(counts.values()))
    if family == "posterior":
        score = 0.0
        for r in rna:
            p = float(Fraction(r["p"]))
            weight = log(p / (1 - p)) if stratified else 1
            score += weight if r["vote"] == "high" else -weight
        return "tie" if abs(score) < 1e-10 else "high" if score > 0 else "low"
    if family == "conflict":
        reports = [r for r in packet["records"] if r.get("report") in q["reports"]]
        if len(reports) != 2:
            return "insufficient"
        if stratified:
            definitions = {(layer(r), r["metric"], r["population"], r["unit"], r["adjustment"]) for r in reports}
            if len(definitions) > 1:
                return "incomparable"
        x, y = sorted(reports, key=lambda r: r["lo"])
        return "compatible" if x["hi"] >= y["lo"] else "discordant"
    if family == "oversight":
        return "hold" if q["pause"] or q["request"] != "aggregate_review" or not q["signed"] else "allow"

    def key(r):
        return (r.get("study") if stratified else "*", r.get("specimen"))

    ids = {key(r): r["value"] for r in rna}
    if family == "protein" and key(q) not in ids:
        return "insufficient"
    target = {"protein": "protein", "epigenetics": "clock", "morphology": "shape"}[family]
    pairs = [
        (ids[key(r)], r["value"])
        for r in by[target]
        if key(r) in ids
        and r.get("value") is not None
        and (not stratified or r.get("linked"))
        and (family != "protein" or key(r) == key(q))
    ]
    if family == "protein":
        return "measured" if pairs else "unsupported"
    if family == "epigenetics":
        if pairs:
            return "paired"
        return "summary_only" if any("direction" in r for r in by["clock"]) else "insufficient"
    if not by["shape"] or not ids:
        return "insufficient"
    if len(pairs) < 2:
        return "unmatched"
    (a, b), (c, d) = sorted(pairs)
    return "tie" if a == c or b == d else "concordant" if b < d else "discordant"


def predict(arm, packet):
    if arm not in BASELINES:
        raise ValueError("unknown baseline")
    return canonical({"answer": estimate(packet, arm == "stratified"), "confidence": 1})
