"""A finite conditional distribution of future observations on image tracks."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from statistics import median

from ..omics.sources import require
from . import HISTORY, HORIZON


@dataclass(frozen=True)
class State:
    origin: complex
    unit: complex
    typical_size: float
    anchor: float
    variation: float
    features: tuple[float, ...]


def check_rows(points, n):
    require(isinstance(points, (list, tuple)) and len(points) == n, f"expected {n} consecutive frames")
    for row in points:
        require(
            isinstance(row, (list, tuple))
            and len(row) == 3
            and all(type(x) in (int, float) and -1e9 <= x <= 1e9 for x in row)
            and row[2] >= 1,
            "expected finite [x, y, positive tracker size] triples",
        )


def describe(history, *, full_anchor=False):
    """Summarize a prefix without looking at any later frame."""
    check_rows(history, HISTORY)
    z = [complex(x, y) for x, y, _ in history]
    sizes = [s for _, _, s in history]
    typical = median(sizes)
    variation = max(0.01, median(abs(math.log(s / typical)) for s in sizes))
    steps = [z[i] - z[i - 4] for i in range(4, HISTORY)]
    energy = math.fsum(abs(d) ** 2 for d in steps)
    rms = max(0.1, math.sqrt(energy / len(steps)))
    heading = next((v / abs(v) for v in reversed(steps) if v), 1 + 0j)
    # Correlation between adjacent four-frame displacements, in local axes.
    turn = sum((a.conjugate() * b for a, b in zip(steps[:-4], steps[4:], strict=True)), 0j)
    turn /= max(1e-12, energy / len(steps) * (len(steps) - 4))
    straight = abs(z[-1] - z[-37]) / (9 * rms)
    recent = abs(steps[-1]) / rms
    features = (
        turn.real,
        turn.imag,
        straight,
        0.5 * recent,
        0.3 * math.log(rms),
        0.3 * math.log(variation),
        0.25 * math.asinh(math.log(sizes[-1] / typical) / variation),
    )
    anchor = typical if full_anchor else median(sizes[-4:])
    return State(z[-1], heading * rms, typical, anchor, variation, features)


@dataclass(frozen=True)
class Example:
    recording: str
    key: str
    features: tuple[float, ...]
    path: tuple[tuple[complex, float], ...]


def example(trace, *, full_anchor=False):
    """Encode the observed continuation in the reference prefix's local coordinates."""
    h = describe(trace["points"][:HISTORY], full_anchor=full_anchor)
    future = trace["points"][HISTORY:]
    check_rows(future, HORIZON)
    path = tuple(
        ((complex(x, y) - h.origin) / h.unit, math.log(s / h.anchor) / h.variation) for x, y, s in future
    )
    return Example(trace["recording"], trace["id"], h.features, path)


def nearest(state, library):
    """Each distinct reference recording contributes one equally likely continuation."""
    best = {}
    for item in library:
        rank = (math.dist(state.features, item.features), item.key)
        if item.recording not in best or rank < best[item.recording][0]:
            best[item.recording] = (rank, item)
    require(len(best) >= 2, "need at least two reference recordings")
    return [best[g][1] for g in sorted(best)]


def triple(z, s):
    return [round(z.real, 6), round(z.imag, 6), round(s, 6)]


def forecast(history, library, *, full_anchor=False):
    """Return all equiprobable scenarios and marginal summaries, in query image units."""
    h = describe(history, full_anchor=full_anchor)
    refs = nearest(h, library)
    scenarios = [[] for _ in refs]
    center = []
    bounds = []
    for k in range(HORIZON):
        offsets, sizes = [], []
        for j, ref in enumerate(refs):
            delta, size_z = ref.path[k]
            # Bound extreme extrapolation of the log ratio to a factor of four.
            s = h.anchor * math.exp(max(-math.log(4), min(math.log(4), size_z * h.variation)))
            offsets.append(delta)
            sizes.append(s)
            scenarios[j].append(triple(h.origin + h.unit * delta, s))
        midpoint = complex(median(p.real for p in offsets), median(p.imag for p in offsets))
        center.append(triple(h.origin + h.unit * midpoint, median(sizes)))
        distances = sorted(abs(d - midpoint) * abs(h.unit) for d in offsets)
        sizes.sort()
        tail = len(refs) // 10
        bounds.append(
            [
                round(distances[math.ceil(0.8 * len(refs)) - 1], 6),
                round(sizes[tail], 6),
                round(sizes[-1 - tail], 6),
            ]
        )
    return {"center": center, "bounds": bounds, "paths": scenarios}


def sample(result, seed, draws):
    require(type(seed) in (int, str), "expected a deterministic seed")
    require(type(draws) is int and 1 <= draws <= 512, "draws must be in [1,512]")
    rng = random.Random(seed)
    return [rng.choice(result["paths"]) for _ in range(draws)]


def baselines(history):
    check_rows(history, HISTORY)
    x, y, size = history[-1]
    z = complex(x, y)
    velocity = (z - complex(*history[-5][:2])) / 4
    recent = median(p[2] for p in history[-4:])
    return {
        "hold": [triple(z, size) for _ in range(HORIZON)],
        "linear": [triple(z + step * velocity, recent) for step in range(1, HORIZON + 1)],
    }
