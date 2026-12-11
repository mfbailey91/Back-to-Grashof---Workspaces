"""Render two synchronized views of saved source-verified UURU traces."""

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np

from grashof_workspace.parameter_atlas import uuru_confirmation as confirmation
from grashof_workspace.parameter_atlas.uuru_pa04 import CONTROL_POINTS
from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry
from grashof_workspace.spatial_fourbar_solver.render import motion_frame_geometry

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.lines import Line2D
from mpl_toolkits.mplot3d import proj3d

CASE_COLORS = ("#255c94", "#a65027")
JOINT_LABELS = ("U / A", "U", "R", "U")
JOINT_LABEL_OFFSETS = ((6, 6), (7, -10), (4, 7), (-5, 7))
LINK_COLORS = ("#384553", "#117a73", "#8d5b98", "#bea144")


def joint_axes(problem, coordinates):
    poses = {
        pose.body_id: pose.world_from_body
        for pose in problem.reconstruct_body_poses(np.asarray(coordinates))
    }
    joints = []
    for joint in problem.geometry.joints:
        a, b = poses[joint.body_a], poses[joint.body_b]
        rotation_a = np.asarray(a.rotation) @ joint.attachment_a.rotation
        rotation_b = np.asarray(b.rotation) @ joint.attachment_b.rotation
        center = np.asarray(a.translation) + np.asarray(a.rotation) @ joint.attachment_a.translation
        axes = (
            (rotation_a[:, 0], rotation_b[:, 1]) if joint.kind.value == "U" else (rotation_a[:, 2],)
        )
        joints.append({"center_m": center.tolist(), "directions": [axis.tolist() for axis in axes]})
    return joints


def load(repo, case, expected):
    path = repo / confirmation.DESTINATION / case / "4/receipt.json"
    if confirmation.pilot._file_sha(path) != expected:
        raise ValueError(f"Unexpected receipt for {case}")
    wrapper = json.loads(path.read_bytes())
    result = confirmation._checkpoint(path, wrapper["identity"])
    evidence = result["evidence"]
    capsule = evidence["case"]["geometry"]
    geometry = SpatialFourBarGeometry.from_json_dict(capsule["standalone"]["geometry"])
    problem = FastLoopProblem(geometry)
    assert evidence["source_verification"]["passed"]
    ray = evidence["trace"]["rays"][0]
    assert ray["returned"] and ray["direction"] == 1
    points = ray["points"]
    arc = np.array([p["arclength"] for p in points])
    phase = np.linspace(0, 1, 33)
    indices = [int(np.argmin(np.abs(arc - step * arc[-1]))) for step in phase]
    assert len(set(indices)) == len(indices)
    frames = [motion_frame_geometry(geometry, points[i]["coordinates"]) for i in indices]
    ground = next(
        (a, b) for body, a, b in frames[0].body_segments if body == geometry.ground_body_id
    )
    parent = capsule["parent"]
    expected_lengths = (
        parent["tool_offset"],
        parent["L2"],
        parent["L1"],
        np.linalg.norm(capsule["query"]["target_m"]),
    )
    assert np.allclose(
        [np.linalg.norm(np.asarray(b) - a) for _, a, b in frames[0].body_segments],
        expected_lengths,
        rtol=0,
        atol=1e-12,
    )
    for frame in frames:
        assert (
            next((a, b) for body, a, b in frame.body_segments if body == geometry.ground_body_id)
            == ground
        )
        assert max(np.linalg.norm(np.asarray(a) - b) for _, a, b in frame.joint_gaps) < 1e-8
    angle = np.array([geometry.designated_readouts(p["lifted_coordinates"])["a"] for p in points])
    heading = np.array([s["pointing_world"] for s in evidence["output_samples"][0]])
    assert len(heading) == len(arc)
    assert np.max(np.abs(np.linalg.norm(heading, axis=1) - 1)) < 1e-12
    return {
        "case_id": case,
        "receipt_sha256": expected,
        "query": capsule["query"],
        "parent_geometry": capsule["parent"],
        "virtual_closure": capsule["source"]["virtual_closure"],
        "joint_axes": [joint_axes(problem, points[i]["coordinates"]) for i in indices],
        "phase": phase.tolist(),
        "indices": indices,
        "arclength": arc.tolist(),
        "axis_a_rad": angle.tolist(),
        "pointing_world": heading.tolist(),
        "ground_id": geometry.ground_body_id,
        "body_segments": [frame.body_segments for frame in frames],
    }


