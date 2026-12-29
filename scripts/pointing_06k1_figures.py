#!/usr/bin/env python3
"""Render ground-fixed directional samples and the exact unlimited torus control."""

import argparse
from collections import Counter
from fractions import Fraction as Q
from math import cos, pi, sin, sqrt
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

import matplotlib
import numpy as np

matplotlib.use("Agg")

from matplotlib import pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, Patch

from grashof_workspace.pointing_families.lwr06k import ideal, model
from grashof_workspace.pointing_families.uru_02g2 import records

SCHEMA = "pointing.06k1.sampled-fields.v1"
STAGE = "06K.1"
GRADES = ("NO", "OPEN", "YES")
COLORS = ("#e0e8ed", "#e6a766", "#147969")
INK = "#16354b"
MEMBERS = ("requests.json", "sampled-fields.json", "ideal-torus.json", "directional-spheres.png",
           "directional-section.png", "manifest.json")
PILOTS = (
    {"id": "near-axis-nominal", "tip_mm": (0,0,460), "tool_mm": 118, "q1_deg": 0},
    {"id": "upper-axis-short-tool", "tip_mm": (0,0,450), "tool_mm": 40, "q1_deg": 0},
    {"id": "off-plane-intermediate", "tip_mm": (135,145,460), "tool_mm": 61, "q1_deg": 0},
)
NAMED = (
    {"id": "straight-contact", "tip_mm": (0,0,908), "direction": (0,0,1), "tool_mm": 118, "q1_deg": 0},
    {"id": "strictly-outside-straight", "tip_mm": (0,0,Q(908000001,1000000)), "direction": (0,0,1),
     "tool_mm": 118, "q1_deg": 0},
    {"id": "projection-axis", "tip_mm": (0,148,0), "direction": (0,1,0), "tool_mm": 118, "q1_deg": 0},
    {"id": "zero-wrist", "tip_mm": (0,118,0), "direction": (0,1,0), "tool_mm": 118, "q1_deg": 0},
    *({"id": f"ground-prefix-{angle}", "tip_mm": (0,0,460), "direction": (Q(3,5),0,Q(-4,5)),
       "tool_mm": 118, "q1_deg": angle} for angle in (-170,0,170)),
)
SECTION = {"id":"fixed-downward-heading", "plane":"XZ", "direction": (0,0,-1), "tool_mm":118,
           "q1_deg":0, "range_mm": 950}


def grade_number(grade):
    if grade not in GRADES:
        raise ValueError(f"unknown grounded oracle grade: {grade}")
    return GRADES.index(grade)


def sphere_directions(azimuths, vertical):
    """Use rational stereographic lifts close to the equal-area cell centers."""
    scale = 2**44
    for j in range(vertical):
        z = -1 + (2*j+1)/vertical
        h = sqrt(1-z*z)
        for i in range(azimuths):
            phi = -pi + (2*i+1)*pi/azimuths
            u, v = (Q(round(scale*h*f(phi)/(1+z)), scale) for f in (cos, sin))
            den = 1+u*u+v*v
            yield 2*u/den, 2*v/den, (1-u*u-v*v)/den


def sampled_solid_angle(grades):
    counts = Counter(grades)
    total = len(grades)
    if not total or any(grade not in GRADES for grade in counts):
        raise ValueError("the directions require a nonempty valid sampled roster")
    return {
        "sample_count": total,
        "counts": {grade: counts[grade] for grade in GRADES},
        "sampled_open_fraction": str(Q(counts["OPEN"], total)),
        "display_estimate_sr": {grade: 4*pi*counts[grade]/total for grade in GRADES},
        "scope": "Equal-area cell-center estimate. Continuous angular-area certification is open.",
    }


def grid_axis(count, bound):
    return [Q(bound*(2*i+1-count), count) for i in range(count)]


def call(oracle, row, tip, direction):
    return oracle(tip, direction, q1_deg=row["q1_deg"], tool_mm=row["tool_mm"])


def identities(item):
    out = dict(item)
    if "tip_mm" in out:
        out["tip_mm"] = list(map(str, out["tip_mm"]))
    if "direction" in out:
        out["direction"] = list(map(str, out["direction"]))
    return out


def make_roster(azimuths, vertical, section_size):
    return {
        "stage": STAGE, "schema": "pointing.06k1.figure-roster.v1",
        "physical_id":model.physical_id(),
        "spheres": [identities(p) for p in PILOTS],
        "directions": {
            "azimuth_bins": azimuths, "vertical_z_bins": vertical,
            "angular_reference": "azimuth and unit direction Z",
            "sampler": "equal-area cell centers with 44-bit dyadic stereographic correction",
            "exact_unit_directions": [list(map(str, d)) for d in sphere_directions(azimuths, vertical)],
        },
        "section": {**identities(SECTION), "cells_per_axis": section_size,
                    "coordinates_mm": list(map(str, grid_axis(section_size, SECTION["range_mm"])))},
        "named_requests": [identities(row) for row in NAMED],
    }


