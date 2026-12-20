"""Admitted-union reconciliation and checked circle dependencies."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3 import evidence
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.directions import heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing

BANK = json.loads((Path(__file__).resolve().parents[1]/"configs/uru_02f3/w5_controls.json").read_bytes())


def independent_engine():
    return Pointwise(FullPolicy(cells=24, use_family=False, use_obstructions=False, use_probes=False, auto_refine=False))


def reseal(packet):
    body = {key: value for key, value in packet.items() if key not in {"sha256", "calculation_id"}}
    packet["sha256"] = digest((body, packet["calculation_id"]))
    return packet


def test_delayed_union_contribution_and_duplicate_receipts():
    controls = BANK["requests"]
    request = controls["W5-union-15"]
    eng = independent_engine()
    authored, q = eng.problem(request, False)
    position = eng.position_packet(authored)
    base = eng.full_record(q)
    assert base["status"] == "OPEN"
    positive = {"kind": "selected", "proof": heading(q, [1, 0, 0])}
    assert evidence.merge(q, base, position, [positive])["status"] == "OPEN"
    union = {"kind": "union-map", "proof": eng.map(request, False, "union", {"cells": 768, "depth": 7})}
    effective = evidence.merge(q, base, position, [union, positive])
    assert effective["status"] == "YES"
    assert evidence.merge(q, base, position, [positive, union, union]) == effective
    assert effective["base_calculation_id"] != effective["calculation_id"]
    assert evidence.verify_effective(q, json.loads(encoded(effective)))
    signed = {"kind": "union-map", "proof": eng.map(request, False, "positive", {"cells": 768, "depth": 7})}
    with pytest.raises(ValueError, match="union map scope"):
        evidence.merge(q, base, position, [signed])
    signed["proof"]["branch"] = "union"
    with pytest.raises(ValueError, match="union map scope"):
        evidence.merge(q, base, position, [signed])
    edited = {**request, "p": [1, 0, "1e-6"]}
    with pytest.raises(ValueError, match="did not reopen"):
        eng.import_evidence(edited, False, effective)
    assert eng.effective(q, position)["status"] == "YES"


def test_clear_and_cold_replay_rejects_stripped_or_mutated_proof():
    request = BANK["requests"]["W5-union-15"]
    request = {**request, "stops": [[-14, 14], *request["stops"][1:]]}
    eng = independent_engine()
    before, _ = eng.point(request, False)
    assert before["base_full"]["status"] == "OPEN"
    missing = BANK["rays"]["near-tangent"]
    active, _ = eng.point({**request, "heading": missing}, False)
    assert active["heading"]["strict_status"] == "NO"
    cleared, _ = eng.point(request, False)
    assert cleared["heading"] is None
    packet = cleared["effective_full"]
    assert packet["status"] == "NO" and packet["claims"]
    fresh = independent_engine()
    assert encoded(fresh.import_evidence(request, False, json.loads(encoded(packet)))) == encoded(packet)
    _, q = eng.problem(request, False)
    stripped = copy.deepcopy(packet)
    stripped["claims"].clear()
    assert not evidence.verify_effective(q, reseal(stripped))
    nested = copy.deepcopy(packet)
    nested["claims"].append({"kind": "full", "proof": packet})
    assert not evidence.verify_effective(q, reseal(nested))


def test_inconsistent_reopened_contributors_are_quarantined(monkeypatch):
    request = BANK["requests"]["W5-union-15"]
    _, q = Pointwise.problem(request, False)
    base = full_pointing(q)
    impossible = {**base, "status": "NO", "strict_status": "NO", "missing_ray": [1, 0, 0]}
    assert not evidence.verify_full(q, impossible)
    # Exercise conflict handling with a deliberately faulty subordinate reader.
    monkeypatch.setattr(evidence, "verify_full", lambda _, packet: packet in (base, impossible))
    claim = {"kind": "full", "proof": impossible}
    mixed = evidence.merge(q, base, None, [claim, claim])
    assert mixed["status"] == "CONFLICT"
    assert mixed["missing_ray"] is None
    assert len(mixed["claims"]) == 1


@pytest.mark.parametrize("azimuth", [0, 90])
def test_circle_position_exclusion_replayed_cold_and_warm(azimuth):
    request = {"abc": [1, 1, "1/4"], "p": ["9/4", 0, 0],
               "stops": [[-60, 60], [-135, 120], [45, 130], [-90, 90], [-90, 90]]}
    pointwise = Pointwise()
    authored, q = pointwise.problem(request, False)
    full = pointwise.effective(q, pointwise.position_packet(authored))
    first = circle(q, azimuth, full)
    point, _ = pointwise.point(request, False)
    assert point["position_evidence"]["strict_status"] == "NO"
    assert first["trace_status"] == "EMPTY"
    assert first == circle(q, azimuth, point["effective_full"])
    assert verify_circle(q, azimuth, first, full)
    forged = {**full, "claims": [{"kind": "full", "proof": None}]}
    assert not verify_circle(q, azimuth, first, reseal(forged))


@pytest.mark.parametrize("branch,sign", [("positive", 1), ("negative", -1)])
def test_excluded_elbow_contact_never_admits_the_seam(branch, sign):
    pure = BANK["requests"][f"W5-{branch}-15"]
    _, q = Pointwise.problem(pure, False)
    full = full_pointing(q)
    result = circle(q, 0, full)
    assert result["strict_status"] == "NO" and result["trace_status"] == "OPEN"
    assert result["contacts"][0]["status"] == "NO"
    beta = result["contacts"][0]["beta"]
    assert 0 < beta < 6.284
    ray = BANK["rays"]["d-plus" if sign > 0 else "d-minus"]
    eng = independent_engine()
    response, _ = eng.point({**pure, "heading": ray}, False)
    assert response["heading"]["strict_status"] == "NO"
    checked = circle(q, 0, response["effective_full"])
    assert checked["contacts"][0]["exact"]["ray"] == response["heading"]["exact_ray"]
    modified = copy.deepcopy(result)
    modified["contacts"][0]["status"] = "YES"
    modified["sha256"] = digest({k: v for k, v in modified.items() if k != "sha256"})
    assert not verify_circle(q, 0, modified, full)
