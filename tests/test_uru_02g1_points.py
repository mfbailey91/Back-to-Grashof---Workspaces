from copy import deepcopy
from dataclasses import replace
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f5f1 import scope, verify_point
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, BASE, profile
from grashof_workspace.pointing_families.uru_02g1 import fixed_query, points, prepared, timings, transfer


TIPS = (
    ("-1.350319071", "-0.006876661", "-0.515546021"),
    ("-0.9952734382603", "0", "0.831648834"),
    ("-0.9952734401822", "0", "0.8316488317"),
    ("-0.9952538", "0", "0.8320621"),
)
PHYSICAL = profile(ARMS["06"], BASE)


def reseal(row):
    return points.seal({k: v for k, v in row.items() if k != "sha256"})


@pytest.mark.parametrize(("tip", "grade"), tuple(zip(TIPS, ("NO", "YES", "NO", "NO"), strict=True)))
def test_contact_cases_reopen_exact_physical_query(tip, grade):
    row = points.solve((PHYSICAL, tip))
    assert row["combined"] == grade
    assert points.verify(PHYSICAL, tip, row)
    if tip == TIPS[2]:
        heading = row["supplemental"] if row["first"]["grade"] == "OPEN" else row["first"]
        assert heading["method"] == "exact-directed"


def test_detached_tip_and_cached_answer_mutations():
    tip = TIPS[0]
    original = points.solve((PHYSICAL, tip))
    detached = deepcopy(original)
    detached["tip"][0] = "-2"
    assert not points.verify(PHYSICAL, tip, reseal(detached))

    false_yes = deepcopy(original)
    anchor = false_yes["analytical"]["anchor"]
    q = scope.request(PHYSICAL, tip, registry=points.CATALOG)
    envelope = verify_point.read_edge(q, encoded(anchor["proof"]["edges"]))
    envelope["U"] = ["0", "0"]
    anchor["grade"] = "YES"
    anchor["reason"] = "all-three-open-failure-bands-avoided"
    anchor["proof"]["failure_bands"] = {name: "OUTSIDE" for name in anchor["proof"]["failure_bands"]}
    false_yes["analytical"] = {"grade": "YES", "reason": "admitted-same-tip-anchor-inclusion",
                                "anchor": reseal(anchor)}
    false_yes["combined"] = "YES"
    assert not points.verify(PHYSICAL, tip, reseal(false_yes))
    verify_point.read_edge.cache_clear()
    points._anchor_wire.cache_clear()
    assert not points.verify(PHYSICAL, tip, reseal(false_yes))
    assert points.solve((PHYSICAL, tip)) == original

    missing = deepcopy(original)
    anchor = missing["analytical"]["anchor"]
    anchor["proof"]["edges"] = None
    anchor["proof"]["stop"] = "edge-range-unresolved"
    anchor["grade"] = "OPEN"
    missing["analytical"] = {"grade": "OPEN", "reason": "negative-mixed-or-both-shoulders",
                              "anchor": reseal(anchor)}
    missing["combined"] = "OPEN"
    assert not points.verify(PHYSICAL, tip, reseal(missing))


def test_transfer_rejects_shoulder_sign_and_wrist_changes():
    phys = profile(ARMS["06"], BASE)
    phys["stops_deg"][1] = [-172, 168]
    tip = ("-258523737/250000000", "1783943/200000000", "505486091/500000000")
    answer = transfer.produce(phys, tip)
    assert answer["grade"] == "YES"
    assert len(answer["checks"]) == 2
    assert transfer.verify(phys, tip, answer)
    for joint, stop in ((1, [-168, 172]), (4, [-164, 164])):
        altered = deepcopy(phys)
        altered["stops_deg"][joint] = stop
        assert not transfer.verify(altered, tip, answer)
    assert not transfer.verify(phys, (tip[0], tip[1], str(-Q(tip[2]))), answer)


def test_returned_preparation_policy_is_isolated():
    before = prepared.policy()
    changed = prepared.policy()
    changed["sectors"].append(1)
    changed["boundary"] = "different policy"
    assert prepared.policy() == before
    receipt = points.seal({"schema": prepared.SCHEMA, "method": prepared.METHOD,
                            "policy": changed, "source": prepared.code_digest(), "profiles": {}})
    with pytest.raises(ValueError, match="wrong prepared evidence version"):
        prepared.load(receipt, None, None)


def test_timing_shape_and_order_are_enforced(monkeypatch):
    monkeypatch.setattr(timings, "THRESHOLD", 1)
    monkeypatch.setattr(timings, "target", lambda job, exact: (None, job["physical"], job["request"]))
    monkeypatch.setattr(timings, "read_decision", lambda *args: ("reference", "OPEN"))
    jobs = [{"physical": "mechanism", "request": label} for label in ("first", "second")]
    raw = {"mode": "reference", "trial": 1, "startup_s": 0.0, "peak_rss_platform_units": 1,
           "preparation": {}, "batches": [{"name": "cohort", "batch": 0, "wall_s": 1.0, "cpu_s": 0.5,
           "samples": [{**job, "mode": "reference", "trial": 1, "batch": 0, "ordinal": i,
                        "sequence": i + 1, "grade": "OPEN", "route": "reference", "repeat": False,
                        "readback_s": .05, "producer_s": .1, "evidence": {}}
                       for i, job in enumerate(jobs)]}]}
    args = ("reference", 1, [["cohort", jobs]], {}, "", (None, None, None, None))
    timings.verify_run(raw, *args)
    short = deepcopy(raw)
    short["batches"][0]["samples"].pop()
    with pytest.raises(ValueError, match="sample count"):
        timings.verify_run(short, *args)
    replaced = deepcopy(raw)
    replaced["batches"][0]["samples"][0]["request"] = "second"
    with pytest.raises(ValueError, match="ordered physical request"):
        timings.verify_run(replaced, *args)
    invalid = deepcopy(raw)
    invalid["batches"][0]["samples"][0]["readback_s"] = float("inf")
    with pytest.raises(ValueError, match="timing magnitude"):
        timings.verify_run(invalid, *args)


def test_legacy_nested_coordinates_and_false_open_fail_successor_reader():
    first = scope.request(PHYSICAL, TIPS[3], registry=points.CATALOG)
    other = scope.request(PHYSICAL, TIPS[1], registry=points.CATALOG)
    forged = replace(first, q=replace(first.q, coordinates=other.q.coordinates),
                     query_id=other.query_id)
    assert first.tip != other.tip and forged.query_id == forged.q.task_id(forged.task)
    assert not fixed_query.check(forged)
    with pytest.raises(ValueError, match="nested exact request"):
        fixed_query.classify(forged)

    packet = fixed_query.classify(first)
    assert packet["grade"] == "NO"
    packet["proof"]["edges"] = None
    packet["proof"]["stop"] = "edge-range-unresolved"
    packet["proof"]["failure_bands"] = {"double-shoulder": "OUTSIDE"}
    packet["grade"] = "OPEN"
    packet["reason"] = "unresolved-mixed"
    assert not fixed_query.verify(first, reseal(packet))
