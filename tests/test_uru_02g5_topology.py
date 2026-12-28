from collections import Counter
from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g4 import coupled, coupled_bounds
from grashof_workspace.pointing_families.uru_02g5 import topology as work
from grashof_workspace.pointing_families.uru_02g5 import topology_bounds as bounds
from grashof_workspace.pointing_families.uru_02g5 import topology_holds as holds


def reseal(packet):
    return records.sealed({key:value for key,value in packet.items() if key!="sha256"})


def test_registry_keeps_individual_stops_when_arms_repeat():
    roster = work.registry()
    assert len(roster)==12 and Counter(row.batch for row in roster.values())=={"T1":2,"T2":4,"T3":1,"T4":5}
    assert sum(row.arm=="10" for row in roster.values())==6
    assert len({row.label for row in roster.values()})==12
    for physical_id,row in roster.items():
        assert row.model.identity==physical_id


@pytest.mark.parametrize("base,slope,A",[
    (Q(1),Q(3),Q(1)), (Q(1),Q(-1,2),Q(2)), (Q(1),Q(1,10**15),Q(3)),
    (Q(1),Q(-1,10**15),Q(3)), (Q(1),Q(-3),Q(1)),
])
def test_forward_vertex_against_independent_minimum(base,slope,A):
    left = Q(1,7)
    B = slope-2*A*left
    C = base-slope*left+A*left*left
    candidate = bounds.lower_envelope(base,slope,A)
    reader = bounds.polynomial_minimum(A,B,C,left,left+2)
    assert reader==candidate
    assert (reader<0)==(slope==-3)
    if slope<0:
        assert bounds.polynomial_minimum(A,B,C,left,left+(-slope)/(4*A))>candidate


@pytest.fixture(scope="module")
def admitted():
    return {
        trial.label: work.prove(trial) for trial in work.registry().values() if trial.batch!="T4"
    }


def test_g4_arm_lookup_and_forward_slope_fail_before_successor(admitted):
    t1 = work.registry()["c16222561df8e3bc3ca369ba6d6a7d686ac88d011cbea55ee50f14161bb98618"]
    t2 = work.registry()["60f38e5aa81f616a11abe6a0967117ac78bf1a39f6f27f0e17e8eb0153ca30b4"]
    assert coupled.target("10").identity!=t1.model.identity
    with pytest.raises(ValueError,match="global mixed-band guard"):
        coupled_bounds.global_checks(t2.model)
    saved = admitted[t2.label]
    slope = Q(saved["margins"]["forward_residual_slope"])
    assert Q("-0.453")<slope<Q("-0.452")
    assert Q("0.0205")<Q(saved["margins"]["forward_squared_minimum"])<Q("0.0206")


def test_all_seven_receipts_reopen_by_exact_id(admitted):
    read = [work.reopen(records.unseal(item) | {"sha256":item["sha256"]}) for item in admitted.values()]
    assert Counter(row["batch"] for row in read)=={"T1":2,"T2":4,"T3":1}
    assert all(row["components"]==4 and row["exact_height_envelope"]=="OPEN" for row in read)
    assert all(item["controls"]=={"disks":4,"strict_exclusions":2,"same_tip_reach":2,"widened_swivel":2}
               for item in read)
    item = next(row for row in read if row["profile"]=="G-10-160-165-165")
    assert item["wrist_prerequisite"]=="uniform-separation-165-165"


@pytest.mark.parametrize("mutation",("physical-id","stops","cover","witness","coefficient","task"))
def test_resealed_wrong_evidence_is_rejected(admitted,mutation):
    packet = deepcopy(admitted["G-10-160-165-165"])
    if mutation=="physical-id":
        packet["physical_id"] = admitted["G-10-160-165-150"]["physical_id"]
    elif mutation=="stops":
        packet["physical"]["stops_deg"][4] = ["-150","150"]
    elif mutation=="cover":
        packet["covers"]["below-split"] = packet["covers"]["below-split"][:-1]
    elif mutation=="witness":
        packet["witnesses"]["disks"][2]["tip"][2] = "0"
    elif mutation=="coefficient":
        packet["margins"]["forward_squared_minimum"] = "1"
    else:
        packet["task"] = "reach"
    with pytest.raises(ValueError):
        work.reopen(reseal(packet))


def test_double_wrist_second_radius_and_contact(admitted):
    saved = admitted["G-06-170-150-150"]
    result = work.reopen(saved)
    assert result["wrist_prerequisite"]=="double-wrist-strip"
    near = bounds.I(*map(Q,saved["radii"][0]))
    assert Q("1.2676341165")<near.lo<near.hi<Q("1.2676341166")
    assert saved["floor_controls"]["at"]=="exact-active-root"
    stale = deepcopy(saved)
    stale["radii"][0] = ["12665186307/10000000000","12665186309/10000000000"]
    with pytest.raises(ValueError,match="radial floor"):
        work.reopen(reseal(stale))
    stale = deepcopy(saved)
    stale["wrist_prerequisite"] = admitted["G-10-170-150-150"]["wrist_prerequisite"]
    with pytest.raises(ValueError,match="topology record"):
        work.reopen(reseal(stale))


def test_inner_06_obstacle_and_positive_outer_margins():
    entries = [trial for trial in work.registry().values() if trial.batch=="T4"]
    for trial in entries:
        receipt = holds.propose(trial)
        verdict = holds.reopen(trial,receipt)
        assert verdict["decision"]=="PARTIAL" and not verdict["evidence_of_new_component"]
        assert verdict["cells"]["historical_outer"]["tip_radius"]==["361/250","289/200"]
        assert set(verdict["cells"]["historical_outer"]["separate_exclusions"])=={
            "shoulder-shoulder","wrist-wrist"}
        assert len(verdict["controls"])==3
        assert all(probe["reach"]=="YES" and probe["full"]=="NO" for probe in verdict["controls"])
    case = next(v for v in entries if v.label=="G-06-160-150-150")
    receipt = holds.propose(case)
    outer = receipt["cells"]["historical_outer"]
    assert Q("0.0200")<Q(outer["shoulder_margin_lower"])<Q("0.0201")
    assert Q("0.1906")<Q(outer["wrist_margin_lower"])<Q("0.1907")
    receipt["cells"]["tightest_scanned_transition"]["tip_radius"][0] = "13/10"
    with pytest.raises(ValueError,match="held cells"):
        holds.reopen(case,reseal(receipt))
