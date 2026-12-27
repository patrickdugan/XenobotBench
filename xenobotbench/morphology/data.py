"""Audit the reduced table against the paper's public data. Never execute upstream files."""

import csv
import io
import json
from decimal import Decimal
from pathlib import Path

from ..omics.sources import require, sha

HERE = Path(__file__).parent
SOURCE = HERE / "sources.json"
DATA = HERE / "geometry.csv"


def extract(repository):
    spec = json.loads(SOURCE.read_bytes())
    files = {}
    for name, pin in spec["files"].items():
        raw = (repository / name).read_bytes()
        require(sha(raw) == pin, f"pin mismatch {name}")
        files[name.split("/")[-1]] = raw.decode("utf-8-sig")
    require(spec["doi"] in files["README.md"], "wrong study")
    require(
        'colnames(mypcadat2)[13] <- "ShapeSmoothness"' in files["Fig3:4_Step2Image_PCA350Bots.Rmd"]
        and "concavity <- vol_bot/vol_ellipsoid" in files["Fig3:4_Step1_Pipeline_BotMorphology.Rmd"],
        "wrong descriptor",
    )
    groups = {}
    seen = set()
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["group", "radius", "aspect", "smoothness"])
    for name, total, kept in (("AllMov3.csv", 334, 282), ("AllMov4.csv", 91, 68)):
        rows = list(csv.DictReader(io.StringIO(files[name])))
        selected = [r for r in rows if r["Keep"] == "TRUE"]
        require(len(rows) == total and len(selected) == kept, "selection changed")
        for r in selected:
            key = r["Filename"], r["Name"]
            require(key not in seen, "duplicate source row")
            seen.add(key)
            group = groups.setdefault(r["Filename"], len(groups))
            radius, aspect, y = (Decimal(r[k]) for k in ("MaxRadius", "Aspect", "Elliptical Tendency"))
            require(radius > 0 and aspect >= 1 and 0 < y < 1, "unexpected measurement")
            writer.writerow([group, f"{radius:.3f}", f"{aspect:.4f}", f"{y:.6f}"])
    require(len(groups) == 25, "group drift")
    return out.getvalue().encode()


def load():
    raw = DATA.read_bytes()
    require(sha(raw) == json.loads(SOURCE.read_bytes())["geometry_sha256"], "geometry checksum")
    rows = [
        (int(g), float(r), float(a), float(y)) for g, r, a, y in list(csv.reader(raw.decode().splitlines()))[1:]
    ]
    require(len(rows) == 350 and len({row[0] for row in rows}) == 25, "invalid table")
    return rows
