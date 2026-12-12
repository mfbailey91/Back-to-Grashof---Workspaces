"""Reduced SF4 Minibex export and CovSolverData inspection.

The adapter treats interval solution boxes as validated local manifold pieces,
not as component-connectivity evidence.  COV parsing reads Ibex's binary level-5
format directly so search status and pending/unknown counts do not depend on
terminal text.
"""

from __future__ import annotations

import hashlib
import math
import os
import struct
import subprocess
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from grashof_workspace.spatial4bar_explorer.geometry import JointKind

from .assembly import reduced_global_problem
from .constraints import coordinate_slices
from .models import JointSpec, RigidTransform, SpatialFourBarGeometry

IBEX_SOURCE_COMMIT = "356cc59e3f023b55d83353c61a52a5f1857c49dd"
IBEX_VERSION = "2.9.1.0"
SOPLEX_VERSION = "4.0.2"
DEFAULT_IBEXSOLVE = Path("/Users/mikebailey/.codex/sf4-tools/ibex-2.9.1-soplex/bin/ibexsolve")
COV_SIGNATURE = b"IBEX COVERING FILE \x00"
COV_SOLVER_FORMAT_IDS = (0, 0, 0, 0, 0, 0)
COV_SOLVER_FORMAT_VERSIONS = (1, 1, 1, 1, 1, 2)

Matrix = tuple[tuple[str, str, str, str], ...]
Box = tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class MinibexExport:
    geometry_sha256: str
    intrinsic_sha256: str
    problem_id: str
    cut_joint_id: str
    variable_names: tuple[str, ...]
    full_coordinate_indices: tuple[int, ...]
    constraint_expressions: tuple[str, ...]
    text: str
    text_sha256: str


@dataclass(frozen=True, slots=True)
class CovSolution:
    box_index: int
    parameter_indices: tuple[int, ...]
    unicity_box: Box


@dataclass(frozen=True, slots=True)
class CovManifoldBoundary:
    box_index: int
    parameter_indices: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class CovSolverSummary:
    format_level: int
    format_ids: tuple[int, ...]
    format_versions: tuple[int, ...]
    dimension: int
    equality_count: int
    inequality_count: int
    ibu_boundary_type: int
    manifold_boundary_type: int
    variable_names: tuple[str, ...]
    boxes: tuple[Box, ...]
    inner_indices: tuple[int, ...]
    ibu_boundary_indices: tuple[int, ...]
    solutions: tuple[CovSolution, ...]
    manifold_boundaries: tuple[CovManifoldBoundary, ...]
    search_status: int
    solver_time_seconds: float
    cell_count: int
    pending_indices: tuple[int, ...]
    unknown_indices: tuple[int, ...]
    file_sha256: str

    @property
    def search_complete(self) -> bool:
        return self.search_status in (0, 1)

    @property
    def solution_box_count(self) -> int:
        return len(self.solutions)

    @property
    def pending_box_count(self) -> int:
        return len(self.pending_indices)

    @property
    def unknown_box_count(self) -> int:
        return len(self.unknown_indices)

    def to_json_dict(self) -> dict[str, object]:
        return {
            "format_level": self.format_level,
            "format_ids": list(self.format_ids),
            "format_versions": list(self.format_versions),
            "dimension": self.dimension,
            "equality_count": self.equality_count,
            "inequality_count": self.inequality_count,
            "ibu_boundary_type": self.ibu_boundary_type,
            "ibu_boundary_type_name": {0: "INNER_PT", 1: "INNER_AND_OUTER_PT"}[
                self.ibu_boundary_type
            ],
            "manifold_boundary_type": self.manifold_boundary_type,
            "manifold_boundary_type_name": {
                0: "EQU_ONLY",
                1: "FULL_RANK",
                2: "HALF_BALL",
            }[self.manifold_boundary_type],
            "variable_names": list(self.variable_names),
            "total_box_count": len(self.boxes),
            "inner_box_count": len(self.inner_indices),
            "ibu_boundary_box_count": len(self.ibu_boundary_indices),
            "validated_solution_box_count": self.solution_box_count,
            "manifold_boundary_box_count": len(self.manifold_boundaries),
            "unknown_box_count": self.unknown_box_count,
            "pending_box_count": self.pending_box_count,
            "search_status": self.search_status,
            "search_complete": self.search_complete,
            "solver_time_seconds": self.solver_time_seconds,
            "cell_count": self.cell_count,
            "file_sha256": self.file_sha256,
            "component_connectivity_certified": False,
        }


