"""Ground-fixed rendering of actual SF4 solved body poses."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
import PIL
from matplotlib import font_manager
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.artist import Artist
from mpl_toolkits.mplot3d.axes3d import Axes3D
from numpy.typing import NDArray

from .constraints import FastLoopProblem, IndependentBodyProblem
from .models import SpatialFourBarGeometry
from .pilot import PilotCaseRun

matplotlib.use("Agg", force=True)

Array = NDArray[np.float64]
FIGURE_SIZE_INCHES = (6.4, 5.6)
FONT_FAMILY = "DejaVu Sans"


@dataclass(frozen=True, slots=True)
class RenderFrame:
    body_segments: tuple[
        tuple[str, tuple[float, float, float], tuple[float, float, float]], ...
    ]
    joint_gaps: tuple[
        tuple[str, tuple[float, float, float], tuple[float, float, float]], ...
    ]
    normalized_translation_error: float
    rotation_error_rad: float
    independent_residual_norm: float


def motion_frame_geometry(
    geometry: SpatialFourBarGeometry,
    coordinates: tuple[float, ...] | Array,
) -> RenderFrame:
    """Return raw solved endpoints; no endpoint is snapped or overwritten."""

    q = np.asarray(coordinates, dtype=float).reshape(7)
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    poses = fast.reconstruct_body_poses(q)
    pose_by_id = {
        pose.body_id: (
            np.asarray(pose.world_from_body.rotation, dtype=float),
            np.asarray(pose.world_from_body.translation, dtype=float),
        )
        for pose in poses
    }
    local_attachments: dict[str, list[Array]] = {
        body.body_id: [] for body in geometry.bodies
    }
    gaps: list[tuple[str, tuple[float, float, float], tuple[float, float, float]]] = []
    for joint in geometry.joints:
        local_a = np.asarray(joint.attachment_a.translation, dtype=float)
        local_b = np.asarray(joint.attachment_b.translation, dtype=float)
        local_attachments[joint.body_a].append(local_a)
        local_attachments[joint.body_b].append(local_b)
        world_a = _world_point(pose_by_id[joint.body_a], local_a)
        world_b = _world_point(pose_by_id[joint.body_b], local_b)
        gaps.append((joint.joint_id, _tuple3(world_a), _tuple3(world_b)))
    segments: list[
        tuple[str, tuple[float, float, float], tuple[float, float, float]]
    ] = []
    for body in geometry.bodies:
        attachments = local_attachments[body.body_id]
        if len(attachments) != 2:
            raise ValueError(f"body {body.body_id} must have exactly two attachments")
        first = _world_point(pose_by_id[body.body_id], attachments[0])
        second = _world_point(pose_by_id[body.body_id], attachments[1])
        segments.append((body.body_id, _tuple3(first), _tuple3(second)))
    closure = fast.error_report(q)
    body_vector = independent.pose_vector_from_coordinates(q)
    audit = independent.error_report(body_vector)
    return RenderFrame(
        body_segments=tuple(segments),
        joint_gaps=tuple(gaps),
        normalized_translation_error=closure.normalized_translation_norm,
        rotation_error_rad=closure.rotation_error_rad,
        independent_residual_norm=audit.residual_norm,
    )


def render_pilot_animation(
    run: PilotCaseRun,
    output: Path,
    *,
    maximum_frames: int = 72,
    fps: int = 12,
    dpi: int = 100,
) -> Path:
    coordinates = run.animation_coordinates()
    return render_motion_gif(
        run.case.geometry,
        coordinates,
        output,
        maximum_frames=maximum_frames,
        fps=fps,
        dpi=dpi,
        label=run.case.case_id,
    )


def render_motion_gif(
    geometry: SpatialFourBarGeometry,
    coordinates: tuple[tuple[float, ...], ...],
    output: Path,
    *,
    maximum_frames: int = 72,
    fps: int = 12,
    dpi: int = 100,
    label: str | None = None,
) -> Path:
    if not coordinates:
        raise ValueError("animation requires at least one solved coordinate state")
    if maximum_frames < 2 or fps <= 0 or dpi <= 0:
        raise ValueError("animation frame, fps and dpi settings must be positive")
    selected_indices = np.linspace(
        0,
        len(coordinates) - 1,
        min(maximum_frames, len(coordinates)),
        dtype=int,
    )
    selected = tuple(coordinates[int(index)] for index in selected_indices)
    frames = tuple(motion_frame_geometry(geometry, values) for values in selected)
    bounds = _equal_bounds(frames, geometry.reference_length)

    with plt.rc_context({"font.family": FONT_FAMILY}):
        figure = plt.figure(figsize=FIGURE_SIZE_INCHES)
        try:
            axes = cast(Axes3D, figure.add_subplot(111, projection="3d"))
            colors = ("#111111", "#1f77b4", "#ff7f0e", "#2ca02c")
            body_lines = []
            for body_index, body in enumerate(geometry.bodies):
                is_ground = body.body_id == geometry.ground_body_id
                line = axes.plot(
                    [],
                    [],
                    [],
                    color="#111111" if is_ground else colors[body_index % len(colors)],
                    linewidth=5.0 if is_ground else 3.0,
                    marker="o",
                    markersize=4,
                    label=f"{body.body_id}{' (ground)' if is_ground else ''}",
                )[0]
                body_lines.append(line)
            gap_lines = [
                axes.plot([], [], [], color="#d62728", linewidth=1.0, linestyle=":")[0]
                for _ in geometry.joints
            ]
            error_text = axes.text2D(
                0.02,
                0.96,
                "",
                transform=axes.transAxes,
                va="top",
            )
            axes.set_xlim(bounds[0])
            axes.set_ylim(bounds[1])
            axes.set_zlim(bounds[2])
            axes.set_box_aspect((1.0, 1.0, 1.0))
            axes.set_xlabel("x")
            axes.set_ylabel("y")
            axes.set_zlabel("z")
            axes.set_title(label or geometry.geometry_id)
            axes.legend(loc="lower left", fontsize=8)

            def draw(frame_index: int) -> tuple[Artist, ...]:
                frame = frames[frame_index]
                segment_by_id = {item[0]: item for item in frame.body_segments}
                for line, body in zip(body_lines, geometry.bodies, strict=True):
                    _, first, second = segment_by_id[body.body_id]
                    line.set_data_3d(
                        (first[0], second[0]),
                        (first[1], second[1]),
                        (first[2], second[2]),
                    )
                for line, (_, first, second) in zip(
                    gap_lines,
                    frame.joint_gaps,
                    strict=True,
                ):
                    line.set_data_3d(
                        (first[0], second[0]),
                        (first[1], second[1]),
                        (first[2], second[2]),
                    )
                error_text.set_text(
                    "raw solved poses (no snapping)\n"
                    f"closure |t|/L={frame.normalized_translation_error:.2e}  "
                    f"rot={frame.rotation_error_rad:.2e} rad\n"
                    f"independent residual={frame.independent_residual_norm:.2e}"
                )
                return cast(tuple[Artist, ...], (*body_lines, *gap_lines, error_text))

            animation = FuncAnimation(
                figure,
                draw,
                frames=len(frames),
                interval=1000.0 / fps,
                blit=False,
            )
            output.parent.mkdir(parents=True, exist_ok=True)
            animation.save(output, writer=PillowWriter(fps=fps), dpi=dpi)
        finally:
            plt.close(figure)
    return output


def render_provenance(
    *,
    maximum_frames: int,
    fps: int,
    dpi: int,
) -> dict[str, object]:
    """Return the renderer, font and fixed visual contract used for a GIF."""

    if maximum_frames < 2 or fps <= 0 or dpi <= 0:
        raise ValueError("animation frame, fps and dpi settings must be positive")
    font_path = Path(
        font_manager.findfont(
            font_manager.FontProperties(family=[FONT_FAMILY]),
            fallback_to_default=False,
        )
    ).resolve()
    return {
        "matplotlib_version": matplotlib.__version__,
        "matplotlib_backend": str(matplotlib.get_backend()),
        "pillow_version": PIL.__version__,
        "writer": "matplotlib.animation.PillowWriter",
        "container": "GIF",
        "maximum_frames": maximum_frames,
        "fps": fps,
        "dpi": dpi,
        "figure_size_inches": list(FIGURE_SIZE_INCHES),
        "font_family": FONT_FAMILY,
        "font_file": str(font_path),
        "font_file_sha256": hashlib.sha256(font_path.read_bytes()).hexdigest(),
        "pose_contract": "raw solved body poses; ground fixed; no endpoint snapping",
        "closure_error_visible": True,
    }


def _world_point(pose: tuple[Array, Array], local: Array) -> Array:
    rotation, translation = pose
    return np.asarray(rotation @ local + translation, dtype=float)


def _tuple3(values: Array) -> tuple[float, float, float]:
    return (float(values[0]), float(values[1]), float(values[2]))


def _equal_bounds(
    frames: tuple[RenderFrame, ...],
    reference_length: float,
) -> tuple[
    tuple[float, float],
    tuple[float, float],
    tuple[float, float],
]:
    points = np.asarray(
        [
            endpoint
            for frame in frames
            for _, first, second in frame.body_segments
            for endpoint in (first, second)
        ],
        dtype=float,
    )
    lower = np.min(points, axis=0)
    upper = np.max(points, axis=0)
    center = 0.5 * (lower + upper)
    span = max(float(np.max(upper - lower)), 0.5 * reference_length)
    half = 0.55 * span
    if not math.isfinite(half) or half <= 0.0:
        raise ValueError("animation bounds are not finite")
    return (
        (float(center[0] - half), float(center[0] + half)),
        (float(center[1] - half), float(center[1] + half)),
        (float(center[2] - half), float(center[2] + half)),
    )


__all__ = [
    "RenderFrame",
    "motion_frame_geometry",
    "render_motion_gif",
    "render_pilot_animation",
    "render_provenance",
]
