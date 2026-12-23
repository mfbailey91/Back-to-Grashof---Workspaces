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
