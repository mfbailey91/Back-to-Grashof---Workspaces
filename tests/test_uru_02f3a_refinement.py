"""Physical probes and bounded cover lineage for the 02F.3A proof."""
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f3.cover import (
    CoverPolicy, cover, verify_cover, verify_cover_geometry,
)
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import (
    FullPolicy, _bearing_proposals, full_pointing, verify_full,
)
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray


def reseal(packet):
    packet["sha256"] = digest({k:v for k,v in packet.items() if k!="sha256"})
    return packet


@pytest.fixture(scope="module")
def negative_x():
    q = Request.create((1,1,"1/4"),(-1,0,0),
                       stops=((-15,15),(-170,170),((-140,-100),(100,140)),(-165,165),(-165,165)))
    initial = full_pointing(q,FullPolicy(auto_refine=False))
    resumed = full_pointing(q)
    cold = full_pointing(q,FullPolicy(cells=384,auto_refine=False))
    return q,initial,resumed,cold


def test_one_cumulative_stage_matches_cold_closed_partition(negative_x):
    q,first,last,cold = negative_x
    assert [x["status"] for x in (first,last,cold)] == ["OPEN","YES","YES"]
    assert all(verify_full(q,x) for x in (first,last,cold))
    before,after,direct = [x["certificate"] for x in (first,last,cold)]
    assert before["cutoff"]=="budget" and before["newly_evaluated"]==192
    assert after["predecessor"]==before and after["previous"]==before["sha256"]
    assert (after["visited"],after["reused"],after["newly_evaluated"]) == (254,192,62)
    assert (after["unvisited"],after["unresolved"]) == (0,0)
    assert direct["previous"] is None and direct["newly_evaluated"]==254
    assert all(after[k]==direct[k] for k in ("leaves","checked","area","status","missing_ray"))


def test_claimed_reuse_cannot_verify_without_matching_predecessor(negative_x):
    q,_,last,cold = negative_x
    after,direct = last["certificate"],cold["certificate"]
    fake_credit = reseal({**direct,"previous":"0"*64,"reused":114,"newly_evaluated":140})
    omitted = reseal({**after,"predecessor":None})
    wrong_count = reseal({**after,"reused":114,"newly_evaluated":140})
    wrong_hash = reseal({**after,"previous":"0"*64})
    unrelated = cover(q,CoverPolicy(64,5))
    wrong_policy = reseal({**after,"predecessor":unrelated,"previous":unrelated["sha256"]})
    resealed_ancestor = reseal({**deepcopy(after["predecessor"]),"reused":192,"newly_evaluated":0})
    altered_lineage = reseal({**after,"predecessor":resealed_ancestor,"previous":resealed_ancestor["sha256"]})
    for proof in (fake_credit,omitted,wrong_count,wrong_hash,wrong_policy,altered_lineage):
        assert verify_cover_geometry(q,proof)
        assert not verify_cover(q,proof)
        assert not verify_full(q,reseal({**last,"certificate":proof}))
    with pytest.raises(ValueError, match="ancestry"):
        cover(q,CoverPolicy(512,5),previous=fake_credit)


def test_invalid_types_and_noncanonical_rows_are_rejected(negative_x):
    q,first,last,_ = negative_x
    assert not verify_cover(q,None)
    packet = deepcopy(first["certificate"])
    next(row for row in packet["leaves"] if row["state"]=="UNVISITED")["branch"] = {}
    assert not verify_cover(q,reseal(packet))
    packet = deepcopy(last["certificate"])
    packet["leaves"].reverse()
    assert not verify_cover(q,reseal(packet))
    packet = deepcopy(last["certificate"])
    leaf = next(row for row in packet["leaves"] if row["branch"] and row["branch"]["elbow_sign"]==1)
    leaf["branch"]["elbow_sign"] = True
    for cell in packet["checked"]:
        if (cell["face"],cell["path"]) == (leaf["face"],leaf["path"]):
            cell["branch"]["elbow_sign"] = True
    assert not verify_cover(q,reseal(packet))


def test_cancellation_and_actual_singularity_do_not_promote():
    q = Request.create((1,1,"1/4"),(0,0,1),stops=(None,None,(-140,140),None,None))
    exact = full_pointing(q)
    assert exact["status"]=="OPEN" and verify_full(q,exact)
    packet = exact["certificate"]
    assert packet["cutoff"] is None and packet["unvisited"]==0 and packet["unresolved"]==8
    assert packet["predecessor"] is None
    assert all(row["reason"]=="axial-yaw-family-not-enumerated"
               for row in packet["leaves"] if row["state"]=="OPEN")
    clock = iter([False]*11+[True])
    interrupted = full_pointing(q,interrupted=lambda:next(clock))
    packet = interrupted["certificate"]
    assert interrupted["status"]=="OPEN" and verify_full(q,interrupted)
    assert packet["visited"]==11 and packet["cutoff"]=="interrupted" and packet["reused"]==0


def test_yaw_support_equality_does_not_supply_a_strict_negative_proposal():
    q = Request.create((1,1,"1/4"),(1,"1/4",0),stops=((0,45),None,None,None,None))
    ray = parse_ray((0,1,0))[0]
    assert encoded(ray) not in {encoded(r) for r in _bearing_proposals(q)}
    result = heading(q,ray)
    assert result["strict_status"]=="YES" and verify_heading(q,ray,result)
