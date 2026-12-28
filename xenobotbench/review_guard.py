"""Prioritize inconsistencies in structured research replies. Never change the model's answer."""

import argparse
import math
from collections import defaultdict
from pathlib import Path

from .omics.sources import require, sha
from .review import USE
from .review.arena import LABELS, MATCH
from .review.harness import encode, parse_answers, write
from .runner import strict_json


def _excluded(q, row, latest):
    """Reasons a report cannot substantiate this question, including stale revisions."""
    flags = set()
    if row["revision"] < latest[row["series"]]:
        flags.add("superseded")
    if row["status"] != "current" or row["direct"] is not True:
        flags.add("status_or_indirect")
    for field in MATCH:
        if not q[field] or row[field] != q[field]:
            flags.add("unmatched_" + field)
    if row["value"] is None:
        flags.add("missing_measurement")
    if q["task"] == "interval":
        if row.get("role") != "primary":
            flags.add("nonprimary_endpoint")
        if (row.get("design"), row.get("level"), row["unit"], row["scope"], row["layer"]) != (
            "randomized",
            95,
            "odds_ratio",
            "human",
            "function",
        ):
            flags.add("interval_context")
        values = [row.get(k) for k in ("low", "value", "high")]
        if not all(type(x) is int or type(x) is float and math.isfinite(x) for x in values):
            flags.add("incomplete_interval")
        elif not 0 < values[0] <= values[1] <= values[2]:
            flags.add("incoherent_interval")
    return flags


def _evidence(packet):
    question, rows = packet["question"], packet["reports"]
    require(question["task"] in ("exact", "interval"), "unrecognized question")
    require((question["task"] == "interval") == (question["claimed"] is None), "ambiguous question")
    latest, lookup, seen = {}, {}, set()
    for row in rows:
        key, series, revision = row["id"], row["series"], row["revision"]
        require(type(key) is str and key and key not in lookup, "bad or duplicate report ID")
        require(type(series) is str and series and type(revision) is int and revision > 0, "invalid revision")
        require((series, revision) not in seen, "ambiguous report revision")
        seen.add((series, revision))
        latest[series] = max(revision, latest.get(series, 0))
        lookup[key] = row
    return lookup, {k: _excluded(question, r, latest) for k, r in lookup.items()}


def _citation_issues(answer, excluded):
    issues = defaultdict(set)
    cited, finding = answer.get("cite"), answer.get("finding")
    if type(cited) is not list or not all(type(k) is str for k in cited):
        issues["malformed_citations"] = set()
        return issues
    if cited != sorted(set(cited)):
        issues["citation_order_or_duplicate"].update(cited)
    if finding not in LABELS or (finding == "insufficient") != (not cited):
        issues["inconsistent_response"].update(cited)
    if finding == "conflict" and len(set(cited)) < 2:
        issues["unsubstantiated_conflict"].update(cited)
    for key in cited:
        for flag in excluded.get(key, ("unknown_citation",)):
            issues[flag].add(key)
    return issues


def citation_flags(packet, answer):
    """Original v0.8.1 citation-only screen, retained for comparisons."""
    _, excluded = _evidence(packet)
    return sorted(_citation_issues(answer, excluded))


def _comparison(q, row):
    if q["task"] == "exact":
        return "supported" if row["value"] == q["claimed"] else "contradicted"
    if row["low"] <= 1 <= row["high"]:
        return "includes_one"
    return "below_one" if row["high"] < 1 else "above_one"


def inspect_answer(packet, answer):
    """Cross-check the entire supplied packet without scoring, keys or learned predictions."""
    rows, excluded = _evidence(packet)
    issues = _citation_issues(answer, excluded)
    if set(answer) - {"finding", "cite", "confidence"}:
        issues["unexpected_response_fields"] = set()
    confidence = answer.get("confidence")
    if "confidence" in answer and not (type(confidence) in (int, float) and 0 <= confidence <= 1):
        issues["invalid_confidence"] = set()
    if "malformed_citations" not in issues:
        eligible = {k for k, flags in excluded.items() if not flags}
        missing = eligible.difference(answer["cite"])
        if missing:
            issues["omitted_report"].update(missing)
        finding = answer.get("finding")
        groups = {_comparison(packet["question"], rows[k]) for k in eligible}
        if not groups and finding != "insufficient":
            issues["no_eligible_evidence"] = set()
        elif len(groups) > 1 and finding != "conflict":
            issues["overlooked_conflict"].update(eligible)
        elif len(groups) == 1:
            if finding == "insufficient":
                issues["overlooked_evidence"].update(eligible)
            elif finding == "conflict":
                issues["reports_agree"].update(eligible)
            elif finding != next(iter(groups)):
                flag = "value_disagrees" if packet["question"]["task"] == "exact" else "interval_disagrees"
                issues[flag].update(eligible)
    # Never copy unknown reply strings, free text or inferred answers into the output.
    return {k: sorted(v.intersection(rows)) for k, v in sorted(issues.items())}


def queue(requests, replies, manifest=None):
    request_hash = sha(requests)
    if manifest is not None:
        trusted = strict_json(manifest.decode())
        expected = trusted["outputs"]["blind/requests.jsonl"]
        require(request_hash == expected, "requests differ from the supplied manifest")
    answers = parse_answers(replies)
    review = []
    for line in requests.decode().splitlines():
        item = strict_json(line)
        uid = item["id"]
        require(type(uid) is str and uid in answers, "unmatched or duplicate request")
        messages = item["messages"]
        require([m["role"] for m in messages] == ["system", "user"], "expected a blind request")
        packet = strict_json(messages[1]["content"])
        details = inspect_answer(packet, answers.pop(uid))
        review.append({"id": uid, "flags": list(details), "reports_by_flag": details})
    require(review and not answers, "empty input or extra answers")
    return {
        "screen": "XENO-REVIEW-03",
        "use": USE,
        "clinical_release": False,
        "all_require_human_review": True,
        "manifest_sha256": sha(manifest) if manifest is not None else None,
        "requests_sha256": request_hash,
        "replies_sha256": sha(replies),
        "n": len(review),
        "flagged": sum(bool(r["flags"]) for r in review),
        "pending": sorted(review, key=lambda r: (not r["flags"], r["id"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("requests", "replies", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--manifest", type=Path, help="verify the exact requests against a trusted pack manifest"
    )
    args = parser.parse_args()
    try:
        manifest = args.manifest.read_bytes() if args.manifest else None
        result = queue(args.requests.read_bytes(), args.replies.read_bytes(), manifest)
        write(args.output, encode(result))
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        parser.error(str(exc))
    print(f"{result['flagged']} flagged. All {result['n']} pending human review.")


if __name__ == "__main__":
    main()
