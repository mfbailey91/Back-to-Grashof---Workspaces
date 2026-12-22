from math import pi, tau

import pytest

from grashof_workspace.pointing_families.uru_ideal_atlas.circular import AngleSet
from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query


def test_closed_seam_and_singleton_are_not_a_circle():
    subset = AngleSet.from_arcs([(-.2, .2), (pi, pi)])
    assert subset.kind == "ARCS"
    assert subset.pieces == 2
    assert subset.measure == pytest.approx(.4)
    assert subset.contains(0) and subset.contains(tau)
    assert not subset.contains(pi/2)
    singleton = AngleSet.from_arcs([(tau, tau)])
    assert singleton.kind == "FINITE" and singleton.pieces == 1
    assert singleton.contains(0) and not singleton.contains(1e-10)
    assert AngleSet.full().measure == tau


def test_complement_and_boolean_preserve_open_endpoints():
    half = AngleSet.from_arcs([(0, pi)])
    inverse = half.complement()
    assert not inverse.contains(0) and not inverse.contains(pi)
    assert inverse.contains(3*pi/2)
    assert half.union(inverse).kind == "FULL"
    assert half.intersection(inverse).kind == "EMPTY"
    reversed_arc = half.reflected()
    assert half.intersection(reversed_arc).kind == "FINITE"
    assert half.translated(pi).intersection(half).pieces == 2
    puncture = AngleSet.singleton(0).complement()
    assert puncture.kind == "ARCS" and not puncture.contains(0) and puncture.measure == tau


def test_reach_tool_and_elbow_use_separate_exact_inequalities():
    case = Query(("1", "0.68", "1"), ("1.32", "0", "0"))
    assert case.reachable and not case.tool_full and case.elbow_full
    case = Query(("1", "1", "1"), ("1", "0", "0"))
    assert case.reachable and case.tool_full and case.elbow_full
    outer = Query(("1", "1", "1"), ("3.000000000000000001", "0", "0"))
    assert not outer.reachable
    locked_offset = Query((1, 1, 0), (0, 0, 0))
    assert locked_offset.reachable and locked_offset.tool_full and not locked_offset.elbow_full
    assert locked_offset.dimensions[-1] == 0


def test_scale_preserves_exact_role_and_shifts_azimuth_only_by_rotation():
    common = [Query((f"1e{k}", f"1e{k}", f".25e{k}"), (f"1.5e{k}", 0, 0)) for k in (-6,0,6)]
    assert len({q.coordinates for q in common}) == 1
    assert all(q.reachable and q.tool_full and not q.elbow_full for q in common)
    assert Query((1, 1, .25), (0, 1.5, 0)).theta == pi/2
