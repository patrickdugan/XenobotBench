"""Manually abstracted aggregate evidence. These packets never enter fitting."""

from pathlib import Path

from ..omics.sources import require, sha
from ..runner import strict_json
from .arena import Case, oracle, question, report

HERE = Path(__file__).parent


def read(path):
    return strict_json(path.read_text(encoding="utf-8"))


def published():
    catalog = read(HERE / "sources.json")
    studies = read(HERE / "regenerative.json")
    for ctrl in catalog["controls"]:
        path = HERE.parent / ctrl["file"]
        require(sha(path.read_bytes()) == ctrl["sha256"], "source drift")
    raw = read(HERE.parent / "repair" / "observations.json")
    ledger = read(HERE.parent / "omics" / "manifest.json")["ledger"]
    records = []

    def add(group, root, name, q, rows, expected, citations):
        c = Case(
            group, root, name, q["layer"], {"origin": "published aggregate", "question": q, "reports": rows}
        )
        require(
            oracle(c.packet) == {"finding": expected, "cite": sorted(citations)}, f"extraction drift at {name}"
        )
        records.append(c)

    def aggregate(key, study, layer, metric, unit, value, source):
        q = question(study, "preclinical", layer, metric, unit, "summary", value)
        return report(q, key, value, source=source)

    image = "PMID38032125"
    omics = "PMID40479594"
    group = "GSE281379"
    a = [
        aggregate(
            "I01",
            image,
            "image",
            "complete_records",
            "images",
            sum(r["reason"] is None for r in raw),
            "PMID 38032125, Fig 6, complete rows in ScarRaw.csv",
        ),
        aggregate(
            "I02",
            image,
            "image",
            "distinct_plates",
            "plates",
            len({r["plate"] for r in raw}),
            "PMID 38032125, Fig 6, workbook plate labels",
        ),
        aggregate(
            "I03",
            image,
            "morphology",
            "reported_diameter_max",
            "micrometre",
            ledger["diameter"]["value"][1],
            "PMID 38032125, abstract, upper diameter bound",
        ),
    ]
    b = [
        aggregate(
            "R01",
            omics,
            "RNA",
            "expression_change",
            "report",
            ledger["expression"]["value"],
            "PMID 40479594, abstract, expression relative to source",
        ),
        aggregate(
            "E01",
            omics,
            "clock",
            "age_marker",
            "direction",
            ledger["age"]["value"],
            "PMID 40479594, abstract, epigenetic age",
        ),
        aggregate(
            "G01",
            group,
            "RNA",
            "libraries",
            "libraries",
            len(ledger["libraries"]["value"]),
            "GSE281379, GEO series metadata",
        ),
        aggregate(
            "G02",
            group,
            "RNA",
            "filtered_features",
            "genes",
            ledger["filtered"]["value"],
            "GSE281379, lab report, 13-column analysis",
        ),
    ]
    for key, rows in [(image, a), (omics, b)]:
        for row in rows:
            q = question(
                row["cohort"], row["scope"], row["layer"], row["metric"], row["unit"], row["time"], row["value"]
            )
            add("anthrobot", key, row["metric"], q, rows, "supported", [row["id"]])
    # Claims, including deliberate misstatements, are distinct from the source observations.
    for key, name, layer, metric, unit, value, expected, cites in [
        (image, "all_rows_complete", "image", "complete_records", "images", 9, "contradicted", ["I01"]),
        (image, "plate_count_as_donors", "image", "independent_donors", "donors", 3, "insufficient", []),
        (
            image,
            "function_from_pixels",
            "function",
            "restored_neural_function",
            "report",
            "reported",
            "insufficient",
            [],
        ),
        (group, "library_count_as_donors", "RNA", "independent_donors", "donors", 22, "insufficient", []),
        (group, "libraries_vs_matrix", "RNA", "libraries", "libraries", 13, "contradicted", ["G01"]),
        (
            group,
            "same_sample_protein",
            "protein",
            "matched_measurement",
            "report",
            "reported",
            "insufficient",
            [],
        ),
        (
            omics,
            "edited_genome_from_expression",
            "sequence",
            "genome_edit",
            "report",
            "reported",
            "insufficient",
            [],
        ),
        (omics, "age_increase", "clock", "age_marker", "direction", "increase", "contradicted", ["E01"]),
        (omics, "chronological_age", "chronology", "age_marker", "direction", "decrease", "insufficient", []),
        (omics, "unmatched_image", "image", "complete_records", "images", 5, "insufficient", []),
    ]:
        q = question(key, "preclinical", layer, metric, unit, "summary", value)
        add("anthrobot", image if key == image else omics, name, q, a + b, expected, cites)

    clinical = []
    for s in studies:
        q = question(s["name"], "human", "function", s["endpoint"], "odds_ratio", s["time"])
        row = report(
            q,
            "PMID" + s["pmid"],
            s["value"],
            unit=s["metric"],
            design=s["design"],
            role="primary",
            level=95 if s["lo"] is not None else None,
            low=s["lo"],
            high=s["hi"],
            source=s["url"],
        )
        clinical.append(row)
    for r in clinical:
        q = question(r["cohort"], "human", "function", r["metric"], r["unit"], r["time"], r["value"])
        add("regenerative", r["id"], "as_reported", q, clinical, "supported", [r["id"]])
        q = question(r["cohort"], "human", "function", r["metric"], "odds_ratio", r["time"])
        result = "includes_one" if r["cohort"] == "masters" else "insufficient"
        add(
            "regenerative",
            r["id"],
            "primary_OR",
            q,
            clinical,
            result,
            [r["id"]] if result == "includes_one" else [],
        )
    for s in catalog["trials"]:
        q = question(s["study"], "human", "function", s["endpoint"], "odds_ratio", s["follow_up"])
        row = report(
            q,
            "PMID" + s["pmid"],
            s["estimate"],
            source=s["url"],
            level=95,
            low=s["low"],
            high=s["high"],
            role="primary",
            design="randomized",
        )
        add("interval", row["id"], s["study"], q, [row], s["expected"], [row["id"]])
    for root, rows in [(image, a), (omics, b)]:
        q = question(root, "human", "function", "ordinal_mRS", "odds_ratio", "90 days")
        add("boundary", root, "patient_benefit", q, rows, "insufficient", [])
    return records