@dataclass(frozen=True, slots=True)
class IbexRunResult:
    command: tuple[str, ...]
    return_code: int
    elapsed_seconds: float
    stdout_sha256: str
    stderr_sha256: str
    input_cov_sha256: str | None
    output_cov_path: str
    export: MinibexExport
    cov: CovSolverSummary

    def to_json_dict(self) -> dict[str, object]:
        return {
            "command": list(self.command),
            "return_code": self.return_code,
            "elapsed_seconds": self.elapsed_seconds,
            "stdout_sha256": self.stdout_sha256,
            "stderr_sha256": self.stderr_sha256,
            "input_cov_sha256": self.input_cov_sha256,
            "output_cov_path": self.output_cov_path,
            "minibex_text_sha256": self.export.text_sha256,
            "cov": self.cov.to_json_dict(),
            "claim_scope": (
                "validated interval solution boxes and whole-domain search status; "
                "component connectivity remains unresolved"
            ),
        }


def export_reduced_minibex(geometry: SpatialFourBarGeometry) -> MinibexExport:
    """Export the exact reduced cut equations over the full periodic box."""

    problem = reduced_global_problem(geometry)
    reduced_indices = tuple(int(value) for value in problem.reduced_coordinate_indices)
    variable_names = tuple(f"q{index}" for index in reduced_indices)
    variable_by_full_index = dict(zip(reduced_indices, variable_names, strict=True))
    slices = coordinate_slices(geometry)
    cut_joint = (
        problem.spherical_joint
        if hasattr(problem, "spherical_joint")
        else geometry.joints[problem.universal_joint_index]
    )
    transitions = {
        joint.joint_id: _joint_transitions(
            joint,
            slices[index],
            variable_by_full_index,
        )
        for index, joint in enumerate(geometry.joints)
    }
    poses: dict[str, Matrix] = {geometry.ground_body_id: _identity()}
    while len(poses) < 4:
        changed = False
        for joint in geometry.joints:
            if joint.joint_id == cut_joint.joint_id:
                continue
            forward, reverse = transitions[joint.joint_id]
            if joint.body_a in poses and joint.body_b not in poses:
                poses[joint.body_b] = _matmul(poses[joint.body_a], forward)
                changed = True
            elif joint.body_b in poses and joint.body_a not in poses:
                poses[joint.body_a] = _matmul(poses[joint.body_b], reverse)
                changed = True
        if not changed:
            raise ValueError("cut joint did not leave a symbolic reconstruction tree")
    world_a = _matmul(poses[cut_joint.body_a], _constant_transform(cut_joint.attachment_a))
    world_b = _matmul(poses[cut_joint.body_b], _constant_transform(cut_joint.attachment_b))
    constraints = tuple(_sub(world_b[row][3], world_a[row][3]) for row in range(3))
    if cut_joint.kind is JointKind.U:
        compatibility = "0"
        for row in range(3):
            compatibility = _add(
                compatibility,
                _mul(world_a[row][0], world_b[row][1]),
            )
        constraints = (*constraints, compatibility)
    expected = problem.constraint_dimension
    if len(constraints) != expected:
        raise AssertionError(f"expected {expected} reduced equations, got {len(constraints)}")
    pi = _constant(math.pi)
    lines = [
        f"// SF4 reduced equations for {geometry.geometry_id}",
        f"// geometry_sha256={geometry.geometry_sha256}",
        f"// cut_joint_id={cut_joint.joint_id}",
        "Variables",
    ]
    lines.extend(f"  {name} in [-{pi},{pi}];" for name in variable_names)
    lines.append("Constraints")
    lines.extend(f"  {expression}=0;" for expression in constraints)
    lines.append("end")
    text = "\n".join(lines) + "\n"
    return MinibexExport(
        geometry_sha256=geometry.geometry_sha256,
        intrinsic_sha256=geometry.intrinsic_sha256,
        problem_id=problem.problem_id,
        cut_joint_id=cut_joint.joint_id,
        variable_names=variable_names,
        full_coordinate_indices=reduced_indices,
        constraint_expressions=constraints,
        text=text,
        text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )


