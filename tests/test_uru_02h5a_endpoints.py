"""Regressions for rational request anchors beside algebraic section events."""

from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02h.brep import arm02, primitives, sections

X, Y, Z = map(Q, ("-0.984", "0.17825640917555725215970305794296469", "1.61"))
START = (X, Y, Z)
FINISH = (X, Q("0.2"), Z)
SPLIT = (X, Y + Q("1e-37"), Z)


@pytest.fixture(scope="module")
def arm():
    return arm02.build(arm02.physical_card())


def _labeled(packet, name):
    event, = (row for row in packet["events"] if name in row["request"])
    return event


def _span(packet):
    span, = packet["intervals"]
    start, finish = (packet["events"][span[key]] for key in ("start", "finish"))
    assert span["start_closed"] and span["finish_closed"]
    return start, finish


def _bounds(event):
    return tuple(map(Q, event["parameter"]))


def test_exact_start_and_nonzero_span_survive_adjacent_root(arm):
    packet = sections.line(arm, START, FINISH)
    assert packet["status"] == "ACCEPT"
    start, finish = _span(packet)
    assert start is _labeled(packet, "start")
    assert start["location"] == "EXACT" and _bounds(start) == (Q(0), Q(0))
    assert finish["location"] == "ISOLATED" and not finish["request"]
    assert finish["supports"] == ["middle-p-p"]
    assert Y + _bounds(finish)[0]*(FINISH[1]-Y) > SPLIT[1]
    assert packet["contacts"] == []


def test_reversal_and_split_recomposition_keep_same_boundary(arm):
    forward = sections.line(arm, START, FINISH)
    reverse = sections.line(arm, FINISH, START)
    prefix = sections.line(arm, START, SPLIT)
    suffix = sections.line(arm, SPLIT, FINISH)
    assert all(packet["status"] == "ACCEPT" for packet in (forward, reverse, prefix, suffix))
    pre_start, pre_finish = _span(prefix)
    assert _bounds(pre_start) == (Q(0), Q(0)) and _bounds(pre_finish) == (Q(1), Q(1))
    forward_start, forward_exit = _span(forward)
    reverse_entry, reverse_end = _span(reverse)
    suffix_start, suffix_exit = _span(suffix)
    assert forward_start is _labeled(forward, "start")
    assert reverse_end is _labeled(reverse, "finish")
    assert suffix_start is _labeled(suffix, "start")
    assert _bounds(reverse_entry) == tuple(1-v for v in reversed(_bounds(forward_exit)))
    assert _bounds(reverse_end) == (Q(1), Q(1))
    original = tuple(Y+v*(FINISH[1]-Y) for v in _bounds(forward_exit))
    rejoined = tuple(SPLIT[1]+v*(FINISH[1]-SPLIT[1]) for v in _bounds(suffix_exit))
    assert max(original[0], rejoined[0]) <= min(original[1], rejoined[1])
    assert sections.reopen(arm, forward) == forward


def test_proven_endpoint_contact_and_internal_tangency_stay_exact():
    graph = primitives.build("sphere", radius="1")
    for start, parameter, request in (((0, 1, 0), "0", ["start"]), ((-2, 1, 0), "1/2", [])):
        packet = sections.line(graph, start, (2, 1, 0))
        assert packet["status"] == "ACCEPT" and packet["intervals"] == []
        contact, = (packet["events"][index] for index in packet["contacts"])
        assert contact["parameter"] == [parameter, parameter]
        assert contact["location"] == "EXACT" and contact["features"] == ["sphere"]
        assert contact["request"] == request


def test_exhausted_budget_keeps_exact_request_marks_and_enclosure(arm):
    partial = sections.line(arm, START, FINISH, root_budget=225)
    assert partial["status"] == "PARTIAL"
    assert _labeled(partial, "start")["parameter"] == ["0", "0"]
    assert _labeled(partial, "finish")["parameter"] == ["1", "1"]
    assert partial["contacts"] == []
    unresolved, = partial["unresolved"]
    assert Q(unresolved[0]) == 0 and Q(unresolved[1]) > 0
    assert any(row["location"] == "UNRESOLVED" and not row["request"] for row in partial["events"])
    zero = sections.line(arm, START, FINISH, root_budget=0)
    assert zero["status"] == "PARTIAL" and zero["unresolved"] == [["0", "1"]]
    assert _labeled(zero, "start")["parameter"] == ["0", "0"]
    assert _labeled(zero, "finish")["parameter"] == ["1", "1"]