def sample(oracle, roster):
    direction = roster["directions"]
    rays = [tuple(map(Q, d)) for d in direction["exact_unit_directions"]]
    spheres = []
    for pilot in PILOTS:
        grades, unresolved = [], []
        for index, ray in enumerate(rays):
            outcome = call(oracle, pilot, pilot["tip_mm"], ray)
            grade = outcome["grade"]
            grades.append(grade)
            if grade == "OPEN":
                unresolved.append({"sample_index": index, "reason": outcome["reason"],
                                   "solver_result_sha256": records.digest(outcome)})
        basis = np.array([grade_number(grade) for grade in grades])
        spheres.append({"pilot":identities(pilot), "estimates":sampled_solid_angle(grades),
                        "grades": basis.reshape(direction["vertical_z_bins"], direction["azimuth_bins"]).tolist(),
                        "unresolved_samples": unresolved})
    coordinate = [Q(value) for value in roster["section"]["coordinates_mm"]]
    section, section_unresolved = [], []
    for i, z in enumerate(coordinate):
        line = []
        for j, x in enumerate(coordinate):
            outcome = call(oracle, SECTION, (x, 0, z), SECTION["direction"])
            line.append(grade_number(outcome["grade"]))
            if outcome["grade"] == "OPEN":
                section_unresolved.append({"xz_indices":[j,i],"reason":outcome["reason"],
                                           "solver_result_sha256":records.digest(outcome)})
        section.append(line)
    probes = []
    for row in NAMED:
        given = call(oracle, row, row["tip_mm"], row["direction"])
        probes.append({"query": identities(row), "grade": given["grade"], "reason": given["reason"],
                       "branch_count": len(given["branches"]),
                       "solver_result_sha256": records.digest(given)})
    return {
        "schema": SCHEMA, "stage": STAGE, "roster_sha256": records.digest(roster),
        "grade_codes": list(GRADES), "spheres": spheres, "section_samples": section,
        "section_unresolved_samples":section_unresolved, "named_samples": probes,
        "scope": "every grade applies to its named sample only",
    }


def torus_control():
    rows = []
    for setting in (0, 40, 60, 61, 118, 390, 391):
        torus = ideal.GroundedTorus(tool=setting)
        minor = torus.minor
        rows.append({
            "tool_mm": str(setting), "minor_mm": str(minor) if minor is not None else None,
            "dimension": torus.dimension,
            "surface_area_over_pi_squared_mm2": str(torus.surface_area_over_pi_squared),
            "volume_over_pi_squared_mm3": str(torus.volume_over_pi_squared),
            "inner_projected_radius_mm": str(torus.major-minor) if minor is not None else None,
            "outer_projected_radius_mm": str(torus.major+minor) if minor is not None else None,
        })
    reference = ideal.GroundedTorus()
    named = {
        "radial_inner_contact": (128,0,0), "radial_outer_contact": (672,0,0),
        "plane_normal_contact": (400,272,0), "strictly_inner": (Q(127999,1000),0,0),
        "strictly_outer": (Q(672001,1000),0,0), "excluded_elbow_plane_axis": (0,0,0),
    }
    cases = {key:{"tip_mm": list(map(str, loc)), "in_ideal_full_workspace": reference.contains(loc)}
             for key,loc in named.items()}
    return {
        "schema": "pointing.06k1.ideal-torus.v1", "authority":"unlimited calibrated link model with fixed J1",
        "major_mm":"400", "forearm_mm":"390", "elbow_plane":"local XZ",
        "proof_summary": [
            "Wrist reach is distance at most b to the elbow circle. The farthest elbow is at least a>b away.",
            "Distance to the elbow circle is 1-Lipschitz, bounding every wrist at fixed tip by distance plus c.",
            ("For projected tip radius greater than c, a direction away from a nearest elbow attains that bound "
             "with the same nearest azimuth. If the projected tip radius is at most c, an axial wrist is attainable "
             "on the wrist sphere and is unreachable by the arm. On the elbow circle, the plane normal attains c."),
        ],
        "surface_area": "4 π² a (b-c) for the nondegenerate torus",
        "volume": "2 π² a (b-c)² for the nondegenerate torus",
        "settings":rows, "contacts_at_nominal_tool":cases,
        "circle_equality": {"dimension": 1, "curve_length_over_pi_mm": "800", "volume_mm3": "0"},
    }


