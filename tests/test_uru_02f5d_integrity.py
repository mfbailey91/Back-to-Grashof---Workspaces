"""D1 independent accepted controls and resealed negative witnesses."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_uru_02f5d_elbow_labels import both
from grashof_workspace.pointing_families.uru_02f3.directions import heading
from grashof_workspace.pointing_families.uru_02f5c import disk, missing
from grashof_workspace.pointing_families.uru_02f5d.boundary_checks import certify_section
from grashof_workspace.pointing_families.uru_02f5d.verify_discovery import verify_discovery, verify_exclusion
from uru_02f5b_spatial import seal
from uru_02f5c_disk import physical
from uru_02f5c_sections import section


@pytest.fixture(scope="module")
def control_section():
    return section(Fraction(89,100))


@pytest.mark.parametrize("kind,reason",[
    ("width","width differs"),
    ("yaw","yaw ceiling differs"),
    ("missing outside","missing outside ray"),
    ("different inside radius","claimed radius"),
    ("active","active margins differ"),
])
def test_fixed_radius_publisher_recomputes_and_checks_scope(control_section,kind,reason):
    assert certify_section(control_section)==control_section
    edited=deepcopy(control_section)
    if kind=="width":
        edited["width"]=0.0
    elif kind=="yaw":
        edited["yaw_maximum_height"]=["99","100"]
    elif kind=="missing outside":
        edited["outside"]=None
    elif kind=="different inside radius":
        edited["inside"]=section(Fraction(91,100))["inside"]
    else:
        edited["active"]["circumference_interior_A2_B2"]=["0","0"]
    with pytest.raises(ValueError,match=reason):
        certify_section(edited)


def test_discovery_and_direction_have_independent_meanings():
    q=physical({"abc":["2/3","4/3","1/25"],"p":["9/25","-1/25","-24/25"],
                "stops":[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]})
    enclosure=disk.produce(q)
    genuine=missing.search(q,enclosure)
    assert verify_discovery(q,enclosure,genuine)
    ray=[203,-119,441]
    directed=heading(q,ray)
    fake=seal({**{k:v for k,v in genuine.items() if k!="sha256"},"ray":ray,"proof":directed,
               "source":"lifted-inverse-geometry","location":None,"attempts":0})
    assert verify_exclusion(q,ray,directed)
    assert not verify_discovery(q,enclosure,fake)


def test_geometric_epsilon_matches_all_four_physical_sign_controls():
    cases=both()
    assert {(row["side"],row["geometric_epsilon"]) for row in cases}=={(-1,-1),(-1,1),(1,-1),(1,1)}
    assert all(row["source_joint3"]*row["physical_J3_sign"]>0 for row in cases)
