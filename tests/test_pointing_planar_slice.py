"""Work05 marked-planar classification and explicit source-lift controls."""

from __future__ import annotations

import itertools
import math
from fractions import Fraction

import numpy as np
import pytest

from grashof_workspace.parameter_atlas.planar import classify_planar
from grashof_workspace.pointing_families.c import direction as family_c_direction
from grashof_workspace.pointing_families.leaves import FixedPositionParent, virtual_pose
from grashof_workspace.pointing_families.planar_slice import (
    classify_shortest_role,
    family_c_control_bound,
    marked_grashof_record,
    planar_lifts,
    section_task_jacobian,
    tilted_circle_wrist_interval,
)
from grashof_workspace.pointing_families.section_frame import (
    FAMILY_B_EQUATOR_FRAME,
    FramedVirtualPose,
    SectionFrame,
    framed_virtual_pose,
)
from grashof_workspace.pointing_families.source import fk
from grashof_workspace.spatial_experiments.axis_geometry import AxisLine
from grashof_workspace.spatial_experiments.serial_chain import SerialRevoluteChain

_X = (1.0, 0.0, 0.0)
_Y = (0.0, 1.0, 0.0)
_Z = (0.0, 0.0, 1.0)


def _independent_source(family: str, lengths: tuple[float, float, float]):
    """Fixed-spec space-frame POE, independent of the recursive source FK."""

    a, b, c = lengths
    origin, elbow, wrist = (0.0, 0.0, 0.0), (a, 0.0, 0.0), (a + b, 0.0, 0.0)
    specifications = {
        "A": ((origin, _Z), (origin, _Y), (elbow, _Y), (wrist, _Z), (wrist, _Y)),
        "B": ((origin, _Z), (elbow, _Z), (elbow, _Y), (wrist, _Z), (wrist, _Y)),
        "C": ((origin, _Z), (origin, _Y), (elbow, _Z), (elbow, _Y), (wrist, _Y)),
    }
    return SerialRevoluteChain(
        tuple(AxisLine(point, axis) for point, axis in specifications[family]),
        (a + b + c, 0.0, 0.0),
        _X,
        (_X, _Y, _Z),
    )


def _angle_error(left: float, right: float) -> float:
    return abs(math.remainder(left - right, math.tau))


def test_00_old_world_lambda_rejects_b_equator_but_oriented_frame_roundtrips():
    """Discriminator: the new behavior cannot pass through the legacy chart."""

    theta = math.pi / 2.0
    state = fk("B", (1.0, 0.8, 0.3), (theta, 0.0, 0.0, 0.0, 0.0))
    with pytest.raises(ValueError, match="off this fixed-lambda section"):
        virtual_pose(state.rotation, 0.0)

    frame = FAMILY_B_EQUATOR_FRAME
    np.testing.assert_allclose(
        frame.matrix,
        np.column_stack((np.asarray(_Y), np.asarray(_Z), np.asarray(_X))),
        atol=0.0,
    )
    recovered = frame.roundtrip(state.rotation)
    assert _angle_error(recovered.beta, theta) < 1e-15
    assert _angle_error(recovered.alpha, -math.pi / 2.0) < 1e-15
    np.testing.assert_allclose(recovered.tool_rotation, state.rotation, atol=2e-15)


def test_section_frame_is_immutable_right_handed_canonical_and_complete_at_seams():
    frame = FAMILY_B_EQUATOR_FRAME
    np.testing.assert_allclose(frame.matrix.T @ frame.matrix, np.eye(3), atol=0.0)
    assert np.linalg.det(frame.matrix) == pytest.approx(1.0, abs=1e-15)
    assert frame.digest == SectionFrame.from_matrix(frame.matrix).digest
    assert frame.digest == SectionFrame(_Y, _Z, _X).digest
    with pytest.raises(ValueError, match="right-handed and orthonormal"):
        SectionFrame(_X, _Y, (0.0, 0.0, -1.0))
    with pytest.raises(ValueError, match="right-handed and orthonormal"):
        SectionFrame(_X, _X, _Z)

    # beta=0 and pi are the two section-chart poles; alpha remains recoverable.
    for beta, alpha in (
        (0.0, 0.71),
        (math.pi, -1.23),
        (-math.pi, 2.17),
        (math.pi - 1e-12, -math.pi + 1e-12),
    ):
        pose = FramedVirtualPose(frame, beta, alpha)
        recovered = framed_virtual_pose(pose.tool_rotation, frame)
        np.testing.assert_allclose(recovered.tool_rotation, pose.tool_rotation, atol=2e-15)
        np.testing.assert_allclose(recovered.direction, pose.direction, atol=2e-15)


