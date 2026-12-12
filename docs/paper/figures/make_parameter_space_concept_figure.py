"""Generate the three static PA-02B paper figures from the PA-02A atlas."""

from __future__ import annotations

import argparse
import json
import platform
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import combinations, product
from math import atan2, cos, degrees, pi, sin
from pathlib import Path

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Wedge
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from grashof_workspace import fourbar, fourbar_poses, planar3r
from grashof_workspace.parameter_atlas import planar
from grashof_workspace.parameter_atlas.planar import (
    PlanarPoint,
    classify_planar,
    fixed_arm_trajectory,
    from_contrasts,
)

HERE = Path(__file__).resolve().parent
LENGTHS = (1.2, 1.0, 0.6)
DPI = 450
ARC_SAMPLES = 241
HEADING_CHECK_SAMPLES = 721
BRANCH = "elbow_up"
INK, MUTED, GRID = "#192B39", "#586A79", "#DFE5EA"
FULL, OTHER, NON = "#08796C", "#A9631C", "#6756A1"
FILL = {FULL: "#C2E5DC", OTHER: "#F1DCBA", NON: "#DED6EF"}
LINKS = ("#253F56", "#276D9E", "#A03267")
STEMS = ("parameter_space_concept", "parameter_space_fixed_arm", "parameter_space_role_dependence")


@dataclass(frozen=True)
class State:
    id: str
    point: PlanarPoint
    target: tuple[float, float]
    heading: float
    heading_intervals: tuple[tuple[float, float], ...]
    joints: tuple[tuple[float, float], ...]
    max_length_error: float
    fk_target_error: float
    fk_heading_error: float

    @property
    def color(self):
        return region_color(self.point)

    @property
    def coverage_label(self):
        return {
            "incomplete": "Restricted headings",
            "full-boundary": "All headings (boundary)",
            "full-strict": "All headings",
        }[self.point.terminal_coverage]

    @property
    def region_label(self):
        if self.point.terminal_coverage == "full-strict":
            return "Full-heading Grashof"
        return {"grashof": "Other strict Grashof", "non-grashof": "Non-Grashof"}[
            self.point.grashof_class
        ]


def region_color(point):
    if point.terminal_coverage == "full-strict":
        return FULL
    return {"grashof": OTHER, "non-grashof": NON}.get(point.grashof_class, INK)


def solve(point, heading):
    """Solve the wrist, then check lengths, tool position and heading by FK."""
    tol = point.tol * point.perimeter
    target = np.array((point.r, 0.0))
    wrist = target - point.l3 * np.array((cos(heading), sin(heading)))
    result = fourbar_poses.solve_planar_2r(tuple(wrist), point.l1, point.l2, tol=tol)
    if result is None:
        return None
    elbow, _ = result
    proposed = np.array(((0.0, 0.0), elbow, wrist, target))
    links = np.diff(proposed, axis=0)
    angles = [atan2(y, x) for x, y in links]
    lengths = (point.l1, point.l2, point.l3)
    fk_links = np.array([(length * cos(a), length * sin(a)) for length, a in zip(lengths, angles)])
    joints = np.vstack((np.zeros(2), fk_links.cumsum(axis=0)))
    length_error = float(np.max(abs(np.linalg.norm(links, axis=1) - lengths)))
    target_error = float(np.linalg.norm(joints[-1] - target))
    heading_error = abs(atan2(sin(angles[-1] - heading), cos(angles[-1] - heading)))
    if length_error > tol or target_error > tol or heading_error > point.tol:
        raise ValueError(f"Pose residual exceeds tolerance at r={point.r}, phi={heading}")
    return tuple(map(tuple, joints.tolist())), length_error, target_error, heading_error


