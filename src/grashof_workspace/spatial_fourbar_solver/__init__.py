"""Standalone all-six spatial four-bar solver package."""

from .geometry import (
    BodyPose,
    CenterDistanceExclusion,
    PlantedAssembly,
    adapt_reference_geometry,
    center_distance_exclusion,
    make_independent_link_geometry,
    make_no_assembly_fixture,
    make_planted_reference,
)
from .models import (
    AngularInterval,
    BodySpec,
    CoordinateSpec,
    DesignatedAxisName,
    DesignatedAxisSpec,
    JointSpec,
    NumericalSearchBox,
    RigidTransform,
    SpatialFourBarGeometry,
    StandaloneJointRole,
)
from .registry import FAMILY_DEFINITIONS, FamilyDefinition, SolverClass, definition_for

__all__ = [
    "FAMILY_DEFINITIONS",
    "AngularInterval",
    "BodyPose",
    "BodySpec",
    "CenterDistanceExclusion",
    "CoordinateSpec",
    "DesignatedAxisName",
    "DesignatedAxisSpec",
    "FamilyDefinition",
    "JointSpec",
    "NumericalSearchBox",
    "PlantedAssembly",
    "RigidTransform",
    "SolverClass",
    "SpatialFourBarGeometry",
    "StandaloneJointRole",
    "adapt_reference_geometry",
    "center_distance_exclusion",
    "definition_for",
    "make_independent_link_geometry",
    "make_no_assembly_fixture",
    "make_planted_reference",
]
