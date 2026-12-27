"""Trace extraction for the pinned Figure 2 dataset. No source programs are executed."""

from __future__ import annotations

import csv
import io
import math
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path

from ..omics.sources import canonical, require, sha
from ..runner import strict_json
from . import HISTORY, HORIZON

HERE = Path(__file__).parent
PINS = HERE / "sources.json"
TABLE = HERE / "tracks.jsonl"
LENGTH = HISTORY + HORIZON


def windows(raw):
    """First continuous run per corrected track. Unknown and duplicate frames break runs."""
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    runs = defaultdict(list)
    complete = {}
    previous = None
    counts = Counter()
    for frame, group in groupby(reader, key=lambda row: int(row["frame"])):
        require(previous is None or previous < frame, "unordered frames")
        previous = frame
        seen = defaultdict(list)
        for row in group:
            counts["detections"] += 1
            require(row["ignore"] in ("TRUE", "FALSE"), "invalid ignore flag")
            if row["ignore"] == "TRUE":
                counts["ignored"] += 1
                continue
            point = (float(row["x"]), float(row["y"]), int(row["size"]))
            require(all(map(math.isfinite, point)) and point[2] > 0, "invalid observation")
            seen[int(row["track_fixed"])].append(point)
        for track, observations in seen.items():
            if len(observations) > 1:
                counts["ambiguous_frames"] += 1
                continue
            if track in complete:
                continue
            run = runs[track]
            if run and frame != run[-1][0] + 1:
                run.clear()
            run.append((frame, observations[0]))
            if len(run) == LENGTH:
                start, (x0, y0, _) = run[0]
                complete[track] = (start, [[round(x - x0, 3), round(y - y0, 3), s] for _, (x, y, s) in run])
    counts["tracks_with_unambiguous_frames"] = len(runs)
    counts["included"] = len(complete)
    return complete, counts


def extract(root, pins):
    rows = []
    stats = Counter()
    seen = {}
    duplicates = {}
    for name, pin in sorted(pins["files"].items()):
        data = (root / name).read_bytes()
        require(sha(data) == pin, f"source hash mismatch for {name}")
        if name.endswith(".csv"):
            if pin in seen:
                duplicates[name] = seen[pin]
                continue
            seen[pin] = name
            traces, counts = windows(data)
            stats.update(counts)
            recording = sha(name.encode())[:10]
            for track, (start, points) in sorted(traces.items()):
                key = sha(canonical([name, track, start]).encode())[:12]
                rows.append(canonical({"recording": recording, "id": key, "points": points}))
    require(duplicates == pins["duplicate_of"], "recording alias drift")
    return ("\n".join(rows) + "\n").encode(), dict(stats)


def load():
    pins = strict_json(PINS.read_text())
    data = TABLE.read_bytes()
    require(sha(data) == pins["table_sha256"], "trajectory table drift")
    traces = [strict_json(line) for line in data.decode().splitlines()]
    require(len({x["id"] for x in traces}) == len(traces) == pins["counts"]["included"], "track count drift")
    require(len({x["recording"] for x in traces}) == pins["recordings"], "recording count drift")
    require(all(len(x["points"]) == LENGTH for x in traces), "wrong trace length")
    require(len({canonical(x["points"][:HISTORY]) for x in traces}) == len(traces), "duplicate history")
    return traces


def audit(root):
    pins = strict_json(PINS.read_text())
    raw, counts = extract(root, pins)
    require(counts == pins["counts"] and raw == TABLE.read_bytes(), "extraction drift")
    load()
    return counts
