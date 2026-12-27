"""Leave one recording out. The forecast and grading stages have disjoint inputs."""

from __future__ import annotations

import math
from collections import defaultdict
from itertools import combinations
from statistics import mean

from ..omics.sources import canonical, require, sha
from . import HISTORY, HORIZON, VERSION
from .data import HERE, load
from .model import baselines, describe, example, forecast, sample

LEADS = (1, 4, 8, 16, HORIZON)


def predict(trace, library, *, full_anchor=False):
    history = trace["points"][:HISTORY]
    refs = [item for item in library if item.recording != trace["recording"]]
    return forecast(history, refs, full_anchor=full_anchor)


def simulate(track=None, seed=0, draws=16, *, history=None):
    traces = load()
    require((track is None) != (history is None), "provide one track or external history")
    if history is None:
        chosen = next((r for r in traces if r["id"] == track), None)
        require(chosen is not None, "unknown track ID")
        history = chosen["points"][:HISTORY]
        excluded = {chosen["recording"]}
    else:
        describe(history)

        # Block accidental leakage when someone replays a known prefix as external data.
        def signature(points):
            x0, y0, _ = points[0]
            return [(round(x - x0, 3), round(y - y0, 3), s) for x, y, s in points[:HISTORY]]

        key = signature(history)
        excluded = {t["recording"] for t in traces if signature(t["points"]) == key}
    result = forecast(history, [example(r) for r in traces if r["recording"] not in excluded])
    return {
        "version": VERSION,
        "track": track,
        "origin": "empirical simulation",
        "seed": seed,
        "units": "x,y in pixels in the input coordinate system, tracker size in source units",
        "bounds_columns": ["position_radius80", "size_low80", "size_high80"],
        "reference_groups": len(result["paths"]),
        "history": history,
        "center": result["center"],
        "bounds": result["bounds"],
        "draws": sample(result, seed, draws),
    }


def position_energy(x, y, paths, i):
    """Energy score of the finite position distribution, in pixels. Lower is better."""
    pts = [complex(p[i][0], p[i][1]) for p in paths]
    n = len(pts)
    # Each unordered pair occurs twice in the expectation over independent draws.
    error = math.fsum(abs(z - complex(x, y)) for z in pts) / n
    spread = math.fsum(abs(a - b) for a, b in combinations(pts, 2)) / (n * n)
    return error - spread


def loss(history, truth, path, distribution=None):
    """Average and lead-specific forecast errors without pooling raw frames as replicates."""
    h = describe(history)
    require(len(truth) == len(path) == HORIZON, "incomplete forecast")
    rows = []
    for i, ((x, y, s), (px, py, ps)) in enumerate(zip(truth, path, strict=True)):
        distance = abs(complex(px - x, py - y))
        row = {
            "position_px": distance,
            "position_energy_px": distance,
            "position_scaled": distance / abs(h.unit),
            "size_relative": abs(ps - s) / h.typical_size,
        }
        if distribution is not None:
            radius, lo, hi = distribution["bounds"][i]
            row["position_energy_px"] = position_energy(x, y, distribution["paths"], i)
            row.update(
                position_hit=int(distance <= radius),
                radius_px=radius,
                size_hit=int(lo <= s <= hi),
                size_width=(hi - lo) / h.typical_size,
                size_interval_score=(hi - lo + 10 * max(0, lo - s, s - hi)) / h.typical_size,
            )
        rows.append(row)
    return {"average": aggregate(rows), **{str(i): rows[i - 1] for i in LEADS}}


def aggregate(rows):
    return {k: mean(r[k] for r in rows) for k in rows[0]}


def summarize(groups):
    by_recording = {
        g: {lead: aggregate([r[lead] for r in items]) for lead in items[0]} for g, items in groups.items()
    }
    summary = {}
    for lead in next(iter(by_recording.values())):
        values = aggregate([row[lead] for row in by_recording.values()])
        summary[lead] = {k: round(v, 6) for k, v in values.items()}
    return summary, by_recording


def campaign():
    traces = load()
    library = [example(r) for r in traces]
    other_library = [example(r, full_anchor=True) for r in traces]
    groups = defaultdict(lambda: defaultdict(list))
    cases = []
    for r in traces:
        history = r["points"][:HISTORY]
        result = predict(r, library)
        earlier = predict(r, other_library, full_anchor=True)
        base = baselines(history)
        truth = r["points"][HISTORY:]
        groups["full_anchor"][r["recording"]].append(loss(history, truth, earlier["center"], earlier))
        for name, path in {**base, "ensemble": result["center"]}.items():
            groups[name][r["recording"]].append(
                loss(history, truth, path, result if name == "ensemble" else None)
            )
        cases.append(
            {
                "id": r["id"],
                "history": history,
                "observed": truth,
                "center": result["center"],
                "bounds": result["bounds"],
                "examples": sample(result, r["id"], 10),
                "recording": r["recording"],
            }
        )
    scores, per = {}, {}
    for name, group in groups.items():
        scores[name], per[name] = summarize(group)
    wins = {
        name: {
            metric: sum(per["ensemble"][g]["average"][metric] < b["average"][metric] for g, b in ref.items())
            for metric in ("position_px", "size_relative")
        }
        for name, ref in per.items()
        if name in ("hold", "linear")
    }
    pins = {
        name: sha((HERE / name).read_bytes())
        for name in ("__init__.py", "benchmark.py", "model.py", "data.py", "sources.json", "tracks.jsonl")
    }
    report = {
        "version": VERSION,
        "history": HISTORY,
        "horizon": HORIZON,
        "tracks": len(traces),
        "recordings": len(groups["ensemble"]),
        "fold": "leave one recording out",
        "scope": "Retrospective image observations only. Recent size anchor selected after initial evaluation.",
        "weighting": "Equal weight per recording, then per track, then per evaluated frame",
        "scenarios_per_track": len(groups["ensemble"]) - 1,
        "source_sha256": pins,
        "cases_sha256": sha(canonical(cases).encode()),
        "scores": scores,
        "recording_wins_over": wins,
    }
    return report, cases
