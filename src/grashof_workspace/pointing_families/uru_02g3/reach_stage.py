"""Replayable reach-only products, kept out of the triangulated atlas."""

import gzip
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
from io import BytesIO

import numpy as np

from ..uru_02g2 import records
from .reach import LABEL, B, Bound, Chart
from .reach_reconstruction import (
    ATLAS_PIN,
    CUTS,
    EDGE_DEPTH,
    EDGE_PIN,
    ROSTER,
    grid,
    independent,
    inputs,
    line_cover,
)

DEPTHS = {"10-narrow": 9, "02-narrow": 9, "02-typical90": 8}
SECTION_DEPTH = 12


def measurements(rows):
    result = {}
    for case in ROSTER:
        group = [r for r in rows if r["case"] == case]
        grades = Counter(tuple(c[2] for c in r["cells"]) for r in group)
        isolated = grades["NO", "OPEN", "YES", "OPEN", "NO"]
        split = grades["YES", "OPEN", "NO", "OPEN", "YES"]
        max_open = max(Q(r["unresolved_fraction"]) for r in group)
        checks = [p for r in group for p in r["probes"]]
        if (
            len(group) != ROSTER[case]
            or isolated + split != len(group)
            or max_open > Q(1, 10**9)
            or any(p["cover"] != p["independent"] for p in checks)
        ):
            raise ValueError(f"unresolved reach challenge pattern at {case}")
        result[case] = {
            "edges": len(group),
            "verified_probe_matches": len(checks),
            "positive_bands": isolated,
            "excluded_bands": split,
            "largest_total_open_fraction": str(max_open),
        }
    return result


def controls(physical, case):
    model = Chart.bind(physical)
    generator = np.random.default_rng(73352)
    # Signed whole-cube challenges plus an interior concentration for Narrow.
    size = 2048 if case.endswith("-narrow") else 256
    ticks = generator.integers(-300000, 300001, (size, 3), dtype=np.int64)
    if case.endswith("-narrow"):
        inside = generator.integers(
            [-151000, -38000, -151000], [151000, 38000, 151000], (size, 3), dtype=np.int64
        )
        ticks = np.vstack((ticks, inside))
    read = independent(physical, ticks, 100000)
    bounds = [Bound(col.astype(float), col.astype(float)).divide(B(Q(100000))) for col in ticks.T]
    got = [LABEL[int(v)] for v in model.classify(bounds)]
    if any(a != b and "OPEN" not in (a, b) for a, b in zip(got, read, strict=True)):
        raise ValueError("opposing independent RL point evidence")
    return {
        "size": len(read),
        "seed": 73352,
        "chart_then_independent": dict(Counter(a + "/" + b for a, b in zip(got, read, strict=True))),
        "decisive_conflicts": 0,
    }


