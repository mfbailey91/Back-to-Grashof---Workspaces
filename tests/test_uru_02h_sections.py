"""Directed physical strata and independently verified 02H.0 section packets."""

from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h import sections

LENGTHS = (Q(8, 5), Q(6, 5), Q(1, 5))
ARM = make_profile(LENGTHS, CLASSES["typical90"])

REVIEW = [
    (("13/5", 0, 0), ("5/2", 0, 0), 1, 0),
    (("13/5", 0, 0), ("27/10", 0, 0), 0, 1),
    ((-1, 0, "8/5"), (-1, "3/10", "8/5"), 1, 1),
    ((0, 0, 2), (1, 0, 2), 1, 0),
    ((0, 0, 0), (2, 0, 0), 1, 0),
    ((2, 0, 1), (2, 1, 1), 1, 0),
]


@pytest.mark.parametrize("p,q,spans,contacts", REVIEW)
def test_review_segments_reopen_in_both_directions(p, q, spans, contacts):
    forward = sections.reopen(ARM, sections.cut(ARM, p, q))
    reverse = sections.reopen(ARM, sections.cut(ARM, q, p))
    assert forward["status"] == reverse["status"] == "ACCEPT"
    assert (len(forward["intervals"]), len(forward["contacts"])) == (spans, contacts)
    assert sections.reversed_packet(forward) == reverse


def test_outside_request_remains_distinct_at_an_outer_singleton():
    packet = sections.reopen(ARM, sections.cut(ARM, ("13/5", 0, 0), ("27/10", 0, 0)))
    assert packet["intervals"] == []
    event, = (item for item in packet["events"] if item["request"] == "start")
    assert event == {"parameter": ["0", "0"], "location": "EXACT", "dimension": 0,
                     "features": ["radial-outer"], "reflections": [], "request": "start",
                     "left": "OUTSIDE_REQUEST", "point": "YES", "right": "NO"}
    assert packet["contacts"] == [0]


def test_exact_rear_tangent_and_scaled_nearby_chords():
    for scale in (Q(1, 1000), Q(1), Q(1000)):
        physical = make_profile(tuple(x * scale for x in LENGTHS), CLASSES["typical90"])
        for shift, spans, contacts in ((-Q(1, 10**24), 0, 0), (Q(0), 0, 1), (Q(1, 10**24), 1, 0)):
            x = (-1 + shift) * scale
            packet = sections.reopen(physical, sections.cut(physical,
                                     (x, 0, scale * Q(7, 5)), (x, 0, scale * Q(9, 5))))
            assert packet["status"] == "ACCEPT"
            assert (len(packet["intervals"]), len(packet["contacts"])) == (spans, contacts)
            if contacts:
                event = packet["events"][packet["contacts"][0]]
                assert (event["parameter"], event["features"], event["left"], event["right"]) == (
                    ["1/2", "1/2"], ["rear-cap"], "NO", "NO")


@pytest.mark.parametrize("target", ("grade", "feature", "request", "contact", "location", "enclosure", "partial"))
def test_resealed_section_mutations_do_not_reopen(target):
    body = records.unseal(sections.cut(ARM, ("13/5", 0, 0), ("27/10", 0, 0)))
    event = body["events"][0]
    if target == "grade":
        event["left"] = "NO"
    elif target == "feature":
        event["features"] = []
    elif target == "request":
        event["request"] = "interior"
    elif target == "contact":
        body["contacts"] = []
    elif target == "location":
        event["location"] = "ISOLATED"
    elif target == "enclosure":
        event["parameter"] = ["0", "1/1000000000000"]
    else:
        body["status"] = "PARTIAL"
        body["unresolved"] = [["0", "1"]]
    with pytest.raises(ValueError):
        sections.reopen(ARM, records.sealed(body))


