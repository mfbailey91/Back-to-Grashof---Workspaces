"""Render the known-family analytical control and overlay saved h/4 pointing samples."""

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path

import matplotlib
import numpy as np
from render_pa04_confirmed_controls import CASE_COLORS, confirmed_controls

from grashof_workspace.parameter_atlas import uuru
from grashof_workspace.spatial_experiments.l5_reconstruction.models import L5PositiveControlGeometry
from grashof_workspace.spatial_experiments.l5_reconstruction.positive_control import (
    build_positive_control_arm,
    direction_oracle,
    point_completeness_oracle,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

MARGIN_TOLERANCE_M = 1e-10
COMPLETE = "#d3e7da"
PARTIAL = "#f1e0ce"


def direction(beta, azimuth):
    beta = np.asarray(beta)
    return np.stack(
        [np.sin(beta) * math.cos(azimuth), np.sin(beta) * math.sin(azimuth), np.cos(beta)],
        axis=-1,
    )


def circle_control(case, geometry):
    query = case["query"]
    assert query["chart_id"] == "ZYZ_WORLD"
    assert query["tool_direction_local"] == [0.0, 0.0, 1.0]
    for key in ("basis", "reference"):
        assert np.array_equal(case["virtual_closure"][key], np.eye(3))
    azimuth = query["lambda_rad"]
    assert case["virtual_closure"]["lambda_fixed"] == azimuth
    beta0 = query["source_coordinates"][1]
    p = np.asarray(query["target_m"])
    fk = build_positive_control_arm(geometry).chain.evaluate(uuru.WITNESSES[0])
    assert np.linalg.norm(fk.p - p) < 1e-12
    assert np.linalg.norm(fk.d - direction(beta0, azimuth)) < 1e-12
    parent = point_completeness_oracle(geometry, p, margin_tol_m=MARGIN_TOLERANCE_M)

    # On this circle, p·d = a*sin(beta) + b*cos(beta).
    offset = geometry.tool_offset
    rho2 = float(p @ p)
    a = p[0] * math.cos(azimuth) + p[1] * math.sin(azimuth)
    b = p[2]
    amplitude = math.hypot(a, b)
    center = math.atan2(a, b)
    low = (rho2 + offset**2 - geometry.r_max**2) / (2 * offset)
    high = (rho2 + offset**2 - geometry.r_min**2) / (2 * offset)
    # Both measured examples have an inactive inner-shell bound on this circle.
    assert high > amplitude and low < amplitude
    half_width = math.pi if low <= -amplitude else math.acos(low / amplitude)
    limits = (center - half_width, center + half_width)
    endpoints = []
    if half_width < math.pi:
        for beta in limits:
            oracle = direction_oracle(
                geometry, p, direction(beta, azimuth), margin_tol_m=MARGIN_TOLERANCE_M
            )
            assert oracle.feasibility.value == "BOUNDARY"
            endpoints.append(
                {
                    "beta_rad": beta,
                    "relative_a_rad": beta - beta0,
                    "margin_m": oracle.margin_m,
                    "status": oracle.feasibility.value,
                }
            )
    for beta in np.linspace(-math.pi, math.pi, 257):
        dot = a * math.sin(beta) + b * math.cos(beta)
        oracle = direction_oracle(
            geometry, p, direction(beta, azimuth), margin_tol_m=MARGIN_TOLERANCE_M
        )
        if oracle.feasibility.value != "BOUNDARY":
            assert (oracle.feasibility.value == "FEASIBLE") == (low <= dot <= high)

    saved = np.asarray(case["pointing_world"])
    axis_a = np.asarray(case["axis_a_rad"])
    map_error = float(np.linalg.norm(saved - direction(beta0 + axis_a, azimuth), axis=1).max())
    assert map_error < 1e-8
    saved_margins = [
        direction_oracle(geometry, p, d, margin_tol_m=MARGIN_TOLERANCE_M).margin_m for d in saved
    ]
    assert min(saved_margins) >= -MARGIN_TOLERANCE_M
    return {
        "case_id": case["case_id"],
        "receipt_sha256": case["receipt_sha256"],
        "ratios": [geometry.L2 / geometry.L1, geometry.tool_offset / geometry.L1],
        "target_m": list(query["target_m"]),
        "chart": query["chart_id"],
        "beta_anchor_rad": beta0,
        "lambda_rad": azimuth,
        "parent_coverage": parent.label.value,
        "parent_margins_m": [parent.inner_margin_m, parent.outer_margin_m],
        "circle_coefficients": {"a": a, "b": b, "dot_lower": low, "dot_upper": high},
        "feasible_beta_interval_rad": limits,
        "analytic_endpoints": endpoints,
        "analytic_arc_rad": 2 * half_width,
        "saved_axis_a_span_rad": float(np.ptp(axis_a)),
        "saved_axis_a_winding": round(float((axis_a[-1] - axis_a[0]) / math.tau)),
        "saved_sample_count": len(saved),
        "minimum_saved_direction_margin_m": min(saved_margins),
        "maximum_map_error": map_error,
        "pointing_world": saved.tolist(),
    }


def parameter_slice(template):
    ratios = np.linspace(0.5, 1.2, 101)
    offsets = np.linspace(0.05, 0.35, 81)
    inner, outer, labels = [], [], []
    for t in offsets:
        inner_row, outer_row, label_row = [], [], []
        for r in ratios:
            design = replace(
                template,
                L2=float(r),
                tool_offset=float(t),
                home_wrist_center=(1.0 + float(r), 0.0, 0.0),
                home_tool_point=(1.0 + float(r) + float(t), 0.0, 0.0),
                r_min=abs(1.0 - float(r)),
                r_max=1.0 + float(r),
            )
            p = build_positive_control_arm(design).chain.evaluate(uuru.WITNESSES[0]).p
            result = point_completeness_oracle(design, p, margin_tol_m=MARGIN_TOLERANCE_M)
            inner_row.append(result.inner_margin_m)
            outer_row.append(result.outer_margin_m)
            label_row.append(result.label.value)
        inner.append(inner_row)
        outer.append(outer_row)
        labels.append(label_row)
    return {
        "r": ratios.tolist(),
        "t": offsets.tolist(),
        "inner_margin_m": inner,
        "outer_margin_m": outer,
        "labels": labels,
    }


def render(data, output):
    fig = plt.figure(figsize=(8.9, 5.55), layout="constrained")
    grid = fig.add_gridspec(2, 2, width_ratios=(1.5, 1))
    ax = fig.add_subplot(grid[:, 0])
    axes = [fig.add_subplot(grid[i, 1]) for i in range(2)]
    fig.suptitle("Pointing coverage across two positive-control geometries", weight="bold")
    domain = data["parameter_slice"]
    margin = np.minimum(domain["inner_margin_m"], domain["outer_margin_m"])
    ax.contourf(domain["r"], domain["t"], margin, levels=[-1, 0, 1], colors=[PARTIAL, COMPLETE])
    ax.contour(domain["r"], domain["t"], margin, levels=[0], colors="#46545d", linewidths=1.25)
    states = np.asarray(domain["labels"])
    boundary_t, boundary_r = np.nonzero(states == "BOUNDARY")
    ax.scatter(
        np.asarray(domain["r"])[boundary_r],
        np.asarray(domain["t"])[boundary_t],
        marker=".",
        s=4,
        color="#46545d",
    )
    ax.set(
        xlabel=r"Forearm ratio $r=L_2/L_1$",
        ylabel=r"Tool offset ratio $t=\mathrm{offset}/L_1$",
        title="Analytical positive-control parameter slice",
    )
    ax.legend(
        handles=[
            Patch(facecolor=COMPLETE, label="Complete sphere"),
            Patch(facecolor=PARTIAL, label="Partial sphere"),
            Line2D([], [], color="#46545d", label="Equality boundary"),
        ],
        loc="upper left",
        fontsize=8,
        framealpha=0.95,
    )
    for i, (circle, color, ring) in enumerate(
        zip(data["controls"], CASE_COLORS, axes, strict=True), 1
    ):
        r, t = circle["ratios"]
        ax.scatter(r, t, s=115, color=color, edgecolors="white", zorder=2)
        ax.text(r, t, str(i), color="white", ha="center", va="center", weight="bold", fontsize=8)
        ax.annotate(
            f"({r:.2f}, {t:.2f})",
            (r, t),
            xytext=(10, -15),
            textcoords="offset points",
            fontsize=8,
            color="#263241",
        )
        beta = np.linspace(*circle["feasible_beta_interval_rad"], 401)
        guide = np.linspace(0, math.tau, 401)
        ring.plot(np.sin(guide), np.cos(guide), color="#a9acae", lw=1, ls="--")
        ring.plot(np.sin(beta), np.cos(beta), color="#82b8a0", lw=5, solid_capstyle="butt")
        lam = circle["lambda_rad"]
        saved = np.asarray(circle["pointing_world"])
        ring.scatter(
            saved @ [math.cos(lam), math.sin(lam), 0],
            saved[:, 2],
            s=4,
            color=color,
            alpha=0.75,
            linewidths=0,
            zorder=3,
        )
        ends = [end["beta_rad"] for end in circle["analytic_endpoints"]]
        ring.scatter(
            np.sin(ends),
            np.cos(ends),
            s=32,
            facecolors="white",
            edgecolors="#28423a",
            linewidths=1,
            zorder=4,
        )
        ring.axhline(0, lw=0.5, color="#d8dcdf", zorder=0)
        ring.axvline(0, lw=0.5, color="#d8dcdf", zorder=0)
        ring.set(
            xlim=(-1.14, 1.14),
            ylim=(-1.14, 1.14),
            aspect="equal",
            xticks=[-1, 0, 1],
            yticks=[-1, 0, 1],
        )
        ring.spines[:].set_visible(False)
        ring.tick_params(length=0, labelsize=8)
        ring.set_title(
            f"{i}   {circle['analytic_arc_rad']:.3f} rad feasible on this circle",
            fontsize=9,
            color=color,
        )
        ring.set_ylabel(r"$d_z$", fontsize=9)
        if i == 2:
            ring.set_xlabel(r"$d\cdot(\cos\lambda,\sin\lambda,0)$", fontsize=9)
    axes[0].legend(
        handles=[
            Line2D([], [], color="#82b8a0", lw=4, label="Analytical arc"),
            Line2D([], [], color="#435260", marker=".", ls="", label="Saved h/4 samples"),
        ],
        loc="center left",
        bbox_to_anchor=(1, 0.5),
        frameon=False,
        fontsize=8,
    )
    for extension in ("png", "svg"):
        fig.savefig(output / f"positive-control-parameter-slice.{extension}", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--controls-output", type=Path, help="Write a compact saved-trace input for the bridge."
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    repo = Path.cwd().resolve()
    cases = confirmed_controls(repo)
    controls = [
        circle_control(case, L5PositiveControlGeometry(**case["parent_geometry"])) for case in cases
    ]
    assert [control["parent_coverage"] for control in controls] == ["COMPLETE", "PARTIAL"]
    assert np.allclose(
        [control["analytic_arc_rad"] for control in controls],
        [math.tau, 4.612059998482617],
        atol=1e-12,
        rtol=0,
    )
    assert np.allclose(
        [end["relative_a_rad"] for end in controls[1]["analytic_endpoints"]],
        [-2.496558193896944, 2.115501804585673],
        atol=1e-12,
        rtol=0,
    )
    assert abs(controls[1]["saved_axis_a_span_rad"] - 4.611927389726873) < 1e-12
    if args.controls_output is not None:
        saved_fields = (
            "case_id",
            "receipt_sha256",
            "lambda_rad",
            "target_m",
            "chart",
            "analytic_endpoints",
            "feasible_beta_interval_rad",
            "saved_sample_count",
            "saved_axis_a_span_rad",
            "saved_axis_a_winding",
            "pointing_world",
        )
        compact = {
            "schema": "pa04_h4_saved_pointing_v1",
            "sampling": "All saved samples from the positive returned h/4 ray",
            "controls": [{key: control[key] for key in saved_fields} for control in controls],
        }
        args.controls_output.write_text(
            json.dumps(compact, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
        )
    data = {
        "source_joint_witness_rad": uuru.WITNESSES[0],
        "L1_m": 1.0,
        "target_rule": "p(r,t) = FK(arm(r,t), q0); target changes with geometry",
        "pointing_rule": "ZYZ_WORLD, fixed lambda, local direction ez, beta = beta0 + A",
        "circle_scope": "Known unrestricted U-R-U 5R family across admissible assemblies",
        "classification_source": "l5_reconstruction.positive_control (direction and point oracles)",
        "equality_margin_m": MARGIN_TOLERANCE_M,
        "plot_boundary": "Grid contour interpolates zero margin; analytical arc uses exact endpoints",
        "new_research_solves": 0,
        "controls": controls,
        "parameter_slice": parameter_slice(uuru.source_config(repo).geometry),
    }
    render(data, args.output)
    (args.output / "positive-control-parameter-slice.json").write_text(
        json.dumps(data, separators=(",", ":"), sort_keys=True, allow_nan=False) + "\n"
    )
