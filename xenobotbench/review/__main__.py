"""Run a patient-free literature review benchmark locally."""

import argparse
import secrets
from pathlib import Path

from . import USE
from .harness import build, compare_forms, frozen, score, verify


def main():
    parser = argparse.ArgumentParser(description=USE)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, args in {
        "build": ["folder"],
        "verify": ["folder"],
        "predict": ["folder", "output"],
        "score": ["folder", "submission", "output"],
        "agreement": ["first", "second", "output"],
    }.items():
        p = commands.add_parser(name)
        for arg in args:
            p.add_argument(arg, type=Path)
        if name in ("build", "verify"):
            p.add_argument("--pilot", action="store_true", help="only retain/check public pilot artifacts")
        if name == "build":
            p.add_argument("--seed", type=int, default=secrets.randbits(128))
    params = vars(parser.parse_args())
    name = params.pop("command")
    try:
        {"build": build, "verify": verify, "predict": frozen, "score": score, "agreement": compare_forms}[name](
            **params
        )
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    print(f"{name} OK. {USE}")


if __name__ == "__main__":
    main()