def make_state(state_id, lengths, radius, heading):
    point = classify_planar(*lengths, radius)
    if point.terminal_coverage == "incomplete":
        bar = planar3r.Planar3R(*lengths).fourbar_at_radius(radius)
        bounds = fourbar_poses.admissible_input_angle_interval(bar, tol=point.tol * point.perimeter)
        if bounds is None:
            raise ValueError(f"No orientation interval for {state_id}")
        # The four-bar input points from tool to wrist. Terminal heading is its
        # opposite. Reflect the principal input interval before shifting by pi.
        low, high = bounds
        intervals = ((low - pi, high - pi), (pi - high, pi - low))
        if high == pi:
            intervals = ((low - pi, pi - low),)
    else:
        intervals = ((-pi, pi),)
    if not any(low <= heading <= high for low, high in intervals):
        raise ValueError(f"Selected heading outside the analytic intervals for {state_id}")
    solution = solve(point, heading)
    if solution is None:
        raise ValueError(f"No arm pose for {state_id}")
    return State(state_id, point, (radius, 0.0), heading, intervals, *solution)


def check_heading_arcs(state):
    """Check the drawing arcs and their gaps, including all interval endpoints."""
    point = state.point
    feasible = 0
    max_errors = np.zeros(3)
    for heading in np.linspace(-pi, pi, HEADING_CHECK_SAMPLES):
        on_arc = any(
            low - point.tol <= heading <= high + point.tol for low, high in state.heading_intervals
        )
        solved = solve(point, heading)
        if on_arc != (solved is not None):
            raise ValueError(f"Heading arc disagrees with wrist solve in {state.id} at {heading}")
        if solved is not None:
            feasible += 1
            max_errors = np.maximum(max_errors, solved[1:])
    for low, high in state.heading_intervals:
        for heading in np.linspace(low, high, ARC_SAMPLES):
            solved = solve(point, heading)
            if solved is None:
                raise ValueError(f"Infeasible point on wrist arc in {state.id} at {heading}")
            max_errors = np.maximum(max_errors, solved[1:])
    return {
        "state_id": state.id,
        "grid_headings": HEADING_CHECK_SAMPLES,
        "feasible_grid_headings": feasible,
        "max_length_error": max_errors[0],
        "max_fk_target_error": max_errors[1],
        "max_fk_heading_error": max_errors[2],
    }


def setup_physical(ax, bounds, ticks):
    ax.set(xlim=bounds[0], ylim=bounds[1], aspect="equal", xticks=ticks[0], yticks=ticks[1])
    ax.set_axisbelow(True)
    ax.grid(color=GRID, lw=0.45)
    for spine in ax.spines.values():
        spine.set_color(GRID)


def arm_panel(ax, state, offsets, *, ground_label=True):
    p = state.point
    circle = np.linspace(-pi, pi, ARC_SAMPLES)
    ax.plot(p.r - p.l3 * np.cos(circle), -p.l3 * np.sin(circle), ":", color=MUTED, lw=1)
    for low, high in state.heading_intervals:
        arc = np.linspace(low, high, ARC_SAMPLES)
        ax.plot(p.r - p.l3 * np.cos(arc), -p.l3 * np.sin(arc), color=FULL, lw=1.6)
    joints = np.asarray(state.joints)
    ax.plot([0, p.r], [0, 0], "--", color=MUTED, lw=1, zorder=3)
    for index, (a, b, color, offset) in enumerate(zip(joints[:-1], joints[1:], LINKS, offsets), 1):
        ax.plot(*np.array([a, b]).T, color=color, lw=2, marker="o", ms=2.4, zorder=5)
        ax.annotate(
            f"Link {index}",
            (a + b) / 2,
            xytext=offset,
            textcoords="offset points",
            ha="center",
            va="center",
            color=color,
            fontsize=7,
            zorder=10,
            bbox={"fc": "white", "ec": "none", "alpha": 0.94, "pad": 0.45},
        )
    wrist, tool = joints[-2:]
    ax.annotate(
        "",
        wrist + 0.83 * (tool - wrist),
        xytext=wrist + 0.12 * (tool - wrist),
        arrowprops={"arrowstyle": "-|>", "color": "white", "lw": 0.9, "mutation_scale": 7},
        zorder=7,
    )
    ax.scatter(*state.target, color=state.color, edgecolor="white", linewidth=0.55, s=25, zorder=8)
    ax.scatter(0, 0, color=INK, marker="s", s=11, zorder=7)
    ax.annotate(
        "Fixed tool",
        state.target,
        xytext=(14, 31 if ground_label else 15),
        textcoords="offset points",
        ha="right" if ground_label else "left",
        va="center",
        fontsize=7,
        color=INK,
        arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.6},
        bbox={"fc": "white", "ec": "none", "pad": 0.45},
        zorder=10,
    )
    if ground_label:
        ax.text(
            0.035, 0.94, f"Virtual ground r = {p.r:g}", transform=ax.transAxes, va="top", fontsize=7
        )
    ax.text(0.035, 0.055, "Wrist locus", transform=ax.transAxes, fontsize=7, color=FULL)


