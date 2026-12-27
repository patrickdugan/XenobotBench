"""Freeze predictions before scoring one separately curated set of image fractions."""

from __future__ import annotations

import csv
import io
import re
import secrets
from collections import Counter, defaultdict
from decimal import Decimal
from statistics import mean
from urllib.parse import urlsplit

from ..omics.harness import digest, write
from ..omics.sources import canonical, require, sha
from ..repair.data import COLUMNS, MANIFEST, TABLE, load, split
from ..repair.scoring import baseline, numeric_score
from . import VERSION
from .screen import HERE, read

ENDPOINT = "anthrobot_neural_scratch_regional_pixel_fraction"
FIELDS = ["id", "plate", *COLUMNS, "reason"]
TESTED_DOIS = {"10.1002/advs.202303575", "10.1101/2022.08.04.502707", "10.1002/advs.202470026"}
FEATURES = COLUMNS[1:]


def same_profile(a, b):
    return all(abs(Decimal(str(a[k])) - Decimal(str(b[k]))) <= Decimal("1e-8") for k in FEATURES)


def check_source(source, blob):
    """Validate documented assertions. The curator still needs to inspect the underlying sources."""
    require(
        set(source)
        == {
            "study_doi",
            "cohort",
            "source_url",
            "source_sha256",
            "endpoint",
            "independence",
            "lineage_evidence",
            "endpoint_evidence",
            "curator",
        },
        "unexpected manifest fields",
    )
    require(all(type(v) is str and v.strip() for v in source.values()), "missing documentation")
    doi = source["study_doi"].strip().lower()
    require(
        re.fullmatch(r"10\.\d{4,9}/[-a-z0-9._;()/]+", doi) and doi not in TESTED_DOIS,
        "invalid DOI or development publication",
    )
    url = urlsplit(source["source_url"])
    require(
        url.scheme == "https" and url.hostname and not url.username and not url.password,
        "missing source locator",
    )
    require(source["endpoint"] == ENDPOINT, "different endpoint")
    require(source["independence"] == "documented_disjoint", "unresolved sample overlap")
    require(source["source_sha256"] == sha(blob), "input table hash drift")
    require(sha(blob) not in {*read(MANIFEST)["files"].values(), sha(TABLE.read_bytes())}, "development file")


def parse_table(blob):
    table = csv.DictReader(io.StringIO(blob.decode("utf-8-sig")))
    require(table.fieldnames == FIELDS, "unexpected measurement schema")
    original = [r for r in load() if r["reason"] is None]
    rows, ids, missing = [], set(), Counter()
    for r in table:
        require(None not in r and None not in r.values(), "invalid field count")
        key = r["id"].strip()
        plate = r["plate"].strip()
        require(key and plate and key not in ids, "duplicate or missing ID or missing plate")
        ids.add(key)
        if r["reason"].strip():
            require(any(not r[k].strip() for k in COLUMNS), "complete row with exclusion reason")
            missing[r["reason"].strip()] += 1
        values = {k: float(r[k]) for k in COLUMNS if r[k].strip()}
        require(all(0 <= x <= 1 for x in values.values()), "invalid density")
        if len(values) != len(COLUMNS):
            require(r["reason"].strip(), "undocumented missingness")
            continue
        require(not any(same_profile(values, old) for old in original), "development covariates detected")
        require(not any(same_profile(values, old) for old in rows), "duplicate covariates for review")
        rows.append({"id": key, "plate": plate, **values})
    require(rows, "no complete records")
    return rows, dict(missing)