def run_ibexsolve(
    export: MinibexExport,
    work_dir: Path,
    *,
    ibexsolve: Path = DEFAULT_IBEXSOLVE,
    eps_min: float = 0.5,
    eps_max: float = 0.5,
    timeout_seconds: float = 20.0,
    random_seed: int = 20261208,
    input_cov: Path | None = None,
) -> IbexRunResult:
    """Run the pinned solver and parse a new, optionally resumed, COV artifact."""

    if not ibexsolve.is_file() or not os.access(ibexsolve, os.X_OK):
        raise FileNotFoundError(f"ibexsolve is unavailable or not executable: {ibexsolve}")
    for name, value in (("eps_min", eps_min), ("eps_max", eps_max), ("timeout", timeout_seconds)):
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(f"{name} must be finite and positive")
    work_dir.mkdir(parents=True, exist_ok=True)
    source = work_dir / f"{export.problem_id}.mbx"
    input_cov_sha256: str | None = None
    if input_cov is None:
        cov_path = work_dir / f"{export.problem_id}.cov"
    else:
        resolved_input = input_cov.resolve()
        if not resolved_input.is_file():
            raise FileNotFoundError(f"Ibex input COV is absent: {resolved_input}")
        input_summary = parse_cov_solver_data(resolved_input)
        if input_summary.variable_names != export.variable_names:
            raise ValueError("input COV variable identity does not match the Minibex export")
        if input_summary.dimension != len(export.variable_names):
            raise ValueError("input COV dimension does not match the Minibex export")
        input_cov_sha256 = input_summary.file_sha256
        cov_path = work_dir / f"{export.problem_id}-from-{input_cov_sha256[:12]}.cov"
    if cov_path.exists():
        raise FileExistsError(f"refusing to overwrite an existing COV artifact: {cov_path}")
    if source.exists():
        if source.read_text(encoding="utf-8") != export.text:
            raise FileExistsError(f"refusing to replace a differing Minibex source: {source}")
    else:
        source.write_text(export.text, encoding="utf-8")
    options = [
        str(ibexsolve),
        "--boundary=full-rank",
        f"--eps-min={eps_min:.17g}",
        f"--eps-max={eps_max:.17g}",
        f"--timeout={timeout_seconds:.17g}",
        f"--random-seed={random_seed}",
        f"--output={cov_path}",
    ]
    if input_cov is not None:
        options.append(f"--input={input_cov.resolve()}")
    options.append(str(source))
    command = tuple(options)
    started = time.perf_counter()
    completed = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=False,
        timeout=timeout_seconds + 15.0,
    )
    elapsed = time.perf_counter() - started
    if not cov_path.is_file():
        raise RuntimeError(
            f"ibexsolve did not produce a COV artifact (exit {completed.returncode})"
        )
    cov = parse_cov_solver_data(cov_path)
    if cov.variable_names != export.variable_names:
        raise ValueError("COV variable identity does not match the Minibex export")
    if cov.dimension != len(export.variable_names):
        raise ValueError("COV dimension does not match the Minibex export")
    return IbexRunResult(
        command=command,
        return_code=completed.returncode,
        elapsed_seconds=elapsed,
        stdout_sha256=hashlib.sha256(completed.stdout).hexdigest(),
        stderr_sha256=hashlib.sha256(completed.stderr).hexdigest(),
        input_cov_sha256=input_cov_sha256,
        output_cov_path=str(cov_path),
        export=export,
        cov=cov,
    )