def test_framed_freeze_has_new_frame_bound_identity_and_legacy_api_is_unchanged():
    lengths = (1.0, 0.8, 0.3)
    q = np.zeros(5)
    target = tuple(fk("B", lengths, q).position)
    parent = FixedPositionParent("B", lengths, target)
    legacy = parent.freeze(q, 0.0)
    framed = parent.freeze_in_frame(q, FAMILY_B_EQUATOR_FRAME)

    assert legacy.geometry.geometry_id == "pl_abcd_b_source_leaf"
    assert framed.geometry.geometry_id.endswith(FAMILY_B_EQUATOR_FRAME.digest)
    assert framed.geometry.geometry_id != legacy.geometry.geometry_id
    assert isinstance(legacy.seed_virtual, type(parent.lift(q, 0.0)))
    assert isinstance(framed.seed_virtual, FramedVirtualPose)
    np.testing.assert_allclose(framed.problem.residual(np.zeros(7)), 0.0, atol=1e-15)
    np.testing.assert_allclose(framed.coordinates_from_source(q), 0.0, atol=1e-15)
    audit = framed.audit_lift(np.zeros(7), q)
    assert (
        max(
            audit.normalized_position_error,
            audit.pointing_error,
            audit.rotation_matrix_error,
        )
        < 2e-15
    )


def test_b_framed_child_uses_the_reverse_virtual_transition_on_both_planar_lifts():
    lengths = (1.0, 0.8, 0.3)
    target = (0.7, 0.0, 0.0)
    seed_theta = 0.3
    for elbow_index in (0, 1):
        seed = planar_lifts("B", lengths, target, seed_theta)[elbow_index]
        child = FixedPositionParent("B", lengths, target).freeze_in_frame(
            seed.q, FAMILY_B_EQUATOR_FRAME
        )
        for theta in (-2.4, -0.3, 0.8, 2.7):
            source = planar_lifts("B", lengths, target, theta)[elbow_index]
            coordinates = child.coordinates_from_source(source.q)
            observation = child.virtual_coordinates(coordinates)
            assert isinstance(observation, FramedVirtualPose)
            assert _angle_error(observation.beta, theta) < 2e-15
            assert _angle_error(observation.alpha, -math.pi / 2.0) < 2e-15
            assert coordinates[1] == pytest.approx(seed_theta - theta, abs=2e-15)
            np.testing.assert_allclose(child.problem.residual(coordinates), 0.0, atol=1e-14)
            audit = child.audit_lift(coordinates, source.q)
            assert (
                max(
                    audit.normalized_position_error,
                    audit.pointing_error,
                    audit.rotation_matrix_error,
                )
                < 5e-15
            )


@pytest.mark.parametrize(
    "lengths,expected_inversion,expected_full",
    (
        ((1.0, 0.8, 0.3, 0.7), "TERMINAL_CRANK", True),
        ((1.0, 0.8, 0.7, 0.3), "GROUND_DOUBLE_CRANK", True),
        ((0.3, 0.8, 1.0, 0.7), "OTHER_SHORTEST_INVERSION", False),
        ((0.8, 0.3, 1.0, 0.7), "OTHER_SHORTEST_INVERSION", False),
    ),
)
def test_all_four_marked_inversions_keep_roles_ordered(lengths, expected_inversion, expected_full):
    record = marked_grashof_record(*lengths)
    independent = classify_shortest_role(*lengths)
    assert record.G == Fraction(1, 5)
    assert record.inversion == expected_inversion
    assert record.designated_full is expected_full
    assert independent.designated_full is expected_full
    assert record.role_classifier_full is expected_full
    assert record.numerical_return == "NOT_RUN"
    assert (record.planar_winding == 1) is expected_full