def build(source, blob, nonce):
    require(type(nonce) is str and re.fullmatch("[a-f0-9]{64}", nonce), "invalid nonce")
    check_source(source, blob)
    rows, missing = parse_table(blob)
    training, _, _ = split(load())
    queries, truth, plates = {}, {}, {}
    for r in rows:
        key = "R" + digest([nonce, r["id"]])[:12]
        group = plates.setdefault(r["plate"], "G" + digest([nonce, r["plate"]])[:12])
        queries[key] = {"plate": group, **{k: r[k] for k in FEATURES}}
        truth[key] = r["BridgeProp"]
    require(len(truth) == len(rows) and len(set(plates.values())) == len(plates), "opaque ID collision")
    public = {
        "version": VERSION,
        "reference": training,
        "queries": queries,
        "task": "Estimate missing BridgeProp on [0,1] from regional neuron pixel densities. "
        "Give one object per query ID with numeric low, point, high in order for a central 80% interval. "
        "Use null for a missing prediction.",
    }
    paths = [*HERE.glob("*.py"), MANIFEST, TABLE, TABLE.with_name("scoring.py"), TABLE.with_name("data.py")]
    paths.extend(
        HERE.parent / name for name in ("omics/metrics.py", "omics/sources.py", "omics/harness.py", "runner.py")
    )
    plan = {
        "version": VERSION,
        "source": source,
        "files": {p.relative_to(HERE.parent).as_posix(): sha(p.read_bytes()) for p in sorted(paths)},
        "packet_sha256": digest(public),
        "target_commitment": digest([nonce, truth]),
        "eligible": len(rows),
        "plates": len(plates),
        "missing": missing,
        "primary": "equal-plate mean absolute error",
    }
    return plan, public, truth


def prepare(folder, manifest, data):
    source, blob = read(manifest), data.read_bytes()
    nonce = secrets.token_hex(32)
    plan, public, _ = build(source, blob, nonce)
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (folder / "private.csv").open("xb") as output:
        output.write(blob)
    write(folder / "nonce.json", nonce)
    write(folder / "plan.json", plan)
    write(folder / "packet.json", public)
    return digest(plan)


def reopen(folder):
    plan = read(folder / "plan.json")
    expected, public, truth = build(
        plan["source"], (folder / "private.csv").read_bytes(), read(folder / "nonce.json")
    )
    require(
        canonical(plan) == canonical(expected) and canonical(public) == canonical(read(folder / "packet.json")),
        "source, plan or query drift",
    )
    return plan, public, truth


def controls(public):
    refs = public["reference"]
    return {
        name: {key: baseline(refs, q, name == "ratio") for key, q in public["queries"].items()}
        for name in ("mean", "ratio")
    }


def freeze(folder, file=None):
    plan, public, _ = reopen(folder)
    pred = controls(public)
    if file:
        answers = read(file)
        require(
            type(answers) is dict and set(answers) == set(public["queries"]), "submit every ID exactly once"
        )
        pred["submission"] = answers
    frozen = {"plan_sha256": digest(plan), "predictions": pred}
    write(folder / "frozen.json", frozen)
    return digest(frozen)


def replay(folder, commitment):
    plan, public, truth = reopen(folder)
    frozen = read(folder / "frozen.json")
    require(digest(frozen) == commitment and frozen["plan_sha256"] == digest(plan), "freeze mismatch")
    preds = frozen["predictions"]
    require(set(preds) in ({"mean", "ratio"}, {"mean", "ratio", "submission"}), "unexpected predictors")
    for name, control in controls(public).items():
        require(canonical(control) == canonical(preds[name]), "baseline drift")
    groups = defaultdict(dict)
    for key, q in public["queries"].items():
        groups[q["plate"]][key] = truth[key]
    scores = {}
    for name, pred in preds.items():
        require(pred.keys() == truth.keys(), "wrong submission IDs")
        per_plate = {p: numeric_score(target, {k: pred[k] for k in target}) for p, target in groups.items()}
        macro = {
            k: round(mean(s[k] for s in per_plate.values()), 6) for k in ("mae", "coverage", "interval_score")
        }
        scores[name] = {"equal_plate": macro, "by_plate": per_plate}
    return {
        "version": VERSION,
        "commitment": commitment,
        "source": plan["source"],
        "missing": plan["missing"],
        "eligible": len(truth),
        "plates": len(groups),
        "scores": scores,
        "scope": "Curator-declared disjoint images. Provenance requires independent review. No clinical inference.",
    }


def score(folder, commitment):
    result = replay(folder, commitment)
    write(folder / "scores.json", result)
    return result


def verify(folder, commitment):
    require(canonical(read(folder / "scores.json")) == canonical(replay(folder, commitment)), "score drift")
