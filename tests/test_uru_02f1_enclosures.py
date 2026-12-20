import copy
from itertools import pairwise

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f1.atlas_verify import (
    verify_chart_plan,
    verify_enclosure,
)
from grashof_workspace.pointing_families.uru_02f1.enclosures import chart_plan, solve_enclosure


def reseal(plan):
    plan["chart_id"] = digest({k:v for k,v in plan.items() if k != "chart_id"})


def test_indexed_ray_side_and_turn_changes_are_invalid_after_reseal():
    q = Request.create((1, 1, 1), (1, 0, 0), stops=(0, None, None, None, None))
    plan = chart_plan(q, "outer", 10**6)
    verify_chart_plan(q, plan)
    for key, value in (("ray", ["-1", "0"]), ("turn", 1)):
        changed = copy.deepcopy(plan)
        changed["axes"][0][0][0]["direction"][key] = value
        reseal(changed)
        with pytest.raises(ValueError, match="ray or lifted turn"):
            verify_chart_plan(q, changed)
    changed = copy.deepcopy(plan)
    changed["axes"][0][0][0]["endpoint"]["side"] = "upper"
    reseal(changed)
    with pytest.raises(ValueError, match="side"):
        verify_chart_plan(q, changed)


def test_opposite_transfer_lanes_are_held():
    q = Request.create((1, 1, .25), (0., 0., 1.1))
    a = solve_enclosure(q, "outer", 10**6)
    assert a["status"] == "YES"
    assert verify_enclosure(q, a)["transfer"] == "OPEN"
    b = solve_enclosure(q, "inner", 10**6)
    assert verify_enclosure(q, b)["transfer"] == "YES"
    with pytest.raises(ValueError, match="identity"):
        verify_enclosure(Request.create((1, 1, .25), (0., 0., 1.2)), b)


def test_directed_bounds_nest_for_reflection_and_periodic_widths():
    from fractions import Fraction as Q

    from grashof_workspace.pointing_families.uru_02f1.enclosures import (
        DENOMINATORS,
        coordinate_transport,
    )
    from grashof_workspace.pointing_families.uru_02f1.endpoints import LiftedRay

    q = Request.create((1., 1., .25), (0., 1., .5),
                       stops=((-163, 199), (-180, 180), (15, 145), None, None),
                       signs=(-1, 1, 1, 1, 1), offsets=(17, 0, 0, 0, 0))

    def directional_pairs(d, role):
        plan = chart_plan(q, role, d)
        verify_chart_plan(q, plan)
        assert coordinate_transport(plan["axes"], role) is not None
        return [tuple(LiftedRay(r["direction"]["anchor"], Q(r["direction"]["t"])) for r in bounds[0])
                for bounds in plan["axes"] if bounds is not None]

    for role in ("inner", "outer"):
        spans = [directional_pairs(d, role) for d in DENOMINATORS]
        for old, new in pairwise(spans):
            for (lo0, hi0), (lo1, hi1) in zip(old, new, strict=True):
                if role == "inner":
                    assert lo1.compare(lo0) <= 0 <= hi1.compare(hi0)
                else:
                    assert hi1.compare(hi0) <= 0 <= lo1.compare(lo0)
        assert spans[0][0][1].full_above(spans[0][0][0]) == 1
        assert spans[0][1][1].full_above(spans[0][1][0]) == 0
