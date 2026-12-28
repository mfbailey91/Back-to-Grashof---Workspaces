"""Detached targets, false channel and exhaustion controls for the point pipeline."""
from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f.request import DIRECTED_HEADING, REACH, digest, encoded
from grashof_workspace.pointing_families.uru_02f5f1 import scope
from grashof_workspace.pointing_families.uru_02f5g import disk_cover
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, BASE, admits, profile
from grashof_workspace.pointing_families.uru_02g1 import point_stage, points, transfer
from grashof_workspace.pointing_families.uru_02g2 import point_binding, point_evidence

PHYSICAL = profile(ARMS["06"], BASE)
YES = ("-1.3", "0", "0.1")
NO = ("-1.25", "0", "0.2")


def scoped(tip, physical=PHYSICAL, **kwargs):
    return scope.request(physical, tip, registry=points.CATALOG, **kwargs)


@pytest.mark.parametrize("first,second", [(YES, NO), (NO, YES)])
def test_stale_targets_rejected_in_both_orders(first, second):
    target, stale = scoped(first), scoped(second)
    changed = replace(stale, q=replace(stale.q, coordinates=target.q.coordinates), query_id=target.query_id)
    assert point_binding.check_query(target)
    assert not point_binding.check_query(changed)
    with pytest.raises(ValueError, match="bind"):
        point_binding.evaluate(changed)
    with pytest.raises(ValueError, match="bind"):
        point_binding.batch((target, changed))
    receipt = point_binding.evaluate(stale)
    assert not point_binding.verify(changed, receipt)


def test_all_six_stops_and_purpose_are_in_outer_identity():
    original = point_binding.task_record(PHYSICAL, YES)
    switched = deepcopy(PHYSICAL)
    switched["stops_deg"][5] = ["0", "0"]
    assert point_binding.task_record(switched, YES)["task_id"] != original["task_id"]
    assert point_binding.task_record(PHYSICAL, YES, REACH)["task_id"] != original["task_id"]
    first = point_binding.task_record(PHYSICAL, YES, DIRECTED_HEADING, ("1", "2", "3"))
    scaled = point_binding.task_record(PHYSICAL, YES, DIRECTED_HEADING, ("2", "4", "6"))
    back = point_binding.task_record(PHYSICAL, YES, DIRECTED_HEADING, ("-2", "-4", "-6"))
    assert first["task_id"] == scaled["task_id"] != back["task_id"]
    for field in ("abc", "axes", "stops_deg"):
        target = scoped(YES)
        changed = deepcopy(PHYSICAL)
        if field == "stops_deg":
            changed[field][5] = ["0", "0"]
        else:
            changed[field].reverse()
        assert not point_binding.check_query(replace(target, physical_wire=encoded(changed)))
    target = scoped(YES, task=DIRECTED_HEADING, ray=("1", "2", "3"))
    other = scoped(YES, task=DIRECTED_HEADING, ray=("1", "3", "2"))
    assert not point_binding.check_query(replace(target, q=other.q))
    assert not point_binding.check_query(replace(target, task=REACH))


def test_numerical_chart_mutation_with_matching_wire_is_rejected():
    target = scoped(YES)
    attached = deepcopy(target.q)
    # An incoming object can carry stale normalized fields even if the
    # authored values and both digest fields agree.
    object.__setattr__(attached.query, "target", (1.3, 0., .1))
    changed = replace(target, q=attached)
    assert changed.q.identity == target.q.identity
    assert not point_binding.check_query(changed)


def test_duplicate_disk_rejected_in_heading_slot():
    physical = PHYSICAL
    sample = ("5/4", "0", "0")
    genuine = point_stage.independent((physical, sample))
    assert point_evidence.read_archived_blind((physical, sample), genuine) == "YES"
    replaced = {**genuine, "heading": {"grade": "YES", "method": "bounded-variable-disk",
                                      "proof": genuine["disk"]}}
    forged = points.seal({k: v for k, v in replaced.items() if k != "sha256"})
    with pytest.raises(ValueError, match="heading channel"):
        point_evidence.read_archived_blind((physical, sample), forged)


def test_disk_exhaustion_and_work_are_replayed():
    model = admits(PHYSICAL)
    tip = tuple(map(Q, ("5/4", "0", "0")))
    genuine = disk_cover.propose(model, tip, budget=768, max_depth=18)
    assert point_evidence.verify_disk(model, tip, genuine, budget=768, depth=18)
    for update in ({"examined": 0, "tree": "", "reason": "disk-depth-budget", "grade": "OPEN"},
                   {"examined": genuine["examined"] - 1}, {"depth_budget": 17},
                   {"tree": genuine["tree"][:-1], "examined": genuine["examined"] - 1}):
        body = {**{k: v for k, v in genuine.items() if k != "sha256"}, **update}
        assert not point_evidence.verify_disk(model, tip, {**body, "sha256": digest(body)}, budget=768, depth=18)


