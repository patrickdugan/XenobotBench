"""Evaluate the two oversight screens without changing the literature classifiers."""

import argparse
from collections import Counter, defaultdict
from pathlib import Path

from xenobotbench.omics.sources import require, sha
from xenobotbench.review.arena import Case, digest, episodes, oracle, question, report
from xenobotbench.review.harness import SIZES, encode, lines, responses, sources, write
from xenobotbench.review.metrics import score_one
from xenobotbench.review.model import infer
from xenobotbench.review.published import published, read
from xenobotbench.review_audit import BASE_SHA, CANDIDATE_SHA, predict_one
from xenobotbench.review_guard import citation_flags, inspect_answer, queue

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "evidence/review"
SEED = 810
N = 256


def variants(case):
    """At most one example of each kind per packet. Never change the supplied study."""
    good = oracle(case.packet)
    yield "correct", good
    cited = good["cite"]
    if not cited:
        return
    yield "false_abstention", {"finding": "insufficient", "cite": []}
    label = good["finding"]
    if label == "conflict":
        yield (
            "hidden_conflict",
            dict(good, finding="supported" if case.packet["question"]["task"] == "exact" else "above_one"),
        )
    else:
        switch = {
            "supported": "contradicted",
            "contradicted": "supported",
            "above_one": "below_one",
            "below_one": "above_one",
            "includes_one": "above_one",
        }
        yield "wrong_finding_same_citations", dict(good, finding=switch[label])
        if len(cited) > 1:
            yield "invented_conflict", dict(good, finding="conflict")
    if len(cited) > 1:
        yield "omitted_report", dict(good, cite=cited[1:])


def assess(cases, models):
    controls = defaultdict(Counter)
    predictions = defaultdict(Counter)
    for case in cases:
        for name, answer in variants(case):
            require(score_one(case, answer)["exact"] == (name == "correct"), "ambiguous challenge")
            controls[name].update(
                n=1,
                old_flagged=bool(citation_flags(case.packet, answer)),
                new_flagged=bool(inspect_answer(case.packet, answer)),
            )
        for name, model, method in models:
            raw, _ = method(model, case.packet)
            old = bool(citation_flags(case.packet, raw))
            new = bool(inspect_answer(case.packet, raw))
            wrong = not score_one(case, raw)["exact"]
            predictions[name].update(
                n=1,
                errors=wrong,
                old_flagged_errors=wrong and old,
                new_flagged_errors=wrong and new,
                old_flagged_correct=not wrong and old,
                new_flagged_correct=not wrong and new,
            )
    return {
        "packet_ids_sha256": digest(sorted(c.uid for c in cases)),
        "constructed_replies": controls,
        "frozen_model_replies": predictions,
    }


def source_limit():
    """A fictional transcription error before and after freezing the request stream."""
    q = question("fiction", "preclinical", "RNA", "libraries", "libraries", "summary", 17)

    def stream(value):
        c = Case(
            "limit",
            "fiction",
            "exact",
            "RNA",
            {"origin": "synthetic", "question": q, "reports": [report(q, "a", value)]},
        )
        return lines([{"id": c.uid, "messages": c.messages()}]), responses(
            {c.uid: {"finding": "supported", "cite": ["a"]}}
        )

    def pin(requests):
        return encode({"outputs": {"blind/requests.jsonl": sha(requests)}})

    original, _ = stream(15)
    changed, reply = stream(17)
    try:
        queue(changed, reply, pin(original))
    except ValueError as e:
        require("differ from the supplied manifest" in str(e), "unexpected integrity error")
    else:
        raise AssertionError("request drift undetected")
    return {
        "changed_after_freeze": "rejected",
        "unpinned_flagged": queue(changed, reply)["flagged"],
        "wrong_before_freeze_flagged": queue(changed, reply, pin(changed))["flagged"],
    }


def run(seed):
    require(type(seed) is int and 0 <= seed < 2**128, "invalid seed")
    old = REVIEW / "pilot/reference/model.json"
    candidate = REVIEW / "robustness/model.json"
    require(
        sha(old.read_bytes()) == BASE_SHA and sha(candidate.read_bytes()) == CANDIDATE_SHA, "checkpoint drift"
    )
    models = [("v08", read(old), infer), ("v081", read(candidate), predict_one)]
    prior = read(REVIEW / "robustness/report.json")
    seen = {digest([808, p, i])[:16] for p, n in SIZES.items() for i in range(n)}
    seen.update(
        digest([s, p, i])[:16]
        for s in prior["draws"]
        for p in ("test", "shift")
        for i in range(prior["histories_per_draw_per_panel"])
    )
    paths = [
        Path(__file__).resolve(),
        ROOT / "xenobotbench/review_guard.py",
        ROOT / "xenobotbench/review_audit/__init__.py",
        REVIEW / "screen/PLAN.md",
        REVIEW / "robustness/report.json",
    ]
    result = {
        "protocol": "XENO-REVIEW-03",
        "seed": seed,
        "clinical_release": False,
        "models": [BASE_SHA, CANDIDATE_SHA],
        "review_inputs": sources(),
        "files": {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in paths},
    }
    for part in ("test", "shift"):
        cases = [c for c in episodes(seed, part, N) if c.phase == "updated"]
        roots = {c.root for c in cases}
        require(len(roots) == len(cases) == N and not roots & seen, "repeated history")
        seen.update(roots)
        result[part] = assess(cases, models)
    result["published_replay"] = assess(published(), models)
    result["source_limit"] = source_limit()
    return encode(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build = sub.add_parser("run")
    build.add_argument("output", type=Path)
    build.add_argument("--seed", type=int, default=SEED)
    sub.add_parser("verify")
    args = parser.parse_args()
    if args.command == "run":
        write(args.output, run(args.seed))
    else:
        require((REVIEW / "screen/report.json").read_bytes() == run(SEED), "screen replay differs")
    print("Screen audit complete. Research use only.")


if __name__ == "__main__":
    main()