def test_development_root_budget_returns_reversible_explicit_hold():
    p, q = (-1, 0, "8/5"), (-1, "3/10", "8/5")
    packet = sections.reopen(ARM, sections.cut(ARM, p, q, root_budget=0))
    assert packet["status"] == "PARTIAL"
    assert packet["unresolved"] == [["0", "1"]]
    assert packet["intervals"] == []
    assert sections.reversed_packet(packet) == sections.cut(ARM, q, p, root_budget=0)


@pytest.mark.parametrize("p,q,budget", (
    (("4/5", 0, "23/10"), ("4/5", 0, "12/5"), 1),  # whole span is feasible
    ((-1, 0, "8/5"), (-1, "3/10", "8/5"), 1),  # only the reader can separate the events
    (("-99/100", "0.15089800062523", "81/50"), ("-99/100", "3/10", "81/50"),
     sections.DEFAULT_BUDGET),  # writer root enclosure touches t = 0
))
def test_unseparated_boxes_never_replace_request_endpoints_or_create_contacts(p, q, budget):
    packet = sections.reopen(ARM, sections.cut(ARM, p, q, root_budget=budget))
    assert packet["status"] == "PARTIAL"
    assert packet["unresolved"] == [["0", "1"]]
    assert packet["contacts"] == packet["intervals"] == []
    first, last = packet["events"][0], packet["events"][-1]
    assert (first["request"], first["parameter"], first["left"]) == ("start", ["0", "0"], sections.OUTSIDE)
    assert (last["request"], last["parameter"], last["right"]) == ("end", ["1", "1"], sections.OUTSIDE)
    reverse = sections.reopen(ARM, sections.cut(ARM, q, p, root_budget=budget))
    assert reverse == sections.reversed_packet(packet)


def test_fully_admitted_span_recovers_at_normal_budget():
    packet = sections.reopen(ARM, sections.cut(ARM, ("4/5", 0, "23/10"), ("4/5", 0, "12/5")))
    assert packet["status"] == "ACCEPT" and packet["contacts"] == []
    span, = packet["intervals"]
    assert (span["start"], span["finish"], span["start_closed"], span["finish_closed"]) == (0, 1, True, True)


def test_equatorial_inactive_factor_near_endpoint_does_not_break_replay():
    physical = make_profile((Q(6, 5), Q(6, 5), Q(3, 5)), CLASSES["typical90"])
    # At h < 0 the reader drops an inactive circle factor. Its root in
    # the writer's first enclosure still prevents endpoint separation.
    p, q = ("6/5", "0.3913451576031247", "6/5"), ("6/5", "2/5", "6/5")
    packet = sections.reopen(physical, sections.cut(physical, p, q))
    assert packet["status"] == "PARTIAL" and packet["unresolved"] == [["0", "1"]]
    assert packet["intervals"] == packet["contacts"] == []
    assert sections.reversed_packet(packet) == sections.reopen(physical, sections.cut(physical, q, p))


@pytest.mark.parametrize("sign", (-1, 1))
@pytest.mark.parametrize("start,finish,t,reflections", (
    ((0, 0), ("1/10", 0), "0", []),
    ((0, "-1/10"), (0, "1/5"), "1/3", ["y-sign"]),
    (("-1/10", "-1/10"), ("1/5", "1/5"), "1/3", ["y-sign"]),
))
def test_polar_plane_tangency_preserves_all_incident_features(sign, start, finish, t, reflections):
    z = sign * Q(13, 5)
    p, q = (*start, z), (*finish, z)
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    assert packet["status"] == "ACCEPT" and packet["intervals"] == []
    index, = packet["contacts"]
    event = packet["events"][index]
    assert event["parameter"] == [t, t] and event["location"] == "EXACT"
    assert event["reflections"] == reflections
    assert event["features"] == ["middle-lateral", "radial-outer", "rear-cap", "rear-join"]
    assert (event["left"], event["point"], event["right"]) == (
        sections.OUTSIDE if t == "0" else "NO", "YES", "NO")
    assert sections.reversed_packet(packet) == sections.reopen(ARM, sections.cut(ARM, q, p))


