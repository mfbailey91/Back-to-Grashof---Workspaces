"""Faithful standalone adapter for the frozen source-derived UURU control.

The adapter preserves the R3A/R3C source record as provenance but emits only an
SF4 mechanism-explorer specimen.  It does not assert source-component identity,
workspace equivalence, or reconstruction eligibility (ADR-053/ADR-064).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

import numpy as np
from numpy.typing import NDArray

from grashof_workspace.spatial4bar_explorer.geometry import (
    Frame3,
    JointGeometry,
    JointKind,
    LinkGeometry,
)
from grashof_workspace.spatial4bar_explorer.geometry import (
    SpatialFourBarGeometry as ReferenceGeometry,
)
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_behavior_atlas.uuru_geometry import (
    geometry_record_from_uuru_problem,
)
from grashof_workspace.spatial_experiments.l5_reconstruction.uuru_leaf import (
    ClosedUURULeafProblem,
)

from .geometry import PlantedAssembly, adapt_reference_geometry
from .models import SpatialFourBarGeometry

Array = NDArray[np.floating]
Vec3 = tuple[float, float, float]

SOURCE_UURU_KIND_SEQUENCE = ("U", "U", "R", "U")
SOURCE_UURU_ROLE_SEQUENCE = ("U_v", "U_phys", "R_phys", "U_phys")
FIXED_LAMBDA_MAP = "fixed_lambda_extrinsic_zyz_v2"


def lift_fixed_lambda_coordinates(
    source_witness: Sequence[float] | Array, standalone: Sequence[float] | Array
) -> NDArray[np.float64]:
    """Lift incremental directed SF4 coordinates to the frozen source chart."""
    witness = np.asarray(source_witness, dtype=float)
    q = np.asarray(standalone, dtype=float)
    if (
        witness.shape != (7,)
        or q.shape != (7,)
        or not (np.all(np.isfinite(witness)) and np.all(np.isfinite(q)))
    ):
        raise ValueError("Coordinate lift requires two finite seven-coordinate vectors")
    offset = np.array((q[1], q[0], -q[6], -q[5], -q[4], -q[3], -q[2]))
    return cast(NDArray[np.float64], witness + offset)


@dataclass(frozen=True, slots=True)
class SourceUURUStandaloneControl:
    """One source-derived UURU specimen with conservative authority fields."""

    assembly: PlantedAssembly
    source_geometry_sha256: str
    source_problem_id: str
    source_coordinates: tuple[float, float, float, float, float, float, float]
    source_residual_norm: float
    source_joint_role_sequence: tuple[str, str, str, str]
    ordered_joint_source_map: tuple[str, str, str, str]
    designated_axis_source_map: tuple[tuple[str, str], tuple[str, str]]
    source_chart_singular: bool
    provenance: str = "mechanism_explorer_only"
    accepted_for_reconstruction: bool = False
    workspace_equivalence: bool = False
    source_component_identity: str = "UNRESOLVED_SOURCE_COMPONENT"
    coordinate_map: str | None = None

    def __post_init__(self) -> None:
        if self.assembly.geometry.family is not OrderedFamily.UURU:
            raise ValueError("source UURU control must emit UURU geometry")
        if self.provenance != "mechanism_explorer_only":
            raise ValueError("source control must retain mechanism_explorer_only provenance")
        if self.accepted_for_reconstruction or self.workspace_equivalence:
            raise ValueError("standalone source control cannot promote workspace authority")
        if len(self.source_geometry_sha256) != 64:
            raise ValueError("source_geometry_sha256 must be a SHA-256 hex digest")
        if not math.isfinite(self.source_residual_norm):
            raise ValueError("source_residual_norm must be finite")

    @property
    def geometry(self) -> SpatialFourBarGeometry:
        return self.assembly.geometry

    def to_json_dict(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "record_kind": (
                "sf4_source_uuru_standalone_control_v2"
                if self.coordinate_map == FIXED_LAMBDA_MAP
                else "sf4_source_uuru_standalone_control_v1"
            ),
            "geometry": self.geometry.to_json_dict(),
            "geometry_sha256": self.geometry.geometry_sha256,
            "source_geometry_sha256": self.source_geometry_sha256,
            "source_problem_id": self.source_problem_id,
            "source_coordinates": list(self.source_coordinates),
            "source_residual_norm": self.source_residual_norm,
            "source_joint_role_sequence": list(self.source_joint_role_sequence),
            "ordered_joint_source_map": list(self.ordered_joint_source_map),
            "designated_axis_source_map": [
                {"sf4_axis": sf4_axis, "source_coordinate": source_coordinate}
                for sf4_axis, source_coordinate in self.designated_axis_source_map
            ],
            "source_chart_singular": self.source_chart_singular,
            "source_component_identity": self.source_component_identity,
            "provenance": self.provenance,
            "accepted_for_reconstruction": self.accepted_for_reconstruction,
            "workspace_equivalence": self.workspace_equivalence,
            "authority_note": (
                "Standalone physical-mechanism control only; does not reinterpret "
                "R3A/H13 source-policy or component correspondence."
            ),
        }
        if self.coordinate_map is not None:
            payload["coordinate_map"] = self.coordinate_map
        return payload


def adapt_source_uuru_problem(
    problem: ClosedUURULeafProblem,
    x_source: Array,
    *,
    geometry_id: str | None = None,
    residual_tolerance: float = 1e-8,
    fixed_lambda_map: bool = False,
) -> SourceUURUStandaloneControl:
    """Convert one real frozen UURU leaf seed into exact body-local joint data.

    The ordered SF4 loop follows the source mechanism in the direction
    ``virtual U -> wrist U -> elbow R -> shoulder U``.  This reverse traversal
    keeps the designated virtual joint first while retaining the ordered UURU
    family and makes the actual ground link ``J3-J0``.  Reversed physical U
    joints swap their proximal/distal axis roles in the directed SF4 frame.
    """

    if problem.joint_kind_sequence != SOURCE_UURU_KIND_SEQUENCE:
        raise ValueError(
            "source problem must have exact UURU joint-kind sequence; "
            f"got {problem.joint_kind_sequence}"
        )
    if problem.joint_role_sequence != SOURCE_UURU_ROLE_SEQUENCE:
        raise ValueError(
            "source problem must preserve U_v/U_phys/R_phys/U_phys roles; "
            f"got {problem.joint_role_sequence}"
        )
    if not math.isfinite(residual_tolerance) or residual_tolerance <= 0.0:
        raise ValueError("residual_tolerance must be finite and positive")
    values = np.asarray(x_source, dtype=float).reshape(-1)
    if values.shape != (7,) or not np.all(np.isfinite(values)):
        raise ValueError("source UURU seed must contain seven finite coordinates")
    residual_norm = float(np.linalg.norm(problem.residual(values)))
    if residual_norm > residual_tolerance:
        raise ValueError(
            f"source UURU seed does not satisfy its frozen closure equations: {residual_norm:.3e}"
        )

    q_source = problem.physical_q(values)
    source_state = problem.independent_chain.evaluate(q_source)
    axes = source_state.axes
    if len(axes) != 5:
        raise ValueError("source UURU independent chain must contain five revolute axes")

    virtual_home_first, virtual_home_second = problem.chart.virtual_u_axes(problem.p_star)
    chart_z = _unit(virtual_home_first.w)
    chart_y = _unit(virtual_home_second.w)
    if fixed_lambda_map:
        if problem.chart.sequence != "ZYZ":
            raise ValueError("Fixed-lambda SF4 map requires the extrinsic ZYZ source chart")
        # scipy lowercase zyz gives Z(lambda) Y(beta) Z(alpha). At fixed
        # lambda, relative motion uses beta first and alpha second.
        virtual_first = _rotate_about_axis(chart_y, chart_z, problem.lambda_fixed)
        virtual_second = _rotate_about_axis(chart_z, virtual_first, float(values[1]))
        axis_source_map = (("a", "virtual_beta"), ("b", "virtual_alpha"))
    else:
        virtual_first = chart_z
        virtual_second = _rotate_about_axis(chart_y, chart_z, float(values[0]))
        axis_source_map = (("a", "virtual_alpha"), ("b", "virtual_beta"))

    shoulder_center = _pair_center(axes[0].r, axes[1].r, pair="shoulder U")
    elbow_center = _as_vec3(axes[2].r)
    wrist_center = _pair_center(axes[3].r, axes[4].r, pair="wrist U")
    virtual_center = _as_vec3(problem.p_star)

    # The loop is traversed from the virtual joint through the tool/wrist side
    # back to the shoulder.  J1 and J3 therefore reverse the source-chain U
    # direction: x lives on body_a and y lives on body_b in the SF4 convention.
    joint_frames: tuple[Frame3, Frame3, Frame3, Frame3] = (
        _u_frame(virtual_first, virtual_second),
        _u_frame(_unit(axes[4].w), _unit(axes[3].w)),
        _r_frame(_unit(axes[2].w)),
        _u_frame(_unit(axes[1].w), _unit(axes[0].w)),
    )
    centers = (virtual_center, wrist_center, elbow_center, shoulder_center)
    kinds = (JointKind.U, JointKind.U, JointKind.R, JointKind.U)
    joints = tuple(
        JointGeometry(
            name=("virtual_U", "wrist_U", "elbow_R", "shoulder_U")[index],
            kind=kind,
            center=center,
            frame=frame,
        )
        for index, (kind, center, frame) in enumerate(
            zip(kinds, centers, joint_frames, strict=True)
        )
    )
    reference = ReferenceGeometry(
        family=OrderedFamily.UURU,
        joints=(joints[0], joints[1], joints[2], joints[3]),
        links=(
            LinkGeometry("tool_link", 0, 1),
            LinkGeometry("forearm_link", 1, 2),
            LinkGeometry("upper_arm_link", 2, 3),
            LinkGeometry("fixed_point_ground", 3, 0),
        ),
        ground_link=3,
        tool_joint=0,
    )
    validation_errors = reference.validation_errors()
    if validation_errors:
        raise ValueError(f"derived source UURU reference geometry is invalid: {validation_errors}")

    source_record = geometry_record_from_uuru_problem(problem)
    revision = "_fixed_lambda" if fixed_lambda_map else ""
    identifier = geometry_id or f"source_uuru{revision}_{source_record.geometry_sha256[:16]}"
    assembly = adapt_reference_geometry(reference, geometry_id=identifier)
    source_chart = problem.chart.decompose(problem.virtual_R(values))
    coordinates = tuple(float(value) for value in values)
    return SourceUURUStandaloneControl(
        assembly=assembly,
        source_geometry_sha256=source_record.geometry_sha256,
        source_problem_id=problem.problem_id,
        source_coordinates=(
            coordinates[0],
            coordinates[1],
            coordinates[2],
            coordinates[3],
            coordinates[4],
            coordinates[5],
            coordinates[6],
        ),
        source_residual_norm=residual_norm,
        source_joint_role_sequence=SOURCE_UURU_ROLE_SEQUENCE,
        ordered_joint_source_map=(
            "virtual_U",
            "physical_wrist_U_reversed",
            "physical_elbow_R_reversed",
            "physical_shoulder_U_reversed",
        ),
        designated_axis_source_map=axis_source_map,
        source_chart_singular=bool(source_chart.singular),
        coordinate_map=FIXED_LAMBDA_MAP if fixed_lambda_map else None,
    )


def _pair_center(
    first: tuple[float, float, float], second: tuple[float, float, float], *, pair: str
) -> Vec3:
    left = np.asarray(first, dtype=float).reshape(3)
    right = np.asarray(second, dtype=float).reshape(3)
    separation = float(np.linalg.norm(left - right))
    if separation > 1e-9:
        raise ValueError(f"{pair} axes do not share a declared center: {separation:.3e}")
    midpoint = 0.5 * (left + right)
    return (float(midpoint[0]), float(midpoint[1]), float(midpoint[2]))


def _u_frame(first_axis: Vec3, second_axis: Vec3) -> Frame3:
    x_axis = _unit(first_axis)
    y_raw = _unit(second_axis)
    if abs(_dot(x_axis, y_raw)) > 1e-9:
        raise ValueError("source U axes must be orthogonal")
    z_axis = _unit(_cross(x_axis, y_raw))
    y_axis = _unit(_cross(z_axis, x_axis))
    return (x_axis, y_axis, z_axis)


def _r_frame(axis: Vec3) -> Frame3:
    z_axis = _unit(axis)
    candidates: tuple[Vec3, Vec3, Vec3] = (
        (1.0, 0.0, 0.0),
        (0.0, 1.0, 0.0),
        (0.0, 0.0, 1.0),
    )
    reference = min(candidates, key=lambda item: abs(_dot(item, z_axis)))
    x_axis = _unit(_cross(reference, z_axis))
    y_axis = _unit(_cross(z_axis, x_axis))
    return (x_axis, y_axis, z_axis)


def _rotate_about_axis(vector: Vec3, axis: Vec3, angle: float) -> Vec3:
    unit_axis = _unit(axis)
    cosine = math.cos(angle)
    sine = math.sin(angle)
    return _add(
        _add(_scale(vector, cosine), _scale(_cross(unit_axis, vector), sine)),
        _scale(unit_axis, _dot(unit_axis, vector) * (1.0 - cosine)),
    )


def _as_vec3(value: tuple[float, float, float]) -> Vec3:
    vector = tuple(float(component) for component in value)
    if len(vector) != 3 or any(not math.isfinite(component) for component in vector):
        raise ValueError("expected three finite vector components")
    return (vector[0], vector[1], vector[2])


def _unit(value: tuple[float, float, float]) -> Vec3:
    vector = _as_vec3(value)
    length = math.sqrt(_dot(vector, vector))
    if length <= 1e-15:
        raise ValueError("cannot normalize a zero source axis")
    return _scale(vector, 1.0 / length)


def _dot(left: Vec3, right: Vec3) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def _cross(left: Vec3, right: Vec3) -> Vec3:
    return (
        left[1] * right[2] - left[2] * right[1],
        left[2] * right[0] - left[0] * right[2],
        left[0] * right[1] - left[1] * right[0],
    )


def _scale(vector: Vec3, factor: float) -> Vec3:
    return (factor * vector[0], factor * vector[1], factor * vector[2])


def _add(left: Vec3, right: Vec3) -> Vec3:
    return (left[0] + right[0], left[1] + right[1], left[2] + right[2])


__all__ = [
    "SOURCE_UURU_KIND_SEQUENCE",
    "SOURCE_UURU_ROLE_SEQUENCE",
    "SourceUURUStandaloneControl",
    "adapt_source_uuru_problem",
]
