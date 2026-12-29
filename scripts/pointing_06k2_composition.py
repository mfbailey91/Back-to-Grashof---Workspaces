#!/usr/bin/env python3
"""Reopen a sampled fixed/prefix/free directional comparison and axial proof plot."""

import argparse
import platform
import resource
import sys
from fractions import Fraction as Q
from math import hypot
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp
from time import perf_counter

import numpy as np
from pointing_06k1_figures import (
    COLORS,
    GRADES,
    INK,
    ListedColormap,
    Patch,
    grade_number,
    plt,
    sampled_solid_angle,
    sphere_directions,
)

from grashof_workspace.pointing_families.lwr06k import grounded, model, prefixes, screws
from grashof_workspace.pointing_families.uru_02g2 import records

STAGE = "06K.2"
TIP = (0, 0, 460)
TOOL = 118
CONTROLS = (
    ("dyadic-composition-gain", TIP, (0, 7, -24), TOOL),
    ("endpoint-composition-gain", TIP, (0, 3, -4), TOOL),
    ("remaining-prefix-uncertainty", TIP, (0, 0, -1), TOOL),
    ("elbow-floor-exclusion", TIP, (0, 0, 1), TOOL),
    ("stopped-origin-control", (0, 0, 0), (0, 1, 0), TOOL),
)
METHODS = ("fixed-q1", "dyadic-prefix-union", "direct-free-q1")
GAINS = ("no sampled gain", "fixed excluded and free witnessed", "fixed open and free witnessed")
GAIN_COLORS = ("#edf2f4", "#077669", "#e6a766")
PERFORMANCE = "performance.json"


def parent_binding(path):
    body = records.read(path)
    if (body["stage"], body["branch"]) != ("06K.1", "codex/pointing-06k-1"):
        raise ValueError("the composition comparison requires the 06K.1 handoff")
    for entry in body["evidence"]:
        if records.sha(records.member(path.parent, entry["path"])) != entry["sha256"]:
            raise ValueError(f"changed 06K.1 evidence: {entry['path']}")
    return {"head": body["head_commit"], "handoff_sha256": records.sha(path)}


def make_roster(azimuths, vertical, levels):
    return {
        "schema": "pointing.06k2.composition-roster.v1", "stage": STAGE,
        "physical_id": model.physical_id(), "shoulder_tip_mm": list(map(str, TIP)), "tool_mm": str(TOOL),
        "azimuth_bins": azimuths, "vertical_z_bins": vertical,
        "sampler": "equal-area centers with 44-bit dyadic stereographic correction",
        "rational_unit_rays": [list(map(str, ray)) for ray in sphere_directions(azimuths, vertical)],
        "reference_partitions_deg": [list(map(str, row)) for row in prefixes.partitions(levels)],
        "controls": [{"id": name, "tip_mm": list(map(str, tip)), "ray": list(map(str, ray)), "tool_mm": str(tool)}
                     for name, tip, ray, tool in CONTROLS],
    }


def point_readback(tip, ray, tool, lift_cards):
    result = None
    unit = np.array(tuple(map(float, ray)), dtype=float)/hypot(*ray)
    for card in lift_cards:
        for lift in card["lifts"]:
            axes = lift["q_deg"]
            if not all(lo <= axis <= hi for axis, (lo, hi) in zip(axes, model.STOPS_DEG, strict=True)):
                continue
            forward = screws.forward(axes, tool_mm=float(tool))
            tip_error = hypot(*(forward.tip-np.array(tuple(map(float, tip)), dtype=float)))
            direction_error = hypot(*(forward.direction-unit))
            if tip_error <= 1e-8 and direction_error <= 1e-10:
                return {"q_deg": axes, "position_error_mm": tip_error, "direction_error": direction_error}
            result = {"q_deg": axes, "position_error_mm": tip_error, "direction_error": direction_error}
    return {"failed": True, "last_attempt": result}


