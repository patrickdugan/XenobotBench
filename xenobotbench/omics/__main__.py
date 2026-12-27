"""Run with python -m xenobotbench.omics."""

import argparse
from pathlib import Path

from .harness import prepare, run, verify
from .sources import audit, canonical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("prepare", "run", "verify", "audit"):
        cmd = sub.add_parser(name)
        cmd.add_argument("directory", type=Path)
        if name == "prepare":
            cmd.add_argument("--roots", type=int, default=4)
            cmd.add_argument("--inkymini", action="store_true")
        if name == "run":
            cmd.add_argument("--allow-network", action="store_true")
    args = parser.parse_args()
    path = args.directory
    if args.command == "prepare":
        print(canonical(prepare(path, args.roots, args.inkymini)))
    elif args.command == "audit":
        print(canonical(audit(path)))
    elif args.command == "run":
        run(path, args.allow_network)
        print(path / "summary.json")
    else:
        result = verify(path)
        print("VERIFIED", result["plan"]["n"], "trials per arm")


if __name__ == "__main__":
    main()
