"""Audit the closed literature screen or score a separately documented external study offline."""

import argparse
from pathlib import Path

from ..omics.sources import canonical
from .external import freeze, prepare, score, verify
from .screen import verify_review


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("review", "prepare", "freeze", "score", "verify"):
        p = commands.add_parser(name)
        p.add_argument("folder", type=Path)
        if name == "review":
            p.add_argument("--repository", type=Path)
        elif name == "prepare":
            p.add_argument("manifest", type=Path)
            p.add_argument("data", type=Path)
        elif name == "freeze":
            choice = p.add_mutually_exclusive_group(required=True)
            choice.add_argument("--answers", type=Path)
            choice.add_argument("--baselines-only", action="store_true")
        else:
            p.add_argument("commitment")
    a = parser.parse_args()
    if a.action == "review":
        print(canonical(verify_review(a.folder, a.repository)))
    elif a.action == "prepare":
        print(prepare(a.folder, a.manifest, a.data))
    elif a.action == "freeze":
        print(freeze(a.folder, a.answers))
    elif a.action == "score":
        print(canonical(score(a.folder, a.commitment)))
    else:
        verify(a.folder, a.commitment)
        print("VERIFIED", a.commitment)


if __name__ == "__main__":
    main()