def workspace_panel(ax, trajectory, state=None):
    low, high = trajectory.reachable_r
    ax.add_patch(Wedge((0, 0), high, 0, 360, width=high - low, fc="#ECF0F3", ec=MUTED, lw=0.7))
    for component in trajectory.full_coverage:
        low, high = component.r
        ax.add_patch(Wedge((0, 0), high, 0, 360, width=high - low, fc=FILL[FULL], ec=FULL, lw=0.8))
    if state is not None:
        ax.plot([0, state.point.r], [0, 0], "--", color=MUTED, lw=0.75)
        ax.scatter(*state.target, color=state.color, s=29, ec="white", lw=0.7, zorder=6)


def atlas_faces():
    for signs in product((-1, 1), repeat=3):
        face = np.diag(signs)
        representative = from_contrasts(tuple(sum(face) / 4))
        yield face, region_color(classify_planar(*representative))


def point_at(radius):
    return classify_planar(*LENGTHS, radius)


def draw_path(plot, trajectory, transform=lambda x: x, *, extension=None):
    path = np.array([sample.point.contrasts for sample in trajectory.samples])
    plot(*transform(path).T, color=INK, lw=1.45, zorder=6)
    for component in trajectory.full_coverage:
        ends = np.array([point_at(r).contrasts for r in component.r])
        plot(*transform(ends).T, color=FULL, lw=3.15, solid_capstyle="round", zorder=7)
    if extension is not None:
        points = np.array([path[-1], extension.contrasts])
        plot(*transform(points).T, color=MUTED, lw=1.35, ls="--", zorder=6)


def atlas_3d(ax, trajectory, state=None, extension=None):
    faces = list(atlas_faces())
    ax.add_collection3d(
        Poly3DCollection(
            [face for face, _ in faces],
            facecolors=[FILL[color] for _, color in faces],
            alpha=0.43,
            edgecolor=MUTED,
            linewidth=0.55,
            zorder=1,
        )
    )
    for dimension, name in enumerate("uvw"):
        axis = np.eye(3)[dimension]
        ax.plot(*np.array([-axis, axis]).T, color=MUTED, ls=":", lw=0.8, zorder=2)
        ax.text(*(1.13 * axis), name, color=INK, fontsize=8, ha="center", va="center")
    draw_path(ax.plot, trajectory, extension=extension)
    if state is not None:
        ax.scatter(
            *state.point.contrasts,
            s=31,
            color=state.color,
            edgecolor="white",
            lw=0.85,
            depthshade=False,
            zorder=9,
        )
    ax.set(xlim=(-1.18, 1.18), ylim=(-1.18, 1.18), zlim=(-1.18, 1.18))
    ax.set_box_aspect((1, 1, 1), zoom=1.52)
    ax.set_proj_type("ortho")
    ax.view_init(elev=22, azim=-52)
    ax.set_axis_off()


