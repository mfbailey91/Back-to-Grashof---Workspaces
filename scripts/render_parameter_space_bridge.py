"""Render analytical planar/spatial continuity; no IK or continuation calls.

Input contains only the needed fields from a read-only audit of frozen controls.
The two left panels show a common scalar full-output condition, not equivalent
configuration spaces. The right panel distinguishes full S2 from one full S1
section in the structured spatial positive-control family.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D

FULL = "#c7dfcd"
CIRCLE_ONLY = "#edbf60"
PARTIAL = "#ece5dc"
EMPTY = "#c6c8cc"
BLUE = "#275d88"
ORANGE = "#a85b2e"
REPOSITORY = Path(__file__).resolve().parents[1]


def rotation_y(angle: float) -> np.ndarray:
    c, s = np.cos(angle), np.sin(angle)
    return np.array(((c, 0., s), (0., 1., 0.), (-s, 0., c)))


def rotation_z(angle: float) -> np.ndarray:
    c, s = np.cos(angle), np.sin(angle)
    return np.array(((c, -s, 0.), (s, c, 0.), (0., 0., 1.)))


def source_vectors(q0: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Elementary home-axis FK of the specified five-revolute-joint control."""
    q1, q2, q3, q4, q5 = q0
    shoulder = rotation_z(q1) @ rotation_y(q2)
    proximal = shoulder @ rotation_y(q3)
    ex = np.array((1., 0., 0.))
    return shoulder @ ex, proximal @ ex, proximal @ rotation_z(q4) @ rotation_y(q5) @ ex


def circle_fraction(point: np.ndarray, t: float, inner: float,
                    outer: float, normal: np.ndarray) -> float:
    """Exact uniform arc fraction of the specified great-circle section."""
    rho_squared = float(point @ point)
    if t == 0.0:
        return float(inner <= np.sqrt(rho_squared) <= outer)
    amplitude = float(np.linalg.norm(point - float(point @ normal) * normal))
    low = (rho_squared + t*t - outer*outer) / (2.0*t)
    high = (rho_squared + t*t - inner*inner) / (2.0*t)
    if amplitude == 0.0:
        return float(low <= 0.0 <= high)
    lo = float(np.clip(low / amplitude, -1.0, 1.0))
    hi = float(np.clip(high / amplitude, -1.0, 1.0))
    return float(max(0.0, np.arccos(lo) - np.arccos(hi)) / np.pi)


def fractions(rho: float, t: float, inner: float, outer: float) -> dict[str, float]:
    if rho * t == 0.0:
        value = float(inner <= max(rho, t) <= outer)
        return {"s2_area_fraction": value, "planar_s1_length_fraction": value}
    low = (rho * rho + t * t - outer * outer) / (2.0 * rho * t)
    high = (rho * rho + t * t - inner * inner) / (2.0 * rho * t)
    lo, hi = float(np.clip(low, -1.0, 1.0)), float(np.clip(high, -1.0, 1.0))
    return {
        "s2_area_fraction": max(0.0, hi - lo) / 2.0,
        "planar_s1_length_fraction": max(0.0, np.arccos(lo) - np.arccos(hi)) / np.pi,
    }


