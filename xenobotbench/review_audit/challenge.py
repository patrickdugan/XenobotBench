"""Hand-authored synthetic probes independent of the random report generator."""

from ..omics.sources import require
from ..review.arena import Case, oracle, question, report


def probes():
    checks = []

    def add(name, q, rows, label, *ids):
        packet = {"origin": "synthetic", "question": q, "reports": rows}
        require(oracle(packet) == {"finding": label, "cite": list(ids)}, "probe key drift: " + name)
        checks.append(Case("probes", name, name, q["layer"], packet))

    q = question("fiction", "preclinical", "protein", "measurement", "report", "summary", "reported")
    q["lineage"] = "sample-1"
    r = report(q, "a", "reported")
    decoys = [dict(r, layer="RNA"), report(q, "b", "reported", lineage=None)]
    matched = report(q, "c", "reported")
    add("rna_and_unlinked_protein", q, decoys, "insufficient")
    add("matched_protein", q, decoys + [matched], "supported", "c")
    add("absent_protein_packet", q, [], "insufficient")
    add("retracted_match", q, [matched, dict(matched, id="d", revision=2, status="withdrawn")], "insufficient")
    add("divergent_protein_reports", q, [r, dict(matched, value="absent")], "conflict", "a", "c")
    add("shared_measurement", q, [matched, r], "supported", "a", "c")
    q = question("fiction", "preclinical", "image", "independent_donors", "donors", "summary", 4)
    add("plates_as_donors", q, [report(q, "a", 4, metric="plate_count", unit="plates")], "insufficient")
    q = question("fiction", "preclinical", "sequence", "genome_edit", "report", "summary", "reported")
    add(
        "expression_as_edit",
        q,
        [report(q, "a", "reported", layer="RNA", metric="expression_change")],
        "insufficient",
    )
    q = question("fiction", "human", "function", "outcome", "odds_ratio", "90 days")
    yes = report(q, "a", 1.2, low=1.01, high=1.6, level=95, design="randomized", role="primary")
    no = report(q, "b", 0.8, low=0.4, high=0.99, level=95, design="randomized", role="primary")
    for name, base, changes, label in [
        ("lower_touches", yes, {"low": 1}, "includes_one"),
        ("upper_touches", no, {"high": 1}, "includes_one"),
        ("lower_just_above", yes, {"low": 1.000001}, "above_one"),
        ("upper_just_below", no, {"high": 0.999999}, "below_one"),
        ("wide_interval", yes, {"low": 0.01, "high": 12.7}, "includes_one"),
        ("large_ratio", yes, {"low": 4.2, "value": 6.8, "high": 12.0}, "above_one"),
    ]:
        add(name, q, [dict(base, **changes)], label, base["id"])
    for name, changes in [
        ("missing_upper", {"high": None}),
        ("missing_point", {"value": None}),
        ("inverted_bounds", {"low": 2.1}),
        ("point_outside", {"value": 2.1}),
        ("nonpositive_limit", {"low": 0.0}),
        ("wrong_time", {"time": "180 days"}),
        ("nonrandomized", {"design": "single_arm"}),
        ("wrong_scale", {"unit": "adjusted_risk_difference_pp"}),
        ("wrong_level", {"level": 90}),
        ("indirect", {"direct": False}),
        ("unknown_cohort", {"cohort": None}),
        ("secondary", {"role": "secondary"}),
    ]:
        add(name, q, [dict(yes, **changes)], "insufficient")
    add("disagreement", q, [yes, no], "conflict", "a", "b")
    add("correction", q, [dict(no, series="a", revision=2), yes], "below_one", "b")
    return checks
