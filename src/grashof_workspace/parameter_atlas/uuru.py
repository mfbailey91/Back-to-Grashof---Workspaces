"""Bounded source-generated UURU geometry, query and retrieval contract."""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import product
from math import atan2, cos, isfinite, sin, sqrt, tau
from pathlib import Path
from typing import Literal, cast

import numpy as np

from ..spatial4bar_explorer.models import OrderedFamily
from ..spatial_experiments.l5_behavior_atlas.uuru_geometry import (
    geometry_record_from_uuru_problem,
    reconstruct_uuru_problem,
)
from ..spatial_experiments.l5_reconstruction.models import CampaignConfig, load_campaign_config
from ..spatial_experiments.l5_reconstruction.positive_control import build_positive_control_arm
from ..spatial_experiments.l5_reconstruction.spherical_chart import charts_from_config
from ..spatial_experiments.l5_reconstruction.uuru_leaf import problem_from_source_seed
from ..spatial_fourbar_solver.constraints import FastLoopProblem, IndependentBodyProblem
from ..spatial_fourbar_solver.models import SpatialFourBarGeometry
from ..spatial_fourbar_solver.source_uuru import adapt_source_uuru_problem

GEOMETRY_SCHEMA = "pa_source_ordered_uuru_v2"
QUERY_SCHEMA = "pa_source_witness_query_v2"
FEATURE_SCHEMA = "pa_uuru_directed_attachment_witness_v2"
METRIC_SCHEMA = "pa_uuru_partitioned_rms_v2"
PROTOCOL = "source_witness_fixed_lambda_numerical_v2"
SOURCE_CONFIG = Path("configs/l5_positive_control_v1.json")
WITNESSES = (
    (0.4, -0.6, 1.25, 0.45, -0.35),
    (-0.65, 0.3, 0.65, -0.72, 0.24),
    (0.85, -0.35, 2.45, 0.55, 0.36),
    (-0.62, 0.22, 0.12, 0.21, -0.18),
)
Split = Literal["train", "calibration", "final"]


@dataclass(frozen=True, slots=True)
class ParentDesign:
    group: str
    l2_ratio: float
    tool_ratio: float
    split: Split


