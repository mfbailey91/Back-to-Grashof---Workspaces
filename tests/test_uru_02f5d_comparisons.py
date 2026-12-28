from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5d.balanced import (
    AXES, COAXIAL, SLOTS, TASK, describe, five_axis, radial_sets,
)
from grashof_workspace.pointing_families.uru_02f5d.balanced_verify import read_point


def stops(shoulder):
    return [[-170,170],[-shoulder,shoulder],[-135,135],[-180,180],[-120,120]]


@pytest.mark.parametrize("axis",range(3))
@pytest.mark.parametrize("side",(-1,1))
def test_straight_wrist_shell_contacts(axis,side):
    c=Q(1,5)
    for contact,expected in ((2-c,"Y"),(2-c+Q(1,1000),"N")):
        p=[0,0,0]
        p[axis]=side*contact
        assert read_point([1,1,c],stops(180),p)==("Y",expected)


@pytest.mark.parametrize("side",(-1,1))
@pytest.mark.parametrize("c",(Q(1,10),Q(1,5)))
def test_closed_polar_full_contact_on_narrow_sheet(side,c):
    p=[0,0,side*(2-c)]
    assert read_point([1,1,c],stops(90),p)==("Y","Y")


@pytest.mark.parametrize("delta",({"axes":(*AXES[:-1],"Z")},{"flange":"coaxial with lateral offset"},
                                  {"stops_deg":[[-170,170],[-90,90],[-135,135],[-180,180],[-120,120],[1,360]]},
                                  {"angles":{"offsets":[0,0,0,0,0,12]}}))
def test_flange_calibration_changes_require_another_architecture(delta):
    original=dict(axes=AXES,slots=SLOTS,flange=COAXIAL,task=TASK,
                  family="A",abc=[1,1,"1/10"],stops_deg=[*stops(90),[-360,360]])
    assert five_axis(original)["stops"]==stops(90)
    with pytest.raises(ValueError):
        five_axis({**original,**delta})


def test_connected_band_cannot_be_replaced_by_parent_separate_bands():
    changed=stops(90)
    changed[2]=[[-175,-120],[120,175]]
    assert describe(changed,(1,1,Q(1,10))) is None


def test_narrow_shoulder_counterexample_to_wide_shell_transfer():
    p=(-1,Q(1,5),0)
    assert read_point([1,1,Q(1,10)],stops(180),p)==("Y","Y")
    assert read_point([1,1,Q(1,10)],stops(90),p)==("Y","N")


def test_exact_degenerate_original_intervals():
    _,f=radial_sets(Q(8,5),Q(3,5),Q(4,5))
    assert f==[]
    _,f=radial_sets(Q(3,2),Q(3,4),Q(3,4))
    assert [r["kind"] for r in f]==["point","sphere"]
    assert f[1]["lo"]["rational"]==f[1]["hi"]["rational"]=="3/2"


def test_arbitrary_degree_stops_use_literal_angles():
    a,b,c=Q(3,2),Q(3,4),Q(3,4)
    reach100,full100=radial_sets(a,b,c,Q(100))
    reach137,full137=radial_sets(a,b,c,Q(137))
    reach170,full170=radial_sets(a,b,c,Q(170))
    assert reach100[0]["lo"]["value"]>reach137[0]["lo"]["value"]>reach170[0]["lo"]["value"]
    assert full100==full137==full170==[]
    assert describe(stops(180),(a,b,c))["kind"]=="radial"
