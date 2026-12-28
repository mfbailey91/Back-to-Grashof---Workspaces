"""Reproduce successor wire defects using genuine proof combinations."""
import json
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f3.transfers import COMPACT_STUDY, check_direction, check_study, compact_point
from reopen_uru_02f3a_study import reopen
from serve_uru_02f3 import point_wire

BASE = {
    "abc": [1, 1, .25], "p": [-1, 0, 0],
    "stops": [[-15, 15], [-170, 170], [[-140, -100], [100, 140]], [-165, 165], [-165, 165]],
}
R003 = {**BASE, "p": [1, 0, 0], "stops": [*BASE["stops"][:2], [[25, 40], [460, 500]], *BASE["stops"][3:]]}
LIMITED = FullPolicy(cells=24, use_family=False, use_obstructions=False, use_probes=False, auto_refine=False)


def download(point, section, mapping, physical=BASE, selected=None):
    def pack(value):
        return None if value is None else {**value, "record_json": encoded(value).decode()}
    packets = {"point":point,"sphere":point["effective_full"],"circle":section,"map":mapping}
    return json.loads(encoded({
        "schema":"uru.02f4a.pointwise-evidence.v2", "physical":physical, "selected":selected, "azimuth":"0",
        "checked":{key+"_json":None if packet is None else encoded(packet).decode() for key,packet in packets.items()},
        "position":point_wire(point), "heading":point["heading"], "full":point["full_pointing"],
        "effective_id":point["effective_full"]["calculation_id"], "circle":pack(section), "map":pack(mapping),
    }))


@pytest.fixture(scope="module")
def map_states():
    engine = Pointwise(FullPolicy(auto_refine=False))
    _,q = engine.problem(BASE,True)
    early,_ = engine.point(BASE,True)
    earlier_circle = circle(q,0,early["effective_full"])
    mapping = engine.map(BASE,True,"union",{"cells":768,"depth":7})
    latest,_ = engine.point(BASE,True)
    latest_circle = circle(q,0,latest["effective_full"])
    assert early["effective_full"]["strict_status"]=="OPEN" and latest["effective_full"]["strict_status"]=="YES"
    return early, earlier_circle, mapping, latest, latest_circle


def test_verified_map_must_agree_with_effective_stage(map_states):
    early, earlier_circle, mapping, latest, latest_circle = map_states
    assert check_direction(download(latest,latest_circle,mapping))["verdict"]=="YES"
    with pytest.raises(ValueError):
        check_direction(download(early,earlier_circle,mapping))


def test_stale_open_circle_must_agree_with_current_full_sphere(map_states):
    _, earlier_circle, mapping, latest, latest_circle = map_states
    assert check_direction(download(latest,latest_circle,mapping))["section"]["trace"]=="FULL"
    with pytest.raises(ValueError):
        check_direction(download(latest,earlier_circle,mapping))


def test_selected_support_is_reproducible_after_clear_and_mutation():
    engine=Pointwise(LIMITED)
    earlier,_=engine.point(R003,True)
    selected={**R003,"heading":[1,0,0]}
    newer,_=engine.point(selected,True)
    previous=earlier["effective_full"]
    splice=engine._decorate(newer["checked_position"],previous,newer["heading"]["checked_heading"],selected["heading"])
    with pytest.raises(ValueError):
        reopen_point(selected,splice,binary64=True)
    staged=deepcopy(newer["effective_full"])
    cold=Pointwise(LIMITED)
    result=cold.import_evidence(selected,True,staged)
    assert result["claims"]
    staged["claims"][0]["proof"]["physical_id"]="tampered caller"
    result["claims"][0]["proof"]["physical_id"]="tampered response"
    assert cold.point(R003,True)[0]["position_evidence"]["strict_status"]=="YES"


def test_import_does_not_alias_caller_or_response():
    engine=Pointwise(LIMITED)
    selected={**R003,"heading":[1,0,0]}
    newer,_=engine.point(selected,True)
    staged=deepcopy(newer["effective_full"])
    cold=Pointwise(LIMITED)
    response=cold.import_evidence(selected,True,staged)
    staged["claims"][0]["proof"]["physical_id"]="tampered caller"
    response["claims"][0]["proof"]["physical_id"]="tampered response"
    assert cold.point(R003,True)[0]["position_evidence"]["strict_status"]=="YES"


@pytest.fixture(scope="module")
def compact_selection():
    engine=Pointwise(LIMITED)
    authored={**R003,"heading":[1,0,0]}
    point,_=engine.point(authored,True)
    rescaled,_=engine.point({**R003,"heading":[2,0,0]},True)
    opposite,_=engine.point({**R003,"heading":[-1,0,0]},True)
    wire=point_wire(point)
    evidence={field:wire[field] for field in ("request_id","profile_id","calculation_id",
                "evidence_hash","direction_evidence_hash","engine")}
    evidence["witness_id"]=point["heading"]["witness"]["witness_id"]
    evidence["point_json"]=wire["study_point_json"]
    study={"schema":COMPACT_STUDY,"identities":point["identities"],"input":authored,
           "policy":{"assisted":False},"evidence":evidence}
    return study,point,rescaled,opposite


def test_same_exact_oriented_ray_can_have_positive_scale(compact_selection):
    study,point,rescaled,opposite=compact_selection
    first=download(point,None,None,R003,[1,0,0])
    scaled=download(rescaled,None,None,R003,[2,0,0])
    reversed_ray=download(opposite,None,None,R003,[-1,0,0])
    assert first["effective_id"]==scaled["effective_id"]
    assert reopen(study,direction=first)["heading"]==reopen(study,direction=scaled)["heading"]
    with pytest.raises(ValueError):
        reopen(study,direction=reversed_ray)


def test_compact_verifies_retained_reference_and_rejects_conflicting_aliases(compact_selection):
    study,point,_,_=compact_selection
    capsule=compact_point(point)
    checked=point["heading"]["checked_heading"]
    assert capsule["selected"]=={"claim":digest(checked)}
    assert encoded(check_study(study)["point"])==encoded(point)
    for selection in (
            {"claim":"0"*64},{"claim":capsule["selected"]["claim"],"proof":checked},
            {"claim":{"reference":"selected"}},{"proof":checked}):
        damaged=deepcopy(study)
        damaged["evidence"]["point_json"]=encoded({**capsule,"selected":selection}).decode()
        with pytest.raises(ValueError):
            check_study(damaged)
    for alias in ("receipt_json","sphere_json"):
        damaged=deepcopy(study)
        damaged["evidence"][alias]="{}"
        with pytest.raises(ValueError):
            check_study(damaged)


def test_position_receipt_is_detached_from_the_inherited_memo():
    engine=Pointwise(LIMITED)
    point,_=engine.point(R003,True)
    receipt=point["checked_position"]["receipt"]
    seal=receipt["sha256"]
    receipt["sha256"]="edited by the caller"
    fresh,_=engine.point(R003,True)
    assert fresh["checked_position"]["receipt"]["sha256"]==seal