def call_method(method, tip, ray, tool, levels, direct):
    if method == "fixed-q1":
        packet = grounded.solve_world(tip, ray, q1_deg=0, tool_mm=tool)
        details = {"branch_count": len(packet["branches"])}
        lifts = [branch["lift"] for branch in packet["branches"] if branch["grade"] == "YES"]
    elif method == "dyadic-prefix-union":
        packet = prefixes.compare_prefixes(tip, ray, tool_mm=tool, levels=levels)
        details = {"levels":packet["levels"], "samples":packet["samples"]}
        lifts = [packet["witness"]["witness"]] if packet["witness"] else []
    else:
        packet = direct(tip, ray, tool_mm=tool, first_only=False)
        details = {"arcs_rad":packet["arcs_rad"], "arc_precision":packet["arc_precision"]}
        lifts = [row["lift"] for row in packet["witnesses"]]
    grade = packet["grade"]
    row = dict(details, grade=grade, producer_grade=grade, reason=packet["reason"],
               producer_sha256=records.digest(packet))
    if grade == "YES":
        row["independent_screw_readback"] = point_readback(tip, ray, tool, lifts)
        if row["independent_screw_readback"].get("failed"):
            row.update(grade="OPEN", reason="world-request-screw-readback-failed")
            if method == "dyadic-prefix-union":
                row["levels"] = [
                    dict(level, grade="OPEN", reason=row["reason"]) if level["grade"] == "YES" else level
                    for level in row["levels"]
                ]
    return row


def summarize(rows, levels):
    estimates = {method: sampled_solid_angle([row[method]["grade"] for row in rows]) for method in METHODS}
    progression = []
    for level in range(levels):
        history = [row["dyadic-prefix-union"]["levels"][level] for row in rows]
        schedules = {row["scheduled_prefixes"] for row in history}
        if len(schedules) != 1:
            raise ValueError("prefix receipts disagree on the scheduled partition")
        progression.append({
            "scheduled_prefixes": schedules.pop(),
            "actual_grounded_calls": sum(row["evaluated_prefixes"] for row in history),
            **sampled_solid_angle([row["grade"] for row in history]),
        })

    gains = {name: 0 for name in GAINS}
    conflicts, adjusted = [], []
    for i, row in enumerate(rows):
        fixed, reference, direct = (row[method]["grade"] for method in METHODS)
        if direct == "YES" and fixed in ("NO", "OPEN"):
            gains[GAINS[1] if fixed == "NO" else GAINS[2]] += 1
        else:
            gains[GAINS[0]] += 1
        if ((fixed == "YES" and reference != "YES")
                or (fixed == "YES" and direct == "NO")
                or {reference, direct} == {"YES", "NO"}):
            conflicts.append({"sample_index": i, "grades": {method: row[method]["grade"] for method in METHODS}})
        for method in METHODS:
            if row[method]["grade"] != row[method]["producer_grade"]:
                adjusted.append({"sample_index":i,"method":method,"reason":row[method]["reason"]})
    return {"field_estimates": estimates, "nested_reference_progression": progression,
            "direct_composition_gain_samples": gains, "conflicts": conflicts,
            "held_world_readbacks": adjusted,
            "scope": "Cell-center grades only. Sample counts and solid-angle estimates are numerical."}


def _peak_bytes():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else peak*1024)


def _mark(performance, name, started):
    performance[name] = {"elapsed_seconds": perf_counter()-started,
                         "cumulative_shared_process_peak_rss_bytes": _peak_bytes()}


def perform_samples(roster, direct):
    point = tuple(map(Q, roster["shoulder_tip_mm"]))
    tool = Q(roster["tool_mm"])
    rays = [tuple(map(Q, raw)) for raw in roster["rational_unit_rays"]]
    levels = len(roster["reference_partitions_deg"])
    by_method, measured = {}, {}
    for method in METHODS:
        start = perf_counter()
        by_method[method] = [call_method(method, point, ray, tool, levels, direct) for ray in rays]
        _mark(measured, method, start)
    rows = [dict(zip(METHODS, column, strict=True))
            for column in zip(*(by_method[method] for method in METHODS), strict=True)]
    controls = []
    start = perf_counter()
    for request in roster["controls"]:
        tip = tuple(map(Q, request["tip_mm"]))
        ray = tuple(map(Q, request["ray"]))
        offset = Q(request["tool_mm"])
        controls.append({"request": request, **{method: call_method(method, tip, ray, offset, levels, direct)
                                               for method in METHODS}})
    _mark(measured, "named-controls", start)
    summary = summarize(rows, levels)
    control_summary = summarize(controls, levels)
    return {
        "schema": "pointing.06k2.composition-fields.v1", "stage": STAGE,
        "roster_sha256":records.digest(roster), "samples":rows, "controls":controls,
        "strict_ideal_origin":prefixes.strict_ideal_origin(), "summary":summary,
        "held_named_readbacks":control_summary["held_world_readbacks"],
        "named_conflicts":control_summary["conflicts"],
        "continuous_angular_bound":prefixes.angular_annulus_bound(point, tool),
    }, measured


