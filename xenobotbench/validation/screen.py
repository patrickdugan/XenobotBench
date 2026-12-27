"""Reproduce the search inventory and verify the original fractions against integer counts."""

from __future__ import annotations

import io
import zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path

from ..omics.sources import canonical, require, sha
from ..repair.data import COLUMNS, MANIFEST, audit, cells, load
from ..runner import strict_json
from . import VERSION

HERE = Path(__file__).parent
HEADERS = ["Name", "Total", "Bridge", "NeuronUp", "NeuronDown", "AdjLeft", "AdjRight", "FarLeft", "FarRight"]


def read(path):
    return strict_json(path.read_text(encoding="utf-8"))


def extract_counts(repo):
    """The cached regional summaries and the CSV are excluded from this calculation."""
    raw = (repo / "Fig6" / "Fig6_ScarRaw.xlsx").read_bytes()
    require(sha(raw) == read(MANIFEST)["files"]["Fig6_ScarRaw.xlsx"], "unexpected workbook")
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        sheet = cells(archive, 2)
    letters = "ABCDEFGHI"
    require([sheet[f"{k}1"] for k in letters] == HEADERS, "unexpected count fields")
    records = []
    for i in range(2, 11):
        fields = [sheet[f"{k}{i}"] for k in letters]
        record = {"id": fields[0], "reason": sheet.get(f"R{i}")}
        if record["reason"] is None:
            record["counts"] = [int(x) for x in fields[1:]]
        else:
            require(fields[1:] == ["NA"] * 8, "partial raw counts")
            record["counts"] = None
        records.append(record)
    return records


def recompute(counts):
    n, bridge, up, down, left, right, far_left, far_right = counts
    require(n > 0 and all(type(v) is int and 0 <= v <= n for v in counts), "invalid pixel count")
    return [
        Fraction(bridge, n),
        Fraction(up + down, 2 * n),
        Fraction(left + right, 2 * n),
        Fraction(far_left + far_right, 2 * n),
    ]


def check_counts(records):
    by_id = {r["id"]: r for r in records}
    rows = load()
    require(len(by_id) == len(records) == len(rows), "duplicate or missing count record")
    errors = []
    missed = Counter()
    for r in rows:
        source = by_id[r["id"]]
        require(source["reason"] == r["reason"], "changed missingness")
        if r["reason"]:
            require(source["counts"] is None, "missing record has counts")
            missed[r["reason"]] += 1
            continue
        for k, value in zip(COLUMNS, recompute(source["counts"]), strict=True):
            error = abs(value - Fraction(str(r[k])))
            require(error <= Fraction(1, 2_000_000_000), f"fraction drift in {r['id']} {k}")
            errors.append(error)
    return {
        "records": len(rows),
        "complete": len(rows) - sum(missed.values()),
        "missing": dict(missed),
        "matching_cells": len(errors),
        "max_absolute_rounding_error": float(max(errors)),
        "additional_observations": 0,
    }


def screen(folder):
    ledger = read(folder / "review.json")
    search = read(folder / "search.json")
    require(sha((folder / "search.json").read_bytes()) == ledger["search_sha256"], "inventory drift")
    indices = {}
    for query in search["queries"]:
        ids = query["ids"]
        require(len(ids) == len(set(ids)) <= query["limit"], "invalid search page")
        indices.setdefault(query["index"], set()).update(ids)
    require(set.union(*indices.values()) == set(search["catalog"]), "catalog inconsistent with queries")
    sources = ledger["decisions"]
    require(len({s["key"] for s in sources}) == len(sources), "duplicate decision")
    for candidate in sources:
        require(
            candidate["reason"]
            and candidate["status"] in {"development", "incompatible", "unverified", "eligible"},
            "invalid decision for this closed review",
        )
        require(set(candidate["records"]) <= search["catalog"].keys(), "invalid literature ID")
    decisions = Counter(c["status"] for c in sources)
    counts = folder / "counts.json"
    require(sha(counts.read_bytes()) == ledger["counts_sha256"], "count table drift")
    return {
        "version": VERSION,
        "review_sha256": sha((folder / "review.json").read_bytes()),
        "searches": len(search["queries"]),
        "within_index_unique_ids": {k: len(v) for k, v in indices.items()},
        "reviewed_leads": dict(decisions),
        "source_check": check_counts(read(counts)),
        "external_validation": {
            "status": "awaiting_separate_evaluation"
            if decisions["eligible"]
            else "no_qualifying_cohort_identified",
            "scored_rows": 0,
            "performance": None,
        },
    }


def verify_review(folder, repo=None):
    expected = screen(folder)
    require(canonical(read(folder / "report.json")) == canonical(expected), "review report drift")
    if repo:
        audit(repo)
        require(extract_counts(repo) == read(folder / "counts.json"), "raw count drift")
        raw = (repo / "Fig5" / "Traversal.csv").read_bytes()
        require(sha(raw) == read(folder / "review.json")["traversal_sha256"], "traversal drift")
        require("BridgeProp" not in raw.decode("utf-8-sig").splitlines()[0], "check updated endpoint")
    return expected
