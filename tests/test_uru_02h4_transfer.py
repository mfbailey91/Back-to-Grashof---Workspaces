"""Transfer the same physically verified incidence model to both new arms."""

from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, sections

CASES = (
    (("6/5", "6/5", "3/5"), Q(9, 5)),
    (("19/10", "9/10", "1/5"), Q(13, 5)),
)


@pytest.mark.parametrize(("lengths", "radius"), CASES)
def test_literal_transfer_closes_incidence_and_signed_pole_sections(lengths, radius):
    physical = make_profile(lengths, CLASSES["typical90"])
    graph = arm02.build(physical)
    assert graph["model"]["physical"] == physical
    audit = arm02.reopen(graph, physical)
    assert audit["incidence"]["counts"] == {"faces":12, "edges":28, "vertices":18, "strata":2, "supports":12}
    assert audit["directed_uses"] == 56
    for signed in (-1, 1):
        tangent = sections.line(graph, (-1, 0, signed*radius), (1, 0, signed*radius))
        control = records.unseal(sections.reopen(graph, tangent))
        assert control["status"] == "ACCEPT"
        assert control["intervals"] == []
        contact, = (control["events"][index] for index in control["contacts"])
        assert contact["parameter"] == ["1/2", "1/2"]
        assert len(contact["supports"]) == 4
        frame = records.unseal(sections.plane(graph, [0, 0, 1], signed*radius))
        assert frame["dimension"] == 0


def test_held_extra_profile_cannot_claim_the_transferred_topology():
    physical = make_profile(("19/10", "9/10", "21/100"), CLASSES["typical90"])
    with pytest.raises(ValueError):
        arm02.build(physical)
