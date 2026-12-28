import copy
import math
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from grashof_workspace.pointing_families.uru_02f5.bounds import I, offset_range
from grashof_workspace.pointing_families.uru_02f5.certificates import seal
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate, profile_theorem
from grashof_workspace.pointing_families.uru_02f5.verify import verify, verify_profile


FREE = ((-30, 30), None, ((-170, -90), (90, 170)), None, None)
FINITE = ((-13, 13), (-170, 170), ((-175, -120), (120, 175)), (-165, 165), (-165, 165))
AXES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def request(lengths, target, stops=FREE, **calibration):
    return Request.create(tuple(lengths), tuple(target), stops=stops, **calibration)


def checked(q):
    packet = evaluate(q)
    assert verify(q, packet)
    return packet


def profile(q):
    packet = profile_theorem(q)
    assert verify_profile(q, packet)
    return packet


@pytest.mark.parametrize(
    "c,x,status,margin,expected",
    (
        ("1/10", "899/1000", "YES", "outer_margin", Q(1, 1000)),
        ("1/10", "9/10", "YES", "outer_margin", 0),
        ("1/10", "901/1000", "NO", "outer_margin", -Q(1, 1000)),
        ("1/4", "501/1000", "YES", "yaw_margin", Q(1, 2000)),
        ("1/4", "1/2", "YES", "yaw_margin", 0),
        ("1/4", "499/1000", "NO", "yaw_margin", -Q(1, 2000)),
    ),
)
def test_closed_radial_and_yaw_contacts(c, x, status, margin, expected):
    q = request(("3/5", "4/5", c), (x, 0, 0))
    packet = checked(q)
    assert packet["status"] == status
    # Margins are serialized in normalized coordinates.
    scaled = str(expected / Q(7, 5))
    assert packet["proof"][margin] == [scaled, scaled]
    if status == "NO":
        ray = packet["missing_ray"]
        assert ray is not None
        direct = heading(q, ray)
        assert direct["strict_status"] == "NO" and verify_heading(q, ray, direct)


def test_closed_yaw_profile_contact_and_two_active_tip_constraints():
    length = ("3/5", "4/5", "1/3")
    q = request(length, ("2/3", 0, 0))
    assert profile(q)["contact"] == ["profile_yaw_margin"]
    assert profile(q)["status"] == "NONEMPTY"
    packet = checked(q)
    assert packet["status"] == "YES"
    assert packet["proof"]["outer_margin"] == ["0", "0"]
    assert packet["proof"]["yaw_margin"] == ["0", "0"]
    assert checked(request(length, ("667/1000", 0, 0)))["status"] == "NO"
    assert checked(request(length, ("666/1000", 0, 0)))["status"] == "NO"
    assert profile(request(("3/5", "4/5", "1001/3000"), (1, 0, 0)))["status"] == "EMPTY"
    assert profile(q)["symbolic_axial_witness"] == ["H", 0, 0]


def test_symbolic_radial_only_and_double_profile_contacts():
    # Equal links, exact cos(l)=-1/2 and cos(h/2)=1/6. The authored
    # degree API cannot spell h exactly, so verify the algebraic contact.
    cos_h = 2 * Q(1, 6) ** 2 - 1
    inner = Q(1, 3)
    outer = Q(1)
    finger = Q(1, 3)
    assert inner ** 2 == 2 + 2 * cos_h
    assert outer ** 2 == 2 + 2 * Q(-1, 2)
    r = outer - finger
    assert inner + finger == r
    assert r / 2 == finger  # Double contact with sin(30°)=1/2.
    assert r ** 2 / 2 > finger ** 2  # Radial-only contact at 45°.


@pytest.mark.parametrize("x,status,margin", (("1099/1000", "NO", "-1/1400"),
                                             ("11/10", "YES", "0"),
                                             ("1101/1000", "YES", "1/1400")))
def test_inner_shell_contact(x, status, margin):
    stops = ((-30, 30), None, ((-90, -60), (60, 90)), None, None)
    q = request(("3/5", "4/5", "1/10"), (x, 0, 0), stops)
    packet = checked(q)
    assert packet["status"] == status
    assert packet["proof"]["inner_margin"] == [margin, margin]