def parse_cov_solver_data(path: Path) -> CovSolverSummary:
    """Parse the documented native little-endian COV level-5 format."""

    data = path.read_bytes()
    reader = _CovReader(data)
    if reader.read_bytes(len(COV_SIGNATURE)) != COV_SIGNATURE:
        raise ValueError("invalid COV signature")
    level = reader.read_u32()
    if level != 5:
        raise ValueError(f"expected CovSolverData format level 5, got {level}")
    format_ids = tuple(reader.read_u32() for _ in range(level + 1))
    versions = tuple(reader.read_u32() for _ in range(level + 1))
    if format_ids != COV_SOLVER_FORMAT_IDS or versions != COV_SOLVER_FORMAT_VERSIONS:
        raise ValueError(
            "unsupported CovSolverData identity: "
            f"ids={format_ids}, versions={versions}"
        )
    dimension = reader.read_u32()
    if dimension == 0:
        raise ValueError("COV dimension must be positive")
    total_boxes = reader.read_u32()
    boxes = tuple(reader.read_box(dimension) for _ in range(total_boxes))
    inner_indices = tuple(reader.read_u32() for _ in range(reader.read_u32()))
    ibu_boundary_type = reader.read_u32()
    if ibu_boundary_type not in (0, 1):
        raise ValueError(f"unsupported CovIBUList boundary type {ibu_boundary_type}")
    ibu_boundary_indices = tuple(reader.read_u32() for _ in range(reader.read_u32()))
    equality_count = reader.read_u32()
    inequality_count = reader.read_u32()
    if equality_count > dimension:
        raise ValueError("COV equality count exceeds its dimension")
    manifold_boundary_type = reader.read_u32()
    if manifold_boundary_type not in (0, 1, 2):
        raise ValueError(
            f"unsupported CovManifold boundary type {manifold_boundary_type}"
        )
    parameter_count = max(0, dimension - equality_count) if equality_count > 0 else 0
    solutions: list[CovSolution] = []
    if equality_count > 0:
        for _ in range(reader.read_u32()):
            box_index = reader.read_u32()
            parameters = tuple(reader.read_u32() for _ in range(parameter_count))
            unicity = reader.read_box(dimension)
            solutions.append(CovSolution(box_index, parameters, unicity))
    manifold_boundaries: list[CovManifoldBoundary] = []
    for _ in range(reader.read_u32()):
        box_index = reader.read_u32()
        parameters = tuple(reader.read_u32() for _ in range(parameter_count))
        manifold_boundaries.append(CovManifoldBoundary(box_index, parameters))
    names = tuple(reader.read_cstring() for _ in range(dimension))
    search_status = reader.read_u32()
    if search_status not in range(6):
        raise ValueError(f"invalid COV solver status {search_status}")
    solver_time = reader.read_f64()
    cells = reader.read_u32()
    pending = tuple(reader.read_u32() for _ in range(reader.read_u32()))
    if not reader.at_end:
        raise ValueError(f"unexpected trailing COV bytes: {reader.remaining}")
    _validate_indices("inner", inner_indices, total_boxes)
    _validate_indices("IBU boundary", ibu_boundary_indices, total_boxes)
    _validate_indices("solution", tuple(item.box_index for item in solutions), total_boxes)
    _validate_indices(
        "manifold boundary",
        tuple(item.box_index for item in manifold_boundaries),
        total_boxes,
    )
    _validate_indices("pending", pending, total_boxes)
    for label, items in (
        ("solution", solutions),
        ("manifold boundary", manifold_boundaries),
    ):
        for item in items:
            if len(set(item.parameter_indices)) != len(item.parameter_indices) or any(
                index >= dimension for index in item.parameter_indices
            ):
                raise ValueError(f"COV {label} parameter indices are invalid")
    inner_set = set(inner_indices)
    ibu_boundary_set = set(ibu_boundary_indices)
    solution_set = {item.box_index for item in solutions}
    manifold_boundary_set = {item.box_index for item in manifold_boundaries}
    if inner_set & ibu_boundary_set:
        raise ValueError("COV inner and IBU-boundary indices overlap")
    if equality_count > 0 and inner_set:
        raise ValueError("COV equality problems cannot retain inner boxes")
    if equality_count > 0 and not solution_set <= ibu_boundary_set:
        raise ValueError("COV equality solutions are not IBU-boundary boxes")
    ibu_unknown_set = set(range(total_boxes)) - inner_set - ibu_boundary_set
    expected_manifold_parent = (
        ibu_boundary_set if manifold_boundary_type == 2 else ibu_unknown_set
    )
    if not manifold_boundary_set <= expected_manifold_parent:
        raise ValueError("COV manifold-boundary parent classification is invalid")
    if solution_set & manifold_boundary_set:
        raise ValueError("COV solution and manifold-boundary indices overlap")
    known_solution_set = solution_set if equality_count > 0 else inner_set
    manifold_unknown_set = (
        set(range(total_boxes)) - known_solution_set - manifold_boundary_set
    )
    if not set(pending) <= manifold_unknown_set:
        raise ValueError("COV pending boxes are not manifold-unknown boxes")
    unknown = tuple(sorted(manifold_unknown_set - set(pending)))
    if search_status in (0, 1) and (unknown or pending):
        raise ValueError("complete COV status retains unknown or pending boxes")
    return CovSolverSummary(
        format_level=level,
        format_ids=format_ids,
        format_versions=versions,
        dimension=dimension,
        equality_count=equality_count,
        inequality_count=inequality_count,
        ibu_boundary_type=ibu_boundary_type,
        manifold_boundary_type=manifold_boundary_type,
        variable_names=names,
        boxes=boxes,
        inner_indices=inner_indices,
        ibu_boundary_indices=ibu_boundary_indices,
        solutions=tuple(solutions),
        manifold_boundaries=tuple(manifold_boundaries),
        search_status=search_status,
        solver_time_seconds=solver_time,
        cell_count=cells,
        pending_indices=pending,
        unknown_indices=unknown,
        file_sha256=hashlib.sha256(data).hexdigest(),
    )