def render(cases, output):
    output.mkdir(parents=True, exist_ok=True)
    clouds = [
        np.array([p for frame in c["body_segments"] for _, a, b in frame for p in (a, b)])
        for c in cases
    ]
    centers = [(points.min(axis=0) + points.max(axis=0)) / 2 for points in clouds]
    radius = 0.61 * max(float(np.ptp(points, axis=0).max()) for points in clouds)
    fig = plt.figure(figsize=(10.5, 6.5), layout="constrained", facecolor="#fbfaf7")
    grid = fig.add_gridspec(3, 3, width_ratios=(1, 1.32, 1), height_ratios=(1, 1, 0.13))
    legend = fig.add_subplot(grid[2, :])
    legend.set_axis_off()
    legend.legend(
        handles=[
            Line2D(
                [], [], ls="--", color=LINK_COLORS[3], label="Virtual ground, shared metre scale"
            ),
            Line2D([], [], lw=2, color="#485662", label="U has two axes, R has one"),
            Line2D([], [], lw=2, color="#a73372", label="A: virtual U axis, beta increment"),
        ],
        loc="center",
        ncol=3,
        frameon=False,
        fontsize=9,
    )
    fig.suptitle("Two returned UURU traces", x=0.07, ha="left", fontsize=18, weight="bold")
    phase_label = fig.text(0.955, 0.969, "", ha="right", fontsize=9)
    motions = []
    for row, (case, color) in enumerate(zip(cases, CASE_COLORS, strict=True)):
        mechanism = fig.add_subplot(grid[row, 0], projection="3d")
        winding = fig.add_subplot(grid[row, 1])
        sphere = fig.add_subplot(grid[row, 2], projection="3d", computed_zorder=False)
        for axis, midpoint, span in ((mechanism, centers[row], radius), (sphere, (0, 0, 0), 1.06)):
            axis.set_box_aspect((1, 1, 1), zoom=1.42 if axis is mechanism else 1.15)
            axis.set_facecolor(fig.get_facecolor())
            axis.view_init(22, -58)
            for setter, coordinate in zip(
                (axis.set_xlim, axis.set_ylim, axis.set_zlim), midpoint, strict=True
            ):
                setter(coordinate - span, coordinate + span)
            axis.set_axis_off()
        mechanism.set_title(case["case_id"], fontsize=10, color=color)
        lines = [
            mechanism.plot(
                [],
                [],
                [],
                marker="o",
                markersize=4,
                lw=2.5,
                color=LINK_COLORS[i],
                ls="--" if body == case["ground_id"] else "-",
            )[0]
            for i, (body, _, _) in enumerate(case["body_segments"][0])
        ]
        glyphs = [
            [
                mechanism.plot(
                    [], [], [], lw=1.35, color="#a73372" if (j, i) == (0, 0) else "#485662"
                )[0]
                for i in range(len(joint["directions"]))
            ]
            for j, joint in enumerate(case["joint_axes"][0])
        ]
        labels = [
            mechanism.annotate(
                label,
                xy=(0, 0),
                xytext=offset,
                textcoords="offset points",
                fontsize=8,
                weight="bold",
                color="#263442",
            )
            for label, offset in zip(JOINT_LABELS, JOINT_LABEL_OFFSETS, strict=True)
        ]
        angle = np.asarray(case["axis_a_rad"])
        arc = np.asarray(case["arclength"])
        winding.plot(arc, angle, color=color, linewidth=2)
        winding.axhline(angle[0], color="#a8a4a1", linewidth=0.6)
        (marker,) = winding.plot([], [], "o", color=color)
        for fraction in (0.27, 0.71):
            start = int(len(arc) * fraction)
            stop = min(start + max(2, len(arc) // 24), len(arc) - 1)
            winding.annotate(
                "",
                xy=(arc[stop], angle[stop]),
                xytext=(arc[start], angle[start]),
                arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.6, "mutation_scale": 10},
            )
        turns = round(float((angle[-1] - angle[0]) / (2 * np.pi)))
        winding.set(
            title=f"{turns:d} net turns · {np.ptp(angle):.2f} rad span",
            xlabel="Trace arclength",
            ylabel="Unwrapped A (rad)",
        )
        winding.spines[["right", "top"]].set_visible(False)
        winding.grid(axis="y", alpha=0.2)
        angle_grid = np.linspace(0, 2 * np.pi, 100)
        for i, j in ((0, 1), (0, 2), (1, 2)):
            ring = np.zeros((len(angle_grid), 3))
            ring[:, i], ring[:, j] = np.cos(angle_grid), np.sin(angle_grid)
            sphere.plot(*ring.T, color="#a3a9aa", alpha=0.6, lw=0.65)
        heading = np.asarray(case["pointing_world"])
        sphere.plot(*heading.T, color=color, lw=2)
        (direction,) = sphere.plot([], [], [], marker="o", color=color)
        sphere.set_title(r"Pointing on $S^2$ at fixed $\lambda$", fontsize=10)
        motions.append(
            (case, lines, glyphs, labels, marker, direction, arc, angle, heading, sphere, mechanism)
        )

    arrows = [None] * len(motions)

    def update(k):
        phase_label.set_text(f"Normalized arclength phase {cases[0]['phase'][k]:.2f}")
        for row, motion in enumerate(motions):
            (
                case,
                lines,
                glyphs,
                labels,
                marker,
                direction,
                arc,
                angle,
                heading,
                sphere,
                mechanism,
            ) = motion
            index = case["indices"][k]
            for line, (_, a, b) in zip(lines, case["body_segments"][k], strict=True):
                line.set_data_3d(*np.array([a, b]).T)
            projection = mechanism.get_proj()
            for joint, axes, label in zip(case["joint_axes"][k], glyphs, labels, strict=True):
                p = np.asarray(joint["center_m"])
                for line, axis in zip(axes, joint["directions"], strict=True):
                    offset = 0.10 * np.asarray(axis)
                    line.set_data_3d(*np.array([p - offset, p + offset]).T)
                x, y, _ = proj3d.proj_transform(*p, projection)
                label.xy = (float(x), float(y))
            marker.set_data([arc[index]], [angle[index]])
            direction.set_data_3d(*heading[index : index + 1].T)
            if arrows[row] is not None:
                arrows[row].remove()
            before, after = max(index - 3, 0), min(index + 3, len(heading) - 1)
            tangent = heading[after] - heading[before]
            # This glyph uses the local direction of travel of the saved trace.
            arrows[row] = sphere.quiver(
                *heading[index],
                *tangent,
                length=0.21,
                normalize=True,
                color=CASE_COLORS[row],
                linewidth=1.1,
                arrow_length_ratio=0.32,
                zorder=6,
            )

    update(12)
    for extension in ("png", "svg"):
        fig.savefig(output / f"confirmed-traces.{extension}", dpi=300)
    animation = FuncAnimation(fig, update, frames=len(cases[0]["phase"]), interval=125)
    animation.save(output / "confirmed-motion.gif", writer=PillowWriter(fps=8), dpi=88)
    plt.close(fig)
    (output / "figure-data.json").write_text(
        json.dumps(
            {
                "scale": "Both mechanisms shown in metres at a shared axis scale. Sphere axes are unit length.",
                "mechanism_axis_half_span_m": radius,
                "mechanism_centers_m": [center.tolist() for center in centers],
                "phase_is_physical_time": False,
                "joint_axis_half_length_m": 0.10,
                "camera": {"elevation": 22, "azimuth": -58},
                "sampling": "Nearest accepted sample to a uniform normalized arclength phase.",
                "controls": cases,
            },
            separators=(",", ":"),
        )
        + "\n"
    )


def confirmed_controls(repo):
    return [load(repo, case, digest) for case, (_, digest) in CONTROL_POINTS.items()]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    cases = confirmed_controls(Path.cwd().resolve())
    assert abs(np.ptp(cases[1]["axis_a_rad"]) - 4.61) < 0.01
    render(cases, args.output)