def draw_composition(path, roster, fields):
    shape = (roster["vertical_z_bins"], roster["azimuth_bins"])
    rows = fields["samples"]
    fig, axes = plt.subplots(2, 2, figsize=(11.7, 8.0), layout="constrained", sharex=True, sharey=True)
    labels = ("Fixed J1 at 0°", "Nested grounded prefixes", "Direct free J1", "Sampled composition gain")
    grade_legend = [Patch(facecolor=c,label=g) for c,g in zip(COLORS,GRADES,strict=True)]
    for ax, method, title in zip(axes.flat, (*METHODS, None), labels, strict=True):
        if method:
            grades = [grade_number(row[method]["grade"]) for row in rows]
            counts = fields["summary"]["field_estimates"][method]["counts"]
            detail = "  ·  ".join(f"{label} {counts[label]}" for label in ("YES", "NO", "OPEN"))
            palette = COLORS
        else:
            grades = []
            for row in rows:
                fixed, free = row[METHODS[0]]["grade"], row[METHODS[2]]["grade"]
                grades.append((1 if fixed == "NO" else 2) if free == "YES" and fixed != "YES" else 0)
            legend = [Patch(facecolor=c,label=g) for c,g in zip(GAIN_COLORS[1:],GAINS[1:],strict=True)]
            gains = fields["summary"]["direct_composition_gain_samples"]
            detail = f"{gains[GAINS[1]]} fixed exclusions gained · {gains[GAINS[2]]} fixed OPEN witnessed"
            palette = GAIN_COLORS
            ax.legend(handles=legend, loc="upper left", fontsize=8)

        ax.imshow(np.array(grades).reshape(*shape), cmap=ListedColormap(palette), interpolation="nearest",
                  extent=(-180,180,-1,1), origin="lower", aspect="auto", vmin=-.5, vmax=2.5)
        ax.axhline(0, color=INK, alpha=.2, linewidth=.8)
        ax.set_title(f"{title}\n{detail}", color=INK, fontsize=11, fontweight="bold")
        ax.set(xticks=(-180,-90,0,90,180), yticks=(-1,-.5,0,.5,1))
    for ax in axes[1]:
        ax.set_xlabel("Direction azimuth (°)")
    for ax in axes[:,0]:
        ax.set_ylabel("Unit direction Z")
    fig.suptitle("KUKA LWR composition · tip (0, 0, 460) mm · coaxial tool 118 mm\n"
                 "Finite directional samples", color=INK, fontsize=15, fontweight="bold")
    fig.legend(handles=grade_legend, loc="outside lower center", frameon=False, ncols=3)
    fig.savefig(path, dpi=165)
    plt.close(fig)


def _center(bounds):
    lower, upper = map(Q, bounds)
    return float((lower+upper)/2)


def draw_axial(path, theorem):
    threshold = _center(theorem["C_star_mm"])
    equality = _center(theorem["R_star_mm"])
    floor, upper = equality-threshold, equality+threshold
    offset = np.linspace(0, max(model.TOOL_OFFSETS_MM), 350)
    inside = np.linspace(0, threshold, 200)
    fig, ax = plt.subplots(figsize=(9.65, 6), layout="constrained")
    ax.fill_between(inside, floor+inside, upper-inside, color=GAIN_COLORS[1], alpha=.22,
                    label="Proven positive-axis full-pointing interval")
    ax.plot(offset, floor+offset, color=INK, linewidth=1.45, label="Outward necessary radius")
    ax.plot(offset, upper-offset, color=INK, linewidth=1.45, linestyle="--", label="Inward necessary radius")
    ax.scatter([threshold], [equality], color=GAIN_COLORS[1], zorder=3)
    ax.annotate(f"Critical tool ≈ {threshold:.6f} mm\nOne guaranteed axial tip",
                xy=(threshold,equality),xytext=(threshold+8,equality+36),
                arrowprops={"arrowstyle":"->","color":INK},color=INK)
    ax.scatter([118, 118], [floor+118, upper-118], color="#a64e2c", zorder=3)
    ax.annotate("Nominal tool · bounds disjoint", xy=(118, floor+118), xytext=(83, floor+118-7),
                arrowprops={"arrowstyle":"->","color":"#a64e2c"},color="#a64e2c")
    ax.set(xlabel="Coaxial tool offset c (mm)",ylabel="Tip radius (mm)")
    ax.set_title("Stopped KUKA LWR · positive-axis analytical sweep",
                 color=INK, fontsize=14, fontweight="bold")
    ax.set_xticks((0, 20, 40, 60, 80, 100, 118))
    ax.grid(alpha=.19)
    fig.legend(*ax.get_legend_handles_labels(), loc="outside lower center", frameon=False, ncols=3, fontsize=8)
    fig.savefig(path,dpi=165)
    plt.close(fig)