def parent_designs() -> tuple[ParentDesign, ...]:
    """Freeze 24 distinct dimensionless positive-control parent designs."""
    ratios = product((0.68, 0.74, 0.80, 0.86, 0.92, 0.98), (0.14, 0.18, 0.20, 0.24))
    return tuple(
        ParentDesign(
            f"uru-{l2:.2f}-{tool:.2f}",
            l2,
            tool,
            ("train", "calibration", "train", "final")[(i + i // 4) % 4],
        )
        for i, (l2, tool) in enumerate(ratios)
    )


@dataclass(frozen=True, slots=True)
class WitnessQuery:
    parent_group: str
    split: Split
    query_slot: int
    chart_id: str
    chart_sequence: str
    target_m: tuple[float, ...]
    lambda_rad: float
    source_coordinates: tuple[float, ...]
    tool_direction_local: tuple[float, ...]
    source_pointing_world: tuple[float, ...]
    component_identity: str = "UNRESOLVED_SOURCE_COMPONENT"
    contract: str = QUERY_SCHEMA
    protocol: str = PROTOCOL


@dataclass(frozen=True, slots=True)
class DirectedFeatures:
    partition: tuple[object, ...]
    # Four directed within-body transforms. Rotations are intentionally redundant.
    translations: tuple[tuple[float, ...], ...]
    rotations: tuple[tuple[float, ...], ...]
    tool_direction_local: tuple[float, ...]
    periodic: tuple[tuple[float, float], ...]
    schema: str = FEATURE_SCHEMA


def _revolute_frame_gauge(geometry: SpatialFourBarGeometry) -> np.ndarray:
    """Resolve the arbitrary roll of the two coincident R attachment frames."""
    previous, revolute, following = geometry.joints[1:]
    a, b = revolute.attachment_a, revolute.attachment_b
    ra, rb = np.asarray(a.rotation), np.asarray(b.rotation)
    candidates = (
        ra.T
        @ (np.asarray(previous.attachment_b.translation) - a.translation)
        / geometry.reference_length,
        rb.T
        @ (np.asarray(following.attachment_a.translation) - b.translation)
        / geometry.reference_length,
        ra.T @ np.asarray(previous.attachment_b.rotation)[:, 0],
        ra.T @ np.asarray(previous.attachment_b.rotation)[:, 1],
    )
    # The adjacent U frame supplies two perpendicular fallback directions.
    for candidate in candidates:
        x = np.array([candidate[0], candidate[1], 0.0])
        norm = float(np.linalg.norm(x))
        if norm > 1e-10:
            x /= norm
            return np.column_stack((x, [-x[1], x[0], 0.0], [0.0, 0.0, 1.0]))
    raise ValueError("Cannot resolve the directed revolute frame")


def features(geometry: SpatialFourBarGeometry, query: WitnessQuery) -> DirectedFeatures:
    if geometry.family is not OrderedFamily.UURU or any(
        not c.periodic or c.period != tau or c.physical_limit is not None
        for joint in geometry.joints
        for c in joint.coordinates
    ):
        raise ValueError("The contract requires unrestricted 2*pi-periodic ordered UURU")
    scale = geometry.reference_length
    if not isfinite(scale) or scale <= 1e-12:
        raise ValueError("Degenerate length scale")
    gauges = [np.eye(3), np.eye(3), _revolute_frame_gauge(geometry), np.eye(3)]
    translations, rotations = [], []
    for i, joint in enumerate(geometry.joints):
        entry = geometry.joints[i - 1].attachment_b
        exit_ = joint.attachment_a
        into_entry = (np.asarray(entry.rotation) @ gauges[i - 1]).T
        offset = into_entry @ (np.asarray(exit_.translation) - entry.translation) / scale
        rotation = into_entry @ np.asarray(exit_.rotation) @ gauges[i]
        translations.append(tuple(float(v) for v in offset))
        rotations.append(tuple(float(v) for v in rotation.flat))
    # Positions in the directed cycle, rather than display names, identify roles.
    partition = (
        geometry.family.value,
        geometry.ground_body_id == geometry.joints[0].body_a,
        next(
            i for i, joint in enumerate(geometry.joints) if joint.body_a == geometry.ground_body_id
        ),
        tuple(
            (axis.axis.value, axis.local_axis_index, axis.sign) for axis in geometry.designated_axes
        ),
        tuple(joint.standalone_role.value for joint in geometry.joints),
        tuple(c.scope.value for joint in geometry.joints for c in joint.coordinates),
        query.chart_id,
        query.chart_sequence,
        "pointing_S2",
        query.protocol,
    )
    return DirectedFeatures(
        partition,
        tuple(translations),
        tuple(rotations),
        query.tool_direction_local,
        tuple((cos(angle), sin(angle)) for angle in (query.lambda_rad, *query.source_coordinates)),
    )


def _rotation_angle(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    relative = np.asarray(a).reshape(3, 3).T @ np.asarray(b).reshape(3, 3)
    skew = np.array(
        [
            relative[2, 1] - relative[1, 2],
            relative[0, 2] - relative[2, 0],
            relative[1, 0] - relative[0, 1],
        ]
    )
    return atan2(float(np.linalg.norm(skew)), float(np.trace(relative) - 1.0))


def distance(left: DirectedFeatures, right: DirectedFeatures) -> float | None:
    """Compare compatible representations without asserting component identity."""
    if left.partition != right.partition or left.schema != right.schema:
        return None
    translation = float(
        np.mean(
            np.sum((np.asarray(left.translations) - np.asarray(right.translations)) ** 2, axis=1)
        )
    )
    rotation = float(
        np.mean(
            [
                (_rotation_angle(a, b) / np.pi) ** 2
                for a, b in zip(left.rotations, right.rotations, strict=True)
            ]
        )
    )
    a, b = np.asarray(left.tool_direction_local), np.asarray(right.tool_direction_local)
    output = (atan2(float(np.linalg.norm(np.cross(a, b))), float(a @ b)) / np.pi) ** 2
    periodic = float(
        np.mean(
            [
                (atan2(c * y - s * x, c * x + s * y) / np.pi) ** 2
                for (c, s), (x, y) in zip(left.periodic, right.periodic, strict=True)
            ]
        )
    )
    return sqrt((translation + rotation + output + periodic) / 4)


def generate(parent: ParentDesign, slot: int, config: CampaignConfig) -> dict[str, object]:
    """Forward-generate a target and freeze a regular chart at its source witness."""
    if parent not in parent_designs() or not 0 <= slot < len(WITNESSES):
        raise ValueError("Parent or source witness is outside the frozen design")
    return _generate_capsule(parent, slot, config)


def _generate_capsule(parent: ParentDesign, slot: int, config: CampaignConfig) -> dict[str, object]:
    """Build a source capsule for a caller that has already validated its design."""
    second, tool = parent.l2_ratio, parent.tool_ratio
    design = replace(
        config.geometry,
        L1=1.0,
        L2=second,
        tool_offset=tool,
        r_min=abs(1.0 - second),
        r_max=1.0 + second,
        home_wrist_center=(1.0 + second, 0.0, 0.0),
        home_tool_point=(1.0 + second + tool, 0.0, 0.0),
    )
    arm = build_positive_control_arm(design)
    q = WITNESSES[slot]
    source = arm.chain.evaluate(q)
    charts = charts_from_config(config.charts)
    chart = max(charts, key=lambda candidate: abs(sin(candidate.decompose(source.R).beta)))
    if abs(sin(chart.decompose(source.R).beta)) < 0.05:
        raise ValueError("Source witness fails the frozen regular-chart margin")
    target = cast(tuple[float, float, float], tuple(float(v) for v in source.p))
    built = problem_from_source_seed(arm, chart, q, target, leaf_id=f"{parent.group}-{slot}")
    if built is None:
        raise ValueError("Source witness could not be lifted to its frozen leaf")
    problem, x = built
    control = adapt_source_uuru_problem(problem, x, fixed_lambda_map=True)
    source_record = geometry_record_from_uuru_problem(problem)
    recovered = reconstruct_uuru_problem(source_record)
    output_local = tuple(float(v) for v in (arm.chain.R0_array.T @ arm.chain.d0_array))
    query = WitnessQuery(
        parent.group,
        parent.split,
        slot,
        chart.chart_id,
        chart.sequence,
        target,
        problem.lambda_fixed,
        tuple(float(v) for v in x),
        output_local,
        tuple(float(v) for v in source.d),
    )
    roundtrip = SpatialFourBarGeometry.from_json_dict(control.geometry.to_json_dict())
    fast = FastLoopProblem(roundtrip)
    independent = IndependentBodyProblem(roundtrip)
    witness = np.zeros(7)
    body_poses = independent.pose_vector_from_coordinates(witness)
    checks = {
        "source_closure": float(np.linalg.norm(recovered.residual(x))),
        "source_pointing": float(np.linalg.norm(recovered.virtual_R(x) @ output_local - source.d)),
        "standalone_fast": float(np.linalg.norm(fast.residual(witness))),
        "standalone_independent": float(np.linalg.norm(independent.residual(body_poses))),
    }
    if (
        control.geometry.geometry_sha256 != roundtrip.geometry_sha256
        or geometry_record_from_uuru_problem(recovered).geometry_sha256
        != source_record.geometry_sha256
        or max(checks.values()) > 1e-8
    ):
        raise ValueError(f"Source and standalone witness integrity failed: {checks}")
    return {
        "schema": GEOMETRY_SCHEMA,
        "parent": design.to_json_dict(),
        "source": source_record.payload(),
        "standalone": control.to_json_dict(),
        "standalone_witness": [0.0] * 7,
        "query": query,
        "features": features(roundtrip, query),
        "checks": checks,
    }


def source_config(repo: Path) -> CampaignConfig:
    return load_campaign_config(repo / SOURCE_CONFIG)
