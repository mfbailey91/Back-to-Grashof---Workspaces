"""Render the geometry, motion and source-pointing samples from one verified pilot receipt."""

import argparse
from pathlib import Path

import matplotlib
import numpy as np

from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry
from grashof_workspace.spatial_fourbar_solver.pilot_checkpoint import (
    _load_checkpoint,
    _load_json_object,
    write_deterministic_report,
)
from grashof_workspace.spatial_fourbar_solver.render import motion_frame_geometry, render_motion_gif

matplotlib.use("Agg", force=True)
import matplotlib.pyplot as plt


def render(receipt: Path, out: Path) -> None:
    wrapper = _load_json_object(receipt)
    result, digest = _load_checkpoint(
        receipt, expected_kind="pa-uuru-pilot", expected_identity=wrapper["identity"]
    )
    evidence = result["evidence"]
    if not evidence["source_verification"]["passed"]:
        raise ValueError("A verified source trace is required to render this example")
    case = evidence["case"]
    row = case["geometry"]
    geometry = SpatialFourBarGeometry.from_json_dict(row["standalone"]["geometry"])
    rays = evidence["trace"]["rays"]
    chosen = max(
        range(len(rays)), key=lambda index: (rays[index]["returned"], len(rays[index]["points"]))
    )
    selected = rays[chosen]
    coordinates = tuple(tuple(point["coordinates"]) for point in selected["points"])
    outputs = evidence["output_samples"][chosen]
    if not coordinates or len(coordinates) != len(outputs):
        raise ValueError("Motion and output are out of sync")

    out.mkdir(parents=True, exist_ok=True)
    title = case["case_id"] + " · " + selected["termination"]
    render_motion_gif(
        geometry, coordinates, out / "motion.gif", maximum_frames=36, fps=10, dpi=100, label=title
    )
    fast = FastLoopProblem(geometry)
    middle = coordinates[len(coordinates) // 3]
    shape = motion_frame_geometry(geometry, middle)
    poses = {
        pose.body_id: pose.world_from_body
        for pose in fast.reconstruct_body_poses(np.asarray(middle))
    }
    fig = plt.figure(figsize=(10.4, 5.5), facecolor="#f7f8f6")
    body = fig.add_subplot(1, 2, 1, projection="3d")
    output = fig.add_subplot(1, 2, 2, projection="3d")
    colors = ("#2d6a87", "#9a514e", "#465e99", "#273537")
    endpoints = []
    for (body_id, a, b), color in zip(shape.body_segments, colors, strict=True):
        endpoints.extend((a, b))
        label = (
            "Ground"
            if body_id == geometry.ground_body_id
            else geometry.bodies[
                next(i for i, obj in enumerate(geometry.bodies) if obj.body_id == body_id)
            ]
            .name.replace("_", " ")
            .capitalize()
        )
        body.plot(*np.array([a, b]).T, color=color, linewidth=3, marker="o", label=label)
    for joint in geometry.joints:
        body_a, body_b = poses[joint.body_a], poses[joint.body_b]
        rotation_a = np.asarray(body_a.rotation) @ joint.attachment_a.rotation
        rotation_b = np.asarray(body_b.rotation) @ joint.attachment_b.rotation
        center = np.asarray(body_a.rotation) @ joint.attachment_a.translation + body_a.translation
        directions = (
            (rotation_a[:, 2],) if joint.kind.value == "R" else (rotation_a[:, 0], rotation_b[:, 1])
        )
        for i, axis in enumerate(directions):
            body.quiver(
                *center,
                *axis,
                length=0.21 * geometry.reference_length,
                color=("#147f69", "#a36509")[i],
                linewidth=1.2,
            )
        body.text(*center, joint.joint_id, fontsize=8, color="#273537")
    cloud = np.asarray(endpoints)
    center = (cloud.min(axis=0) + cloud.max(axis=0)) / 2
    extent = np.ptp(cloud, axis=0).max() * 0.60
    for dim, setter in enumerate((body.set_xlim, body.set_ylim, body.set_zlim)):
        setter(center[dim] - extent, center[dim] + extent)
    body.set(xlabel="x (m)", ylabel="y (m)", zlabel="z (m)")
    body.set_title("Ground-relative geometry and directed axes", fontsize=11, loc="left")
    body.legend(fontsize=7, frameon=False, loc="upper left")

    angles = np.linspace(0, 2 * np.pi, 80)
    for dims in ((0, 1), (0, 2), (1, 2)):
        circle = np.zeros((len(angles), 3))
        circle[:, dims[0]], circle[:, dims[1]] = np.cos(angles), np.sin(angles)
        output.plot(*circle.T, linewidth=0.6, color="#9baba8", alpha=0.65)
    pointing = np.asarray([sample["pointing_world"] for sample in outputs])
    output.plot(*pointing.T, color="#137c68", linewidth=2.4)
    output.scatter(*pointing[0], color="#243238", label="Source witness", s=30)
    output.scatter(*pointing[len(coordinates) // 3], color="#c47820", label="Shown pose", s=30)
    output.set(
        xlabel="world x",
        ylabel="world y",
        zlabel="world z",
        xlim=(-1.05, 1.05),
        ylim=(-1.05, 1.05),
        zlim=(-1.05, 1.05),
    )
    output.set_title("Measured pointing samples on the unit sphere", fontsize=11, loc="left")
    output.legend(fontsize=8, frameon=False, loc="upper left")
    for axis in (body, output):
        axis.set_box_aspect((1, 1, 1))
        axis.view_init(22, -53)
        axis.tick_params(labelsize=7)
    fig.suptitle(title, fontsize=17, fontweight="bold", x=0.04, ha="left")
    fig.text(
        0.04,
        0.89,
        "Green and ochre arrows show the ordered joint axes. The orange pointing sample matches the displayed pose.",
        fontsize=9,
        color="#273537",
    )
    fig.text(
        0.04,
        0.04,
        "Witness-conditioned numerical trace · source component correspondence unresolved · mechanism exploration",
        fontsize=9,
        color="#273537",
    )
    fig.subplots_adjust(top=0.83, bottom=0.10, wspace=0.13, left=0.04, right=0.95)
    fig.savefig(out / "geometry-and-pointing.png", dpi=180, facecolor=fig.get_facecolor())
    plt.close(fig)
    write_deterministic_report(
        out / "example.json",
        {
            "case_id": case["case_id"],
            "geometry_sha256": geometry.geometry_sha256,
            "producer_receipt_sha256": digest,
            "run": wrapper["identity"]["run"],
            "query": row["query"],
            "selected_ray": selected["direction"],
            "termination": selected["termination"],
            "sample_count": len(coordinates),
            "source_verification": evidence["source_verification"],
            "source_component_identity": evidence["source_component_identity"],
            "provenance": evidence["provenance"],
            "accepted_for_reconstruction": False,
            "artifacts": ["motion.gif", "geometry-and-pointing.png"],
        },
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    render(args.receipt, args.output)
