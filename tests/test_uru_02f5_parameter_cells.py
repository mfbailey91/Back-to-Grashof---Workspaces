from copy import deepcopy
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))

from grashof_workspace.pointing_families.uru_02f.request import digest
from run_uru_02f5_parameter_cells import classify, geometry_bounds, verify_cell


def make_box(condition="finite", share=("1/3","3/5"), finger=("1/5","1/4")):
    return {"condition":condition,"band":[100,140],"yaw":14,"total_link_length":"2",
            "share":list(share),"finger":list(finger),"corner_profiles":["a","b","c","d"]}


def grades(box, values):
    return {(name,box["condition"]):value for name,value in zip(box["corner_profiles"],values,strict=True)}


def reseal(packet):
    packet["sha256"]=digest({k:v for k,v in packet.items() if k!="sha256"})
    return packet


def test_link_product_encloses_the_interior_stationary_point():
    result=geometry_bounds(["1/3","3/5"],["1/5","1/4"],[100,140],14)
    assert result["link_product"]==["8/9","1"]
    narrow=geometry_bounds(["1/9","1/3"],["1/5","1/4"],[100,140],14)
    assert narrow["link_product"]==["32/81","8/9"]
    mirror=geometry_bounds(["2/3","8/9"],["1/5","1/4"],[100,140],14)
    assert narrow==mirror


@pytest.mark.parametrize("condition",["free","finite"])
def test_uniform_empty_and_opposite_corners(condition):
    impossible=make_box(condition,finger=("1/2","3/5"))
    all_open=grades(impossible,["OPEN"]*4)
    packet=classify(impossible,all_open)
    assert packet["status"]=="EMPTY" and packet["uniform"] and verify_cell(packet,impossible,all_open)
    mixed=make_box(condition,finger=("1/5","3/10"))
    opposite=grades(mixed,["NONEMPTY","OPEN","OPEN","EMPTY"])
    packet=classify(mixed,opposite)
    assert packet["status"]=="MIXED" and not packet["uniform"] and verify_cell(packet,mixed,opposite)


def test_corner_agreement_does_not_promote_finite():
    finite=make_box(finger=("1/25","1/10"))
    evidence=grades(finite,["NONEMPTY"]*4)
    assert classify(finite,evidence)["status"]=="OPEN"
    free=make_box("free",finger=("1/25","1/10"))
    evidence=grades(free,["NONEMPTY"]*4)
    verified=classify(free,evidence)
    assert verified["status"]=="NONEMPTY" and verify_cell(verified,free,evidence)
    altered=deepcopy(verified)
    altered["box"]=finite
    assert not verify_cell(reseal(altered),finite,grades(finite,["NONEMPTY"]*4))


@pytest.mark.parametrize("field",["bounds","status","corner_grades","box"])
def test_resealed_changes_invalidate_the_packet(field):
    box=make_box()
    evidence=grades(box,["OPEN"]*4)
    packet=classify(box,evidence)
    if field=="bounds":
        packet[field]["free_finger_threshold"]=["0","1"]
    elif field=="status":
        packet[field]="EMPTY"
    elif field=="corner_grades":
        packet[field][0]="NONEMPTY"
    else:
        packet[field]["yaw"]=15
        box=make_box()
    assert not verify_cell(reseal(packet),box,evidence)


@pytest.mark.parametrize("bad",["14",[True,1],["1/3","1/3"],["2/3","1/3"],["0","1/2"]])
def test_reject_malformed_or_out_of_domain_boxes(bad):
    with pytest.raises(ValueError):
        geometry_bounds(bad,["1/25","1/5"],[100,140],14)
