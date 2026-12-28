"""Exact controls for the two-stop Family A theorem in Work 02.2."""

from math import asin, cos, pi, radians, sin, sqrt, tau

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from grashof_workspace.pointing_families.limited_a import (
    ClosedInterval,
    bearing_requirement,
    classify,
    direction,
    elbow_radius_intervals,
    yaw_bearing_set,
)
from grashof_workspace.pointing_families.limits import (
    LiftedIntervalSet,
    PhysicalJointLimit,
)
from grashof_workspace.pointing_families.source import fk


def _poe_reference(lengths, q):
    """Fixed-specification A chain, independent of the production registry."""
    offsets = np.cumsum([0.0, *lengths])
    transform = np.eye(4)
    for axis_name, slot, angle in zip("zyyzy", (0, 0, 1, 2, 2), q, strict=True):
        axis = np.array([0.0, 1.0, 0.0] if axis_name == "y" else [0.0, 0.0, 1.0])
        point = np.array([offsets[slot], 0.0, 0.0])
        rotation = Rotation.from_rotvec(angle * axis).as_matrix()
        screw = np.eye(4)
        screw[:3, :3] = rotation
        screw[:3, 3] = point - rotation @ point
        transform = transform @ screw
    position = (transform @ np.array([sum(lengths), 0.0, 0.0, 1.0]))[:3]
    return position, transform[:3, 0]


def _assert_witness(lengths, target, pointing, result):
    assert result.decision == "YES"
    assert result.q is not None
    source = fk("A", lengths, result.q)
    independent_position, independent_direction = _poe_reference(lengths, result.q)
    np.testing.assert_allclose(source.position, target, atol=3e-14, rtol=0)
    np.testing.assert_allclose(source.direction, pointing, atol=3e-14, rtol=0)
    np.testing.assert_allclose(independent_position, target, atol=3e-14, rtol=0)
    np.testing.assert_allclose(independent_direction, pointing, atol=3e-14, rtol=0)


def test_elbow_image_keeps_disconnected_contacts_and_full_turn():
    contacts = elbow_radius_intervals(1.0, 1.0, ((0.0, 0.0), (pi, pi)))
    assert contacts == (ClosedInterval(0.0, 0.0), ClosedInterval(2.0, 2.0))
    assert elbow_radius_intervals(1.0, 1.0, ((-pi, pi),)) == (
        ClosedInterval(0.0, 2.0),
    )
    ordinary = elbow_radius_intervals(1.0, 1.0, ((radians(80), radians(140)),))
    np.testing.assert_allclose(
        (ordinary[0].low, ordinary[0].high),
        (0.6840402866513374, 1.532088886237956),
        atol=4e-16,
        rtol=0,
    )


def test_yaw_set_preserves_seam_and_antipodal_sector():
    sectors = yaw_bearing_set(((radians(345), radians(375)),))
    assert not sectors.full
    for phase in (0.0, radians(10), radians(350), pi, radians(170), radians(190), tau):
        assert sectors.contains(phase)
    assert not sectors.contains(pi / 2)
    assert yaw_bearing_set(((-pi / 2, pi / 2),)).full


def test_worked_slice_full_none_and_narrow_partial():
    lengths = (1.0, 1.0, 0.25)
    elbow = ((radians(80), radians(140)),)
    yaw = ((radians(-15), radians(15)),)
    assert classify(lengths, (1, 0, 0), yaw, elbow).kind == "FULL"
    assert classify(lengths, (-1, 0, 0), yaw, elbow).kind == "FULL"
    no_direction = classify(lengths, (0, 1, 0), yaw, elbow)
    assert no_direction.kind == "NONE"
    assert no_direction.method == "all nonvertical wrist bearings miss the yaw sectors"
    narrow = classify(
        lengths, (1, 0, 0), ((radians(-14), radians(14)),), elbow
    )
    assert narrow.kind == "PARTIAL"
    assert narrow.feasible_direction is not None
    assert narrow.excluded_direction is not None