def test_ties_contacts_assembly_and_degenerate_members_remain_separate():
    tie = marked_grashof_record(0.5, 1.0, 1.0, 0.5)
    assert tie.designated_full
    assert tie.shortest_roles == ("g", "a")
    assert set(tie.contacts) == {
        "GRASHOF_CHANGE_POINT",
        "INNER_WRIST",
        "OUTER_WRIST",
        "SHORTEST_TIE",
    }
    assert tie.planar_winding is None

    inner = marked_grashof_record(1.0, 0.8, 0.3, 0.5)
    outer = marked_grashof_record(1.0, 0.8, 0.3, 1.5)
    assert inner.inner_margin == 0 and "INNER_WRIST" in inner.contacts
    assert outer.outer_margin == 0 and "OUTER_WRIST" in outer.contacts
    assert inner.designated_full and outer.designated_full

    unassemblable = marked_grashof_record(3.0, 0.2, 0.1, 0.1)
    assert not unassemblable.assembly and not unassemblable.designated_full

    zero_ground = marked_grashof_record(1.0, 1.0, 0.5, 0.0)
    zero_terminal = marked_grashof_record(1.0, 1.0, 0.0, 0.5)
    for record, contact in (
        (zero_ground, "ZERO_GROUND"),
        (zero_terminal, "ZERO_TERMINAL"),
    ):
        assert record.designated_full
        assert record.role_classifier_full is None
        assert record.inversion == "NOT_APPLICABLE_ZERO_MEMBER"
        assert contact in record.contacts
        assert record.planar_winding is None
        assert record.numerical_return == "NOT_RUN"


def test_marked_record_rescales_without_changing_classification():
    reference = marked_grashof_record(1.0, 0.8, 0.3, 0.7)
    for scale in (Fraction(1, 1000000), Fraction(37, 10), Fraction(1000000)):
        values = tuple(float(scale * value) for value in map(Fraction, (1.0, 0.8, 0.3, 0.7)))
        result = marked_grashof_record(*values)
        assert result.designated_full == reference.designated_full
        assert result.shortest_roles == reference.shortest_roles
        assert float(result.G) == pytest.approx(float(scale * reference.G), rel=2e-15)
        assert float(result.inner_margin) == pytest.approx(
            float(scale * reference.inner_margin), rel=2e-15
        )
        assert float(result.outer_margin) == pytest.approx(
            float(scale * reference.outer_margin), rel=2e-15
        )


def test_actual_marked_records_never_label_partial_or_unassembled_designs_as_cranks():
    full = 0
    for lengths in itertools.product(range(1, 13), repeat=4):
        record = marked_grashof_record(*lengths)
        oracle_full = classify_planar(*lengths).terminal_coverage != "incomplete"
        assert record.designated_full is oracle_full
        full += int(record.designated_full)
        if not oracle_full:
            assert record.inversion not in {"TERMINAL_CRANK", "GROUND_DOUBLE_CRANK"}
            assert record.planar_winding is None
    assert full == 6084


@pytest.mark.parametrize("family", ("A", "B", "C"))
def test_local_regular_lifts_do_not_claim_a_partial_design_has_a_full_circuit(family):
    record = marked_grashof_record(1.0, 0.8, 0.3, 2.0)
    assert record.assembly and not record.designated_full
    assert record.G < 0 and record.inversion == "NON_GRASHOF_ROCKER"
    assert record.planar_winding is None
    lifts = planar_lifts(family, (1.0, 0.8, 0.3), (2.0, 0.0, 0.0), 0.0)
    assert all(
        lift.contact is None and lift.locally_regular and lift.planar_winding is None
        for lift in lifts
    )


@pytest.mark.parametrize("family", ("A", "B", "C"))
@pytest.mark.parametrize(
    "theta",
    (0.0, 0.63, math.pi / 2.0, -math.pi / 2.0, math.pi, -math.pi + 1e-12),
)
def test_both_planar_elbows_match_production_fk_and_fixed_spec_poe(family, theta):
    lengths = (1.0, 0.8, 0.3)
    lam = 0.41 if family != "B" else 0.0
    radial = np.array((math.cos(lam), math.sin(lam), 0.0))
    target = 0.7 * radial
    source = _independent_source(family, lengths)
    lifts = planar_lifts(family, lengths, target, theta, lam=lam)
    assert tuple(lift.elbow_sign for lift in lifts) == (-1, 1)
    assert np.linalg.norm(np.asarray(lifts[0].elbow) - np.asarray(lifts[1].elbow)) > 0.1

    for lift in lifts:
        q = np.asarray(lift.q)
        recursive = fk(family, lengths, q)
        independent = source.evaluate(q)
        np.testing.assert_allclose(independent.p, target, atol=2e-15, rtol=0.0)
        np.testing.assert_allclose(independent.d, lift.direction, atol=2e-15, rtol=0.0)
        np.testing.assert_allclose(independent.R, recursive.rotation, atol=2e-15, rtol=0.0)
        assert lift.position_residual < 5e-15
        assert lift.direction_residual < 5e-15
        assert lift.locally_regular
        assert lift.planar_winding == 1
        assert lift.numerical_return == "NOT_RUN"
        if family == "A":
            assert q[0] == lam and q[3] == 0.0
            frame = SectionFrame.world_meridian(lam)
        elif family == "B":
            assert q[2] == 0.0 and q[4] == 0.0
            frame = FAMILY_B_EQUATOR_FRAME
        else:
            assert q[0] == lam and q[2] == 0.0
            frame = SectionFrame.world_meridian(lam)
        observation = frame.roundtrip(recursive.rotation)
        np.testing.assert_allclose(observation.tool_rotation, recursive.rotation, atol=2e-15)
        assert observation.frame.digest == lift.frame_digest
        assert _angle_error(observation.beta, lift.virtual_beta) < 2e-14
        assert _angle_error(observation.alpha, lift.virtual_alpha) < 2e-14