def _validate_indices(label: str, indices: tuple[int, ...], box_count: int) -> None:
    if tuple(sorted(indices)) != indices or len(set(indices)) != len(indices):
        raise ValueError(f"COV {label} indices are not strictly increasing")
    if any(index >= box_count for index in indices):
        raise ValueError(f"COV {label} index is outside the box list")


class _CovReader:
    def __init__(self, data: bytes) -> None:
        self.data = data
        self.offset = 0

    @property
    def remaining(self) -> int:
        return len(self.data) - self.offset

    @property
    def at_end(self) -> bool:
        return self.offset == len(self.data)

    def read_bytes(self, count: int) -> bytes:
        if count < 0 or self.offset + count > len(self.data):
            raise ValueError("truncated COV artifact")
        value = self.data[self.offset : self.offset + count]
        self.offset += count
        return value

    def read_u32(self) -> int:
        return int(struct.unpack("<I", self.read_bytes(4))[0])

    def read_f64(self) -> float:
        value = float(struct.unpack("<d", self.read_bytes(8))[0])
        if not math.isfinite(value):
            raise ValueError("COV contains a non-finite real value")
        return value

    def read_box(self, dimension: int) -> Box:
        result = tuple((self.read_f64(), self.read_f64()) for _ in range(dimension))
        if any(lower > upper for lower, upper in result):
            raise ValueError("COV box has a reversed bound")
        return result

    def read_cstring(self) -> str:
        end = self.data.find(b"\x00", self.offset)
        if end < 0:
            raise ValueError("unterminated COV string")
        raw = self.data[self.offset : end]
        self.offset = end + 1
        return raw.decode("utf-8")


def _joint_transitions(
    joint: JointSpec,
    coordinate_slice: slice,
    variable_by_full_index: dict[int, str],
) -> tuple[Matrix, Matrix]:
    coordinates = tuple(
        variable_by_full_index.get(index, "0")
        for index in range(coordinate_slice.start, coordinate_slice.stop)
    )
    motion = _motion_transform(joint.kind, coordinates)
    attachment_a = _constant_transform(joint.attachment_a)
    attachment_a_inverse = _constant_inverse(joint.attachment_a)
    attachment_b = _constant_transform(joint.attachment_b)
    attachment_b_inverse = _constant_inverse(joint.attachment_b)
    forward = _matmul(_matmul(attachment_a, motion), attachment_b_inverse)
    reverse = _matmul(
        _matmul(attachment_b, _rigid_inverse(motion)),
        attachment_a_inverse,
    )
    return forward, reverse


def _motion_transform(kind: JointKind, coordinates: Sequence[str]) -> Matrix:
    if kind is JointKind.R:
        rotation = _rotation_z(coordinates[0])
    elif kind is JointKind.U:
        rotation = _matmul(_rotation_x(coordinates[0]), _rotation_y(coordinates[1]))
    else:
        rotation = _matmul(
            _matmul(_rotation_x(coordinates[0]), _rotation_y(coordinates[1])),
            _rotation_z(coordinates[2]),
        )
    return rotation


def _rotation_x(angle: str) -> Matrix:
    cosine, sine = _cos(angle), _sin(angle)
    return (
        ("1", "0", "0", "0"),
        ("0", cosine, _neg(sine), "0"),
        ("0", sine, cosine, "0"),
        ("0", "0", "0", "1"),
    )


def _rotation_y(angle: str) -> Matrix:
    cosine, sine = _cos(angle), _sin(angle)
    return (
        (cosine, "0", sine, "0"),
        ("0", "1", "0", "0"),
        (_neg(sine), "0", cosine, "0"),
        ("0", "0", "0", "1"),
    )


