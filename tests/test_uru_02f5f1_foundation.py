"""Face the reviewed sharing, query tolerance and causal evidence regressions."""
from copy import deepcopy
import os

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02f5f import scope

HISTORICAL = os.environ.get("URU_5F1_TEST_OLD") == "1"
if HISTORICAL:
    from grashof_workspace.pointing_families.uru_02f5f import point, verify_point as reader, rays
else:
    from grashof_workspace.pointing_families.uru_02f5f1 import point, verify_point as reader, rays, scope as isolated_scope


def query(tip=("-0.9952538", 0, "0.8320621")):
    request = scope.request if HISTORICAL else isolated_scope.request
    return request(make_profile(scope.CORRECTED, CLASSES["narrow"]), tip,
                         registry=scope.Catalog(scope.LOCKED_IDS, "physical-test"))


def reseal(packet):
    packet["sha256"] = digest({k:v for k,v in packet.items() if k != "sha256"})
    return packet


def test_resealed_promotion_fails_after_mutating_public_envelope():
    q = query()
    packet = point.classify(q)
    assert packet["grade"] == "NO" and reader.verify(q, packet)
    args = (q.lengths if HISTORICAL else q, encoded(packet["proof"]["edges"]))
    value = reader.read_edge(*args)
    value["U"] = ["0", "0"]
    fake = deepcopy(packet)
    fake["grade"] = "YES"
    fake["reason"] = "all-three-open-failure-bands-avoided"
    fake["proof"]["failure_bands"] = {k:"OUTSIDE" for k in packet["proof"]["failure_bands"]}
    assert not reader.verify(q, reseal(fake))
    reader.read_edge.cache_clear()
    assert not reader.verify(q, fake)


def test_nested_packet_and_policy_are_isolated_between_queries():
    q = query()
    first = point.classify(q)
    original = encoded(first)
    first["proof"]["edges"]["edges"]["planar"].clear()
    first["policy"]["edge_budget"] = 4
    first["physical"]["abc"][0] = "99"
    assert encoded(point.classify(q)) == original


@pytest.mark.parametrize("tip, expected", [
    (("-0.9952734382603", 0, "0.831648834"), "YES"),
    (("-0.9952734401822", 0, "0.8316488317"), "NO"),
    (("-0.9952734382603", 0, "-0.831648834"), "YES"),
    (("-0.9952734401822", 0, "-0.8316488317"), "NO"),
])
def test_checked_contact_closes_only_at_sufficient_budget(tip, expected):
    q = query(tip)
    low = {**reader.POLICY, "edge_budget": 4}
    limited = point.classify(q, policy=low)
    assert limited["grade"] == "OPEN" and reader.verify(q, limited, policy=low)
    proof = point.classify(q)
    assert proof["grade"] == expected and reader.verify(q, proof)
    assert sum(map(len, proof["proof"]["edges"]["edges"].values())) <= 96


def test_checked_branch_cause_resists_relabeling():
    q = query()
    proof = rays.propose(q, "mixed", partition=point.classify(q)["proof"]["edges"])
    assert rays.verify(q, proof)
    if HISTORICAL:
        proof["family"] = "double-shoulder"
    else:
        proof["established_causes"] = ["double-shoulder"]
    assert not rays.verify(q, reseal(proof))


@pytest.mark.skipif(HISTORICAL, reason="historical producer uses the independent final predicate directly")
def test_checker_rejects_defective_producer_decision(monkeypatch):
    q = query()
    real = point.classify(q)
    assert real["grade"] == "NO"
    monkeypatch.setattr(point, "signed_decision", lambda *a: (
        "YES", "all-three-open-failure-bands-avoided",
        {k:"OUTSIDE" for k in real["proof"]["failure_bands"]},
    ))
    corrupted = point.classify(q)
    assert corrupted["grade"] == "YES" and not reader.verify(q, corrupted)


@pytest.mark.skipif(HISTORICAL, reason="mandatory inventory belongs to successor")
def test_required_parent_controls_fail_closed_on_resealed_omission(tmp_path):
    from report_uru_02f5f import seal, verify_manifest
    from grashof_workspace.pointing_families.uru_02f5f1.evidence import NECESSARY_FILES, require_parent_artifacts

    omitted = "challenge/blind-reference/independent.jsonl.gz"
    for name in NECESSARY_FILES - {"manifest.json", "SHA256SUMS", "URU_02F5F_Offline.zip", omitted}:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("control")
    seal(tmp_path, run_id="omission-control", parent="fixture", source="fixture")
    assert verify_manifest(tmp_path)
    with pytest.raises(ValueError, match="blind-reference/independent.jsonl.gz"):
        require_parent_artifacts(tmp_path)


@pytest.mark.skipif(HISTORICAL, reason="successor reduced request ownership")
def test_request_profile_records_are_isolated_and_mutations_abstain():
    first, second = query(), query()
    before = encoded(second.q.physical_profile.record)
    packet = point.classify(second)
    first.q.physical_profile.record["domains"][0][0][0]["value"] = "-20"
    assert encoded(second.q.physical_profile.record) == before
    assert not reader.verify(first, packet)
    assert reader.verify(query(), packet)
    with pytest.raises(ValueError, match="detached calibrated request"):
        point.classify(first)
