"""Sound family proofs are reopened against exact physical stops and geometry."""
from __future__ import annotations

import json
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3 import families
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading

INPUTS = Path(__file__).resolve().parents[1]/"configs/uru_02f3/w5_controls.json"
CASES = json.loads(INPUTS.read_bytes())
W = CASES["requests"]["W5-union-15"]


def test_w5_union_proof_and_independent_reader(monkeypatch):
    q = physical_input(W)
    proof = families.family_certificate(q)
    assert proof["elbow_arcs"] == [["-140", "-100"], ["100", "140"]]
    assert proof["forearm_axis_cosine_squared_upper"] == "25/64"
    assert Q(proof["cap_cosine_lower"]) > Q(9,10)

    def no_producer(*_args, **_kwargs):
        raise AssertionError("reader called the certificate producer")

    monkeypatch.setattr(families, "family_certificate", no_producer)
    assert families.verify_family(q, proof)


@pytest.mark.parametrize(("axis", "change"), [
    (0, [-14, 14]), (1, [-30, 30]), (2, [100, 140]), (3, [-100, 100]), (4, [-100, 100]),
])
def test_each_physical_joint_can_disable_the_family(axis, change):
    row = deepcopy(W)
    row["stops"][axis] = change
    baseline = families.family_certificate(physical_input(W))
    current = physical_input(row)
    assert families.family_certificate(current) is None
    assert not families.verify_family(current, baseline)


@pytest.mark.parametrize(("key", "value"), [
    ("direction_sign", -1), ("geometry_scale", "2"), ("yaw_wedge", ["-14", "14"]),
    ("radial_band_squared", ["5/8", "25/16"]),
    ("elbow_arcs", [["100", "140"], ["-140", "-100"]]),
    ("elbow_arcs", [["-140", "-100"], ["-140", "-100"]]),
    ("elbow_arcs", [["-140", "-100"], ["99", "140"]]),
    ("shoulder_radius", "180"), ("wrist_radii", ["166", "165"]),
    ("cap_cosine_lower", "1"), ("forearm_axis_cosine_squared_upper", "0"),
])
def test_resealed_semantic_mutation_fails(key, value):
    q = physical_input(W)
    proof = families.family_certificate(q)
    proof[key] = value
    proof["sha256"] = digest({k:v for k,v in proof.items() if k != "sha256"})
    assert not families.verify_family(q, proof)


def test_calibrated_lifted_same_family_keeps_exact_signed_arcs():
    row = deepcopy(W)
    signs, offsets = [-1, 1, -1, -1, 1], [720, -360, 1080, 360, -720]
    for i,(sign,offset) in enumerate(zip(signs,offsets,strict=True)):
        domain = row["stops"][i]
        components = [domain] if i != 2 else domain
        mapped = [sorted(sign*v+offset for v in part) for part in components]
        row["stops"][i] = mapped if i == 2 else mapped[0]
    row["angles"] = {"units":"degrees","signs":signs,"offsets":offsets}
    q = physical_input(row)
    proof = families.family_certificate(q)
    assert families.verify_family(q,proof)
    assert proof["elbow_arcs"] == [["-140", "-100"], ["100", "140"]]
    assert not families.verify_family(physical_input(W),proof)


def test_reversed_planar_bearing_uses_shifted_shoulder():
    row = deepcopy(W)
    row["stops"][0] = [165,195]
    row["stops"][1] = [10,350]
    q = physical_input(row)
    proof = families.family_certificate(q)
    assert families.verify_family(q,proof)
    assert proof["direction_sign"] == -1 and proof["shoulder_radius"] == "170"


def test_unequal_branch_separation_and_exact_overlapping_cap_counterexample():
    positive = physical_input(CASES["requests"]["unequal-family"])
    result = families.family_certificate(positive)
    assert families.verify_family(positive,result)
    assert Q(result["forearm_axis_cosine_squared_upper"]) != Q(25,64)

    q = physical_input(CASES["requests"]["unequal-overlapping-caps"])
    assert families.family_certificate(q) is None
    ray = CASES["rays"]["negative-x"]
    record = heading(q,ray)
    assert record["strict_status"] == "NO"
    assert verify_heading(q,ray,record)


def test_common_rescale_and_reused_independent_geometry():
    initial = physical_input(W)
    before = families.family_certificate(initial)
    counters = families.cache_counts()
    assert families.family_certificate(initial) == before
    after = families.cache_counts()
    assert after["_geometry"]["hits"] > counters["_geometry"]["hits"]
    assert after["_source_profile"]["hits"] > counters["_source_profile"]["hits"]
    assert after["_radial_endpoints"]["hits"] > counters["_radial_endpoints"]["hits"]
    assert after["_yaw_support"]["hits"] > counters["_yaw_support"]["hits"]
    assert after["_wrist_cosine"]["hits"] > counters["_wrist_cosine"]["hits"]

    row = deepcopy(W)
    row["abc"], row["p"] = ([str(4*Q(v)) for v in row[key]] for key in ("abc","p"))
    q = physical_input(row)
    scaled = families.family_certificate(q)
    assert families.verify_family(q, scaled)
    for name in ("radial_band_squared", "cap_cosine_lower", "forearm_axis_cosine_squared_upper"):
        assert scaled[name] == before[name]


@pytest.mark.parametrize(("name","expected"), [
    ("W5-positive-15", ["YES", "NO", "YES", "YES"]),
    ("W5-negative-15", ["YES", "YES", "NO", "YES"]),
    ("W5-union-15", ["YES", "YES", "YES", "YES"]),
    ("W5-union-14", ["YES", "YES", "YES", "NO"]),
    ("Wfree-15", ["YES", "YES", "YES", "YES"]),
    ("Wfree-14", ["YES", "YES", "YES", "NO"]),
])
def test_exact_w5_and_wfree_requested_rays(name, expected):
    q = physical_input(CASES["requests"][name])
    names = ("positive-x", "d-plus", "d-minus", "near-tangent")
    for ray_name,status in zip(names,expected,strict=True):
        ray = CASES["rays"][ray_name]
        answer = heading(q,ray)
        assert answer["status"] == answer["strict_status"] == status
        assert verify_heading(q,ray,answer)
        assert bool(answer["witness"]) == (status == "YES")