def atlas_section(ax, trajectory, state):
    # Intersect the eight sector tetrahedra with the plane through the chart
    # origin and the fixed-arm line. Geometry alone is used for the clipping.
    origin = np.array(trajectory.samples[0].point.contrasts)
    direction = np.array(trajectory.samples[-1].point.contrasts) - origin
    direction /= trajectory.samples[-1].t
    normal = np.cross(origin, direction)
    normal /= np.linalg.norm(normal)
    transverse = np.cross(normal, direction) / np.linalg.norm(direction)

    def transform(points):
        delta = np.asarray(points) - origin
        return np.stack((delta @ direction / (direction @ direction), delta @ transverse), axis=-1)

    tol = state.point.tol
    for face, color in atlas_faces():
        vertices = np.vstack((np.zeros(3), face))
        distances = vertices @ normal
        cut = [vertex for vertex, distance in zip(vertices, distances) if abs(distance) <= tol]
        for i, j in combinations(range(4), 2):
            a, b = distances[[i, j]]
            if (a < -tol and b > tol) or (b < -tol and a > tol):
                cut.append(vertices[i] + a / (a - b) * (vertices[j] - vertices[i]))
        if len(cut) < 3:
            continue
        polygon = transform(cut)
        centered = polygon - polygon.mean(axis=0)
        polygon = polygon[np.argsort(np.arctan2(centered[:, 1], centered[:, 0]))]
        ax.fill(*polygon.T, fc=FILL[color], ec=MUTED, lw=0.55, zorder=1)
    draw_path(ax.plot, trajectory, transform)
    ax.scatter(
        *transform(state.point.contrasts), s=40, color=state.color, ec="white", lw=0.85, zorder=10
    )
    ax.axhline(0, color=GRID, lw=0.45, zorder=0)
    ax.margins(x=0.03, y=0.08)
    ax.set(xticks=(0, 0.25, 0.5), yticks=())
    ax.tick_params(axis="x", length=2, pad=1)
    ax.set_xlabel("Path parameter t", labelpad=1, fontsize=7)
    for edge in ("top", "left", "right"):
        ax.spines[edge].set_visible(False)


def title(fig, name, subtitle):
    fig.text(0.035, 0.962, name, fontsize=15, weight="bold", va="top", color=INK)
    fig.text(0.035, 0.900, subtitle, fontsize=8.1, va="top", color=MUTED)


def panel_title(ax, text):
    ax.set_title(text, loc="left", fontsize=8.3, weight="bold", pad=5, color=INK)


def category_legend(fig, *, boundary=False):
    handles = [
        Patch(fc=FILL[FULL], ec=FULL, label="Strict Grashof, full heading"),
        Patch(fc=FILL[OTHER], ec=OTHER, label="Other strict Grashof"),
        Patch(fc=FILL[NON], ec=NON, label="Non-Grashof"),
    ]
    if boundary:
        handles.extend(
            [
                Line2D([], [], color=INK, lw=1, label="Reachable arm path"),
                Line2D([], [], color=MUTED, ls="--", lw=1, label="Non-assemblable extension"),
            ]
        )
    fig.legend(
        handles=handles,
        ncol=len(handles),
        loc="lower center",
        bbox_to_anchor=(0.5, 0.008),
        frameon=False,
        fontsize=6.8,
        columnspacing=1.15,
        handlelength=1.3,
    )


