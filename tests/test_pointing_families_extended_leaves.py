"""Independent space-frame and body checks for the ordered URSR/URRS lifts."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.extended_leaves import (
    ExtendedFixedPositionParent,
    _native_zyx_angles,
    regular_g_leaf,
    regular_g_roll_coordinates,
)
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.serial_chain import SerialRevoluteChain
from grashof_workspace.spatial_fourbar_solver.constraints import IndependentBodyProblem
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "results" / "pointing_families_six" / "leaves"
_X, _Y, _Z = (1., 0., 0.), (0., 1., 0.), (0., 0., 1.)


def independent_source(family, lengths):
    a, b, _ = lengths
    o, e, w = (0., 0., 0.), (a, 0., 0.), (a + b, 0., 0.)
    geometry = (
        ((o, _Z), (e, _Z), (e, _Y), (e, _X), (w, _Y))
        if family == "F" else
        ((o, _Z), (e, _Y), (w, _Z), (w, _Y), (w, _Z))
    )
    return SerialRevoluteChain(
        tuple(AxisLine(point, axis) for point, axis in geometry),
        (sum(lengths), 0.0, 0.0),
        _X,
        (_X, _Y, _Z),
    )


@pytest.mark.parametrize("pitch", (0.7, math.pi / 2, -math.pi / 2, -2.17))
def test_physical_f_native_zyx_gauge_preserves_assembly(pitch):
    reference = np.array((0.7, pitch, 0.44))
    rot = Rotation.from_euler("ZYX", reference).as_matrix()
    for hint in (reference, np.array((1.6, pitch, -0.2))):
        lifted = _native_zyx_angles(rot, hint)
        np.testing.assert_allclose(
            Rotation.from_euler("ZYX", lifted).as_matrix(), rot, atol=2e-12, rtol=0.0
        )
    np.testing.assert_allclose(_native_zyx_angles(rot, reference), reference, atol=2e-12)


@pytest.mark.parametrize(
    "lengths,q",
    (
        ((1.0, 0.6, 0.0), (0.0, 0.0, 0.0, 0.7, 0.0)),
        ((0.0, 1.0, 1.0), (0.0, 0.0, math.pi, 0.0, 0.0)),
    ),
)
def test_g_exception_lifts_parent_but_not_a_regular_child(lengths, q):
    scene = independent_source("G", lengths).evaluate(q)
    p = tuple(scene.p)
    parent = ExtendedFixedPositionParent("G", lengths, p)
    virtual = parent.lift(q)
    np.testing.assert_allclose(virtual.direction, scene.d, atol=1e-12)
    assert parent.ranks(q, virtual.lam).position_rank <= 2
    with pytest.raises(ValueError, match="singular in the physical source"):
        parent.freeze(q)


def test_exact_g_analytic_circuit_is_regular_and_has_constant_physical_direction():
    child = regular_g_leaf()
    source = independent_source("G", child.parent.lengths)
    first = source.evaluate(child.seed_q)
    body = IndependentBodyProblem(child.geometry)
    hint = child.seed_q
    init = child.seed_virtual
    assert child.parent.ranks(child.seed_q, init.lam).fixed_position_pointing_rank == 1
    for s in np.linspace(0.0, math.tau, 129):
        x = regular_g_roll_coordinates(s)
        q = hint = child.physical_coordinates(x, hint)
        check = source.evaluate(q)
        np.testing.assert_allclose(check.p, first.p, atol=2e-12, rtol=0.0)
        np.testing.assert_allclose(check.d, first.d, atol=2e-12, rtol=0.0)
        np.testing.assert_allclose(
            check.R, first.R @ Rotation.from_rotvec(s * np.array(_X)).as_matrix(),
            atol=2e-12, rtol=0.0,
        )
        virtual = child.virtual_coordinates(x)
        assert virtual.beta == init.beta
        assert virtual.alpha == init.alpha + s
        ranks = child.parent.ranks(q, init.lam)
        assert (ranks.position_rank, ranks.task_rank, ranks.fixed_section_rank) == (3, 4, 4)
        assert ranks.physical_spherical_rank == 3
        assert np.min(np.linalg.svd(child.problem.jacobian(x), compute_uv=False)) > 0.01
        report = body.error_report(body.pose_vector_from_coordinates(x))
        assert report.maximum_normalized_translation_error < 2e-12
        assert report.maximum_angular_constraint_error < 2e-12
    saved = json.loads((EVIDENCE / "G-analytic-roll.json").read_bytes())
    assert saved["analytic"] and not saved["numeric_continuation_used"]
    assert saved["winding_beta"] == 0 and saved["winding_alpha"] == 1
    assert saved["section"]["observed_angle_span_rad"] == 0.0
    ledger = json.loads((EVIDENCE / "ledger.json").read_bytes())
    assert hashlib.sha256((EVIDENCE / "G-analytic-roll.json").read_bytes()).hexdigest() == (
        ledger["analytic_artifact_sha256"]
    )


@pytest.mark.parametrize(
    "case_id,word,task_rank",
    (("F-full", "URSR", 5), ("F-partial", "URSR", 5), ("G-regular", "URRS", 4)),
)
def test_measured_leaf_roundtrips_with_independent_source_and_body(case_id, word, task_rank):
    ledger = json.loads((EVIDENCE / "ledger.json").read_bytes())
    assert ledger["carried_attempt_counts"] == {"B": 2, "C": 2, "D": 2}
    job = next(x for x in ledger["jobs"] if x["id"] == case_id)
    assert job["attempt"] == 1
    original = (EVIDENCE / f"{case_id}.json").read_bytes()
    assert hashlib.sha256(original).hexdigest() == job["output_sha256"]
    bench = json.loads(original)
    assert not bench["analytic"]
    lengths, p, seed = (
        tuple(bench["lengths"]), tuple(bench["target"]), bench["seed_physical_coordinates"]
    )
    family = case_id[0]
    parent = ExtendedFixedPositionParent(family, lengths, p)
    child = parent.freeze(seed, bench["lambda"])
    assert child.geometry.family.value == word
    assert child.geometry.ground_body_id == "B0"
    assert child.geometry.joints[0].registry_correspondence == "U_v"
    old = SpatialFourBarGeometry.from_json_dict(bench["geometry"])
    assert old.intrinsic_sha256 == child.geometry.intrinsic_sha256
    assert old.geometry_sha256 == job["geometry_sha256"]
    assert bench["status"] == "RETURNED_PHYSICAL"
    assert bench["source_ranks"]["task_rank"] == task_rank
    assert bench["decomposition_certificate"]["closed_mechanism_status"] == "LOCAL_ONLY"

    src = independent_source(family, lengths)
    verifier = IndependentBodyProblem(child.geometry)
    for ray in bench["rays"]:
        assert ray["returned"]
        assert ray["return_residual"] < 1e-6
        assert len(ray["samples"]) >= 90
        if case_id == "F-full":
            assert abs(ray["winding_beta"]) == 1
        else:
            assert ray["winding_beta"] == 0
        if family == "G":
            assert abs(ray["winding_alpha"]) == 1
            assert ray["section"]["observed_angle_span_rad"] < 2e-9
        for sample in ray["samples"]:
            x = np.array(sample["coordinates"])
            q = np.array(sample["q"])
            source = src.evaluate(q)
            observation = child.virtual_coordinates(x)
            np.testing.assert_allclose(source.p, p, atol=1e-9, rtol=0.0)
            np.testing.assert_allclose(source.d, observation.direction, atol=1e-9, rtol=0.0)
            np.testing.assert_allclose(source.R, observation.tool_rotation, atol=1e-9, rtol=0.0)
            np.testing.assert_allclose(child.problem.residual(x), 0.0, atol=1e-9)
            y = child.coordinates_from_source(q)
            np.testing.assert_allclose(child.problem.residual(y), 0.0, atol=1e-9)
            recovered = fk(family, lengths, child.physical_coordinates(y, q))
            np.testing.assert_allclose(recovered.rotation, source.R, atol=1e-9, rtol=0.0)
            np.testing.assert_allclose(recovered.position, p, atol=1e-9, rtol=0.0)
            assert sample["source_ranks"]["physical_spherical_rank"] == 3
        for sample in ray["samples"][::11]:
            x = np.array(sample["coordinates"])
            independent = verifier.error_report(verifier.pose_vector_from_coordinates(x))
            assert independent.maximum_normalized_translation_error < 1e-8
            assert independent.maximum_angular_constraint_error < 1e-8
