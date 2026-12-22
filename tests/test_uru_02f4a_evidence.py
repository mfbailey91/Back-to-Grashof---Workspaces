"""Production regressions reproduced on the frozen atlas."""
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.directions import heading
from grashof_workspace.pointing_families.uru_02f3.evidence import merge
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from serve_uru_02f4 import AtlasPointwise

WEAK=FullPolicy(cells=24,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)
W5={"abc":[1,1,.25],"p":[1,0,0],"stops":[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}
ROTATED={**W5,"p":[0,1,0],"stops":[[76,104],*W5["stops"][1:]]}
RAY=["40/41","9/41",0]


def bundle(engine, case, claims):
    authored,q=engine.problem(case,True)
    return merge(q,engine.full_record(q),engine.position_packet(authored),claims)


def test_obstruction_survives_24_inconclusive_claims_and_cold_replay():
    source=Pointwise(WEAK)
    _,q=source.problem(ROTATED,True)
    assert source.point(ROTATED,True)[0]["full_pointing"]["status"]=="OPEN"
    strong=source.point({**ROTATED,"heading":RAY},True)[0]["effective_full"]
    assert strong["status"]=="NO"
    weak=bundle(source,ROTATED,[{"kind":"selected","proof":heading(q,[0,v,100])} for v in range(24)])
    assert weak["status"]=="OPEN"
    ids=set()
    for packets in ((strong,weak),(weak,strong)):
        engine=Pointwise(WEAK)
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda packet:engine.import_evidence(ROTATED,True,packet),packets))
        sealed=engine.point(ROTATED,True)[0]["effective_full"]
        assert sealed["status"]=="NO"
        ids.add(sealed["calculation_id"])
        clean=Pointwise(WEAK)
        assert encoded(clean.import_evidence(ROTATED,True,json.loads(encoded(sealed))))==encoded(sealed)
        malformed=deepcopy(weak)
        malformed["claims"][-1]["proof"]["physical_id"]="0"*64
        with pytest.raises(ValueError):
            engine.import_evidence(ROTATED,True,malformed)
        assert engine.point(ROTATED,True)[0]["effective_full"]["calculation_id"]==sealed["calculation_id"]
    assert len(ids)==1


def test_derived_duplicate_at_the_capacity_boundary():
    engine=AtlasPointwise(WEAK)
    case={**W5,"p":["517/500",0,0]}
    _,q=engine.problem(case,True)
    packet=bundle(engine,case,engine.derived_claims(q)+[
        {"kind":"selected","proof":heading(q,[0,v,100])} for v in range(23)])
    assert len(packet["claims"])==24
    assert engine.import_evidence(case,True,packet)["status"]=="YES"
    assert engine.point(case,True)[0]["effective_full"]["calculation_id"]==packet["calculation_id"]


def test_selected_strict_yes_persists_position_after_clear():
    engine=Pointwise(WEAK)
    raw={**W5,"stops":[W5["stops"][0],W5["stops"][1],[100,140],*W5["stops"][3:]]}
    selected=engine.point({**raw,"heading":[1,0,0]},True)[0]
    assert selected["heading"]["strict_status"]=="YES"
    bare=engine.point(raw,True)[0]
    assert bare["position_evidence"]["strict_status"]=="YES"
    assert bare["heading"] is None
    assert reopen_point(raw,bare,binary64=True)["position_evidence"]["strict_status"]=="YES"
