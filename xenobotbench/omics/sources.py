"""Verify a small curated ledger and optionally re-extract it from pinned local files."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
import struct
from collections import Counter
from pathlib import Path

MANIFEST = Path(__file__).with_name("manifest.json")
GROUPS = {
    "Progenitor_Cells": "Prog",
    "Day_0_Bots": "D0",
    "Day_10_Bots": "D10",
    "Day_10_Bridge_Bots": "Bridge",
    "ALI_Culture": "ALI",
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def extract_series(matrix: bytes, tpm: bytes, report: bytes) -> list[dict]:
    """Read only this digest-checked XDR v3 numeric matrix, column major.

    The two gzip envelopes are part of this specific GEO deposit. Never execute
    R, HTML or any code from a source. Only retain per-library aggregate counts.
    """
    text = gzip.decompress(matrix).decode()
    fields = {row[0]: row[1:] for row in csv.reader(text.splitlines(), delimiter="\t") if row}
    require(fields["!Series_geo_accession"] == ["GSE281379"], "wrong accession")
    data = gzip.decompress(gzip.decompress(tpm))
    rows, cols = 68974, 13
    require(
        data[:6] == b"X\n\0\0\0\3" and struct.unpack_from(">II", data, 23) == (526, rows * cols),
        "unexpected RDS header",
    )
    attrs = data[31 + 8 * rows * cols :]
    require(b"dim" + struct.pack(">IIII", 13, 2, rows, cols) in attrs, "unexpected dimensions")
    names = [s.decode() for s in re.findall(rb"[A-D]\d_P\d_[a-zA-Z0-9_]+", attrs)]
    report_text = gzip.decompress(report).decode()
    require(len(set(names)) == len(names) == cols and "22518 genes after" in report_text, "report drift")
    measured = {}
    for i, name in enumerate(names):
        require(f"\n{name}\n" in report_text, "TPM column absent from lab report")
        values = struct.unpack_from(f">{rows}d", data, 31 + 8 * rows * i)
        require(abs(sum(values) - 1_000_000) < 1 and min(values) >= 0, "invalid TPM")
        measured[name] = sum(v >= 1 for v in values)
    records = []
    for gsm, title in zip(fields["!Sample_geo_accession"], fields["!Sample_title"], strict=True):
        _, passage, suffix = title.split("_", 2)
        group = GROUPS[suffix.split("_Replicate_")[0]]
        # Do not silently expand or join the two Day 10 names lacking a replicate.
        prefix = title.split("_Replicate_")[0]
        col = title if title in measured else prefix if prefix in measured else None
        link = "exact" if col == title else "candidate_only" if col else "absent"
        records.append(
            {
                "gsm": gsm,
                "title": title,
                "group": group,
                "passage": passage,
                "donor": None,
                "column": col,
                "link": link,
                "features_ge_1_tpm": measured.get(col),
            }
        )
    require(Counter(r["column"] for r in records if r["column"]) == Counter(names), "ambiguous aliases")
    return records


def extract_counts(data: bytes) -> list[dict]:
    return [
        {
            "method": r["analysis"],
            "contrast": r["contrast"],
            "total": int(r["DEGs"]),
            "up": int(r["up"]),
            "down": int(r["down"]),
        }
        for r in csv.DictReader(io.StringIO(data.decode()))
        if r["analysis"] in {"A_lab_13", "B_all22", "C1_passage_adjusted"}
    ]


def load():
    data = json.loads(MANIFEST.read_bytes())
    require(sha(canonical(data["ledger"]).encode()) == data["ledger_sha256"], "ledger checksum")
    ledger = data["ledger"]
    for item in ledger.values():
        require(
            item["source"] in data["sources"]
            and item["lineage"]
            and item["uncertainty"]
            and item["missingness"]
            and item["locator"]
            and item["matched_to"] == [],
            "incomplete provenance",
        )
        require(
            item["modality"] in {"transcriptomics", "morphology", "epigenetics", "proteomics"}, "unknown layer"
        )
    require(
        ledger["protein"]["value"] is None and data["sources"]["pride"]["accession"] is None,
        "no verified proteome",
    )
    samples = ledger["libraries"]["value"]
    require(
        len({s["gsm"] for s in samples}) == len(samples) == 22 and all(s["donor"] is None for s in samples),
        "invalid sample lineage",
    )
    require(
        Counter(s["link"] for s in samples) == {"absent": 9, "exact": 11, "candidate_only": 2},
        "unexpected column coverage",
    )
    for row in ledger["rerun"]["value"]:
        require(row["up"] + row["down"] == row["total"], "inconsistent DEG partition")
    return ledger


def audit(directory: Path) -> dict:
    """Input filenames are the basenames of the manifest mirror URLs."""
    ledger = load()
    sources = json.loads(MANIFEST.read_bytes())["sources"]
    files = {}
    for key, src in sources.items():
        if "mirror" in src:
            raw = (directory / src["mirror"].split("/")[-1]).read_bytes()
            require(sha(raw) == src["sha256"], f"source hash mismatch: {key}")
            files[key] = raw
    for key in ("original", "lifecycle"):
        require(json.loads(files[key])["doi"] == sources[key]["doi"], "wrong paper")
    require(
        "30 to 500 microns" in json.loads(files["original"])["abstract"]
        and ledger["diameter"]["value"] == [30, 500],
        "diameter drift",
    )
    abstract = json.loads(files["lifecycle"])["abstract"]
    require(
        "reduction of epigenetic age" in abstract
        and ledger["age"]["value"] == "decrease"
        and "remodeling of gene expression" in abstract,
        "abstract drift",
    )
    require(
        extract_series(files["geo"], files["tpm"], files["lab"]) == ledger["libraries"]["value"],
        "library mismatch",
    )
    require(extract_counts(files["reanalysis"]) == ledger["rerun"]["value"], "contrast mismatch")
    return {
        "verified_files": len(files),
        "libraries": 22,
        "tpm_columns": 13,
        "exact_links": 11,
        "contrasts": len(ledger["rerun"]["value"]),
    }