@pytest.mark.parametrize("family", ("A", "B", "C"))
def test_planar_inner_outer_and_coincident_circle_contacts(family):
    lam = 0.37 if family != "B" else 0.0
    radial = np.array((math.cos(lam), math.sin(lam), 0.0))
    for g, theta, contact in (
        (0.5, 0.0, "INNER_WRIST"),
        (1.5, math.pi, "OUTER_WRIST"),
    ):
        lifts = planar_lifts(family, (1.0, 0.8, 0.3), g * radial, theta, lam=lam)
        assert all(
            lift.contact == contact
            and not lift.locally_regular
            and lift.planar_winding is None
            for lift in lifts
        )
        np.testing.assert_allclose(lifts[0].elbow, lifts[1].elbow, atol=2e-15)

    coincident = planar_lifts(family, (1.0, 1.0, 0.5), 0.5 * radial, 0.0, lam=lam)
    assert all(lift.contact == "COINCIDENT_CIRCLES" for lift in coincident)
    assert np.linalg.norm(
        np.asarray(coincident[0].elbow) - np.asarray(coincident[1].elbow)
    ) == pytest.approx(2.0, abs=2e-15)


@pytest.mark.parametrize("family", ("A", "B", "C"))
def test_one_ulp_inside_outer_contact_retains_two_regular_elbows(family):
    target = (math.nextafter(2.0, 0.0), 0.0, 0.0)
    lifts = planar_lifts(family, (1.0, 0.5, 0.5), target, 0.0)
    assert tuple(lift.elbow_sign for lift in lifts) == (-1, 1)
    assert all(lift.contact is None and lift.locally_regular for lift in lifts)
    assert lifts[0].elbow != lifts[1].elbow
    assert lifts[0].q != lifts[1].q


@pytest.mark.parametrize("family", ("A", "B", "C"))
def test_planar_lifts_cover_zero_ground_zero_terminal_and_unit_rescaling(family):
    lam = -0.52 if family != "B" else 0.0
    radial = np.array((math.cos(lam), math.sin(lam), 0.0))
    for scale in (1e-6, 1.0, 1e6):
        lengths = tuple(scale * value for value in (1.0, 0.8, 0.3))
        target = scale * 0.7 * radial
        for lift in planar_lifts(family, lengths, target, 0.72, lam=lam):
            assert lift.position_residual / scale < 2e-14
            assert lift.direction_residual < 2e-14

    zero_ground = planar_lifts(family, (1.0, 1.0, 0.5), np.zeros(3), 0.81, lam=lam)
    assert all(lift.position_residual < 2e-15 for lift in zero_ground)
    zero_terminal = planar_lifts(family, (1.0, 1.0, 0.0), 0.5 * radial, -1.17, lam=lam)
    assert all(lift.direction_residual < 2e-15 for lift in zero_terminal)


def test_arbitrary_a_plane_can_be_full_while_its_missing_meridian_direction_is_not():
    interval = tilted_circle_wrist_interval((0.3, 0.0, 0.0), 0.3, _X)
    assert interval.minimum_wrist_squared == pytest.approx(0.18, abs=2e-16)
    assert interval.maximum_wrist_squared == pytest.approx(0.18, abs=2e-16)
    assert 0.2**2 < interval.minimum_wrist_squared < 1.8**2
    missing_wrist_squared = float(
        np.dot(
            np.array((0.3, 0.0, 0.0)) - 0.3 * np.asarray(_X),
            np.array((0.3, 0.0, 0.0)) - 0.3 * np.asarray(_X),
        )
    )
    assert missing_wrist_squared == 0.0 < 0.2**2
    assert not marked_grashof_record(1.0, 0.8, 0.3, 0.3).designated_full