def shared_panel(ax: plt.Axes, r: float, title: str, output: str) -> None:
    rho = np.linspace(0.0, 2.1, 701)
    t = np.linspace(0.0, 0.85, 351)
    rr, tt = np.meshgrid(rho, t)
    inner, outer = abs(1.0 - r), 1.0 + r
    reachable = (np.abs(rr - tt) <= outer) & (rr + tt >= inner)
    complete = (np.abs(rr - tt) >= inner) & (rr + tt <= outer)
    cls = np.where(complete, 2, np.where(reachable, 1, 0))
    ax.pcolormesh(rr, tt, cls, shading="nearest", rasterized=True,
                  cmap=ListedColormap([EMPTY, PARTIAL, FULL]), vmin=0, vmax=2)
    # Only active exact full-output boundaries are drawn. The fill evaluates
    # both constraints; an inactive zero of one margin is not a set boundary.
    tt_right = np.linspace(0.0, min(0.85, (outer - inner) / 2.0), 500)
    ax.plot(tt_right + inner, tt_right, color="#334a3a", lw=1.2)
    ax.plot(outer - tt_right, tt_right, color="#334a3a", lw=1.2)
    tt_left = np.linspace(inner, min(0.85, outer), 500)
    xx_left = np.minimum(tt_left - inner, outer - tt_left)
    ax.plot(xx_left, tt_left, color="#334a3a", lw=1.2)
    ax.text(0.99, 0.20, output, ha="center", va="center", fontsize=11,
            color="#23422e", linespacing=1.4)
    ax.text(0.96, 0.77, "Partial output", ha="center", color="#665c50", fontsize=10)
    ax.text(1.95, 0.12, "Unreachable", ha="center", rotation=90,
            color="#50535a", fontsize=9)
    ax.set(xlim=(0, 2.1), ylim=(0, .85),
           xlabel=r"Target radius $x=\|p\|/L_1$",
           ylabel=r"Terminal offset $t=c/L_1$", title=title)
    ax.text(.03, .98, r"$r=L_2/L_1=0.68$", transform=ax.transAxes,
            va="top", fontsize=10, bbox={"facecolor": "white", "alpha": .85, "edgecolor": "none"})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path,
                        default=REPOSITORY / "docs/research/evidence/parameter_space_checkpoint/analytical_inputs.json")
    parser.add_argument("--outdir", type=Path,
                        default=REPOSITORY / "docs/assets/parameter_space_bridge")
    args = parser.parse_args()
    raw = args.evidence.read_bytes()
    data = json.loads(raw)
    if data["schema"] != "parameter_space_analytical_inputs_v1":
        raise ValueError("Unsupported analytical input schema")
    q0 = np.asarray(data["fixed_source_witness_q"], dtype=float)
    u1, u2, d0 = source_vectors(q0)
    vector_errors = {
        name: float(np.linalg.norm(calculated - np.asarray(data["recorded_vectors"][name])))
        for name, calculated in zip(("u1", "u2", "d0"), (u1, u2, d0), strict=True)
    }
    assert max(vector_errors.values()) < 1e-12
    lam = float(data["lambda_rad"])
    n = np.array((-np.sin(lam), np.cos(lam), 0.0))
    assert abs(float(d0 @ n)) < 1e-12
    assert abs(float(u1 @ u2) - np.cos(q0[2])) < 1e-12

    def boundaries(r: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        u = u1 + r[..., None] * u2
        v = u @ d0
        s = 1.0 + r
        numerator = r * (1.0 - np.cos(q0[2]))
        sphere = numerator / (s + v)
        circle = numerator / (v + np.sqrt(s * s - (u @ n) ** 2))
        return sphere, circle

    rgrid = np.linspace(.5, 1.2, 351)
    tgrid = np.linspace(.05, .35, 301)
    rr, tt = np.meshgrid(rgrid, tgrid)
    p = u1 + rr[..., None] * u2 + tt[..., None] * d0
    rho = np.linalg.norm(p, axis=2)
    amp = np.linalg.norm(p - (p @ n)[..., None] * n, axis=2)
    inner_margin = np.abs(rho - tt) - np.abs(1.0 - rr)
    sphere_full = (inner_margin >= 0) & (rho + tt <= 1.0 + rr)
    low = (rho**2 + tt**2 - (1.0 + rr)**2) / (2 * tt)
    high = (rho**2 + tt**2 - (1.0 - rr)**2) / (2 * tt)
    circle_full = (low <= -amp) & (high >= amp)
    bs, bc = boundaries(rr)
    assert np.array_equal(sphere_full, tt <= bs)
    assert np.array_equal(circle_full, tt <= bc)
    assert np.all(sphere_full <= circle_full)
    # A rigorous lower bound for the inactive inner-shell constraint is the
    # minimum of the piecewise-linear projection margin on [.5,1.2].
    knots = np.array([.5, 1.0, 1.2])
    projection_margin = (u1 + knots[:, None] * u2) @ d0 - np.abs(1.0 - knots)
    assert projection_margin.min() > 0

    args.outdir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 11, "axes.titlesize": 13, "axes.labelsize": 11,
                         "svg.fonttype": "none", "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 3, figsize=(17.4, 6.3),
                             gridspec_kw={"width_ratios": [1, 1, 1.12]})
    shared_panel(axes[0], .68, r"A  Planar 3R: full heading on $S^1$", "All headings\nreachable")
    shared_panel(axes[1], .68, r"B  Structured 5R: full pointing on $S^2$", "All directions\nreachable")
    ax = axes[2]
    rline = np.linspace(.5, 1.2, 1500)
    sphere_line, circle_line = boundaries(rline)
    ax.fill_between(rline, .05, sphere_line, color=FULL)
    ax.fill_between(rline, sphere_line, circle_line, color=CIRCLE_ONLY)
    ax.fill_between(rline, circle_line, .35, color=PARTIAL)
    ax.plot(rline, sphere_line, color="#263e2d", lw=1.5)
    ax.plot(rline, circle_line, color="#74501b", lw=1.2, ls=(0, (4, 2)))
    records = []
    for index, (case, color) in enumerate(zip(data["controls"], (BLUE, ORANGE), strict=True), 1):
        r = float(case["r"])
        t = float(case["t"])
        point = u1 + r * u2 + t * d0
        point_rho = float(np.linalg.norm(point))
        target_error = float(np.linalg.norm(point - np.asarray(case["target_over_L1"])))
        assert target_error < 1e-12
        section_fraction = circle_fraction(point, t, abs(1-r), 1+r, n)
        section_arc = 2*np.pi*section_fraction
        saved_arc_error = abs(section_arc - float(case["saved_analytical_circle_arc_rad"]))
        assert saved_arc_error < 1e-10
        sphere_boundary, circle_boundary = boundaries(np.array(r))
        ax.plot(r, t, "o", ms=10, color=color, mec="white", mew=1.1, zorder=5)
        ax.annotate(f"{index}: ({r:.2f}, {t:.2f})", (r, t),
                    xytext=(8, -21) if index == 1 else (8, 9),
                    textcoords="offset points", color=color, fontsize=10)
        records.append({
            "case_id": case["case_id"], "r": r, "t": t, "rho": point_rho,
            "full_s2_outer_boundary_t": float(sphere_boundary),
            "full_fixed_lambda_circle_outer_boundary_t": float(circle_boundary),
            **fractions(point_rho, t, abs(1-r), 1+r),
            "fixed_lambda_s1_length_fraction": section_fraction,
            "recomputed_circle_arc_rad": section_arc,
            "saved_analytical_arc_agreement_abs_rad": saved_arc_error,
            "recomputed_target_agreement_norm": target_error,
            "source_component_identity": "UNRESOLVED_SOURCE_COMPONENT",
            "accepted_for_reconstruction": False,
        })
    ri = .88
    sb, cb = boundaries(np.array(ri))
    ax.annotate("One full circle\nwithin partial S²", (ri, float((sb+cb)/2)),
                xytext=(.53, .295), fontsize=10, color="#6b4a18",
                arrowprops={"arrowstyle": "->", "lw": 1.0, "color": "#6b4a18"})
    ax.set(xlim=(.5, 1.2), ylim=(.05, .35),
           xlabel=r"Link ratio $r=L_2/L_1$", ylabel=r"Terminal offset $t=c/L_1$",
           title=r"C  Spatial family at fixed joint angles $q_0$")
    ax.text(.035, .08, "Full sphere", transform=ax.transAxes, color="#23422e", fontsize=11)
    ax.text(.66, .92, "Partial circle", transform=ax.transAxes, color="#665c50", fontsize=10)
    ax.legend(handles=[Line2D([0],[0],color="#263e2d",lw=1.5,label="Full-S² boundary"),
                       Line2D([0],[0],color="#74501b",lw=1.2,ls="--",label="Full-section boundary")],
              loc="lower right", fontsize=8.5, framealpha=.9)
    for axis in axes:
        axis.spines[["right", "top"]].set_visible(False)
        axis.grid(alpha=.12, lw=.5)
    fig.suptitle("The same full-output condition, with different output spaces\n"
                 r"$|x-t|\geq|1-r|\quad\mathrm{and}\quad x+t\leq1+r$", fontsize=16, y=.985)
    fig.subplots_adjust(left=.055, right=.985, top=.79, bottom=.26, wspace=.30)
    fig.text(.055, .082,
             "A–B: unrestricted joints; planar wrist annulus and spatial wrist shell. "
             "Identical full-output regions do not imply identical partial coverage or configuration spaces.\n"
             "C: the ideal U–R–U 5R positive-control family, q₀ = (0.4, −0.6, 1.25, 0.45, −0.35). "
             "The target p = FK(M, q₀) varies with geometry.\n"
             "All fills and boundaries are analytical across admissible assemblies. "
             "Dots identify the two recorded controls; neither fill certifies a nominated numerical component.",
             fontsize=10.2, va="center", linespacing=1.55)
    for ext in ("png", "pdf", "svg"):
        fig.savefig(args.outdir / f"planar_spatial_bridge.{ext}", dpi=210)
    # Keep generated SVG paths readable in Git without trailing whitespace.
    svg_path = args.outdir / "planar_spatial_bridge.svg"
    svg_path.write_text(
        "\n".join(line.rstrip() for line in svg_path.read_text().splitlines()) + "\n",
        encoding="utf-8",
    )
    plt.close(fig)
    provenance = {
        "schema": "analytical_planar_spatial_continuity_v1",
        "evidence_file": args.evidence.name,
        "evidence_sha256": hashlib.sha256(raw).hexdigest(),
        "source_audit": data["source"],
        "elementary_fk_agreement_with_recorded_vectors": vector_errors,
        "research_jobs_started": 0, "correction_or_continuation_calls": 0,
        "pointwise_scope": "Union of admissible assemblies; source-component correspondence remains unresolved.",
        "shared_inequalities": "abs(x-t)>=abs(1-r) and x+t<=1+r",
        "shared_panel_domain": {"r": .68, "x": [0.,2.1], "t": [0.,.85],
                                "t_zero": "Zero terminal length is a displayed limiting boundary for the planar model."},
        "spatial_panel_domain": {"r": [.5,1.2], "t": [.05,.35]},
        "source_q0": q0.tolist(), "lambda_rad": lam,
        "u1": u1.tolist(), "u2": u2.tolist(), "d0": d0.tolist(), "plane_normal": n.tolist(),
        "moving_target": "p/L1=u1+r*u2+t*d0",
        "whole_sphere_boundary": "t=r*(1-cos(q3))/(1+r+(u1+r*u2).d0)",
        "fixed_circle_boundary": "t=r*(1-cos(q3))/((u1+r*u2).d0+sqrt((1+r)^2-((u1+r*u2).n)^2))",
        "inner_shell_projection_lower_bound": float(projection_margin.min()),
        "grid_validation": {"r_samples": len(rgrid), "t_samples": len(tgrid),
                            "both_boundary_predicates_match_direct_inequalities": True,
                            "minimum_sampled_inner_margin": float(inner_margin.min()),
                            "full_circle_partial_sphere_grid_points": int(np.sum(circle_full & ~sphere_full))},
        "controls": records,
        "fraction_formulas": {
            "definitions": "lo=(x^2+t^2-(1+r)^2)/(2*x*t), hi=(x^2+t^2-(1-r)^2)/(2*x*t); clip to [-1,1]",
            "s2_area": "max(0,clipped_hi-clipped_lo)/2",
            "planar_s1_length": "max(0,acos(clipped_lo)-acos(clipped_hi))/pi",
            "degenerate_x_times_t": "All or no outputs according to constant wrist radius; handled separately."},
        "figure_claim": "Special-family analytical control and planar continuity, not a generic spatial Grashof classifier.",
    }
    (args.outdir / "planar_spatial_bridge.json").write_text(
        json.dumps(provenance, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
