"""Simulate recorded observations, score whole recordings or render a local viewer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..omics.sources import canonical, require
from ..runner import strict_json
from .benchmark import campaign, simulate
from .data import HERE, audit, load


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:
        f.write(text)


def render(report, cases):
    template = (HERE / "viewer.html").read_text(encoding="utf-8")
    payload = canonical({"report": report, "cases": cases}).replace("<", "\\u003c")
    return template.replace("__PAYLOAD__", payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("list")
    commands.add_parser("audit").add_argument("repository", type=Path)
    commands.add_parser("verify").add_argument("report", type=Path)
    for name in ["simulate", "backtest", "viewer"]:
        cmd = commands.add_parser(name)
        cmd.add_argument("--out", type=Path, required=True)
        if name == "simulate":
            source = cmd.add_mutually_exclusive_group(required=True)
            source.add_argument("--track")
            source.add_argument("--history", type=Path, help="JSON array of 40 [x,y,size] triples")
            cmd.add_argument("--seed", type=int, default=0)
            cmd.add_argument("--draws", type=int, default=16)
    args = parser.parse_args()
    if args.action == "list":
        for t in load():
            print(t["id"], t["recording"])
    elif args.action == "audit":
        print(canonical(audit(args.repository)))
    elif args.action == "simulate":
        history = strict_json(args.history.read_text()) if args.history is not None else None
        result = simulate(args.track, args.seed, args.draws, history=history)
        save(args.out, canonical(result) + "\n")
    else:
        report, cases = campaign()
        if args.action == "verify":
            require(canonical(report) == canonical(strict_json(args.report.read_text())), "report drift")
            print("VERIFIED", report["tracks"], "tracks across", report["recordings"], "recordings")
        elif args.action == "backtest":
            save(args.out, json.dumps(report, indent=2, sort_keys=True) + "\n")
        else:
            save(args.out, render(report, cases))


if __name__ == "__main__":
    main()