def figure_one(states, trajectory):
    fig = plt.figure(figsize=(7.2, 5.1))
    title(
        fig,
        "One arm, two task points",
        "Link 1 = 1.2   /   Link 2 = 1.0   /   Link 3 = 0.6   •   Physical lengths in m",
    )
    fig.text(
        0.035,
        0.862,
        "Solid wrist arcs mark attainable headings. The arrow on Link 3 shows the terminal heading.",
        fontsize=7.15,
        va="top",
        color=MUTED,
    )
    grid = fig.add_gridspec(
        2,
        4,
        left=0.066,
        right=0.975,
        top=0.796,
        bottom=0.12,
        wspace=0.31,
        hspace=0.45,
        width_ratios=(1.0, 1.0, 0.86, 0.84),
    )
    bounds = ((-2.98, 2.98), (-2.98, 2.98))
    for row, state in enumerate(states):
        arm = fig.add_subplot(grid[row, 0])
        work = fig.add_subplot(grid[row, 1])
        atlas = fig.add_subplot(grid[row, 2], projection="3d", computed_zorder=False)
        section = fig.add_subplot(grid[row, 3])
        for physical in (arm, work):
            setup_physical(physical, bounds, ((-2, 0, 2), (-2, 0, 2)))
            if row == 1:
                physical.set_xlabel("x (m)", labelpad=1)
        arm.set_ylabel("y (m)", labelpad=0)
        arm_panel(arm, state, ((-14, 5), (-1, 13), (2, -16)))
        workspace_panel(work, trajectory, state)
        atlas_3d(atlas, trajectory, state)
        atlas_section(section, trajectory, state)
        merged_center = (atlas.get_position().x0 + section.get_position().x1) / 2
        top = section.get_position().y1
        fig.text(
            merged_center,
            top + 0.025,
            "Normalized mechanism space (parameter space)",
            fontsize=7.6,
            weight="bold",
            ha="center",
            color=INK,
        )
        atlas.text2D(
            0.5,
            -0.03,
            f"3D atlas\n{state.region_label}",
            transform=atlas.transAxes,
            ha="center",
            fontsize=7,
            color=state.color,
        )
        section.set_title("Slice through arm path", fontsize=7, pad=2)
        panel_title(arm, f"{state.id}   {state.coverage_label}")
        panel_title(work, f"{state.id}   Position workspace")
    category_legend(fig)
    return fig


def radial_mapping(ax, trajectory, extension):
    events = [trajectory.samples[0].point]
    for interval in trajectory.full_coverage:
        events.extend(point_at(r) for r in interval.r if r > 0.0)
    events.append(trajectory.samples[-1].point)
    t_limit = extension.normalized[3]
    ax.set(xlim=(-0.035, 1.04), ylim=(-0.38, 1.32))
    ax.set_axis_off()
    for y, end in ((1, events[-1].normalized[3] / t_limit), (0, events[-1].r / extension.r)):
        ax.plot((0, end), (y, y), color=INK, lw=1.7, zorder=2)
        ax.plot((end, 1), (y, y), color=MUTED, lw=1.3, ls="--", zorder=2)
    for interval in trajectory.full_coverage:
        ax.plot(np.array(interval.t) / t_limit, (1, 1), color=FULL, lw=4, zorder=3)
        ax.plot(np.array(interval.r) / extension.r, (0, 0), color=FULL, lw=4, zorder=3)
    for point in events:
        x_r, x_t = point.r / extension.r, point.normalized[3] / t_limit
        ax.plot([x_r, x_t], [0, 1], color="#A8B6BE", lw=0.65)
        marker = "D" if point.degenerate_ground else "s" if point.assembly_boundary else "o"
        edge = FULL if point.terminal_coverage.startswith("full") else INK
        ax.scatter([x_t, x_r], [1, 0], marker=marker, s=20, ec=edge, fc="white", lw=0.9, zorder=5)
        ax.text(x_t, 1.125, f"{point.normalized[3]:.3g}", ha="center", fontsize=7, color=INK)
        ax.text(x_r, -0.14, f"{point.r:g}", ha="center", va="top", fontsize=7, color=INK)
    ax.text(-0.05, 1, "t", ha="right", va="center", fontsize=9, color=INK)
    ax.text(-0.05, 0, "r (m)", ha="right", va="center", fontsize=8, color=INK)


