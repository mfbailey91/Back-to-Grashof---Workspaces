"""Independent source and closure checks for the frozen B/C/D mechanisms."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.leaves import (
    CHILD_KINDS,
    FixedPositionParent,
    VirtualPose,
    virtual_pose,
)
from grashof_workspace.pointing_families.source import ARCHITECTURES, fk
from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.serial_chain import SerialRevoluteChain
from grashof_workspace.spatial_fourbar_solver.constraints import IndependentBodyProblem
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "results" / "pointing_families" / "leaves"


def independent_source(family, lengths):
    """World-axis POE distinct from new FK's recursive frame transport."""
    spec = ARCHITECTURES[family]
    x = (0.0, lengths[0], lengths[0] + lengths[1])
    axes = {"z": (0.0, 0.0, 1.0), "y": (0.0, 1.0, 0.0)}
    return SerialRevoluteChain(
        tuple(
            AxisLine((x[slot], 0.0, 0.0), axes[axis])
            for slot, axis in zip(spec.slots, spec.axes, strict=True)
        ),
        (sum(lengths), 0.0, 0.0),
        (1.0, 0.0, 0.0),
        ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
    )


@pytest.mark.parametrize("beta", (0.0, math.pi, -0.7, 1.8))
def test_world_chart_roundtrip_and_two_leaves_at_poles(beta):
    lam, alpha = 0.9, -0.4
    original = VirtualPose(lam, beta, alpha)
    other_lambda = lam + (1.13 if beta in (0.0, math.pi) else math.pi)
    for choice in (None, lam, other_lambda):
        recovered = virtual_pose(original.tool_rotation, choice)
        np.testing.assert_allclose(recovered.tool_rotation, original.tool_rotation, atol=1e-12)
        np.testing.assert_allclose(recovered.direction, original.tool_rotation[:, 0], atol=1e-12)
    if beta not in (0.0, math.pi):
        with pytest.raises(ValueError, match="off this fixed-lambda section"):
            virtual_pose(original.tool_rotation, lam + 0.4)


def test_origin_and_zero_terminal_use_declared_coincident_attachments():
    lengths = (1.0, 1.0, 0.0)
    q = (0.9, 0.8, -0.4, math.pi, 0.2)
    parent = FixedPositionParent("D", lengths, (0.0, 0.0, 0.0))
    child = parent.freeze(q)
    assert child.geometry.bodies[0].coincident_attachments_declared
    assert child.geometry.bodies[3].coincident_attachments_declared
    np.testing.assert_allclose(child.problem.residual(np.zeros(7)), 0.0, atol=1e-12)
    with pytest.raises(ValueError, match="do not reach this fixed target"):
        parent.lift(q[:3] + (0.4, 0.2))


@pytest.mark.parametrize("family", ("B", "C", "D"))
@pytest.mark.parametrize("case", ("full", "partial"))
def test_frozen_child_reproduces_all_saved_motion_and_source_lift(family, case):
    case_id = f"{family}-{case}"
    ledger = json.loads((EVIDENCE / "ledger.json").read_bytes())
    job = next(entry for entry in ledger["jobs"] if entry["id"] == case_id)
    raw = (EVIDENCE / f"{case_id}.json").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == job["output_sha256"]
    record = json.loads(raw)
    lengths, target, seed = (
        tuple(record["lengths"]),
        tuple(record["target"]),
        record["seed_physical_coordinates"],
    )
    parent = FixedPositionParent(family, lengths, target)
    child = parent.freeze(seed, record["lambda"])
    assert child.geometry.family == CHILD_KINDS[family]
    assert child.geometry.ground_body_id == "B0"
    saved_geometry = SpatialFourBarGeometry.from_json_dict(record["geometry"])
    assert saved_geometry.geometry_sha256 == record["geometry_sha256"]
    assert child.geometry.intrinsic_sha256 == saved_geometry.intrinsic_sha256
    assert parent.position_singular_values(seed)[-1] > 0.05
    assert np.linalg.svd(child.problem.jacobian(np.zeros(7)), compute_uv=False)[-1] > 0.05
    assert record["status"] == ("RETURNED_PHYSICAL" if case == "full" else "VERIFIED_OPEN_TRACE")
    assert record["component"]
    assert record["decomposition_certificate"]["closed_mechanism_status"] == "LOCAL_ONLY"
    assert record["decomposition_certificate"]["axis_aggregation_status"] == "EXACT_GLOBAL"
    if case == "full":
        assert abs(record["winding_beta"]) == 1
    else:
        assert record["winding_beta"] is None
    assert len(record["samples"]) > 100
    source = independent_source(family, lengths)
    independent = IndependentBodyProblem(child.geometry)
    for ray in record["rays"]:
        assert len(ray["samples"]) > 100
        assert bool(ray["returned"]) == (case == "full")
        for sample in ray["samples"]:
            x = np.asarray(sample["coordinates"])
            q = np.asarray(sample["q"])
            source_state = source.evaluate(q)
            observation = child.virtual_coordinates(x)
            np.testing.assert_allclose(source_state.p, target, atol=1e-9, rtol=0)
            np.testing.assert_allclose(source_state.d, observation.direction, atol=1e-9, rtol=0)
            np.testing.assert_allclose(source_state.R, observation.tool_rotation, atol=1e-9, rtol=0)
            np.testing.assert_allclose(child.problem.residual(x), 0.0, atol=1e-9)
            y = child.coordinates_from_source(q)
            np.testing.assert_allclose(child.problem.residual(y), 0.0, atol=1e-9)
            audit = child.audit_lift(y, child.physical_coordinates(y, q))
            assert max(audit.normalized_position_error, audit.rotation_matrix_error) < 1e-9
        # Independent body equations also check representative non-seed orientations.
        for sample in ray["samples"][::31]:
            extracted = np.asarray(sample["coordinates"])
            report = independent.error_report(independent.pose_vector_from_coordinates(extracted))
            assert report.maximum_normalized_translation_error < 1e-8
            assert report.maximum_angular_constraint_error < 1e-8
            assert report.revolute_orientation_hemisphere_ok


def test_family_d_spherical_shoulder_lift_across_native_euler_pole():
    lengths = (1.0, 0.8, 0.3)
    q = np.array((0.2, 0.0, -0.45, -0.8, 0.7))
    target = tuple(fk("D", lengths, q).position)
    child = FixedPositionParent("D", lengths, target).freeze(q)
    # At the native ZYZ pole, the parallel first and last shoulder axes mean
    # different physical-angle gauges yield the same compound transform.
    alternative = q + np.array((0.7, 0.0, -0.7, 0.0, 0.0))
    coordinates = child.coordinates_from_source(alternative)
    np.testing.assert_allclose(coordinates, 0.0, atol=1e-12)
    np.testing.assert_allclose(
        child.physical_coordinates(coordinates, alternative), alternative, atol=1e-12
    )