def test_worked_slice_tangent_exclusion_and_outward_witness():
    lengths = (1.0, 1.0, 0.25)
    target = np.array([1.0, 0.0, 0.0])
    yaw = ((radians(-14), radians(14)),)
    elbow = ((radians(80), radians(140)),)
    admitted = direction(lengths, target, (1, 0, 0), yaw, elbow)
    _assert_witness(lengths, target, np.array([1.0, 0.0, 0.0]), admitted)

    half_width = asin(lengths[2])
    tangent = np.array([sin(half_width), -cos(half_width), 0.0])
    excluded = direction(lengths, target, tangent, yaw, elbow)
    assert excluded.decision == "NO"
    assert excluded.method == "yaw sectors exclude the wrist bearing"


@pytest.mark.parametrize("q3", [radians(80), radians(140)])
def test_elbow_endpoints_are_closed_physical_tangencies(q3):
    radius = sqrt(2 + 2 * cos(q3))
    lengths = (1.0, 1.0, 0.0)
    target = np.array([radius, 0.0, 0.0])
    result = direction(
        lengths,
        target,
        (0, 0, 1),
        ((0.0, 0.0),),
        ((radians(80), radians(140)),),
    )
    _assert_witness(lengths, target, np.array([0.0, 0.0, 1.0]), result)


def test_signed_bearings_vertical_wrist_and_radius_zero_fold():
    free_elbow = ((0.0, tau),)
    for target in ((1, 0, 0), (-1, 0, 0)):
        result = direction(
            (1.0, 1.0, 0.0), target, (0, 0, 1), ((0.0, 0.0),), free_elbow
        )
        _assert_witness((1.0, 1.0, 0.0), np.array(target), np.array([0, 0, 1]), result)

    vertical = direction(
        (1.0, 1.0, 0.0),
        (0, 0, 1),
        (1, 0, 0),
        ((0.3, 0.3),),
        free_elbow,
    )
    _assert_witness(
        (1.0, 1.0, 0.0), np.array([0, 0, 1]), np.array([1, 0, 0]), vertical
    )

    folded = direction(
        (1.0, 1.0, 0.0),
        (0, 0, 0),
        (0, 1, 0),
        ((0.7, 0.7),),
        ((pi, pi),),
    )
    _assert_witness(
        (1.0, 1.0, 0.0), np.zeros(3), np.array([0, 1, 0]), folded
    )


def test_r_equals_c_semicircle_and_closed_vertical_contact():
    lengths = (1.0, 1.0, 0.25)
    target = (0.25, 0.0, 0.0)
    requirement = bearing_requirement(target, lengths[2])
    assert requirement.kind == "semicircle"
    assert requirement.half_width == pi / 2
    limited = classify(lengths, target, ((0.0, 0.0),), ((0.0, tau),))
    assert limited.kind == "PARTIAL"
    assert classify(
        lengths, target, ((-pi / 2, pi / 2),), ((0.0, tau),)
    ).kind == "FULL"


def test_zero_offset_is_exact_free_direction_limit():
    elbow = ((0.0, tau),)
    assert classify(
        (1.0, 1.0, 0.0), (1, 0, 0), ((0.0, 0.0),), elbow
    ).kind == "FULL"
    assert classify(
        (1.0, 1.0, 0.0), (0, 1, 0), ((0.0, 0.0),), elbow
    ).kind == "NONE"


def test_full_turn_equivalence_scale_invariance_and_nested_profiles():
    lengths = (1.0, 1.0, 0.25)
    target = np.array([1.0, 0.0, 0.0])
    elbow = ((radians(80), radians(140)),)
    centered = classify(lengths, target, ((radians(-15), radians(15)),), elbow)
    lifted = classify(lengths, target, ((radians(345), radians(375)),), elbow)
    assert centered.kind == lifted.kind == "FULL"

    for scale in (0.01, 100.0):
        scaled = classify(
            tuple(scale * value for value in lengths),
            scale * target,
            ((radians(-15), radians(15)),),
            elbow,
        )
        assert scaled.kind == centered.kind

    narrow = classify(
        lengths, target, ((radians(-14), radians(14)),), elbow
    )
    assert narrow.kind == "PARTIAL"
    assert centered.kind == "FULL"


