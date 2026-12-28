from copy import deepcopy
from fractions import Fraction

import pytest

from grashof_workspace.pointing_families.uru_02e.bounds import Frame, Inner, exclusion, inside
from grashof_workspace.pointing_families.uru_02e.readback import SectionReadback
from grashof_workspace.pointing_families.uru_02e.section import (
    SectionSpec,
    build_section,
    seal,
    spatial_intervals,
)


@pytest.fixture(scope="module")
def section():
    return build_section(SectionSpec("control",(1.5,.75,.75),(-3.,-4.),4,1,-3.,depth=2,max_nodes=300))


def test_roots_and_complete_line_section(section):
    opened=SectionReadback(seal(section))
    assert opened.classify(-1.,0.)=="OUTSIDE_SECTION"
    assert opened.classify(2.9,2.9)=="OUT"
    assert sum(opened.area.values())==2*opened.unit**2
    assert opened.line_intervals((0.,-3.),(0.,3.))


def test_reject_deleted_leaf_after_rehash(section):
    bad=deepcopy(section)
    bad["cells"].pop()
    with pytest.raises(ValueError,match="unaccounted"):
        SectionReadback(seal(bad))


def test_reject_falsely_sealed_open_area(section):
    bad=deepcopy(section)
    cell=next(c for c in bad["cells"] if c["state"]=="OPEN")
    cell["state"]="OUT"
    cell["proof"]={"kind":"fake"}
    with pytest.raises(ValueError,match="rejection"):
        SectionReadback(seal(bad))


def test_reject_bridge_after_rehash(section):
    bad=deepcopy(section)
    excluded=next(c for c in bad["cells"] if c["state"]=="OUT")
    bad["geometry"]["inner"].append(excluded["id"])
    with pytest.raises(ValueError,match="geometry mask"):
        SectionReadback(seal(bad))


@pytest.mark.parametrize("scale",[1,2])
def test_independent_three_neighborhoods_keep_the_signed_wrist_forms(scale):
    frame=Frame.make((1.5*scale,.75*scale,.75*scale),(-3.,-4.))

    def tile(z0,z1):
        return tuple(Fraction(value)*scale for value in (".59711",z0,".59712",z1))

    assert inside(frame,spatial_intervals(tile(".11941",".11944")),Inner(.5,1.65,1,1))
    assert exclusion(frame,tile(".175",".215"),48)
    assert inside(frame,spatial_intervals(tile(".23883",".23886")),Inner(.5,-2.4,1,-1))
