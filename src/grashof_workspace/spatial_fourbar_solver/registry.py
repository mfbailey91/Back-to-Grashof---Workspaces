"""Ordered family and coordinate registry for the six standalone SF4 paths."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily

from .models import CoordinateScope, CoordinateSpec, StandaloneJointRole


class SolverClass(str, Enum):
    THREE_U_ONE_R = "three_u_one_r"
    ONE_U_ONE_S_TWO_R = "one_u_one_s_two_r"


@dataclass(frozen=True, slots=True)
class FamilyDefinition:
    family: OrderedFamily
    joint_kinds: tuple[JointKind, JointKind, JointKind, JointKind]
    standalone_roles: tuple[
        StandaloneJointRole,
        StandaloneJointRole,
        StandaloneJointRole,
        StandaloneJointRole,
    ]
    registry_correspondence: tuple[str, str, str, str]
    solver_class: SolverClass

    def __post_init__(self) -> None:
        expected = tuple(JointKind(letter) for letter in self.family.value)
        if self.joint_kinds != expected:
            raise ValueError(f"family {self.family.value} has an inconsistent joint sequence")
        if self.standalone_roles[0] is not StandaloneJointRole.DESIGNATED_OBSERVATION:
            raise ValueError("first joint must be the standalone designated observation joint")
        if any(role is not StandaloneJointRole.PHYSICAL for role in self.standalone_roles[1:]):
            raise ValueError("remaining family joints must have standalone physical roles")
        if self.registry_correspondence[0] != "U_v":
            raise ValueError("first optional registry correspondence must be U_v")

    @property
    def coordinate_count(self) -> int:
        return sum({JointKind.R: 1, JointKind.U: 2, JointKind.S: 3}[kind] for kind in self.joint_kinds)


def _definition(family: OrderedFamily, solver_class: SolverClass) -> FamilyDefinition:
    kinds = tuple(JointKind(letter) for letter in family.value)
    correspondences = tuple(
        "U_v" if index == 0 else f"{kind.value}_phys"
        for index, kind in enumerate(kinds)
    )
    return FamilyDefinition(
        family=family,
        joint_kinds=(kinds[0], kinds[1], kinds[2], kinds[3]),
        standalone_roles=(
            StandaloneJointRole.DESIGNATED_OBSERVATION,
            StandaloneJointRole.PHYSICAL,
            StandaloneJointRole.PHYSICAL,
            StandaloneJointRole.PHYSICAL,
        ),
        registry_correspondence=(
            correspondences[0],
            correspondences[1],
            correspondences[2],
            correspondences[3],
        ),
        solver_class=solver_class,
    )


FAMILY_DEFINITIONS: dict[OrderedFamily, FamilyDefinition] = {
    family: _definition(
        family,
        SolverClass.THREE_U_ONE_R
        if family in (OrderedFamily.UUUR, OrderedFamily.UURU, OrderedFamily.URUU)
        else SolverClass.ONE_U_ONE_S_TWO_R,
    )
    for family in OrderedFamily
}


def definition_for(family: OrderedFamily | str) -> FamilyDefinition:
    parsed = family if isinstance(family, OrderedFamily) else OrderedFamily(family)
    return FAMILY_DEFINITIONS[parsed]


def coordinate_specs_for_joint(kind: JointKind, joint_index: int) -> tuple[CoordinateSpec, ...]:
    """Return the declared solver chart for one ordered joint.

    U uses ``Rx(a) Ry(b)``, R uses ``Rz``, and S uses the local
    ``Rx Ry Rz`` chart.  The S coordinates are explicitly marked as chart
    coordinates; they are not a globally unique representation of SO(3).
    """

    names: tuple[str, ...]
    axes: tuple[int, ...]
    if kind is JointKind.U:
        names = ("tool_a", "tool_b") if joint_index == 0 else (
            f"j{joint_index + 1}_u1",
            f"j{joint_index + 1}_u2",
        )
        axes = (0, 1)
        scope = CoordinateScope.PHYSICAL_ROTATION
    elif kind is JointKind.R:
        names = (f"j{joint_index + 1}_r",)
        axes = (2,)
        scope = CoordinateScope.PHYSICAL_ROTATION
    else:
        names = tuple(f"j{joint_index + 1}_s{axis + 1}" for axis in range(3))
        axes = (0, 1, 2)
        scope = CoordinateScope.LOCAL_ORIENTATION_CHART
    return tuple(
        CoordinateSpec(
            name=name,
            local_axis_index=axis,
            periodic=True,
            period=2.0 * math.pi,
            scope=scope,
        )
        for name, axis in zip(names, axes, strict=True)
    )

