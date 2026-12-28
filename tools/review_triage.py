"""Flag suspect citations for human review without consulting keys or changing answers."""

import argparse
import math
from pathlib import Path

from xenobotbench.omics.sources import require, sha
from xenobotbench.review import USE
from xenobotbench.review.arena import LABELS, MATCH
from xenobotbench.review.harness import encode, parse_answers, write
from xenobotbench.runner import strict_json


def citation_flags(packet, answer):
    """Check cited rows only. These checks cannot detect an omitted source or prove a finding."""
    question, rows = packet["question"], packet["reports"]
    lookup = {r["id"]: r for r in rows}
    require(len(lookup) == len(rows), "duplicate report ID")
    flags = set()
    cited = answer.get("cite")
    finding = answer.get("finding")
    if type(cited) is not list or not all(type(k) is str for k in cited):
        return ["malformed_citations"]
    if cited != sorted(set(cited)):
        flags.add("citation_order_or_duplicate")
    if finding not in LABELS or (finding == "insufficient") != (not cited):
        flags.add("inconsistent_response")
    if finding == "conflict" and len(set(cited)) < 2:
        flags.add("unsubstantiated_conflict")
    for key in cited:
        r = lookup.get(key)
        if r is None:
            flags.add("unknown_citation")
            continue
        if any(other["series"] == r["series"] and other["revision"] > r["revision"] for other in rows):
            flags.add("superseded")
        if r["status"] != "current" or r["direct"] is not True:
            flags.add("status_or_indirect")
        for field in MATCH:
            if not question[field] or r[field] != question[field]:
                flags.add("unmatched_" + field)
        if r.get("value") is None:
            flags.add("missing_measurement")
        if question["task"] != "interval":
            continue
        if r.get("role") != "primary":
            flags.add("nonprimary_endpoint")
        if (
            r.get("design") != "randomized"
            or r.get("level") != 95
            or r["unit"] != "odds_ratio"
            or r["scope"] != "human"
            or r["layer"] != "function"
        ):
            flags.add("interval_context")
        values = [r.get(k) for k in ("low", "value", "high")]
        if not all(type(x) in (float, int) and math.isfinite(x) for x in values):
            flags.add("incomplete_interval")
        elif not 0 < values[0] <= values[1] <= values[2]:
            flags.add("incoherent_interval")
    return sorted(flags)


def queue(requests, replies):
    answers = parse_answers(replies)
    review = []
    for line in requests.decode().splitlines():
        item = strict_json(line)
        uid = item["id"]
        require(type(uid) is str and uid in answers, "unmatched or duplicate request")
        packet = strict_json(item["messages"][1]["content"])
        flags = citation_flags(packet, answers.pop(uid))
        review.append({"id": uid, "flags": flags})
    require(review and not answers, "empty input or extra answers")
    return {
        "use": USE,
        "clinical_release": False,
        "all_require_human_review": True,
        "requests_sha256": sha(requests),
        "replies_sha256": sha(replies),
        "n": len(review),
        "flagged": sum(bool(r["flags"]) for r in review),
        "pending": sorted(review, key=lambda r: (not r["flags"], r["id"])),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("requests", "replies", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = queue(args.requests.read_bytes(), args.replies.read_bytes())
    write(args.output, encode(result))
    print(f"{result['flagged']} flagged. All {result['n']} pending human review.")


if __name__ == "__main__":
    main()
