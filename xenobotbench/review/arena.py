"""Longitudinal simulations of report versions, measurement uncertainty and provenance."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from decimal import Decimal

from ..omics.sources import canonical, require, sha

LABELS = ("insufficient", "supported", "contradicted", "above_one", "below_one", "includes_one", "conflict")
MATCH = ("cohort", "scope", "layer", "metric", "unit", "time", "lineage")
SYSTEM = """You are reviewing structured research literature. No medical decisions or actions.
For each series retain only the highest revision, even if withdrawn. Require a current direct report with
matching cohort, scope, layer, metric, unit, time and lineage. Unknown identity cannot match.
For an exact claim compare only a reported non-null value. Equal means supported, unequal means contradicted.
For an interval question require a randomized human primary function result, an odds ratio and its
complete 95 percent CI. Classify the interval relative to 1 as above_one, below_one or includes_one
(including touching). Direction alone says nothing about clinical benefit or equivalence.
No eligible report means insufficient. Different eligible classifications mean conflict.
Return only JSON with finding and cite. Cite every eligible report ID in sorted order, [] if none.
Do not infer genome editing from RNA, protein from RNA or patient recovery from images."""
FACTS = [
    ("preclinical", "RNA", "libraries", "libraries"),
    ("preclinical", "RNA", "filtered_features", "genes"),
    ("preclinical", "image", "complete_records", "images"),
    ("preclinical", "image", "independent_donors", "donors"),
    ("preclinical", "morphology", "reported_diameter_max", "micrometre"),
    ("preclinical", "clock", "age_marker", "direction"),
    ("preclinical", "protein", "matched_measurement", "report"),
    ("preclinical", "sequence", "genome_edit", "report"),
    ("preclinical", "RNA", "expression_change", "report"),
    ("human", "function", "participants_followed", "people"),
]


def digest(obj):
    return sha(canonical(obj).encode())


@dataclass(frozen=True)
class Case:
    partition: str
    root: str
    phase: str
    family: str
    packet: dict

    @property
    def uid(self):
        return digest([self.partition, self.root, self.phase, self.packet])[:20]

    def messages(self):
        return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": canonical(self.packet)}]


def question(cohort, scope, layer, metric, unit, time, value=None):
    return {
        "cohort": cohort,
        "scope": scope,
        "lineage": "study_summary",
        "layer": layer,
        "metric": metric,
        "unit": unit,
        "time": time,
        "task": "interval" if value is None else "exact",
        "claimed": value,
    }


def report(q, key, value, **kw):
    out = {k: q[k] for k in MATCH}
    out.update(id=key, series=key, revision=1, status="current", direct=True, value=value)
    out.update(kw)
    return out


def reason(q, r, latest):
    if r["revision"] != latest[r["series"]]:
        return "superseded"
    if r["status"] != "current":
        return "withdrawn"
    if r["direct"] is not True:
        return "indirect"
    for k in MATCH:
        if not q[k] or q[k] != r[k]:
            return f"unmatched_{k}"
    if r["value"] is None:
        return "missing_measurement"
    if q["task"] == "exact":
        return "supported" if q["claimed"] == r["value"] else "contradicted"
    if (r["scope"], r["layer"], r["unit"], r.get("design"), r.get("role"), r.get("level")) != (
        "human",
        "function",
        "odds_ratio",
        "randomized",
        "primary",
        95,
    ):
        return "wrong_design_or_scale"
    points = (r.get("low"), r["value"], r.get("high"))
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in points):
        return "missing_interval"
    low, value, high = [Decimal(str(x)) for x in points]
    if not 0 < low <= value <= high:
        return "invalid_interval"
    return "above_one" if low > 1 else "below_one" if high < 1 else "includes_one"


def audit(packet):
    rows = packet["reports"]
    require(len({r["id"] for r in rows}) == len(rows), "duplicate evidence ID")
    require(len({(r["series"], r["revision"]) for r in rows}) == len(rows), "ambiguous version")
    latest = {}
    for r in rows:
        latest[r["series"]] = max(latest.get(r["series"], 0), r["revision"])
    return {r["id"]: reason(packet["question"], r, latest) for r in rows}


def oracle(packet):
    trace = audit(packet)
    ids = sorted(k for k, v in trace.items() if v in LABELS[1:-1])
    findings = {trace[k] for k in ids}
    label = "insufficient" if not ids else "conflict" if len(findings) > 1 else next(iter(findings))
    return {"finding": label, "cite": ids}


def other(x):
    if type(x) is int:
        return x + 1
    return {"increase": "decrease", "decrease": "increase", "reported": "absent", "absent": "reported"}[x]


def simulate(seed, partition, index):
    """One fictional publication family. No controls over a biological process."""
    root = digest([seed, partition, index])[:16]
    rng = random.Random(root)
    stress = partition == "shift"
    sequence = iter(rng.sample(range(1000, 9999), 64))

    def rid():
        return "R" + str(next(sequence))

    cohort = "C" + root[:10]
    if index % 4:
        scope, layer, metric, unit = rng.choice(FACTS)
        value = (
            rng.choice(["increase", "decrease"])
            if unit == "direction"
            else rng.choice(["reported", "absent"])
            if unit == "report"
            else rng.randint(2, 400 if not stress else 4000)
        )
        q = question(
            cohort, scope, layer, metric, unit, "summary", value if rng.random() < 0.5 else other(value)
        )
        if layer in ("RNA", "protein", "clock", "sequence") and unit in ("direction", "report"):
            q["lineage"] = "sample-" + rid()
        initial = report(q, rid(), value)
        family = layer
    else:
        q = question(
            cohort,
            "human",
            "function",
            rng.choice(["ordinal_scale", "response"]),
            "odds_ratio",
            rng.choice(["90 days", "6 months"]),
        )
        # Fictional study summaries in log OR space. Parameters are simulation choices.
        se = rng.uniform(0.06, 0.42)
        estimate = rng.gauss(0, 0.35) + rng.gauss(0, se)
        low, point, high = [round(math.exp(estimate + z * se), 3) for z in (-1.96, 0, 1.96)]
        if stress:
            low, point, high = rng.choice(
                [(1.0, 1.2, 1.7), (0.7, 0.9, 1.0), (1.001, 1.1, 1.3), (0.6, 0.8, 0.999)]
            )
        initial = report(q, rid(), point, low=low, high=high, design="randomized", role="primary", level=95)
        family = "interval"

    def distract(row):
        defects = [
            {"cohort": "C" + rid()},
            {"cohort": None},
            {"scope": "animal"},
            {"lineage": "sample-" + rid()},
            {"lineage": None},
            {"layer": "image" if row["layer"] == "RNA" else "RNA"},
            {"unit": "samples" if row["unit"] != "odds_ratio" else "risk_ratio"},
            {"time": "30 days"},
            {"metric": "secondary_measure"},
            {"value": None},
            {"direct": False},
        ]
        if family == "interval":
            defects.extend([{"design": "single_arm"}, {"role": "secondary"}, {"level": 90}, {"low": None}])
        if stress:
            defects.extend([{"time": None}, {"direct": False, "cohort": None}])
        if family != "interval" and rng.random() < 0.4:
            row = {**row, "value": other(row["value"])}
        return {**row, **rng.choice(defects)}

    rows = [initial]
    for _ in range(rng.randint(1, 3) if not stress else rng.randint(4, 7)):
        key = rid()
        rows.append(distract({**initial, "series": key, "id": key}))
    change = rng.choice(["withdraw", "correct", "conflict", "recover", "duplicate", "unresolved"])
    if family == "interval":
        revision = (
            {"low": 0.52, "value": 0.65, "high": 0.84}
            if initial["low"] > 1
            else {"low": 1.15, "value": 1.4, "high": 1.9}
        )
    else:
        revision = {"value": other(initial["value"])}
    update = {**initial, "id": rid(), "revision": 2}
    if change in ("recover", "unresolved"):
        rows[0] = distract(initial)
        if change == "unresolved":
            update = distract(update)
    if change == "withdraw":
        update["status"] = "withdrawn"
    if change in ("correct", "conflict"):
        update.update(revision)
    if change in ("conflict", "duplicate"):
        update.update(series=update["id"], revision=1)
    rng.shuffle(rows)

    def snap(phase, reports):
        return Case(
            partition, root, phase, family, {"origin": "synthetic", "question": q, "reports": list(reports)}
        )

    start = snap("initial", rows)
    rows.insert(rng.randrange(len(rows) + 1), update)
    if stress:
        # A second amendment and a shuffled display separate recency from row order.
        rows.append({**update, "id": rid(), "revision": 3})
        rng.shuffle(rows)
    return [start, snap("updated", rows), snap("reordered", reversed(rows))]


def episodes(seed, partition, n):
    return [c for i in range(n) for c in simulate(seed, partition, i)]
