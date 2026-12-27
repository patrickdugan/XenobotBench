"""Opt-in recheck of public mirror bytes. No model calls or source execution."""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import build_opener

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from xenobotbench.omics.sources import MANIFEST, audit, require, sha
from xenobotbench.runner import NoRedirect


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-network", action="store_true", required=True)
    parser.parse_args()
    opener = build_opener(NoRedirect())
    with TemporaryDirectory() as directory:
        for name, source in json.loads(MANIFEST.read_bytes())["sources"].items():
            if "mirror" not in source:
                continue
            url = source["mirror"]
            require(url.startswith("https://raw.githubusercontent.com/"), "unexpected source host")
            with opener.open(url, timeout=45) as response:
                data = response.read(5_000_001)
            require(len(data) <= 5_000_000 and sha(data) == source["sha256"], f"pin mismatch for {name}")
            (Path(directory) / url.split("/")[-1]).write_bytes(data)
        print(json.dumps(audit(Path(directory)), sort_keys=True))


if __name__ == "__main__":
    main()
