#!/usr/bin/env python3
"""Plot matched near-pole and cap sections from the actual JS comparison wires."""

import argparse
from fractions import Fraction as Q
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from uru_02h1_frozen import CASE_ORDER

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile
from grashof_workspace.pointing_families.uru_02g2 import records, triangles
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02g2.surface_checks import section, typical_reference
from grashof_workspace.pointing_families.uru_02g5.section_areas import C, S

COLORS = {"V": "#386c9c", "C": "#bd5b24", "C1": "#087c6a"}

def reference_field(physical, offset, span):
    a, b, c, lower, upper = typical_reference(physical)
    a, b, c, low, high = map(float, (a, b, c, (lower.lo+lower.hi)/2, upper))
    exact_grid = np.linspace(-span, span, 601)
    x, y = np.meshgrid(exact_grid, exact_grid)
    height = abs(float(offset)) - a
    radial = x*x + y*y + float(offset)**2
    d = S*x + C*np.abs(y)
    h = -C*x + S*np.abs(y)
    allowed = ((h <= 0) | (d >= c)
               | ((d <= 0) & (x*x + y*y + height*height <= (b-c)**2))
               | ((d > 0) & (np.hypot(h, height) + np.sqrt(np.maximum(0, c*c-d*d)) <= b)))
    return exact_grid, ((radial >= low*low) & (radial <= high*high) & allowed).astype(np.uint8)


def rows_for(case, candidates, matches):
    column = [row for row in candidates if row["case"] == case]
    voxel = next(row for row in column if row["method"] == "V" and row["variant"] == "cartesian"
                 and row["level"] == max(r["level"] for r in column
                                         if r["method"] == "V" and r["variant"] == "cartesian"))
    yield voxel
    for m in matches:
        if m["voxel"]["case"] == case and m["voxel"]["level"] == voxel["level"]:
            yield next(row for row in column if all(row[k] == v for k, v in m["nearest"].items()))


