from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from grashof_workspace.pointing_families.uru_02f5c import boundary, disk, geometry, missing
from project_uru_02f5c import coherent_reach
from publish_uru_02f5b_atlas import domain_overlay
from uru_02f5b_spatial import physical, seal
from uru_02f5b_long_band import audit_outside
from uru_02f5c_sections import section
from verify_uru_02f5c_integrity import reconstruct_row, cardinal


def test_literal_100_band_and_90_band_reject_fixed_120_assumption():
    raw={"abc":["19/25","31/25","6/25"],"p":["27/25","0","0"],
         "stops":[[-13,13],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}
    q=physical(raw)
    assert geometry.elbow_band(q)==(100,140)
    assert domain_overlay(raw)["outer_radius"]>1.08
    _, prior_outer=geometry.shell(Q(19,25),Q(31,25),(Q(120),Q(175)))
    assert prior_outer.hi-Q(6,25)<Q(27,25)
    changed={"abc":["2/3","4/3","49/200"],"p":[0,0,0],
             "stops":[[-16,16],[-170,170],[[-175,-90],[90,175]],[-165,165],[-165,165]]}
    assert Q(audit_outside(changed)["shell_unsquared"][0])>0
    assert all(Pointwise().calculate_full(physical({**changed,"p":[point,0,0]}))["strict_status"]=="YES"
               for point in ("11/10","6/5"))


def test_legacy_controls_reject_incomplete_duplicate_and_foreign_and_allow_order():
    q=boundary.profile((Q(89,100),0,0))
    rays=[[1,0,0],[-1,0,0],[0,0,1],[0,0,-1]]
    entries=[{"ray":r,"proof":heading(q,r)} for r in rays]
    cardinal(q,entries[::-1])
    with pytest.raises(ValueError,match="four signed"):
        cardinal(q,[])
    with pytest.raises(ValueError,match="roster"):
        cardinal(q,entries[:3]+[entries[2]])
    foreign=boundary.profile((Q(91,100),0,0))
    with pytest.raises(ValueError,match="does not match"):
        cardinal(foreign,entries)


def test_inherited_packet_rejects_foreign_physical_id_even_after_reseal():
    q=boundary.profile((Q(89,100),0,0))
    original=Pointwise().calculate_full(q)
    row={"physical_id":q.identity,"packet":original,"seconds":0}
    assert reconstruct_row(row,"b4",0)["grade"]=="YES"
    row["physical_id"]=boundary.profile((Q(91,100),0,0)).identity
    with pytest.raises(ValueError,match="another physical"):
        reconstruct_row(row,"b4",0)


def test_fixed_tip_autonomous_exclusion_requires_original_ray_and_every_branch():
    q=Request.create((Q(2,3),Q(4,3),Q(1,25)),(Q(9,25),-Q(1,25),-Q(24,25)),
                     stops=boundary.STOPS,units="degrees")
    positive=disk.produce(q)
    automatic=missing.search(q,positive)
    assert automatic["strict_status"]=="NO" and automatic["source"]=="disk-geometry"
    assert missing.verify(q,positive,automatic)
    malformed={**automatic,"ray":[automatic["ray"][0],-automatic["ray"][1],automatic["ray"][2]]}
    malformed=seal({k:v for k,v in malformed.items() if k!="sha256"})
    assert not missing.verify(q,positive,malformed)
    malformed=deepcopy(automatic)
    assert len(malformed["proof"]["certificate"]["branches"])>1
    malformed["proof"]["certificate"]["branches"].pop()
    malformed=seal({k:v for k,v in malformed.items() if k!="sha256"})
    assert not missing.verify(q,positive,malformed)


def test_direction_and_reach_cannot_assign_each_others_answer():
    assert coherent_reach("Y","N")==("U","Y","N")
    assert coherent_reach("O","N")==("U","O","N")
    assert coherent_reach("U","Y")==("Y","Y","Y")
    assert coherent_reach("N","O")==("U","N","N")
    with pytest.raises(ValueError,match="position NO"):
        coherent_reach("N","Y")


def test_domain_does_not_transplant_link_order_or_sheet():
    q=boundary.profile()
    packet=boundary.domain(q,"positive-X")
    assert boundary.verify_domain(q,packet,"positive-X")
    assert not boundary.verify_domain(q,packet,"negative-X-strip")
    p047=Request.create((Q(2,3),Q(4,3),Q(1,5)),(0,0,0),stops=boundary.STOPS,units="degrees")
    assert not boundary.verify_domain(p047,packet,"positive-X")


def test_closed_bound_and_strict_witness_cannot_be_replaced_by_endpoint_or_partial_cover():
    r=Q(9,10)
    result=section(r)
    assert Q(result["lower"])<Q(result["upper"]) and result["width"]<1e-5
    assert result["inside"]["disk"]["strict_status"]=="YES"
    assert result["outside"]["verification"]["strict_status"]=="NO"
    with pytest.raises(ValueError,match="incomplete"):
        boundary.verify_partition(r,Q(result["lower"]),result["partition"][:-1])
    with pytest.raises(ValueError,match="strictly fail"):
        boundary.check_strict_pair(r,Q(1),Q(0))
