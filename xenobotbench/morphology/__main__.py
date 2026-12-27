"""Offline grouped morphology benchmark. All files are create-only."""

import argparse
from pathlib import Path

from ..omics.sources import canonical, require
from .data import DATA, extract
from .evaluation import check_retired, freeze, prepare, retire, score, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "freeze", "score", "verify", "retire", "check-retired", "audit"):
        command = actions.add_parser(name)
        command.add_argument("path", type=Path)
        if name in {"freeze", "retire"}:
            command.add_argument("file", type=Path)
    args = parser.parse_args()
    if args.action == "audit":
        require(extract(args.path) == DATA.read_bytes(), "source drift")
        print("Verified 350 rows across 25 filename groups")
    elif args.action == "prepare":
        print(canonical(prepare(args.path)))
    elif args.action == "freeze":
        print(freeze(args.path, args.file))
    elif args.action == "score":
        print(canonical(score(args.path)))
    elif args.action == "verify":
        verify(args.path)
        print("VERIFIED")
    elif args.action == "retire":
        retire(args.path, args.file)
    else:
        check_retired(args.path)
        print("VERIFIED retired evaluation")


if __name__ == "__main__":
    main()