def test_tilted_interval_keeps_tiny_transverse_span_and_does_not_own_callers_array():
    normal = np.array((0.0, 2.0, 0.0))
    original = normal.copy()
    interval = tilted_circle_wrist_interval((1e-10, 0.75, 0.0), 1.0, normal)
    assert interval.minimum_wrist_squared < 1.5625 < interval.maximum_wrist_squared
    np.testing.assert_array_equal(normal, original)

    read_only = np.array((0.0, 2.0, 0.0))
    read_only.flags.writeable = False
    repeated = tilted_circle_wrist_interval((1e-10, 0.75, 0.0), 1.0, read_only)
    assert repeated == interval


def test_b_planar_full_does_not_admit_the_off_plane_control():
    record = marked_grashof_record(1.0, 1.0, 0.5, 0.25)
    assert record.designated_full and min(record.inner_margin, record.outer_margin) > 0
    direction = np.array((0.5, 0.0, -math.sqrt(3.0) / 2.0))
    wrist = np.array((0.25, 0.0, 0.0)) - 0.5 * direction
    assert wrist[0] == 0.0 and wrist[1] == 0.0
    # Every B shoulder center lies on the unit horizontal circle.
    shoulder_distance_squared = Fraction(1) + Fraction(3, 16)
    assert shoulder_distance_squared == Fraction(19, 16)
    assert shoulder_distance_squared != Fraction(1)  # b^2


def test_a_planar_control_has_rank_loss_on_both_strict_elbow_lifts():
    theta = math.pi / 3.0
    target = np.array((0.25, 0.0, 0.0))
    record = marked_grashof_record(1.0, 1.0, 0.5, 0.25)
    assert record.planar_winding == 1
    for lift in planar_lifts("A", (1.0, 1.0, 0.5), target, theta):
        jacobian = section_task_jacobian("A", (1.0, 1.0, 0.5), lift.q, _Y)
        singular_values = np.linalg.svd(jacobian, compute_uv=False)
        assert np.linalg.matrix_rank(jacobian, tol=2e-12) == 3
        assert singular_values[-1] < 2e-15
        q5 = lift.q[4]
        transverse_determinant = (0.25 - 0.5 * math.cos(theta)) * math.cos(q5)
        assert abs(transverse_determinant) < 2e-16


def _family_a_control_witness(target: np.ndarray, direction: np.ndarray) -> np.ndarray:
    """Independent explicit A witness for the Work05 C-exclusion control."""

    wrist = target - 0.5 * direction
    assert np.linalg.norm(wrist - np.array((1.99, 0.0, 0.0))) < 2e-15
    proximal_heading = math.acos(1.99 / 2.0)
    before_wrist = np.array(
        (
            (math.cos(proximal_heading) * direction[0] - math.sin(proximal_heading) * direction[2]),
            direction[1],
            (math.sin(proximal_heading) * direction[0] + math.cos(proximal_heading) * direction[2]),
        )
    )
    q4 = math.atan2(float(before_wrist[1]), float(before_wrist[0]))
    q5 = math.atan2(-float(before_wrist[2]), float(math.hypot(before_wrist[0], before_wrist[1])))
    return np.array((0.0, -proximal_heading, 2.0 * proximal_heading, q4, q5))


def test_c_strict_exclusion_survives_positive_planar_margins_while_a_accepts():
    lengths = (1.0, 1.0, 0.5)
    direction = np.array((-112.0, 15.0, 0.0)) / 113.0
    target = np.array((1.99 - 56.0 / 113.0, 7.5 / 113.0, 0.0))
    record = marked_grashof_record(*lengths, float(np.linalg.norm(target)))
    assert record.planar_winding == 1
    assert min(record.inner_margin, record.outer_margin) > 0
    assert family_c_control_bound() == 0.030453
    assert family_c_direction(lengths, target, direction).feasible is False

    q = _family_a_control_witness(target, direction)
    production = fk("A", lengths, q)
    independent = _independent_source("A", lengths).evaluate(q)
    np.testing.assert_allclose(production.position, target, atol=2e-15, rtol=0.0)
    np.testing.assert_allclose(production.direction, direction, atol=2e-15, rtol=0.0)
    np.testing.assert_allclose(independent.p, target, atol=2e-15, rtol=0.0)
    np.testing.assert_allclose(independent.d, direction, atol=2e-15, rtol=0.0)