def save_axial_proof(output, axial):
    theorem = None
    try:
        theorem = axial.theorem_packet()
        records.write(output/"axial-proof.json", theorem)
        proof = axial.reopen_theorem(theorem)
        if proof["status"] != "ACCEPT":
            raise ValueError("the analytical proof was held during independent reopening")
    except (ValueError, ArithmeticError) as error:
        proof = {"status":"HOLD", "reason":str(error),
                 "theorem_sha256":theorem["sha256"] if theorem else None}
    records.write(output/"axial-proof-readback.json", records.sealed(proof))
    return theorem if proof["status"] == "ACCEPT" else None


def run(args, output):
    from grashof_workspace.pointing_families.lwr06k import axial, free

    started = preparation = perf_counter()
    bound = parent_binding(args.parent_receipt)
    roster = make_roster(args.azimuths, args.vertical, args.levels)
    records.write(output/"requests.json", records.sealed(roster))
    theorem = save_axial_proof(output, axial)
    initial_metrics = {}
    _mark(initial_metrics, "field-preparation", preparation)
    fields, sampling_metrics = perform_samples(roster, free.solve)
    draw = perf_counter()
    records.write(output/"paired-fields.json", records.sealed(fields))
    draw_composition(output/"paired-composition.png", roster, fields)
    if theorem is not None:
        draw_axial(output/"axial-sweep.png", theorem)
    _mark(sampling_metrics, "evidence-and-figures", draw)
    _mark(sampling_metrics, "full-run", started)
    files = records.inventory(output)
    manifest = records.sealed({
        "schema":"pointing.06k2.composition-manifest.v1", "stage": STAGE, "parent":bound,
        "physical_id": model.physical_id(), "files":files, "roster_sha256":fields["roster_sha256"],
    })
    records.write(output/"manifest.json", manifest)
    records.write(output/PERFORMANCE, records.sealed({
        "schema":"pointing.06k2.composition-performance.v1", "stage":STAGE,
        "platform":platform.platform(), "python":platform.python_version(),
        "binding": manifest["sha256"], "measurements":{**initial_metrics, **sampling_metrics},
        "memory_scope":"Cumulative fresh-run process peak; phase values include earlier phases.",
        "time_scope":"The three field phases each include their own same-tip physical readback.",
    }))
    return fields


def readback_expected(output, rebuilt):
    before, after = records.inventory(output), records.inventory(rebuilt)
    del before[PERFORMANCE], after[PERFORMANCE]
    if before != after:
        raise ValueError("scientific composition files did not replay byte-for-byte")
    manifest = records.read(output/"manifest.json")
    performance = records.unseal(records.read(output/PERFORMANCE))
    if performance["schema"] != "pointing.06k2.composition-performance.v1" or performance["binding"] != manifest["sha256"]:
        raise ValueError("performance receipt lost its scientific manifest binding")
    if any(measurement["elapsed_seconds"] <= 0 or measurement["cumulative_shared_process_peak_rss_bytes"] <= 0
           for measurement in performance["measurements"].values()):
        raise ValueError("invalid finite-process measurement")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=("build","verify"))
    ap.add_argument("--stage", choices=(STAGE,), required=True)
    ap.add_argument("--parent-receipt", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--azimuths", type=int, default=32)
    ap.add_argument("--vertical", type=int, default=16)
    ap.add_argument("--levels", type=int, default=4)
    args = ap.parse_args()
    if min(args.azimuths,args.vertical) < 2 or not 1 <= args.levels <= 7:
        ap.error("use at least two bins per dimension and one through seven nested prefix levels")
    if args.action == "build":
        if args.output.exists():
            raise FileExistsError(args.output)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        stage = Path(mkdtemp(prefix=args.output.name+"-attempt-", dir=args.output.parent))
        fields = run(args, stage)
        stage.rename(args.output)
    else:
        with TemporaryDirectory(prefix="pointing-06k2-composition-readback-") as scratch:
            fields = run(args, Path(scratch))
            readback_expected(args.output, Path(scratch))

    summary = {**fields["summary"], "continuous_angular_bound":fields["continuous_angular_bound"],
               "named_conflicts":fields["named_conflicts"], "held_named_readbacks":fields["held_named_readbacks"]}
    print(records.encoded(summary).decode().strip())


if __name__ == "__main__":
    main()