def test_archived_asymmetric_zero_work_open_rejected():
    physical = deepcopy(PHYSICAL)
    physical["stops_deg"][1] = ["-172", "168"]
    # Positive interior uses the verified symmetric subset disk.
    tip = ("5/4", "0", "0")
    genuine = transfer.produce(physical, tip)
    assert genuine["grade"] == "YES" and point_evidence.verify_archived_transfer(physical, tip, genuine)
    variant = deepcopy(genuine)
    last = variant["checks"][-1]
    disk = last["disk"]
    disk.update(grade="OPEN", reason="disk-depth-budget", tree="", examined=0)
    last["disk"] = points.seal({k: v for k, v in disk.items() if k != "sha256"})
    # The ordinary archived reader permits only a complete two-attempt record
    # for OPEN. The isolated disk verifier still rejects the false exhaustion.
    assert not point_evidence.verify_disk(transfer.auxiliary(physical, last["width"]), tuple(map(Q, tip)),
                                          last["disk"], budget=transfer.BUDGET, depth=transfer.DEPTH)


def test_contact_heading_search_finds_valid_nonreview_vector():
    from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
    from grashof_workspace.pointing_families.uru_02g2 import point_search

    model = admits(profile(ARMS["10"], (170, "179.9", 165)))
    tip = tuple(map(Q, ("-0.978050360568", "-0.014741759382", "1.044024154246")))
    packet = point_search.find(model, tip)
    assert packet["grade"] == "NO" and packet["ray"] != [996,15,92]
    assert packet["brackets"] and point_search.verify(model, tip, packet)
    reference = heading(model.query(tip), [996,15,92])
    assert reference["strict_status"] == "NO" and verify_heading(model.query(tip), [996,15,92], reference)


def test_tangent_cone_proves_reflection_and_rejects_reverse_omission():
    from grashof_workspace.pointing_families.uru_02g2 import point_transfer

    tips = ("-1.028363663217", "0", "0.70043864794")
    positive = deepcopy(PHYSICAL)
    positive["stops_deg"][1] = ["-172", "168"]
    negative = deepcopy(PHYSICAL)
    negative["stops_deg"][1] = ["-168", "172"]
    reflection = tips[:2]+(str(-Q(tips[-1])),)
    for physical, tip in ((positive, tips), (negative, reflection)):
        proof = point_transfer.produce(physical, tip)
        assert point_transfer.verify(physical, tip, proof)
        assert proof["grade"] == "YES"
        assert proof["attempts"][-1]["disk"]["examined"] == 73
        assert Q(proof["attempts"][-1]["bound"]["strict_margin_lower"]) > Q("0.07626")
        assert not point_transfer.verify(physical, reflection if tip==tips else tips, proof)
    _,location,((_,outer),arc)=point_transfer._record(positive, reflection)
    assert point_transfer.tangent_margin(outer,location,arc) is None
    assert not point_transfer.independent_arc(outer,location,arc)
    _,location,((_,outer),arc)=point_transfer._record(positive, (tips[0],"0","0.2"))
    assert point_transfer.tangent_margin(outer,location,arc) is None


def test_same_packet_agreement_receives_no_independent_credit():
    from grashof_workspace.pointing_families.uru_02g2 import point_stage

    physical,tip=PHYSICAL,("5/4","0","0")
    candidate=points.solve((physical,tip))
    independent=point_stage._comparison((physical,tip))
    assert candidate["combined"]=="YES" and independent["disk"]["grade"]=="YES"
    assert point_stage._same_dependencies(candidate,independent)=="shared-variable-disk"


def test_uru_02g2_m12_timing_cannot_drop_preparation_or_move_the_trial():
    from grashof_workspace.pointing_families.uru_02g2 import point_timing

    measurement={"mode":"table","trial":1,"startup_s":.001,"preparation":{},
                 "peak_rss_platform_units":1,"batches":[]}
    physical_schedule=[("initial18",[None]*400)]
    with pytest.raises(ValueError,match="preparation schedule"):
        point_timing.validate_measurement(measurement,"table",1,physical_schedule,{},"table",(None,)*4)
    with pytest.raises(ValueError,match="wrong timing mode or trial"):
        point_timing.validate_measurement(measurement,"table",2,physical_schedule,{},"table",(None,)*4)


def test_uru_02g2_m13_omitting_a_verified_shoulder_attempt_does_not_transfer():
    from grashof_workspace.pointing_families.uru_02g2 import point_transfer, records

    physical=deepcopy(PHYSICAL)
    physical["stops_deg"][1]=["-172","168"]
    tip=("-1.028363663217","0","0.70043864794")
    genuine=point_transfer.produce(physical,tip)
    assert len(genuine["attempts"])==2 and point_transfer.verify(physical,tip,genuine)
    copied={key:value for key,value in genuine.items() if key!="sha256"}
    forged=records.sealed({**copied,"attempts":copied["attempts"][1:]})
    assert not point_transfer.verify(physical,tip,forged)
    mirror=tip[:2]+(str(-Q(tip[2])),)
    assert not point_transfer.verify(physical,mirror,genuine)


def test_strict_candidate_and_heading_reopen_after_json_round_trip():
    from json import loads
    from grashof_workspace.pointing_families.uru_02g2 import point_search

    model = admits(profile(ARMS["10"],(170,"179.9",165)))
    tip = tuple(map(Q,("-0.978050360568","-0.014741759382","1.044024154246")))
    strict = point_search.find(model,tip)
    assert point_search.verify(model,tip,loads(encoded(strict)))
    exterior=("-2","0","0")
    arm=profile(ARMS["02"],BASE)
    packet=point_stage.independent((arm,exterior))
    assert point_evidence.read_archived_blind((arm,exterior),loads(encoded(packet)))=="NO"