def test_free_wrist_pole_at_an_admitted_tip():
    stops = ((-30, 30), None, ((60, 120),), None, None)
    q = request(("3/10", "2/5", "1/100"), ("2/5", 0, "31/100"), stops)
    assert checked(q)["status"] == "YES"
    pole = (0, 0, 1)
    row = heading(q, pole)
    assert row["strict_status"] == "YES" and verify_heading(q, pole, row)
    # Q4 is arbitrary at this pole. Both independently substituted values
    # give the same physical tip and tool direction.
    for q4 in (-1.7, 0.9):
        src = (0.0, -math.pi/2, math.pi/2, q4, -math.pi/2)
        physical = fk("A", q.query.lengths, src)
        assert q.profile.admits_literal(src)
        assert math.dist(q.query.target, physical.position) < 1e-12
        assert math.dist(pole, physical.direction) < 1e-12


def test_equal_link_reference_threshold_and_zero_perturbation():
    stops = ((-14, 14), None, ((-140, -100), (100, 140)), None, None)
    under = profile(request((1, 1, "0.2504"), (1, 0, 0), stops))
    over = profile(request((1, 1, "0.2505"), (1, 0, 0), stops))
    lo, hi = (2 * float(Q(x)) for x in under["proof"]["finger_threshold"])
    assert abs((lo + hi) / 2 - 0.250425405) < 5e-10
    assert under["status"] == "NONEMPTY" and over["status"] == "EMPTY"
    # Exact equality between free axes and a closed full-turn lift is physical.
    full_turns = ((-14, 14), (-180, 180), stops[2], (-180, 180), (-180, 180))
    q0 = request((1, 1, "1/25"), ("19/20", 0, 0), stops)
    q1 = request((1, 1, "1/25"), ("19/20", 0, 0), full_turns)
    assert checked(q0)["proof"] == checked(q1)["proof"]
    assert checked(q0)["status"] == checked(q1)["status"] == "YES"


@pytest.mark.parametrize("sheet", (1, -1))
def test_offaxis_unequal_finite_nonstandard_band_and_fk(sheet):
    target = (sheet * Q("934214853/1025000000"), "913211/16015625", 0)
    q = request(("2/3", "4/3", "1/25"), target, FINITE)
    p = checked(q)
    assert p["method"] == "finite-two-elbow-containment"
    assert p["proof"]["sheet"] == sheet
    assert p["proof"]["shoulder_admitted"] is p["proof"]["wrist_admitted"] is True
    for ray in (*AXES, (1, 2, 3)):
        row = heading(q, ray)
        assert row["strict_status"] == "YES" and verify_heading(q, ray, row)
        src = tuple(row["witness"]["source"])
        assert q.profile.admits_literal(src)
        physical = fk("A", q.query.lengths, src)
        assert math.dist(q.query.target, physical.position) / q.query.scale < 1e-12
        assert math.dist(parse_ray(ray)[2], physical.direction) < 1e-12
    for multiplier in (Q(1, 10), Q(10)):
        scaled = request(tuple(x * multiplier for x in q.query.exact_lengths),
                         tuple(x * multiplier for x in q.query.exact_target), FINITE)
        assert checked(scaled)["proof"] == p["proof"]
        assert scaled.identity != q.identity and not verify(scaled, p)


@pytest.mark.parametrize("elbow", (((90, 170),), ((-170, -90),), ((450, 530),)))
def test_one_signed_band_and_calibrated_yaw_seam(elbow):
    stops = ((345, 405), None, elbow, (180, 540), (-180, 180))
    q = request(("3/5", "4/5", "1/10"), ("7/10", 0, 0), stops,
                signs=(-1, 1, -1, 1, -1), offsets=(375, 0, 0, 0, 0))
    assert checked(q)["method"] == "free-axes-containment"
    assert profile(q)["status"] == "NONEMPTY"
    for ray in (*AXES, (1, -2, 3)):
        row = heading(q, ray)
        assert row["strict_status"] == "YES" and verify_heading(q, ray, row)