def figure_two(trajectory, extension):
    fig = plt.figure(figsize=(7.2, 4.65))
    title(
        fig,
        "From a line in the atlas to a workspace",
        "The full-heading pieces of the same arm path map to a disk and an annulus.",
    )
    grid = fig.add_gridspec(
        2,
        2,
        left=0.102,
        right=0.955,
        top=0.80,
        bottom=0.16,
        height_ratios=(2.55, 1.15),
        hspace=0.45,
        wspace=0.37,
    )
    atlas = fig.add_subplot(grid[0, 0], projection="3d", computed_zorder=False)
    work = fig.add_subplot(grid[0, 1])
    mapping = fig.add_subplot(grid[1, :])
    atlas_3d(atlas, trajectory, extension=extension)
    atlas.text2D(
        0.5,
        1.025,
        "Normalized mechanism space (parameter space)",
        ha="center",
        transform=atlas.transAxes,
        color=INK,
        fontsize=8,
        weight="bold",
    )
    setup_physical(work, ((-2.98, 2.98), (-2.98, 2.98)), ((-2, 0, 2), (-2, 0, 2)))
    work.set(xlabel="x (m)", ylabel="y (m)")
    workspace_panel(work, trajectory)
    panel_title(work, "Position workspace")
    for label, target, xytext in [
        ("Inner disk", (0, 0), (-2.56, -1.85)),
        ("Gap", (0.6, 0), (1.90, 0.50)),
        ("Outer annulus", (0.9, 0.9), (-2.63, 2.03)),
    ]:
        work.annotate(
            label,
            target,
            xytext=xytext,
            color=INK,
            fontsize=6.5,
            arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.7},
            bbox={"fc": "white", "ec": "none", "pad": 0.65},
        )
    radial_mapping(mapping, trajectory, extension)
    fig.text(
        0.51,
        0.10,
        "◇ Coincident ground       ○ Change point       □ Collinear assembly",
        ha="center",
        fontsize=7.1,
        color=MUTED,
    )
    category_legend(fig, boundary=True)
    return fig


