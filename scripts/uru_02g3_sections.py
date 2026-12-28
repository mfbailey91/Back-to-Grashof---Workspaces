"""Compare full-pointing regions to physical reach. All figures use the same model units."""
import argparse
from collections import defaultdict
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.patches import Patch

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.sections import assets, positive
from grashof_workspace.pointing_families.uru_02g3 import arm02_family, reach
from grashof_workspace.pointing_families.uru_02g3.reach_reconstruction import inputs

INK, GRAY, PALE, TEAL, ORANGE = "#14334a", "#435d70", "#cfdfeb", "#007d72", "#b75720"


def paths(mesh, normal):
    """Traverse a regular section already aligned with mesh edges. Reject broken loops."""
    v, f = mesh.vertices, mesh.faces
    d = v[:, normal][f]
    if np.any((d.min(axis=1) < 0) & (d.max(axis=1) > 0)) or np.any((d == 0).all(axis=1)):
        raise ValueError("not an aligned regular section")
    graph = defaultdict(set)
    for face in f[(d == 0).sum(axis=1) == 2]:
        i, j = face[v[face, normal] == 0]
        graph[i].add(j)
        graph[j].add(i)
    if not graph or any(len(neighbors) != 2 for neighbors in graph.values()):
        raise ValueError("section loop missing or singular")
    while graph:
        start = min(graph)
        loop = [start, min(graph[start])]
        while loop[-1] != start:
            nxt, = graph.pop(loop[-1])-{loop[-2]}
            loop.append(nxt)
        del graph[start]
        yield v[loop][:, [0, 3-normal]]


def render(previous, signed, output):
    models, _ = inputs(previous)
    if arm02_family.classify_clear(arm02_family.target((170, 150, 165)).physical, ["6/5", 0, 0]) != "YES":
        raise ValueError("missing inner control for arm 02")
    negative = records.unseal(records.read(signed/"strips.json"))["cases"]["10-narrow"]
    level = negative["levels"][-1]
    for key, digest in level["hashes"].items():
        if records.sha(signed/level[key]) != digest:
            raise ValueError("negative mesh changed")
    wire, _ = assets.readback(signed, level, "FL")
    fig = Figure(figsize=(12, 10), facecolor="white")
    FigureCanvasAgg(fig)
    fig.text(.056, .95, "Where can the arm point in every direction?", fontsize=23,
             color=INK, weight="bold")
    fig.text(.057, .916, "URU   /   02G.3      •      Narrow joint limits      •      Shoulder coordinates in model units",
             fontsize=12, color=GRAY)
    keys = [Patch(facecolor=PALE, label="Reachable"),
            Patch(facecolor=TEAL, label="Full pointing · analytical"),
            Patch(facecolor="#f8dfcc", edgecolor=ORANGE, hatch="////", label="Full pointing · diagnostic mesh")]
    fig.legend(handles=keys, loc="upper left", bbox_to_anchor=(.049, .902),
               ncol=3, frameon=False, fontsize=11)
    for col, name in enumerate(("02-narrow", "10-narrow")):
        physical = models[name]
        rule = reach.Chart.bind(physical)
        if not rule.shell_exact or (col and rule.identity != negative["physical_id"]):
            raise ValueError("unverified reach chart")
        full = positive.admit(physical)
        a, b, c = map(float, rule.lengths)
        m = np.sqrt(a*a+b*b+2*a*b*np.cos(np.deg2rad(175)))
        M = np.sqrt(a*a+b*b-a*b)
        low, high = (float((v.lo+v.hi)/2) for v in (full.lower, full.upper))
        co, si = np.cos(np.deg2rad(13)), np.sin(np.deg2rad(13))
        left = .065+.473*col
        fig.text(left, .824, f"Arm {name[:2]}    /    {a:g} + {b:g} + {c:g}", color=INK, fontsize=15, weight="bold")
        for fixed, bottom, h, ylim in ((1, .305, .485, 1.73), (2, .103, .173, .618)):
            ax = fig.add_axes((left, bottom, .429, h))
            x, v = np.meshgrid(np.linspace(-1.73, 1.73, 1201), np.linspace(-ylim, ylim, 1201 if fixed == 1 else 429))
            y = np.zeros_like(x) if fixed == 1 else v
            n = np.maximum(0., np.abs(y)*co-np.abs(x)*si)
            r2 = x*x+v*v
            rho = np.sqrt(np.maximum(0., r2-n*n))
            reach_value = n*n+np.maximum.reduce([m-rho, rho-M, np.zeros_like(x)])**2-c*c
            full_value = np.maximum.reduce([c-np.abs(x)*si+np.abs(y)*co, low*low-r2, r2-high*high])
            if col:
                full_value = np.maximum(full_value, -x)
            if np.any((full_value < 0) & (reach_value > 1e-10)):
                raise ValueError("visible analytical containment failed")
            for value, color in ((reach_value, PALE), (full_value, TEAL)):
                ax.contourf(x, v, value, levels=[-100, 0], colors=[color])
            if col:
                for polygon in paths(wire, fixed):
                    ax.fill(*polygon.T, fc="#f8dfcc", ec=ORANGE, hatch="////", lw=1.1)
            ax.set(xlim=(-1.73, 1.73), ylim=(-ylim, ylim), aspect="equal", xticks=[-1.5,-1,-.5,0,.5,1,1.5])
            ax.set_yticks([-1.5,-1,-.5,0,.5,1,1.5] if fixed == 1 else [-.5,0,.5])
            ax.set_ylabel("Z" if fixed == 1 else "Y", color=GRAY, rotation=0, labelpad=4)
            if fixed == 2:
                ax.set_xlabel("X", color=GRAY)
            for spine in ax.spines.values():
                spine.set_color("#ccd7dd")
            ax.tick_params(colors=GRAY, labelsize=9, length=2.5)
            ax.axvline(0, color=INK, alpha=.27, lw=.65)
            ax.axhline(0, color=INK, alpha=.27, lw=.65)
            ax.text(.025 if fixed == 1 else .455, .95 if fixed == 1 else .93, "Y = 0" if fixed == 1 else "Z = 0",
                    transform=ax.transAxes, color=GRAY, fontsize=10, va="top")
    fig.text(.057, .031, "The hatched region uses the refined negative sheet of arm 10. Its full boundary remains unverified.",
             fontsize=11, color=GRAY)
    fig.savefig(output, dpi=170)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("previous", "signed", "output"):
        parser.add_argument("--"+option, type=Path, required=True)
    render(**vars(parser.parse_args()))