@pytest.mark.parametrize(
    "joint,limit",
    (
        (0, (-14, 13)),
        (0, ((-13, -1), (1, 13))),
        (0, (-90, 90)),
        (1, (-540, 540)),
        (1, (0, 0)),
        (2, ((100, 140),)),
        (2, ((-175, -120), (120, 140), (141, 175))),
        (2, ((-175, -120), (120, 175), (480, 535))),
        (2, ((-180, -120), (120, 180))),
        (2, ((-175, 175),)),
        (3, (90, 90)),
        (4, (-85, 85)),
    ),
)
def test_unsupported_profiles_abstain(joint, limit):
    stops = list(FINITE)
    stops[joint] = limit
    q = request(("2/3", "4/3", "1/25"), (1, 0, 0), stops)
    assert checked(q)["method"] == "unsupported-profile"
    assert profile(q)["status"] == "OPEN"


@pytest.mark.parametrize("axis", (0, 1, 2))
def test_collapsed_geometry_abstains(axis):
    lengths = [Q(2, 3), Q(4, 3), Q(1, 25)]
    lengths[axis] = 0
    if axis<2:
        with pytest.raises(ValueError,match="a,b > 0"):
            request(lengths,(1, 0, 0),FINITE)
        return
    q = request(lengths, (1, 0, 0), FINITE)
    assert checked(q)["method"] == "unsupported-profile"
    assert profile(q)["status"] == "OPEN"


def test_stationary_offset_and_obtuse_wrist_counterexample():
    # (3, 2) has an interior extremum at sqrt(5) missed by a 2..3 endpoint check.
    offsets = offset_range(Q(3), Q(2), I.point(2), I.point(3))
    assert offsets.lo < Q(3, 4)
    assert offsets.hi == Q(7, 9)
    q = request((1, "1/2", "1/50"), ("21/40", 0, 0),
                ((-15, 15), *FINITE[1:]))
    packet = checked(q)
    assert packet["method"] == "finite-guard-open"
    low, high = map(Q, packet["proof"]["forearm_offset_cosine"])
    assert low <= high < 0
    assert max(map(Q,packet["proof"]["wrist_cap_margin"])) < 0


@pytest.mark.parametrize("x,grade", (("449/1000", "YES"),("9/20", "YES"),("451/1000", "OPEN")))
def test_closed_wrist_cap_containment_at_exact_equality(x, grade):
    # For equal links cos(beta)=s/2. The 120° wrist cap has cos(60°)^2=1/4.
    stops = ((-30, 30), None, ((-165, -90), (90, 165)), (-120, 120), (-120, 120))
    q = request((1, 1, "1/20"), (x, 0, 0), stops)
    packet = checked(q)
    assert packet["status"] == grade
    expected = str((Q(1, 2) - Q(x) - Q(1, 20))/2)
    assert packet["proof"]["wrist_cap_margin"] == [expected, expected]


def test_six_axis_success_does_not_exclude_an_oblique_failure():
    q = request((1, "4/5", "1/5"), ("7/8", 0, 0),
                ((-13, 13), (-170, 170), ((-140, -100), (100, 140)), (-165, 165), (-165, 165)))
    packet = checked(q)
    assert packet["method"] == "yaw-wedge-excluded"
    rays = (*AXES, (1, -4, 0), packet["missing_ray"])
    for ray,expected in zip(rays,("YES",)*6+("NO","NO"),strict=True):
        row=heading(q,ray)
        assert row["strict_status"]==expected and verify_heading(q,ray,row)


def test_mutated_resealed_margins_rays_and_physical_inputs_rejected():
    q = request(("3/5", "4/5", "1/4"), ("499/1000", 0, 0))
    packet = checked(q)
    for key, value in (
        ("physical_id", "0" * 64),
        ("length_scale", "1"),
        ("missing_direction", [1, 0, 0]),
        ("missing_ray", parse_ray((1, 0, 0))[0]),
        ("proof", {**packet["proof"], "yaw_margin": ["0", "0"]}),
        ("method", "free-axes-containment"),
    ):
        assert not verify(q, seal({**copy.deepcopy(packet), key: value}))
    altered = request(("4/5", "3/5", "1/4"), ("499/1000", 0, 0))
    assert not verify(altered, packet)
    wider = request(("3/5", "4/5", "1/4"), ("499/1000", 0, 0),
                    ((-31, 31), *FREE[1:]))
    assert not verify(wider, packet)
    assert not verify_profile(altered, profile(q))