def draw_spheres(path, fields):
    fig, panels = plt.subplots(1, len(fields["spheres"]), figsize=(12.1, 4.65), layout="constrained")
    for i, (ax, row) in enumerate(zip(panels, fields["spheres"], strict=True)):
        pilot = row["pilot"]
        estimates = row["estimates"]
        ax.imshow(row["grades"], cmap=ListedColormap(COLORS), extent=(-180,180,-1,1), origin="lower",
                  interpolation="nearest", vmin=-.5, vmax=2.5, aspect="auto")
        ax.set_title(f"Tip ({', '.join(pilot['tip_mm'])}) mm\nTool {pilot['tool_mm']} mm",
                     color=INK, fontsize=11, fontweight="semibold")
        ax.set(xlabel="Direction azimuth (°)", xticks=(-180,-90,0,90,180), yticks=(-1,-.5,0,.5,1))
        if i == 0:
            ax.set_ylabel("Unit direction Z")
        ax.axhline(0, color=INK, alpha=.22, linewidth=.7)
        ax.text(.03, .035, f"OPEN {estimates['counts']['OPEN']} / {estimates['sample_count']} samples",
                transform=ax.transAxes, fontsize=9, color=INK,
                bbox={"boxstyle":"round,pad=.23","facecolor":"white","alpha":.88,"edgecolor":"none"})
    fig.suptitle("Tool directions at fixed tips · J1 grounded at 0°", color=INK, fontsize=15, fontweight="bold")
    fig.legend(handles=[Patch(facecolor=c,label=l) for c,l in zip(
        COLORS, ("Excluded sample","Open sample","Witnessed sample"), strict=True)],
        loc="outside lower center", frameon=False, ncols=3)
    fig.savefig(path,dpi=175)
    plt.close(fig)


def draw_section(path, fields, torus):
    fig, ax = plt.subplots(figsize=(7.7, 7.75), layout="constrained")
    bound = SECTION["range_mm"]
    ax.imshow(fields["section_samples"], cmap=ListedColormap(COLORS), extent=(-bound,bound,-bound,bound),
              origin="lower", interpolation="nearest", vmin=-.5, vmax=2.5, aspect="equal")
    for key in ("inner_projected_radius_mm", "outer_projected_radius_mm"):
        row = next(r for r in torus["settings"] if r["tool_mm"] == str(SECTION["tool_mm"]))
        ax.add_patch(Circle((0,0),float(Q(row[key])),facecolor="none",edgecolor=INK,linestyle="--",linewidth=1.2))
    ax.set(xlabel="Shoulder X (mm)", ylabel="Shoulder Z (mm)", xlim=(-bound,bound), ylim=(-bound,bound))
    ax.axhline(0,color=INK,alpha=.25,linewidth=.7)
    ax.axvline(0,color=INK,alpha=.25,linewidth=.7)
    ax.set_title("Downward tool direction · J1 grounded at 0°\nXZ tip section · tool 118 mm",
                 color=INK,fontsize=14,fontweight="bold")
    fig.legend(handles=[*(Patch(facecolor=c,label=l) for c,l in zip(
        COLORS,("Excluded sample","Open sample","Witnessed sample"),strict=True)),
        Line2D([],[],color=INK,linestyle="--",label="Unlimited full-pointing reference")],
        loc="outside lower center",frameon=False,ncols=2)
    fig.savefig(path,dpi=175)
    plt.close(fig)


def parent_binding(path):
    parent = records.read(path)
    if (parent["stage"], parent["branch"]) != ("06K.0","codex/pointing-06k-0"):
        raise ValueError("grounded displays require the 06K.0 admission handoff")
    for entry in parent["evidence"]:
        if records.sha(records.member(path.parent,entry["path"])) != entry["sha256"]:
            raise ValueError(f"changed 06K.0 source evidence: {entry['path']}")
    return {"head":parent["head_commit"], "handoff_sha256":records.sha(path)}


def run(args, output):
    from grashof_workspace.pointing_families.lwr06k import grounded

    parent = parent_binding(args.parent_receipt)
    roster = make_roster(args.azimuths,args.vertical,args.section_size)
    field = sample(grounded.solve,roster)
    torus = torus_control()
    records.write(output/"requests.json",records.sealed(roster))
    records.write(output/"sampled-fields.json",records.sealed(field))
    records.write(output/"ideal-torus.json",records.sealed(torus))
    draw_spheres(output/"directional-spheres.png",field)
    draw_section(output/"directional-section.png",field,torus)
    records.write(output/"manifest.json",records.sealed({
        "stage":STAGE,"parent":parent,"files":{name:records.sha(output/name) for name in MEMBERS[:-1]},
        "sample_roster":field["roster_sha256"],
    }))
    return {row["pilot"]["id"]: row["estimates"] for row in field["spheres"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("build","verify"))
    ap.add_argument("--stage", choices=(STAGE,), required=True)
    ap.add_argument("--parent-receipt", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--azimuths", type=int, default=48)
    ap.add_argument("--vertical", type=int, default=24)
    ap.add_argument("--section-size", type=int, default=41)
    args = ap.parse_args()
    if min(args.azimuths,args.vertical,args.section_size)<2:
        ap.error("each sampling dimension needs at least two bins")
    if args.action == "build":
        if args.output.exists():
            raise FileExistsError(args.output)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        staged = Path(mkdtemp(prefix=args.output.name+"-attempt-",dir=args.output.parent))
        summary = run(args,staged)
        staged.rename(args.output)
    else:
        with TemporaryDirectory(prefix="pointing-06k1-figure-readback-") as scratch:
            summary = run(args,Path(scratch))
            if records.inventory(Path(scratch)) != records.inventory(args.output):
                raise ValueError("sampled field or ideal torus replay differs")
    print(records.encoded(summary).decode().strip())


if __name__ == "__main__":
    main()