def test_polar_plane_near_miss_retains_only_the_reflection():
    x, z = Q(1, 10**50), Q(13, 5)
    packet = sections.reopen(ARM, sections.cut(ARM, (x, -1, z), (x, 2, z)))
    assert packet["status"] == "ACCEPT" and packet["contacts"] == packet["intervals"] == []
    _, reflection, _ = packet["events"]
    assert reflection["reflections"] == ["y-sign"] and reflection["features"] == []
    assert reflection["point"] == "NO"


@pytest.mark.parametrize("sign", (-1, 1))
def test_signed_axial_span_from_origin_binds_the_inner_boundary_and_outer_join(sign):
    p, q = (0, 0, 0), (0, 0, sign * 3)
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    assert packet["status"] == "ACCEPT" and packet["contacts"] == []
    span, = packet["intervals"]
    assert span["start_closed"] and span["finish_closed"]
    inner, outer = (packet["events"][span[label]] for label in ("start", "finish"))
    assert (inner["features"], inner["left"], inner["point"], inner["right"]) == (
        ["radial-inner"], "NO", "YES", "YES")
    # Check the two rational sides of r = c + sqrt(a² + b² - sqrt(2) ab)
    # using exact signs, independently of both square-root enclosures.
    a, b, c = LENGTHS
    lo, hi = (3 * Q(t) for t in inner["parameter"])
    assert c < lo < hi and (hi - c)**2 < a*a + b*b
    assert (a*a + b*b - (lo - c)**2)**2 > 2*a*a*b*b > (a*a + b*b - (hi - c)**2)**2
    assert outer["parameter"] == ["13/15", "13/15"]
    assert outer["features"] == ["middle-lateral", "radial-outer", "rear-cap", "rear-join"]
    assert (outer["left"], outer["point"], outer["right"]) == ("YES", "YES", "NO")
    assert sections.reversed_packet(packet) == sections.reopen(ARM, sections.cut(ARM, q, p))


def test_full_axial_diameter_preserves_the_inner_gap_and_both_poles():
    p, q = (0, 0, -3), (0, 0, 3)
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    assert packet["status"] == "ACCEPT" and packet["contacts"] == []
    low, high = packet["intervals"]
    events = packet["events"]
    assert events[low["start"]]["parameter"] == ["1/15", "1/15"]
    assert events[high["finish"]]["parameter"] == ["14/15", "14/15"]
    assert events[low["finish"]]["features"] == events[high["start"]]["features"] == ["radial-inner"]
    origin, = events[low["finish"] + 1:high["start"]]
    assert origin["parameter"] == ["1/2", "1/2"] and origin["reflections"] == ["z-reflection"]
    assert origin["left"] == origin["point"] == origin["right"] == "NO"
    assert sections.reversed_packet(packet) == sections.reopen(ARM, sections.cut(ARM, q, p))


@pytest.mark.parametrize("y_sign,z_sign", ((1, 1), (-1, 1), (1, -1), (-1, -1)))
@pytest.mark.parametrize("x,count", (("-0.98176930361464967", 1), ("-0.98176930361464968", 2), ("-0.99", 2)))
def test_signed_near_onset_and_true_double_spans(x, count, y_sign, z_sign):
    p, q = (x, 0, z_sign * Q(8, 5)), (x, y_sign * Q(3, 10), z_sign * Q(8, 5))
    cut = sections.reopen(ARM, sections.cut(ARM, p, q))
    assert cut["status"] == "ACCEPT"
    assert len(cut["intervals"]) == count
    assert not cut["contacts"]
    assert sections.reversed_packet(cut) == sections.reopen(ARM, sections.cut(ARM, q, p))


def test_full_outer_singleton_can_coincide_with_a_reflection_cut():
    p, q = (Q(13, 5), Q(-1, 10), 0), (Q(13, 5), Q(1, 10), 0)
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    event = packet["events"][packet["contacts"][0]]
    assert packet["intervals"] == []
    assert event["features"] == ["radial-outer"]
    assert event["reflections"] == ["y-sign"]
    assert event["parameter"] == ["1/2", "1/2"]