def test_free_travel_recovers_the_ideal_shell_for_directions_and_spheres():
    lengths = (1.0, 0.8, 0.3)
    yaw = ((-pi, pi),)
    elbow = ((-pi, pi),)
    inner, outer = 0.2, 1.8
    rng = np.random.default_rng(20261216)
    for _ in range(160):
        target = rng.uniform(-2.4, 2.4, 3)
        pointing = rng.normal(size=3)
        pointing /= np.linalg.norm(pointing)
        wrist_radius = np.linalg.norm(target - lengths[2] * pointing)
        expected = "YES" if inner <= wrist_radius <= outer else "NO"
        result = direction(lengths, target, pointing, yaw, elbow)
        assert result.decision == expected

    for target, expected in [
        ((1.0, 0.0, 0.0), "FULL"),
        ((0.3, 0.0, 0.0), "PARTIAL"),
        ((2.1, 0.0, 0.0), "PARTIAL"),
        ((0.1, 0.0, 0.0), "FULL"),
        ((3.0, 0.0, 0.0), "NONE"),
    ]:
        assert classify(lengths, target, yaw, elbow).kind == expected


def test_physical_limit_calibration_is_converted_to_source_coordinates():
    zero = 0.2
    yaw = PhysicalJointLimit(
        "shoulder yaw",
        1,
        LiftedIntervalSet.one(zero - radians(15), zero + radians(15)),
        calibration_sign=-1,
        calibration_zero=zero,
    )
    elbow = PhysicalJointLimit(
        "elbow",
        3,
        LiftedIntervalSet.one(radians(80), radians(140)),
    )
    result = classify((1.0, 1.0, 0.25), (1, 0, 0), yaw, elbow)
    assert result.kind == "FULL"


def test_failed_full_is_none_or_unknown_until_both_witnesses_exist():
    radial_none = classify(
        (1.0, 1.0, 0.25),
        (3, 0, 0),
        ((-pi, pi),),
        ((radians(80), radians(140)),),
    )
    assert radial_none.kind == "NONE"
    assert radial_none.feasible_direction is None
    assert "disjoint" in radial_none.method


def test_closed_yaw_seam_is_the_same_endpoint_for_point_and_sphere_queries():
    lengths = (1.0, 1.0, 0.25)
    target = (1.0, 0.25, 0.0)
    yaw = (-0.5, 0.0)
    elbow = (-pi, pi)
    assert direction(lengths, target, (0.0, 1.0, 0.0), yaw, elbow).decision == "YES"
    assert direction(lengths, target, (0.0, -1.0, 0.0), yaw, elbow).decision == "NO"
    assert classify(lengths, target, yaw, elbow).kind == "PARTIAL"


def test_free_travel_retains_sub_ulp_tool_offset_and_folded_radial_width():
    free = (-pi, pi)
    tiny = 2.0**-54
    lengths = (1.0, 1.0, tiny)
    assert direction(lengths, (2.0, 0.0, 0.0), (-1.0, 0.0, 0.0), free, free).decision == "NO"
    assert classify(lengths, (2.0, 0.0, 0.0), free, free).kind == "PARTIAL"

    folded = classify(
        (1.0, 1.0, 1e-10),
        (1e-9, 0.0, 0.0),
        free,
        (pi - 2e-9, pi - 1e-10),
    )
    assert folded.kind == "FULL"
    assert folded.radial_intervals[0].low > 0.0
    assert folded.radial_intervals[0].high > folded.radial_intervals[0].low


@pytest.mark.parametrize(
    ("yaw", "elbow"),
    [
        (((1.0, -1.0),), ((0.0, pi),)),
        (((0.0, pi),), ((float("nan"), pi),)),
        ((), ((0.0, pi),)),
    ],
)
def test_invalid_domains_are_rejected(yaw, elbow):
    with pytest.raises(ValueError):
        classify((1.0, 1.0, 0.25), (1, 0, 0), yaw, elbow)
