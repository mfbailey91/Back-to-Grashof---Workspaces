"""The atlas sphere receipt remains separate from a selected direction and a pose."""
from __future__ import annotations

import copy
import json

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.evidence import verify_effective
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from serve_uru_02f4 import AtlasPointwise


def test_spatial_receipt_reopens_at_an_off_grid_exact_tip():
    raw={"abc":[1,1,.25],"p":["10339/10000","1/10000","1/10000"],
         "stops":[[-14,14],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]}
    tiny=FullPolicy(cells=24,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)
    legacy,_=Pointwise(tiny).point(raw,True)
    assert legacy["effective_full"]["status"]=="OPEN"
    eng=AtlasPointwise(tiny)
    active,_=eng.point({**raw,"heading":[1,0,0]},True)
    assert active["base_full"]["status"]=="OPEN"
    assert active["effective_full"]["status"]=="YES"
    assert active["heading"]["strict_status"]=="YES"
    assert active["position_evidence"]["strict_status"]=="YES"
    packet=reopen_point({**raw,"heading":[1,0,0]},json.loads(encoded(active)),binary64=True)["effective_full"]
    cold=AtlasPointwise(tiny).import_evidence(raw,True,packet)
    assert cold["sha256"]==packet["sha256"]
    assert cold["claims"][0]["kind"]=="spatial"
    broken=copy.deepcopy(packet)
    broken["claims"][0]["proof"]["physical_id"]="0"*64
    _,q=eng.problem(raw,True)
    assert not verify_effective(q,broken)
