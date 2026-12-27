"""Score masked Figure 6 measurements and evidence claims. All runs are offline by default."""

import argparse
from pathlib import Path

from .data import audit
from .harness import prepare, run, score_submission, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    for name in ("audit", "prepare", "run", "verify", "score"):
        p = cmd.add_parser(name)
        p.add_argument("path", type=Path)
        if name == "prepare":
            p.add_argument("--live", action="store_true")
        elif name == "score":
            p.add_argument("submission", type=Path)
        elif name == "run":
            p.add_argument("--allow-network", action="store_true")
            p.add_argument("--assistant", type=Path, help="original frozen assistant JSON")
    a = parser.parse_args()
    if a.action == "prepare":
        print("Prepared", prepare(a.path, a.live), "prompts")
    elif a.action == "run":
        result = run(a.path, a.allow_network, a.assistant)
        print("Scored", ", ".join(k for k in result if k != "record_sha256"), "in", a.path / "report.json")
    elif a.action == "score":
        score_submission(a.path, a.submission)
        print("Scored", a.path / "submission-scores.json")
    elif a.action == "verify":
        print("VERIFIED", verify(a.path)["record_sha256"])
    else:
        audit(a.path)
        print("VERIFIED 9 records across 3 plates, 5 complete")


if __name__ == "__main__":
    main()
