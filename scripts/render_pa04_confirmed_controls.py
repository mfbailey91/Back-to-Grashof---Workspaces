"""Render two synchronized views of saved source-verified UURU traces."""

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np

from grashof_workspace.parameter_atlas import uuru_confirmation as confirmation
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry
from grashof_workspace.spatial_fourbar_solver.render import motion_frame_geometry

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter

CASE_COLORS = ("#255c94", "#a65027")
LINK_COLORS = ("#384553", "#117a73", "#8d5b98", "#bea144")


def load(repo, case, expected):
    path = repo / confirmation.DESTINATION / case / "4/receipt.json"
    if confirmation.pilot._file_sha(path) != expected:
        raise ValueError(f"Unexpected receipt for {case}")
    wrapper = json.loads(path.read_bytes())
    result = confirmation._checkpoint(path, wrapper["identity"])
    evidence = result["evidence"]
    geometry = SpatialFourBarGeometry.from_json_dict(
        evidence["case"]["geometry"]["standalone"]["geometry"]
    )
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
    all_positions = np.array(
        [p for c in cases for frame in c["body_segments"] for _, a, b in frame for p in (a, b)]
    )
    center = (all_positions.min(axis=0) + all_positions.max(axis=0)) / 2
    radius = 0.58 * float(np.ptp(all_positions, axis=0).max())
    fig = plt.figure(figsize=(10.5, 6.5), layout="constrained", facecolor="#fbfaf7")
    grid = fig.add_gridspec(2, 3, width_ratios=(1, 1.32, 1))
    fig.suptitle("Two returned UURU traces", x=0.07, ha="left", fontsize=18, weight="bold")
    phase_label = fig.text(0.94, 0.975, "", ha="right", fontsize=9)
    motions = []
    for row, (case, color) in enumerate(zip(cases, CASE_COLORS, strict=True)):
        mechanism = fig.add_subplot(grid[row, 0], projection="3d")
        winding = fig.add_subplot(grid[row, 1])
        sphere = fig.add_subplot(grid[row, 2], projection="3d")
        for axis, midpoint, span in ((mechanism, center, radius), (sphere, (0, 0, 0), 1.06)):
            axis.set_box_aspect((1, 1, 1))
            axis.view_init(22, -58)
            for setter, coordinate in zip(
                (axis.set_xlim, axis.set_ylim, axis.set_zlim), midpoint, strict=True
            ):
                setter(coordinate - span, coordinate + span)
            axis.set_axis_off()
        mechanism.set_title(
            case["case_id"] + " · ground fixed", loc="left", fontsize=10, color=color
        )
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
        angle = np.asarray(case["axis_a_rad"])
        arc = np.asarray(case["arclength"])
        winding.plot(arc, angle, color=color, linewidth=2)
        winding.axhline(angle[0], color="#a8a4a1", linewidth=0.6)
        (marker,) = winding.plot([], [], "o", color=color)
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
        sphere.set_title("Source pointing on the unit sphere", loc="left", fontsize=10)
        motions.append((case, lines, marker, direction, arc, angle, heading))

    def update(k):
        phase_label.set_text(f"Normalized trace phase {cases[0]['phase'][k]:.2f}")
        for case, lines, marker, direction, arc, angle, heading in motions:
            index = case["indices"][k]
            for line, (_, a, b) in zip(lines, case["body_segments"][k], strict=True):
                line.set_data_3d(*np.array([a, b]).T)
            marker.set_data([arc[index]], [angle[index]])
            direction.set_data_3d(*heading[index : index + 1].T)

    update(8)
    fig.savefig(output / "confirmed-traces.png", dpi=175)
    animation = FuncAnimation(fig, update, frames=len(cases[0]["phase"]), interval=125)
    animation.save(output / "confirmed-motion.gif", writer=PillowWriter(fps=8), dpi=88)
    plt.close(fig)
    (output / "figure-data.json").write_text(
        json.dumps(
            {
                "scale": "Both mechanisms shown in metres at a shared axis scale. Sphere axes are unit length.",
                "camera": {"elevation": 22, "azimuth": -58},
                "sampling": "Nearest accepted sample to a uniform normalized arclength phase.",
                "controls": cases,
            },
            separators=(",", ":"),
        )
        + "\n"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    repo = Path.cwd().resolve()
    cases = [
        load(
            repo,
            "uru-0.68-0.14-0",
            "03d4b27fd94286de3de374fa9a999b0790ce340416556f5c563e22e0ad20c853",
        ),
        load(
            repo,
            "uru-0.98-0.24-0",
            "043af6b2b187da1af39c4740258f62b653ca0b48c0838d43bf469245e2199d34",
        ),
    ]
    assert abs(np.ptp(cases[1]["axis_a_rad"]) - 4.61) < 0.01
    render(cases, args.output)