def figure_three(states):
    fig = plt.figure(figsize=(7.2, 3.7))
    title(
        fig,
        "The same sorted lengths can behave differently",
        "Both loops are strict Grashof. Sorted lengths: (1, 2, 2.5, 3) m.",
    )
    fig.text(
        0.035,
        0.848,
        "Dashed segment: virtual ground, r = 2.5 m. Solid green: attainable headings.",
        fontsize=7.15,
        va="top",
        color=MUTED,
    )
    grid = fig.add_gridspec(
        2,
        2,
        left=0.088,
        right=0.959,
        top=0.73,
        bottom=0.18,
        height_ratios=(4.3, 1.0),
        hspace=0.39,
        wspace=0.32,
    )
    for column, state in enumerate(states):
        arm = fig.add_subplot(grid[0, column])
        headings = fig.add_subplot(grid[1, column])
        setup_physical(arm, ((-1.35, 5.18), (-2.23, 2.23)), ((0, 2, 4), (-2, 0, 2)))
        arm_panel(arm, state, ((-13, 4), (-9, -3), (14, -5)), ground_label=False)
        p = state.point
        panel_title(
            arm, f"{state.id}   ({p.l1:g}, {p.l2:g}, {p.l3:g}, {p.r:g})  ·  {state.coverage_label}"
        )
        headings.plot((-180, 180), (0, 0), ":", color=MUTED, lw=1)
        for low, high in state.heading_intervals:
            headings.plot(
                (degrees(low), degrees(high)), (0, 0), color=FULL, lw=3, solid_capstyle="butt"
            )
        headings.scatter(
            degrees(state.heading), 0, s=17, color=LINKS[2], ec="white", lw=0.45, zorder=4
        )
        headings.set(
            xlim=(-185, 185),
            ylim=(-0.6, 0.65),
            yticks=[],
            xticks=(-180, -90, 0, 90, 180),
            xlabel="Terminal heading φ (deg)",
        )
        headings.tick_params(axis="x", length=2, pad=1)
        for spine in ("left", "right", "top"):
            headings.spines[spine].set_visible(False)
    fig.text(
        0.50,
        0.036,
        "Ordered tuples (l₁, l₂, l₃, r) in m   •   Dot marks the illustrated terminal heading",
        ha="center",
        fontsize=7.25,
        color=MUTED,
    )
    return fig


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=HERE)
    args = parser.parse_args()
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 7.5,
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
            "svg.hashsalt": "pa-02b-stage-1",
            "text.color": INK,
            "axes.labelcolor": INK,
            "xtick.labelcolor": MUTED,
            "ytick.labelcolor": MUTED,
        }
    )
    trajectory = fixed_arm_trajectory(*LENGTHS)
    states = (make_state("A", LENGTHS, 1.9, 0.58), make_state("B", LENGTHS, 1.2, 0.58))
    roles = (
        make_state("C", (1.0, 3.0, 2.0), 2.5, 1.43),
        make_state("D", (2.0, 3.0, 1.0), 2.5, 1.43),
    )
    extension = point_at(3.2)
    heading_checks = [check_heading_arcs(state) for state in states + roles]
    assert solve(states[0].point, 0.0) is not None and solve(states[0].point, pi) is None
    assert [state.point.terminal_coverage for state in states + roles] == [
        "incomplete",
        "full-strict",
    ] * 2
    assert roles[0].point.grashof_class == roles[1].point.grashof_class == "grashof"
    assert extension.assembly_class == "non-assemblable"

    args.output_dir.mkdir(parents=True, exist_ok=True)
    figures = (
        figure_one(states, trajectory),
        figure_two(trajectory, extension),
        figure_three(roles),
    )
    pages = {}
    for stem, fig in zip(STEMS, figures, strict=True):
        pages[stem] = fig.get_size_inches().tolist()
        for ext, metadata in (
            ("svg", {"Date": None}),
            ("pdf", {"CreationDate": None, "ModDate": None}),
            ("png", None),
        ):
            output = args.output_dir / f"{stem}.{ext}"
            fig.savefig(output, dpi=DPI, metadata=metadata)
            if ext == "svg":
                output.write_text(
                    "\n".join(line.rstrip() for line in output.read_text().splitlines()) + "\n"
                )
        plt.close(fig)
    sources = {
        Path(module.__file__).name: sha256(Path(module.__file__).read_bytes()).hexdigest()
        for module in (planar, planar3r, fourbar_poses, fourbar)
    }
    sources[Path(__file__).name] = sha256(Path(__file__).read_bytes()).hexdigest()
    payload = {
        "schema_version": "pa_02b_static_figures_v1",
        "atlas_schema": planar.SCHEMA_VERSION,
        "classification_source": "grashof_workspace.parameter_atlas.planar.classify_planar",
        "trajectory_source": "grashof_workspace.parameter_atlas.planar.fixed_arm_trajectory",
        "heading_bounds_source": "grashof_workspace.fourbar_poses.admissible_input_angle_interval",
        "pose_source": "grashof_workspace.fourbar_poses.solve_planar_2r",
        "source_sha256": sources,
        "runtime": {
            "python": platform.python_version(),
            "matplotlib": matplotlib.__version__,
            "numpy": np.__version__,
        },
        "page_size_inches": pages,
        "png_dpi": DPI,
        "length_unit": "m",
        "coordinate_order": ["l1", "l2", "l3", "r"],
        "physical_target": "p=(r,0); r is virtual ground",
        "normalized_coordinates": "x=(l1,l2,l3,r)/(l1+l2+l3+r); plotted in PA-02A contrasts (u,v,w)",
        "section": "Plane containing the fixed-arm line and the origin of the contrast chart",
        "wrist_and_heading": "wrist=p-l3*(cos(phi),sin(phi)); terminal direction is wrist-to-tool",
        "branch": BRANCH,
        "tolerance": "Per-state PA-02A tol for dimensionless margins and angle checks; tol*perimeter for pose distances",
        "arc_samples": ARC_SAMPLES,
        "states": [asdict(state) for state in states + roles],
        "fixed_arm_trajectory": asdict(trajectory),
        "nonassemblable_extension": asdict(extension),
        "heading_orientation_check": {
            "state_id": "A",
            "phi_0_feasible": True,
            "phi_pi_feasible": False,
        },
        "heading_arc_checks": heading_checks,
    }
    (args.output_dir / "parameter_space_concept.json").write_text(
        json.dumps(payload, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
