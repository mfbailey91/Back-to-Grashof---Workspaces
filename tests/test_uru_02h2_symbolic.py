"""The exact equatorial tangent remains incident to one continuous allowed span."""

from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02
from grashof_workspace.pointing_families.uru_02h.brep.arm_support import physical_card
from grashof_workspace.pointing_families.uru_02h.brep.symbolic import circle_tangent, reopen


@pytest.mark.parametrize("sy,sz", ((1, 1), (-1, 1), (-1, -1), (1, -1)))
def test_exact_algebraic_contact_survives_reflection_and_reversal(sy, sz):
    graph = arm02.build(physical_card())
    first = circle_tangent(graph, 0, "3/10", y_sign=sy, z_sign=sz)
    second = circle_tangent(graph, "3/10", 0, y_sign=sy, z_sign=sz)
    assert first["status"] == second["status"] == "ACCEPT"
    assert first["spans"] == second["spans"] == [["0", "1"]]
    assert len(first["touches"]) == len(second["touches"]) == 1
    assert first["touches"][0]["left"] == first["touches"][0]["right"] == "YES"
    lo, hi = first["touches"][0]["parameter"]
    from fractions import Fraction as Q

    assert second["touches"][0]["parameter"] == [str(1-Q(hi)), str(1-Q(lo))]
    assert reopen(graph, first) == first


def test_resealed_removed_contact_does_not_reopen():
    graph = arm02.build(physical_card())
    wire = circle_tangent(graph, 0, "3/10")
    changed = deepcopy(records.unseal(wire))
    changed["touches"].clear()
    with pytest.raises(ValueError):
        reopen(graph, records.sealed(changed))
