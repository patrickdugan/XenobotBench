"""Offline replication and prediction from frozen weights."""

import argparse
import secrets
from pathlib import Path

from ..omics.sources import require, sha
from ..review import USE
from ..review.harness import encode, responses, write
from ..runner import strict_json
from . import CANDIDATE_SHA, fit, predict_one
from .study import experiment


def predict(checkpoint, requests, output):
    blob = checkpoint.read_bytes()
    require(sha(blob) == CANDIDATE_SHA, "incorrect candidate weights")
    model = strict_json(blob.decode())
    answers = {}
    for line in requests.read_text(encoding="utf-8").splitlines():
        item = strict_json(line)
        uid = item["id"]
        require(type(uid) is str and uid not in answers, "invalid or repeated request ID")
        packet = strict_json(item["messages"][1]["content"])
        answers[uid] = predict_one(model, packet)[0]
    require(answers, "empty request file")
    write(output, responses(answers))


def main():
    parser = argparse.ArgumentParser(description=USE)
    subs = parser.add_subparsers(dest="command", required=True)
    for name, fields in {
        "fit": ["output"],
        "predict": ["checkpoint", "requests", "output"],
        "run": ["folder", "output"],
        "verify": ["folder"],
    }.items():
        sub = subs.add_parser(name)
        for arg in fields:
            sub.add_argument(arg, type=Path)
        if name == "run":
            sub.add_argument("--seed", type=int, default=secrets.randbits(128))
    args = parser.parse_args()
    try:
        if args.command == "fit":
            write(args.output, encode(fit()))
        elif args.command == "predict":
            predict(args.checkpoint, args.requests, args.output)
        elif args.command == "run":
            write(args.output, experiment(args.folder, args.seed))
        else:
            expected = args.folder / "robustness/report.json"
            require(expected.read_bytes() == experiment(args.folder, 809), "replay differs")
    except (ValueError, OSError, TypeError, KeyError, IndexError) as exc:
        parser.error(str(exc))
    print(f"{args.command} OK. {USE}")


if __name__ == "__main__":
    main()