def area_plot(run, models, output):
    """Show individual signed axial requests on the finest nominal wires."""
    root = run / "results/comparison"
    summary = records.unseal(records.read(root / "summary.json"))
    fig, axes = plt.subplots(1, 3, figsize=(12.2, 4.0), layout="constrained", sharey=True)
    for case, axis in zip(CASE_ORDER, axes, strict=True):
        a, b, c = map(Q, models[case]["ordered_lengths"])
        for method, variant in (("V", "cartesian"), ("C", "RLP"), ("C1", "chart-constrained")):
            tag = f"{method}-{case}-{variant}-L3"
            row = next(r for r in summary["observations"] if r["id"] == tag)
            path = records.member(root, f"{tag}.json")
            packet = records.read(path)
            if packet["sha256"] != row["sha256"]:
                raise ValueError("plot observation differs from the verified scorer summary")
            observations = [p for p in records.unseal(packet)["formats"]["JS"]["planes"]
                            if p["historical_request"] and p["measurement"]["relative_error"] is not None
                            and p["plane"]["normal"] == ["0", "0", "1"]]
            axis.scatter([float(Q(p["plane"]["offset"])/(a+b-c)) for p in observations],
                         [100*p["measurement"]["relative_error"] for p in observations],
                         marker={"V": "o", "C": "x", "C1": "+"}[method],
                         s=26, alpha=.76, color=COLORS[method], label=f"{method} {variant}")
        for threshold in (.5, 2.):
            axis.axhline(threshold, linestyle=":", linewidth=.8, color="#596c79")
        axis.set_title("Arm " + case[:2])
        axis.set_xlabel("Signed height / outer radius")
        axis.grid(alpha=.2, linewidth=.5)
    axes[0].set_ylabel("Relative area error (%)")
    axes[0].set_yscale("symlog", linthresh=.01)
    axes[0].set_ylim(bottom=0)
    axes[0].legend(loc="upper center", fontsize=7, frameon=True)
    fig.suptitle("Historical axial area errors · L3 emitted JS sections")
    fig.savefig(output, dpi=175)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--frozen", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--area-errors", type=Path, help="Also render the verified historical score rows")
    args = parser.parse_args()
    if args.output.exists() or args.area_errors and args.area_errors.exists():
        raise FileExistsError(args.output)
    doc = records.read(args.run/"results/candidates.json")
    candidates = records.unseal(doc)["rows"]
    matches = records.unseal(records.read(args.run/"results/matched-budgets.json"))
    if matches["catalog_sha256"] != doc["sha256"]:
        raise ValueError("budget pairing points to another candidate seal")
    models = records.read(args.models)
    lines = {"V": "solid", "C": "dashed", "C1": "dashdot"}
    names = {"V": "Cartesian voxel", "C": "Frozen chart", "C1": "Constrained chart"}
    figure, axes = plt.subplots(3, 2, figsize=(10.8, 10.2), constrained_layout=True)
    for case, panels in zip(CASE_ORDER, axes, strict=True):
        lengths = tuple(map(Q, models[case]["ordered_lengths"]))
        a, b, c = lengths
        arm = case[:2]
        cuts = (a, a+b-c-sum(lengths)/10000)
        spans = [1.025*np.sqrt(float((a+b-c-offset)*(a+b-c+offset))) for offset in cuts]
        physical = make_profile(lengths, models[case]["literal_stops_deg"])
        for column, (axis, z, span) in enumerate(zip(panels, cuts, spans, strict=True)):
            values, reference = reference_field(physical, z, span)
            if reference.any():
                axis.contourf(values, values, reference, [0.5, 1.5], colors=["#d8e5e9"], alpha=.75)
            where = f"z = {float(z):.5g}" if column == 0 else f"z = {float(z):.5g} · near pole"
            axis.set_title(f"Arm {arm} · {where}")
            axis.set(xlabel="X (model units)", ylabel="Y (model units)", aspect="equal",
                     xlim=(-span, span), ylim=(-span, span))
            axis.grid(alpha=.2, linewidth=.5)
        text = []
        absent = [[], []]
        beyond_frame = [[], []]
        for row in rows_for(case, candidates, matches["pairs"]):
            method = row["method"]
            wire = row["wire"]
            located = (args.frozen if row["source"] == "frozen" else args.run) / row["directory"]
            file = records.member(located, wire["mesh"])
            if records.sha(file) != row["format_sha256"]["JS"]:
                raise ValueError("section plot mesh differs from the candidate seal")
            mesh = triangles.wire_mesh(file, wire["key"])
            for index, (axis, z, span) in enumerate(zip(panels, cuts, spans, strict=True)):
                segments, *_ = section(mesh, Plane.create((0, 0, 1), z))
                if len(segments):
                    xy = segments[:, :, :2]
                    if not np.any(np.all((xy.min(axis=1) <= span) & (xy.max(axis=1) >= -span), axis=1)):
                        beyond_frame[index].append(method)
                    axis.add_collection(LineCollection(xy, colors=COLORS[method],
                                                       linestyles=lines[method], linewidths=1.0))
                else:
                    absent[index].append(method)
            text.append(f"{method} {row['variant']} L{row['level']} · {row['triangles']:,}")
        panels[0].text(.015, .015, "\n".join(text), transform=panels[0].transAxes, fontsize=7,
                       bbox={"facecolor": "white", "alpha": .8, "edgecolor": "none"})
        for axis, empty, beyond in zip(panels, absent, beyond_frame, strict=True):
            notes = []
            if empty:
                notes.append(", ".join(empty) + " section empty")
            if beyond:
                notes.append(", ".join(beyond) + " contour outside view")
            if notes:
                axis.text(.025, .965, "\n".join(notes), transform=axis.transAxes,
                          va="top", fontsize=8, color="#183446",
                          bbox={"facecolor": "white", "alpha": .85, "edgecolor": "none"})
    axes[0, 1].legend(handles=[
        Line2D([0], [0], color="#d8e5e9", lw=7, label="Sampled analytical section"),
        *(Line2D([0], [0], color=color, linestyle=lines[key], label=f"{key} · {names[key]}")
          for key, color in COLORS.items()),
    ], fontsize=8, loc="upper right")
    figure.suptitle("Typical90 full pointing · numerical mesh section comparison", fontsize=16)
    figure.savefig(args.output, dpi=175)
    if args.area_errors:
        area_plot(args.run, models, args.area_errors)


if __name__ == "__main__":
    main()