def test_very_close_but_distinct_rear_events_and_widened_root_mutations():
    p, q = (-1 + Q(1, 10**50), 0, Q(7, 5)), (-1 + Q(1, 10**50), 0, Q(9, 5))
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    span, = packet["intervals"]
    first, second = (packet["events"][span[i]] for i in ("start", "finish"))
    separation = Q(second["parameter"][0]) - Q(first["parameter"][1])
    assert 0 < separation < Q(1, 10**23)
    for amount in (Q(1, 10**30), Q(1, 100)):
        changed = records.unseal(sections.cut(ARM, p, q))
        left = changed["events"][span["start"]]
        left["parameter"][1] = str(Q(left["parameter"][1]) + amount)
        with pytest.raises(ValueError):
            sections.reopen(ARM, records.sealed(changed))


def test_same_physical_roots_under_split_and_affine_reparameterization():
    p, q = (Q(-99, 100), 0, Q(8, 5)), (Q(-99, 100), Q(3, 10), Q(8, 5))
    outer = sections.reopen(ARM, sections.cut(ARM, p, q))
    start_scale, finish_scale = Q(1, 100), Q(99, 100)
    small = sections.reopen(ARM, sections.cut(
        ARM, (p[0], q[1] * start_scale, p[2]), (p[0], q[1] * finish_scale, p[2]),
    ))
    for large_event, small_event in zip(
        (event for event in outer["events"] if event["features"]),
        (event for event in small["events"] if event["features"]), strict=True,
    ):
        lo, hi = map(Q, large_event["parameter"])
        a, b = (start_scale + (finish_scale - start_scale) * Q(t) for t in small_event["parameter"])
        assert max(lo, a) <= min(hi, b)
        assert large_event["features"] == small_event["features"]
    middle = (p[0], q[1] / 4, p[2])
    lower = sections.reopen(ARM, sections.cut(ARM, p, middle))
    upper = sections.reopen(ARM, sections.cut(ARM, middle, q))
    assert lower["events"][-1]["point"] == upper["events"][0]["point"] == "YES"
    assert sum(len(packet["intervals"]) for packet in (lower, upper)) == len(outer["intervals"]) + 1


def test_clipped_rear_root_at_endpoints_keeps_physical_owner():
    p, q = (-1, Q(1, 10**10), Q(8, 5)), (-Q(4, 5), Q(1, 10**10), Q(19, 10))
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    span, = packet["intervals"]
    physical, clipped = (packet["events"][span[i]] for i in ("start", "finish"))
    assert physical["features"] == ["rear-cap"] and physical["request"] == "interior"
    assert clipped["features"] == [] and clipped["request"] == "end"
    assert 0 < Q(physical["parameter"][0]) < Q(1, 10**10)


@pytest.mark.parametrize("y_sign,z_sign", ((1, 1), (-1, 1), (1, -1), (-1, -1)))
def test_exact_symbolic_circle_tangency_does_not_split_the_span(y_sign, z_sign):
    from grashof_workspace.pointing_families.uru_02h import sections_circle

    for start, finish in ((0, Q(3, 10)), (Q(3, 10), 0)):
        packet = sections_circle.reopen_circle_tangent(
            ARM, sections_circle.circle_tangent(ARM, start, finish, sign_y=y_sign, sign_z=z_sign))
        span, = packet["intervals"]
        assert (span["start"], span["finish"]) == (0, 2)
        assert packet["contacts"] == []
        event = packet["events"][1]
        assert (event["left"], event["point"], event["right"]) == ("YES", "YES", "YES")
        assert event["features"] == ["middle-lateral"]
        changed = records.unseal(packet)
        changed["events"][1]["right"] = "NO"
        with pytest.raises(ValueError):
            sections_circle.reopen_circle_tangent(ARM, records.sealed(changed))
