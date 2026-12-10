"""Immutable body-local geometry records for the standalone SF4 program."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import (
    canonical_json_sha256,
    canonical_json_text,
)

Vec3 = tuple[float, float, float]
Mat3 = tuple[Vec3, Vec3, Vec3]

GEOMETRY_SCHEMA_VERSION = "sf4_body_local_geometry_v1"
MECHANISM_PROVENANCE = "mechanism_explorer_only"
PHYSICAL_SCOPE = "ideal_rigid_joints_without_collision_or_compliance"


class StandaloneJointRole(str, Enum):
    """SF4 roles that deliberately do not claim manipulator provenance."""

    DESIGNATED_OBSERVATION = "standalone_designated_observation"
    PHYSICAL = "standalone_physical"


class CoordinateScope(str, Enum):
    PHYSICAL_ROTATION = "physical_rotation"
    LOCAL_ORIENTATION_CHART = "local_orientation_chart"


class DesignatedAxisName(str, Enum):
    A = "a"
    B = "b"


@dataclass(frozen=True, slots=True)
class RigidTransform:
    """A proper right-handed transform, stored as row-major ``R`` and ``t``."""

    rotation: Mat3
    translation: Vec3

    def __post_init__(self) -> None:
        _validate_vec3(self.translation, field="translation")
        _validate_rotation(self.rotation, field="rotation")

    @classmethod
    def identity(cls) -> RigidTransform:
        return cls(
            rotation=((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
            translation=(0.0, 0.0, 0.0),
        )

    def to_json_dict(self) -> dict[str, object]:
        return {
            "rotation": [list(row) for row in self.rotation],
            "translation": list(self.translation),
        }

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> RigidTransform:
        _expect_keys(payload, {"rotation", "translation"}, path="transform")
        rows = _sequence(payload["rotation"], path="transform.rotation")
        if len(rows) != 3:
            raise ValueError("transform.rotation must contain three rows")
        parsed_rows = tuple(
            _vec3(row, path=f"transform.rotation[{index}]")
            for index, row in enumerate(rows)
        )
        return cls(
            rotation=_mat3(parsed_rows),
            translation=_vec3(payload["translation"], path="transform.translation"),
        )


@dataclass(frozen=True, slots=True)
class AngularInterval:
    lower: float
    upper: float

    def __post_init__(self) -> None:
        if not math.isfinite(self.lower) or not math.isfinite(self.upper):
            raise ValueError("angular interval endpoints must be finite")
        if self.lower >= self.upper:
            raise ValueError("angular interval must have lower < upper")

    def to_json_dict(self) -> dict[str, float]:
        return {"lower": self.lower, "upper": self.upper}

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> AngularInterval:
        _expect_keys(payload, {"lower", "upper"}, path="angular_interval")
        return cls(
            lower=_number(payload["lower"], path="angular_interval.lower"),
            upper=_number(payload["upper"], path="angular_interval.upper"),
        )


@dataclass(frozen=True, slots=True)
class CoordinateSpec:
    name: str
    local_axis_index: int
    periodic: bool
    period: float
    scope: CoordinateScope
    physical_limit: AngularInterval | None = None

    def __post_init__(self) -> None:
        _require_nonempty(self.name, field="coordinate name")
        if self.local_axis_index not in (0, 1, 2):
            raise ValueError("local_axis_index must be 0, 1 or 2")
        if not math.isfinite(self.period) or self.period <= 0.0:
            raise ValueError("coordinate period must be finite and positive")
        if self.periodic and self.period != math.tau:
            raise ValueError("an SF4 periodic coordinate requires a full-turn (2*pi) period")
        if not self.periodic and self.physical_limit is None:
            raise ValueError("a non-periodic coordinate requires a physical limit")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "local_axis_index": self.local_axis_index,
            "periodic": self.periodic,
            "period": self.period,
            "scope": self.scope.value,
            "physical_limit": (
                None if self.physical_limit is None else self.physical_limit.to_json_dict()
            ),
        }

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> CoordinateSpec:
        _expect_keys(
            payload,
            {"name", "local_axis_index", "periodic", "period", "scope", "physical_limit"},
            path="coordinate",
        )
        raw_limit = payload["physical_limit"]
        limit = (
            None
            if raw_limit is None
            else AngularInterval.from_json_dict(
                _mapping(raw_limit, path="coordinate.physical_limit")
            )
        )
        return cls(
            name=_string(payload["name"], path="coordinate.name"),
            local_axis_index=_integer(
                payload["local_axis_index"], path="coordinate.local_axis_index"
            ),
            periodic=_boolean(payload["periodic"], path="coordinate.periodic"),
            period=_number(payload["period"], path="coordinate.period"),
            scope=CoordinateScope(_string(payload["scope"], path="coordinate.scope")),
            physical_limit=limit,
        )


@dataclass(frozen=True, slots=True)
class BodySpec:
    body_id: str
    name: str
    coincident_attachments_declared: bool = False

    def __post_init__(self) -> None:
        _require_nonempty(self.body_id, field="body_id")
        _require_nonempty(self.name, field="body name")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "body_id": self.body_id,
            "name": self.name,
            "coincident_attachments_declared": self.coincident_attachments_declared,
        }

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> BodySpec:
        _expect_keys(
            payload,
            {"body_id", "name", "coincident_attachments_declared"},
            path="body",
        )
        return cls(
            body_id=_string(payload["body_id"], path="body.body_id"),
            name=_string(payload["name"], path="body.name"),
            coincident_attachments_declared=_boolean(
                payload["coincident_attachments_declared"],
                path="body.coincident_attachments_declared",
            ),
        )


@dataclass(frozen=True, slots=True)
class JointSpec:
    joint_id: str
    name: str
    kind: JointKind
    body_a: str
    body_b: str
    attachment_a: RigidTransform
    attachment_b: RigidTransform
    coordinates: tuple[CoordinateSpec, ...]
    standalone_role: StandaloneJointRole
    registry_correspondence: str | None

    def __post_init__(self) -> None:
        _require_nonempty(self.joint_id, field="joint_id")
        _require_nonempty(self.name, field="joint name")
        _require_nonempty(self.body_a, field="body_a")
        _require_nonempty(self.body_b, field="body_b")
        if self.body_a == self.body_b:
            raise ValueError("a joint must connect two distinct bodies")
        expected_count = {JointKind.R: 1, JointKind.U: 2, JointKind.S: 3}[self.kind]
        if len(self.coordinates) != expected_count:
            raise ValueError(
                f"{self.kind.value} joint requires {expected_count} coordinates, "
                f"got {len(self.coordinates)}"
            )
        expected_axes = {
            JointKind.R: (2,),
            JointKind.U: (0, 1),
            JointKind.S: (0, 1, 2),
        }[self.kind]
        actual_axes = tuple(coordinate.local_axis_index for coordinate in self.coordinates)
        if actual_axes != expected_axes:
            raise ValueError(
                f"{self.kind.value} joint coordinate axes must be {expected_axes}, got {actual_axes}"
            )
        names = tuple(coordinate.name for coordinate in self.coordinates)
        if len(set(names)) != len(names):
            raise ValueError(f"joint {self.joint_id} has duplicate coordinate names")
        if self.registry_correspondence is not None:
            _require_nonempty(self.registry_correspondence, field="registry_correspondence")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "joint_id": self.joint_id,
            "name": self.name,
            "kind": self.kind.value,
            "body_a": self.body_a,
            "body_b": self.body_b,
            "attachment_a": self.attachment_a.to_json_dict(),
            "attachment_b": self.attachment_b.to_json_dict(),
            "coordinates": [coordinate.to_json_dict() for coordinate in self.coordinates],
            "standalone_role": self.standalone_role.value,
            "registry_correspondence": self.registry_correspondence,
        }

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> JointSpec:
        _expect_keys(
            payload,
            {
                "joint_id",
                "name",
                "kind",
                "body_a",
                "body_b",
                "attachment_a",
                "attachment_b",
                "coordinates",
                "standalone_role",
                "registry_correspondence",
            },
            path="joint",
        )
        raw_correspondence = payload["registry_correspondence"]
        if raw_correspondence is not None and not isinstance(raw_correspondence, str):
            raise TypeError("joint.registry_correspondence must be a string or null")
        return cls(
            joint_id=_string(payload["joint_id"], path="joint.joint_id"),
            name=_string(payload["name"], path="joint.name"),
            kind=JointKind(_string(payload["kind"], path="joint.kind")),
            body_a=_string(payload["body_a"], path="joint.body_a"),
            body_b=_string(payload["body_b"], path="joint.body_b"),
            attachment_a=RigidTransform.from_json_dict(
                _mapping(payload["attachment_a"], path="joint.attachment_a")
            ),
            attachment_b=RigidTransform.from_json_dict(
                _mapping(payload["attachment_b"], path="joint.attachment_b")
            ),
            coordinates=tuple(
                CoordinateSpec.from_json_dict(_mapping(item, path="joint.coordinates[]"))
                for item in _sequence(payload["coordinates"], path="joint.coordinates")
            ),
            standalone_role=StandaloneJointRole(
                _string(payload["standalone_role"], path="joint.standalone_role")
            ),
            registry_correspondence=raw_correspondence,
        )


@dataclass(frozen=True, slots=True)
class DesignatedAxisSpec:
    axis: DesignatedAxisName
    joint_id: str
    coordinate_name: str
    local_axis_index: int
    sign: int

    def __post_init__(self) -> None:
        _require_nonempty(self.joint_id, field="designated axis joint_id")
        _require_nonempty(self.coordinate_name, field="designated axis coordinate_name")
        if self.local_axis_index not in (0, 1):
            raise ValueError("a designated U axis index must be 0 or 1")
        if self.sign not in (-1, 1):
            raise ValueError("designated axis sign must be -1 or +1")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "axis": self.axis.value,
            "joint_id": self.joint_id,
            "coordinate_name": self.coordinate_name,
            "local_axis_index": self.local_axis_index,
            "sign": self.sign,
        }

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> DesignatedAxisSpec:
        _expect_keys(
            payload,
            {"axis", "joint_id", "coordinate_name", "local_axis_index", "sign"},
            path="designated_axis",
        )
        return cls(
            axis=DesignatedAxisName(_string(payload["axis"], path="designated_axis.axis")),
            joint_id=_string(payload["joint_id"], path="designated_axis.joint_id"),
            coordinate_name=_string(
                payload["coordinate_name"], path="designated_axis.coordinate_name"
            ),
            local_axis_index=_integer(
                payload["local_axis_index"], path="designated_axis.local_axis_index"
            ),
            sign=_integer(payload["sign"], path="designated_axis.sign"),
        )


@dataclass(frozen=True, slots=True)
class SpatialFourBarGeometry:
    """A strict unassembled four-body loop with body-local attachments."""

    geometry_id: str
    family: OrderedFamily
    bodies: tuple[BodySpec, BodySpec, BodySpec, BodySpec]
    joints: tuple[JointSpec, JointSpec, JointSpec, JointSpec]
    ground_body_id: str
    designated_joint_id: str
    designated_axes: tuple[DesignatedAxisSpec, DesignatedAxisSpec]
    reference_length: float
    length_unit: str = "normalized_length"
    angle_unit: str = "radian"
    physical_scope: str = PHYSICAL_SCOPE
    provenance: str = MECHANISM_PROVENANCE
    accepted_for_reconstruction: bool = False
    schema_version: str = GEOMETRY_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_nonempty(self.geometry_id, field="geometry_id")
        _require_nonempty(self.length_unit, field="length_unit")
        if self.angle_unit != "radian":
            raise ValueError("SF4 angle_unit must be 'radian'")
        if self.physical_scope != PHYSICAL_SCOPE:
            raise ValueError(f"physical_scope must be {PHYSICAL_SCOPE!r}")
        if self.provenance != MECHANISM_PROVENANCE:
            raise ValueError("SF4 geometry must retain mechanism_explorer_only provenance")
        if self.accepted_for_reconstruction:
            raise ValueError("SF4 geometry cannot be accepted for reconstruction")
        if self.schema_version != GEOMETRY_SCHEMA_VERSION:
            raise ValueError(f"unsupported geometry schema: {self.schema_version}")
        if not math.isfinite(self.reference_length) or self.reference_length <= 0.0:
            raise ValueError("reference_length must be finite and positive")

        body_ids = tuple(body.body_id for body in self.bodies)
        joint_ids = tuple(joint.joint_id for joint in self.joints)
        if len(set(body_ids)) != 4:
            raise ValueError("four body_id values must be unique")
        if len(set(joint_ids)) != 4:
            raise ValueError("four joint_id values must be unique")
        if self.ground_body_id not in body_ids:
            raise ValueError("ground_body_id must identify an actual body")
        if self.designated_joint_id not in joint_ids:
            raise ValueError("designated_joint_id must identify an actual joint")

        expected_kinds = tuple(JointKind(letter) for letter in self.family.value)
        actual_kinds = tuple(joint.kind for joint in self.joints)
        if actual_kinds != expected_kinds:
            raise ValueError(
                f"family/joint mismatch: expected {expected_kinds}, got {actual_kinds}"
            )
        designated = self.joint(self.designated_joint_id)
        if designated is not self.joints[0] or designated.kind is not JointKind.U:
            raise ValueError("the first U joint must be the designated observation joint")
        if designated.standalone_role is not StandaloneJointRole.DESIGNATED_OBSERVATION:
            raise ValueError("designated joint must have the standalone observation role")
        if any(
            joint.standalone_role is not StandaloneJointRole.PHYSICAL for joint in self.joints[1:]
        ):
            raise ValueError("non-designated joints must have standalone physical roles")

        incident: dict[str, list[RigidTransform]] = {body_id: [] for body_id in body_ids}
        graph_neighbors: dict[str, set[str]] = {body_id: set() for body_id in body_ids}
        coordinate_names: list[str] = []
        for joint in self.joints:
            if joint.body_a not in incident or joint.body_b not in incident:
                raise ValueError(f"joint {joint.joint_id} references an unknown body")
            incident[joint.body_a].append(joint.attachment_a)
            incident[joint.body_b].append(joint.attachment_b)
            graph_neighbors[joint.body_a].add(joint.body_b)
            graph_neighbors[joint.body_b].add(joint.body_a)
            coordinate_names.extend(coordinate.name for coordinate in joint.coordinates)
        if any(len(items) != 2 for items in incident.values()):
            raise ValueError("each rigid body must be incident to exactly two joints")
        if any(len(neighbors) != 2 for neighbors in graph_neighbors.values()):
            raise ValueError("body/joint incidence must form a simple four-cycle")
        if len(_reachable_bodies(body_ids[0], graph_neighbors)) != 4:
            raise ValueError("body/joint incidence graph must be connected")
        # Fast closure multiplies A_i M_i(q_i) B_i^-1 in this stored order.
        # An undirected four-cycle is insufficient: each transition must end
        # in the body frame in which the next transition starts.  Reject
        # inconsistent traversal instead of silently changing joint signs,
        # U-axis order, or the designated observation coordinates.
        for index, joint in enumerate(self.joints):
            next_joint = self.joints[(index + 1) % 4]
            if joint.body_b != next_joint.body_a:
                raise ValueError(
                    "ordered joints must form a directed four-cycle: "
                    f"{joint.joint_id}.body_b={joint.body_b!r} does not match "
                    f"{next_joint.joint_id}.body_a={next_joint.body_a!r}"
                )
        if len(set(coordinate_names)) != len(coordinate_names):
            raise ValueError("coordinate names must be globally unique")
        if len(coordinate_names) != 7:
            raise ValueError(f"SF4 geometry requires seven coordinates, got {len(coordinate_names)}")

        lengths: list[float] = []
        for body in self.bodies:
            attachments = incident[body.body_id]
            length = _distance(attachments[0].translation, attachments[1].translation)
            if length <= 1e-12 and not body.coincident_attachments_declared:
                raise ValueError(
                    f"body {body.body_id} has coincident attachments without a declaration"
                )
            lengths.append(length)
        expected_reference = sum(lengths) / 4.0
        tolerance = 1e-10 * max(1.0, expected_reference, self.reference_length)
        if abs(expected_reference - self.reference_length) > tolerance:
            raise ValueError(
                "reference_length must equal the mean body attachment separation "
                f"({expected_reference:.17g})"
            )

        if tuple(axis.axis for axis in self.designated_axes) != (
            DesignatedAxisName.A,
            DesignatedAxisName.B,
        ):
            raise ValueError("designated axes must be ordered (a, b)")
        for axis in self.designated_axes:
            if axis.joint_id != self.designated_joint_id:
                raise ValueError("both designated axes must reference the designated joint")
            coordinate = designated.coordinates[axis.local_axis_index]
            if coordinate.name != axis.coordinate_name:
                raise ValueError("designated axis coordinate mapping is inconsistent")

    def joint(self, joint_id: str) -> JointSpec:
        for joint in self.joints:
            if joint.joint_id == joint_id:
                return joint
        raise KeyError(joint_id)

    @property
    def coordinate_names(self) -> tuple[str, ...]:
        return tuple(
            coordinate.name for joint in self.joints for coordinate in joint.coordinates
        )

    @property
    def body_attachment_lengths(self) -> tuple[float, float, float, float]:
        by_body: dict[str, list[Vec3]] = {body.body_id: [] for body in self.bodies}
        for joint in self.joints:
            by_body[joint.body_a].append(joint.attachment_a.translation)
            by_body[joint.body_b].append(joint.attachment_b.translation)
        values = tuple(
            _distance(by_body[body.body_id][0], by_body[body.body_id][1])
            for body in self.bodies
        )
        return (values[0], values[1], values[2], values[3])

    def designated_readouts(self, coordinates: Sequence[float]) -> dict[str, float]:
        if len(coordinates) != 7:
            raise ValueError(f"expected seven coordinates, got {len(coordinates)}")
        index_by_name = {name: index for index, name in enumerate(self.coordinate_names)}
        return {
            axis.axis.value: axis.sign * float(coordinates[index_by_name[axis.coordinate_name]])
            for axis in self.designated_axes
        }

    def regrounded(self, ground_body_id: str) -> SpatialFourBarGeometry:
        return replace(self, ground_body_id=ground_body_id)

    def scaled(self, factor: float) -> SpatialFourBarGeometry:
        if not math.isfinite(factor) or factor <= 0.0:
            raise ValueError("scale factor must be finite and positive")

        def scaled_transform(transform: RigidTransform) -> RigidTransform:
            x, y, z = transform.translation
            return replace(
                transform,
                translation=(factor * x, factor * y, factor * z),
            )

        joints = tuple(
            replace(
                joint,
                attachment_a=scaled_transform(joint.attachment_a),
                attachment_b=scaled_transform(joint.attachment_b),
            )
            for joint in self.joints
        )
        return replace(
            self,
            joints=(joints[0], joints[1], joints[2], joints[3]),
            reference_length=factor * self.reference_length,
        )

    def to_json_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "geometry_id": self.geometry_id,
            "family": self.family.value,
            "bodies": [body.to_json_dict() for body in self.bodies],
            "joints": [joint.to_json_dict() for joint in self.joints],
            "ground_body_id": self.ground_body_id,
            "designated_joint_id": self.designated_joint_id,
            "designated_axes": [axis.to_json_dict() for axis in self.designated_axes],
            "reference_length": self.reference_length,
            "length_unit": self.length_unit,
            "angle_unit": self.angle_unit,
            "physical_scope": self.physical_scope,
            "provenance": self.provenance,
            "accepted_for_reconstruction": self.accepted_for_reconstruction,
        }

    def canonical_json(self) -> str:
        return canonical_json_text(self.to_json_dict())

    @property
    def geometry_sha256(self) -> str:
        return canonical_json_sha256(self.to_json_dict())

    def intrinsic_payload(self) -> dict[str, object]:
        """Return scale-normalized identity while retaining order, roles and ground."""

        normalized = self.scaled(1.0 / self.reference_length).to_json_dict()
        normalized["geometry_id"] = "<intrinsic>"
        normalized["reference_length"] = 1.0
        normalized["length_unit"] = "reference_length"
        quantized = _quantize_identity(normalized)
        if not isinstance(quantized, dict):
            raise TypeError("intrinsic geometry payload must remain an object")
        return quantized

    @property
    def intrinsic_sha256(self) -> str:
        return canonical_json_sha256(self.intrinsic_payload())

    @classmethod
    def from_json_dict(cls, payload: Mapping[str, object]) -> SpatialFourBarGeometry:
        _expect_keys(
            payload,
            {
                "schema_version",
                "geometry_id",
                "family",
                "bodies",
                "joints",
                "ground_body_id",
                "designated_joint_id",
                "designated_axes",
                "reference_length",
                "length_unit",
                "angle_unit",
                "physical_scope",
                "provenance",
                "accepted_for_reconstruction",
            },
            path="geometry",
        )
        bodies = tuple(
            BodySpec.from_json_dict(_mapping(item, path="geometry.bodies[]"))
            for item in _sequence(payload["bodies"], path="geometry.bodies")
        )
        joints = tuple(
            JointSpec.from_json_dict(_mapping(item, path="geometry.joints[]"))
            for item in _sequence(payload["joints"], path="geometry.joints")
        )
        axes = tuple(
            DesignatedAxisSpec.from_json_dict(
                _mapping(item, path="geometry.designated_axes[]")
            )
            for item in _sequence(payload["designated_axes"], path="geometry.designated_axes")
        )
        if len(bodies) != 4 or len(joints) != 4 or len(axes) != 2:
            raise ValueError("geometry requires four bodies, four joints and two designated axes")
        return cls(
            schema_version=_string(payload["schema_version"], path="geometry.schema_version"),
            geometry_id=_string(payload["geometry_id"], path="geometry.geometry_id"),
            family=OrderedFamily(_string(payload["family"], path="geometry.family")),
            bodies=(bodies[0], bodies[1], bodies[2], bodies[3]),
            joints=(joints[0], joints[1], joints[2], joints[3]),
            ground_body_id=_string(payload["ground_body_id"], path="geometry.ground_body_id"),
            designated_joint_id=_string(
                payload["designated_joint_id"], path="geometry.designated_joint_id"
            ),
            designated_axes=(axes[0], axes[1]),
            reference_length=_number(
                payload["reference_length"], path="geometry.reference_length"
            ),
            length_unit=_string(payload["length_unit"], path="geometry.length_unit"),
            angle_unit=_string(payload["angle_unit"], path="geometry.angle_unit"),
            physical_scope=_string(payload["physical_scope"], path="geometry.physical_scope"),
            provenance=_string(payload["provenance"], path="geometry.provenance"),
            accepted_for_reconstruction=_boolean(
                payload["accepted_for_reconstruction"],
                path="geometry.accepted_for_reconstruction",
            ),
        )


@dataclass(frozen=True, slots=True)
class NumericalSearchBox:
    """A numerical search aid, deliberately separate from physical joint limits."""

    coordinate_names: tuple[str, ...]
    bounds: tuple[AngularInterval, ...]

    def __post_init__(self) -> None:
        if len(self.coordinate_names) != len(self.bounds):
            raise ValueError("search-box coordinate and bound counts must match")
        if len(set(self.coordinate_names)) != len(self.coordinate_names):
            raise ValueError("search-box coordinate names must be unique")

    @classmethod
    def for_geometry(
        cls,
        geometry: SpatialFourBarGeometry,
        *,
        half_width: float = math.pi,
    ) -> NumericalSearchBox:
        if not math.isfinite(half_width) or half_width <= 0.0:
            raise ValueError("half_width must be finite and positive")
        return cls(
            coordinate_names=geometry.coordinate_names,
            bounds=tuple(AngularInterval(-half_width, half_width) for _ in range(7)),
        )

    def to_json_dict(self) -> dict[str, object]:
        return {
            "record_kind": "numerical_search_box_not_physical_domain",
            "coordinate_names": list(self.coordinate_names),
            "bounds": [bound.to_json_dict() for bound in self.bounds],
        }


def _require_nonempty(value: str, *, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must be non-empty")


def _validate_vec3(value: Vec3, *, field: str) -> None:
    if len(value) != 3 or any(not math.isfinite(float(component)) for component in value):
        raise ValueError(f"{field} must contain three finite values")


def _dot(left: Vec3, right: Vec3) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True))


def _determinant(matrix: Mat3) -> float:
    a, b, c = matrix
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def _validate_rotation(rotation: Mat3, *, field: str) -> None:
    if len(rotation) != 3:
        raise ValueError(f"{field} must contain three rows")
    for index, row in enumerate(rotation):
        _validate_vec3(row, field=f"{field}[{index}]")
        if abs(_dot(row, row) - 1.0) > 1e-9:
            raise ValueError(f"{field} row {index} is not unit")
    for first in range(3):
        for second in range(first + 1, 3):
            if abs(_dot(rotation[first], rotation[second])) > 1e-9:
                raise ValueError(f"{field} rows {first}/{second} are not orthogonal")
    if abs(_determinant(rotation) - 1.0) > 1e-9:
        raise ValueError(f"{field} must be a proper right-handed rotation")


def _distance(left: Vec3, right: Vec3) -> float:
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(left, right, strict=True)))


def _reachable_bodies(start: str, graph: Mapping[str, set[str]]) -> set[str]:
    reached: set[str] = set()
    pending = [start]
    while pending:
        body = pending.pop()
        if body in reached:
            continue
        reached.add(body)
        pending.extend(graph[body] - reached)
    return reached


def _expect_keys(payload: Mapping[str, object], expected: set[str], *, path: str) -> None:
    actual = set(payload)
    if actual != expected:
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        raise ValueError(f"{path} keys mismatch; missing={missing}, extra={extra}")


def _mapping(value: object, *, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{path} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise TypeError(f"{path} keys must be strings")
    return value


def _sequence(value: object, *, path: str) -> Sequence[object]:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise TypeError(f"{path} must be an array")
    return value


def _string(value: object, *, path: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{path} must be a string")
    return value


def _boolean(value: object, *, path: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{path} must be a boolean")
    return value


def _number(value: object, *, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{path} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{path} must be finite")
    return result


def _integer(value: object, *, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{path} must be an integer")
    return value


def _vec3(value: object, *, path: str) -> Vec3:
    values = _sequence(value, path=path)
    if len(values) != 3:
        raise ValueError(f"{path} must contain three values")
    return (
        _number(values[0], path=f"{path}[0]"),
        _number(values[1], path=f"{path}[1]"),
        _number(values[2], path=f"{path}[2]"),
    )


def _mat3(rows: tuple[Vec3, ...]) -> Mat3:
    if len(rows) != 3:
        raise ValueError("matrix must contain three rows")
    return (rows[0], rows[1], rows[2])


def _quantize_identity(value: object) -> object:
    """Remove round-off introduced solely by uniform normalization."""

    if isinstance(value, float):
        rounded = round(value, 12)
        return 0.0 if rounded == 0.0 else rounded
    if isinstance(value, list):
        return [_quantize_identity(item) for item in value]
    if isinstance(value, dict):
        return {key: _quantize_identity(item) for key, item in value.items()}
    return value

