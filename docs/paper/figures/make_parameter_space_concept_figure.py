"""Regenerate the exact planar concept figure; no spatial evidence is consumed."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, Patch, Wedge
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

ROOT = Path(__file__).resolve().parent
LENGTHS = (1.2, 1.0, 0.6)
RADII = (1.9, 1.2)
COLORS = {"full": "#167C68", "other_grashof": "#C47D16", "non_grashof": "#6669A8"}
LINK_COLORS = ("#34495E", "#3C82B7", "#A35479")


def contrasts(radius: np.ndarray | float) -> np.ndarray:
    l1, l2, l3 = LENGTHS
    r = np.asarray(radius)
    perimeter = l1 + l2 + l3 + r
    return np.stack(((l1 + l2 - l3 - r) / perimeter,
                     (l1 + l3 - l2 - r) / perimeter,
                     (l1 + r - l2 - l3) / perimeter), axis=-1)


def solve(radius: float, heading: float) -> np.ndarray | None:
    l1, l2, l3 = LENGTHS
    tool = np.array((radius, 0.0))
    wrist = tool - l3 * np.array((np.cos(heading), np.sin(heading)))
    cosine = (float(wrist @ wrist) - l1*l1 - l2*l2) / (2*l1*l2)
    if cosine < -1-1e-12 or cosine > 1+1e-12:
        return None
    q2 = float(np.arccos(np.clip(cosine, -1, 1)))
    q1 = float(np.arctan2(wrist[1], wrist[0])
               - np.arctan2(l2*np.sin(q2), l1+l2*np.cos(q2)))
    joint2 = l1*np.array((np.cos(q1), np.sin(q1)))
    solved_wrist = joint2 + l2*np.array((np.cos(q1+q2), np.sin(q1+q2)))
    solved_tool = solved_wrist + l3*np.array((np.cos(heading), np.sin(heading)))
    assert np.linalg.norm(solved_tool-tool) < 1e-12
    return np.vstack(((0, 0), joint2, solved_wrist, solved_tool))


def setup_physical(ax: plt.Axes) -> None:
    ax.set(xlim=(-3.05, 3.05), ylim=(-3.05, 3.05), aspect="equal")
    ax.set_xticks((-2, 0, 2))
    ax.set_yticks((-2, 0, 2))
    ax.set_xlabel("x [length units]")
    ax.set_ylabel("y [length units]")
    ax.grid(color="#DDE2E6", linewidth=0.5)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():
        spine.set_color("#C0C7CC")


def arm_panel(ax: plt.Axes, radius: float) -> int:
    setup_physical(ax)
    phis = np.linspace(-np.pi, np.pi, 721)
    accepted = np.array([solve(radius, float(phi)) is not None for phi in phis])
    tool = np.array((radius, 0.0))
    locus = tool - LENGTHS[2]*np.column_stack((np.cos(phis), np.sin(phis)))
    ax.plot(locus[:, 0], locus[:, 1], color="#B8C0C6", ls=":", lw=1)
    locus[~accepted] = np.nan
    ax.plot(locus[:, 0], locus[:, 1], color=COLORS["full"], lw=2,
            label="Attainable wrist positions")
    valid_phis = phis[accepted]
    for phi in np.linspace(float(valid_phis.min()), float(valid_phis.max()), 9):
        points = solve(radius, float(phi))
        if points is not None:
            ax.plot(points[:, 0], points[:, 1], color="#6F7B85", alpha=.14, lw=1)
    points = solve(radius, .55)
    assert points is not None
    ax.plot((0, radius), (0, 0), "--", color="#B38342", lw=1.5)
    for i, color in enumerate(LINK_COLORS):
        ax.plot(points[i:i+2, 0], points[i:i+2, 1], color=color, lw=3,
                marker="o", markersize=3)
        mid = .5*(points[i]+points[i+1])
        ax.annotate(f"Link {i+1}", mid, xytext=(-5, -13), textcoords="offset points",
                    fontsize=8, color=color)
    ax.scatter((0, radius), (0, 0), s=(35, 45), marker="s", color="#202C34", zorder=5)
    ax.annotate("base", (0, 0), xytext=(-22, 9), textcoords="offset points", fontsize=8)
    ax.annotate("fixed tool", (radius, 0), xytext=(6, 9), textcoords="offset points", fontsize=8)
    ax.text(.03, .95, f"virtual ground r = {radius:.1f}", transform=ax.transAxes,
            va="top", fontsize=9)
    text = ("Full wrist circle (all headings)" if accepted.all()
            else "Partial wrist circle (restricted headings)")
    ax.text(.03, .04, text, transform=ax.transAxes, fontsize=9)
    return int(accepted.sum())


def workspace_panel(ax: plt.Axes, radius: float) -> None:
    setup_physical(ax)
    ax.add_patch(Circle((0, 0), 2.8, facecolor="#EEF1F3", edgecolor="#99A5AF", lw=.8))
    ax.add_patch(Circle((0, 0), .4, facecolor=COLORS["full"], alpha=.3, edgecolor="none"))
    ax.add_patch(Wedge((0, 0), 1.6, 0, 360, width=.8,
                      facecolor=COLORS["full"], alpha=.3, edgecolor="none"))
    for boundary in (.4, .8, 1.6):
        ax.add_patch(Circle((0, 0), boundary, fill=False, edgecolor=COLORS["full"], lw=.7))
    ax.plot((0, radius), (0, 0), "--", color="#34495E", lw=1)
    ax.scatter((radius,), (0,), color="#17252D", s=40, zorder=5)
    ax.annotate(f"r = {radius:.1f}", (radius, 0), xytext=(4, 9), textcoords="offset points", fontsize=9)
    ax.text(.03, .04, "Full heading: [0, 0.4] ∪ [0.8, 1.6]", transform=ax.transAxes, fontsize=9)


def parameter_panel(ax: plt.Axes, radius: float) -> None:
    faces, colors = [], []
    for su in (-1, 1):
        for sv in (-1, 1):
            for sw in (-1, 1):
                faces.append(((su, 0, 0), (0, sv, 0), (0, 0, sw)))
                category = "non_grashof" if su*sv*sw > 0 else "full" if su > 0 else "other_grashof"
                colors.append(COLORS[category])
    ax.add_collection3d(Poly3DCollection(faces, facecolors=colors, alpha=.18,
                                         edgecolors="#8C969C", linewidths=.5))
    for k in range(3):
        points = np.zeros((2, 3))
        points[:, k] = (-1, 1)
        ax.plot(*points.T, color="#99A5AF", linewidth=.7)
    trajectory = contrasts(np.linspace(0, sum(LENGTHS), 201))
    ax.plot(*trajectory.T, color="#263D49", lw=2)
    point = contrasts(radius)
    ax.scatter(*point, color="#101C23", s=45, depthshade=False)
    ax.set(xlim=(-1.1, 1.1), ylim=(-1.1, 1.1), zlim=(-1.1, 1.1))
    ax.set_xlabel("u", labelpad=-4)
    ax.set_ylabel("v", labelpad=-4)
    ax.set_zlabel("w", labelpad=-4)
    ax.set_xticks((-1, 0, 1))
    ax.set_yticks((-1, 0, 1))
    ax.set_zticks((-1, 0, 1))
    ax.tick_params(labelsize=7, pad=0)
    ax.set_box_aspect((1, 1, 1))
    ax.view_init(elev=22, azim=-52)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.pane.fill = False
    ax.grid(False)
    ax.text2D(.04, .94, f"Current: ({point[0]:.2f}, {point[1]:.2f}, {point[2]:.2f})",
              transform=ax.transAxes, fontsize=9)


def main() -> None:
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "pdf.fonttype": 42,
                         "svg.fonttype": "none", "svg.hashsalt": "parameter-space-concept-v1"})
    fig = plt.figure(figsize=(13.5, 8.5), layout="constrained")
    counts = []
    for row, radius in enumerate(RADII):
        arm = fig.add_subplot(2, 3, row*3+1)
        workspace = fig.add_subplot(2, 3, row*3+2)
        parameter = fig.add_subplot(2, 3, row*3+3, projection="3d")
        label = "Reachable, incomplete" if row == 0 else "Every terminal heading reachable"
        arm.set_title(f"{chr(65+row*3)}  {label}", loc="left", fontsize=11)
        workspace.set_title(f"{chr(66+row*3)}  Workspace", loc="left", fontsize=11)
        parameter.set_title(f"{chr(67+row*3)}  Normalized mechanism space", loc="left", fontsize=11)
        counts.append(arm_panel(arm, radius))
        workspace_panel(workspace, radius)
        parameter_panel(parameter, radius)
    fig.suptitle("One planar arm, two task points: workspace and mechanism parameter space\n"
                 "Link lengths: l₁ = 1.2, l₂ = 1.0, l₃ = 0.6", fontsize=14)
    fig.legend(handles=[Patch(color=COLORS["full"], alpha=.4, label="Grashof + full terminal rotation"),
                        Patch(color=COLORS["other_grashof"], alpha=.4, label="Other Grashof regions"),
                        Patch(color=COLORS["non_grashof"], alpha=.4, label="Non-Grashof regions")],
               loc="outside lower center", ncol=3, frameon=False, fontsize=9)
    for extension in ("svg", "pdf", "png"):
        output = ROOT / f"parameter_space_concept.{extension}"
        export_metadata = (
            {"Date": None} if extension == "svg"
            else {"CreationDate": None, "ModDate": None} if extension == "pdf"
            else None
        )
        fig.savefig(output, dpi=180, metadata=export_metadata)
        if extension == "svg":
            output.write_text(
                "\n".join(line.rstrip() for line in output.read_text().splitlines()) + "\n"
            )
    plt.close(fig)
    metadata = {"status": "preliminary_exact_planar_illustration", "link_lengths": LENGTHS,
                "workspace_radii": RADII, "sampled_heading_count": 721,
                "accepted_heading_sample_counts": counts, "elbow_branch": "positive_q2",
                "drawn_ring": "Wrist locus p-l3*(cos(phi),sin(phi)); not terminal-direction arrows",
                "fk_residual_assertion": 1e-12, "full_orientation_radial_intervals": [[0, .4], [.8, 1.6]],
                "spatial_evidence_consumed": False,
                "regenerate": "python docs/paper/figures/make_parameter_space_concept_figure.py"}
    (ROOT / "parameter_space_concept.json").write_text(json.dumps(metadata, indent=2)+"\n")
    print(json.dumps(metadata))


if __name__ == "__main__":
    main()