def plate(sections):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.colors import ListedColormap
    from matplotlib.figure import Figure
    from matplotlib.patches import Patch

    colors = ["#f1f2f4", "#e68428", "#206b77"]
    fig = Figure(figsize=(15, 6.5), dpi=150, facecolor="white")
    FigureCanvasAgg(fig)
    fig.suptitle("Reachable positions within joint limits", x=0.07, y=0.973, ha="left", fontsize=17)
    fig.text(
        0.07,
        0.905,
        "Physical sections   /   adaptive interval bounds   /   URU 02G.3",
        color="#455665",
        fontsize=11,
    )
    for ax, section in zip(fig.subplots(1, 3), sections, strict=True):
        full = 1 << section["depth"]
        cells = np.full((full, full), -1, dtype=np.int8)
        for row in section["blocks"]:
            scale = full >> row["level"]
            index = {"NO": 0, "OPEN": 1, "YES": 2}[row["grade"]]
            for x, y in row["lower_indices"]:
                cells[y * scale : (y + 1) * scale, x * scale : (x + 1) * scale] = index
        if np.any(cells < 0):
            raise ValueError("section raster gap")
        # Downsample conservatively so any unresolved strip remains visible.
        sub = cells.reshape(512, full // 512, 512, full // 512)
        rendered = np.where((sub == 1).any(axis=(1, 3)), 1, sub.max(axis=(1, 3)))
        e = float(Q(section["extent"]))
        ax.imshow(
            rendered,
            extent=(-e, e, -e, e),
            origin="lower",
            cmap=ListedColormap(colors),
            vmin=0,
            vmax=2,
            interpolation="nearest",
        )
        arm = section["case"].endswith("-narrow")
        ax.set_title(
            f"Arm {section['case'][:2]}  ·  Narrow     z = 0"
            if arm
            else "Arm 02  ·  Typical90     x = −1.35",
            fontsize=12,
        )
        if arm:
            ax.set(xlim=(-1.7, 1.7), ylim=(-1.7, 1.7))
        ax.set(xlabel="X" if arm else "Y", ylabel="Y" if arm else "Z")
        ax.tick_params(labelsize=8)
        for spine in ax.spines.values():
            spine.set_color("#c3cbd3")
    fig.subplots_adjust(left=0.07, right=0.96, bottom=0.18, top=0.82, wspace=0.18)
    fig.legend(
        [Patch(color=c) for c in colors],
        ["Excluded", "Unresolved in display cell", "Reachable"],
        loc="lower center",
        bbox_to_anchor=(0.5, 0.046),
        ncol=3,
        frameon=False,
    )
    fig.text(
        0.5,
        0.025,
        "Axes in model units. The orange cells conservatively enlarge the unresolved boundary for display.",
        ha="center",
        fontsize=9,
        color="#455665",
    )
    stream = BytesIO()
    fig.savefig(stream, format="png")
    return stream.getvalue()


def run(previous, output, verify=False):
    model, rows = inputs(previous)
    if not verify:
        output.mkdir(parents=True, exist_ok=False)
    files = {}

    def emit(name, payload):
        if verify:
            if records.member(output, name).read_bytes() != payload:
                raise ValueError("reach replay mismatch at " + name)
        else:
            (output / name).write_bytes(payload)
        files[name] = sha256(payload).hexdigest()

    covers = []
    for case in ROSTER:
        covers.extend(line_cover(Chart.bind(model[case]), [r for r in rows if r["case"] == case]))
    summary = {
        "schema": "uru.02g3.reach.v2",
        "task": "reach",
        "mesh_export": False,
        "prior_RL_mesh_edges_failed": 222,
        "mesh_replacements": 0,
        "inputs": {"D06": EDGE_PIN, "atlas": ATLAS_PIN},
        "parameter_depth": EDGE_DEPTH,
        "line_enclosures": measurements(covers),
        "spatial": {},
    }
    emit("edge_covers.jsonl", b"".join(map(records.encoded, covers)))
    sections = []
    for case in CUTS:
        profile = model[case]
        chart = Chart.bind(profile)
        if case.endswith("-narrow") and not chart.shell_exact:
            raise ValueError("unverified collinear extension")
        item = {
            "physical": profile,
            "physical_id": chart.identity,
            "guard_bounds": chart.guards(),
            "method": "signed-yaw-collinear-shell" if chart.shell_exact else "six-feature-distance",
            "independent": controls(profile, case),
        }
        for key, section, depth in (("section", True, SECTION_DEPTH), ("cube", False, DEPTHS[case])):
            data = grid(profile, case, section, depth)
            if section:
                sections.append(data)
            name = f"{case}-{key}.json.gz"
            payload = records.encoded(data)
            # Readback compares uncompressed science, independent of the zlib build.
            if verify:
                saved = records.member(output, name).read_bytes()
                if gzip.decompress(saved) != payload:
                    raise ValueError(f"detached RL partition at {name}")
                files[name] = sha256(saved).hexdigest()
            else:
                emit(name, gzip.compress(payload, compresslevel=5, mtime=0))
            item[key] = {k: v for k, v in data.items() if k != "blocks"}
            item[key]["leaf_cells"] = sum(len(b["lower_indices"]) for b in data["blocks"])
        summary["spatial"][case] = item
    if verify:
        files["reach_sections.png"] = records.sha(records.member(output, "reach_sections.png"))
    else:
        emit("reach_sections.png", plate(sections))
    summary["files"] = dict(files)
    emit("reach.json", records.encoded(records.sealed(summary)))
    if {p.name for p in output.iterdir()} != set(files):
        raise ValueError("reach evidence inventory changed")
    return summary