def _rotation_z(angle: str) -> Matrix:
    cosine, sine = _cos(angle), _sin(angle)
    return (
        (cosine, _neg(sine), "0", "0"),
        (sine, cosine, "0", "0"),
        ("0", "0", "1", "0"),
        ("0", "0", "0", "1"),
    )


def _constant_transform(transform: RigidTransform) -> Matrix:
    return (
        (
            _constant(transform.rotation[0][0]),
            _constant(transform.rotation[0][1]),
            _constant(transform.rotation[0][2]),
            _constant(transform.translation[0]),
        ),
        (
            _constant(transform.rotation[1][0]),
            _constant(transform.rotation[1][1]),
            _constant(transform.rotation[1][2]),
            _constant(transform.translation[1]),
        ),
        (
            _constant(transform.rotation[2][0]),
            _constant(transform.rotation[2][1]),
            _constant(transform.rotation[2][2]),
            _constant(transform.translation[2]),
        ),
        ("0", "0", "0", "1"),
    )


def _constant_inverse(transform: RigidTransform) -> Matrix:
    matrix = np.eye(4, dtype=float)
    matrix[:3, :3] = np.asarray(transform.rotation, dtype=float)
    matrix[:3, 3] = np.asarray(transform.translation, dtype=float)
    inverse = np.linalg.inv(matrix)
    rows = [
        tuple(_constant(float(inverse[row, column])) for column in range(4))
        for row in range(4)
    ]
    return (
        (rows[0][0], rows[0][1], rows[0][2], rows[0][3]),
        (rows[1][0], rows[1][1], rows[1][2], rows[1][3]),
        (rows[2][0], rows[2][1], rows[2][2], rows[2][3]),
        (rows[3][0], rows[3][1], rows[3][2], rows[3][3]),
    )


def _identity() -> Matrix:
    return (
        ("1", "0", "0", "0"),
        ("0", "1", "0", "0"),
        ("0", "0", "1", "0"),
        ("0", "0", "0", "1"),
    )


def _matmul(left: Matrix, right: Matrix) -> Matrix:
    rows: list[tuple[str, str, str, str]] = []
    for row in range(4):
        values: list[str] = []
        for column in range(4):
            value = "0"
            for index in range(4):
                value = _add(value, _mul(left[row][index], right[index][column]))
            values.append(value)
        rows.append((values[0], values[1], values[2], values[3]))
    return (rows[0], rows[1], rows[2], rows[3])


def _rigid_inverse(matrix: Matrix) -> Matrix:
    rows: list[tuple[str, str, str, str]] = []
    for row in range(3):
        translation = "0"
        for index in range(3):
            translation = _add(translation, _mul(matrix[index][row], matrix[index][3]))
        rows.append(
            (
                matrix[0][row],
                matrix[1][row],
                matrix[2][row],
                _neg(translation),
            )
        )
    return (rows[0], rows[1], rows[2], ("0", "0", "0", "1"))


def _constant(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError("Minibex constants must be finite")
    if value == 0.0:
        return "0"
    if value == 1.0:
        return "1"
    if value == -1.0:
        return "-1"
    return f"{value:.17g}"


def _sin(value: str) -> str:
    return "0" if value == "0" else f"sin({value})"


def _cos(value: str) -> str:
    return "1" if value == "0" else f"cos({value})"


def _neg(value: str) -> str:
    if value == "0":
        return "0"
    if value.startswith("-") and not value.startswith("-("):
        return value[1:]
    return f"-({value})"


def _add(left: str, right: str) -> str:
    if left == "0":
        return right
    if right == "0":
        return left
    return f"({left})+({right})"


def _sub(left: str, right: str) -> str:
    return _add(left, _neg(right))


def _mul(left: str, right: str) -> str:
    if left == "0" or right == "0":
        return "0"
    if left == "1":
        return right
    if right == "1":
        return left
    if left == "-1":
        return _neg(right)
    if right == "-1":
        return _neg(left)
    return f"({left})*({right})"


__all__ = [
    "COV_SIGNATURE",
    "DEFAULT_IBEXSOLVE",
    "IBEX_SOURCE_COMMIT",
    "IBEX_VERSION",
    "SOPLEX_VERSION",
    "CovManifoldBoundary",
    "CovSolution",
    "CovSolverSummary",
    "IbexRunResult",
    "MinibexExport",
    "export_reduced_minibex",
    "parse_cov_solver_data",
    "run_ibexsolve",
]
