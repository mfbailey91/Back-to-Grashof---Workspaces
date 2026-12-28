"""02F1 authority regressions from the old point/bulk contradiction."""
from __future__ import annotations

import copy
import json

import pytest

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f1 import solver
from grashof_workspace.pointing_families.uru_02f1.cache import MechanismCache, Prepared
from grashof_workspace.pointing_families.uru_02f1.request import Policy, calibrated_components, physical_input
from grashof_workspace.pointing_families.uru_02f1.verify import reopen


def reseal(record):
    record["sha256"] = digest({k: v for k, v in record.items() if k != "sha256"})


def test_default_extension_has_one_strict_answer():
    q = Request.create((1.5, .75, .75), (2.9828979173151655, 0, 0))
    point = solver.decide(q)
    assert point == solver.decide(q, bulk=True)
    assert reopen(json.loads(json.dumps(point)))["strict_status"] == "NO"


def test_first_pilot_residual_uses_atlas_without_older_search(monkeypatch):
    def unavailable(*args, **kwargs):
        raise AssertionError("assistance entered an unassisted calculation")

    monkeypatch.setattr(solver, "_chart_witness", unavailable)
    monkeypatch.setattr(solver, "_direct_witness", unavailable)
    q = Request.create((1.5, .75, .75), (0., -2/9, 4/3))
    out = solver.decide(q, policy=Policy(assisted=False))
    assert out["lanes"]["rules"]["status"] == "OPEN"
    view = reopen(out)
    assert view["status"] == "YES" and view["source_stage"] == "F2"
    assert view["strict_status"] == "OPEN"


def test_independent_ray_exclusion_reopens_without_rule_loop(monkeypatch):
    q = Request.create((1.5, .75, .75), (0, 2.1, 0))
    receipt = solver.decide(q)
    assert receipt["lanes"]["combined"]["method"] == "yaw-elbow"

    def unavailable(*args, **kwargs):
        raise AssertionError("checker executed search or dispatch")

    monkeypatch.setattr(solver, "rule_candidates", unavailable)
    monkeypatch.setattr(solver.old, "yaw_elbow", unavailable)
    assert reopen(receipt)["strict_status"] == "NO"


def test_resealed_changed_stop_margin_is_rejected():
    q = Request.create((1.5, .75, .75), (0., -2/9, 4/3))
    record = json.loads(json.dumps(solver.decide(q, policy=Policy(assisted=False))))
    changed = copy.deepcopy(record)
    v = next(v for v in changed["evidence"] if v["witness"])
    original = v["id"]
    v["witness"]["stop_clearance"][0] += 1.e-4
    v["id"] = digest({k: value for k, value in v.items() if k != "id"})
    for result in changed["lanes"].values():
        result["evidence"] = [v["id"] if old == original else old for old in result["evidence"]]
    reseal(changed)
    with pytest.raises(ValueError, match="stop_clearance"):
        reopen(changed)


def test_warm_prepared_path_and_exact_turn_mapping(monkeypatch):
    q = physical_input({"abc": [1, 1, 1], "p": [0, 3, 0], "stops": [[105, 195], None, None, None, None],
                        "angles": {"offsets": [15, 0, 0, 0, 0]}})
    other = Request.from_profile((1, 1, 1), (0, 2.5, 0), q.physical_profile)
    expected = solver.decide(other)
    cache = MechanismCache()
    solver.decide(q, cache=cache)
    monkeypatch.setattr(Prepared, "build", lambda req: pytest.fail("unexpected warm rebuild"))
    assert expected == solver.decide(other, cache=cache)
    assert cache.built == 1 and cache.skipped_rebuilds == 1
    mapped = Request.create((1, 1, 1), (1, 1, 1), stops=[[[350, 365], [720, 745]], None, None, None, None],
                            signs=(-1, 1, 1, 1, 1), offsets=(10, 0, 0, 0, 0))
    yaw, *_ = calibrated_components(mapped)
    assert yaw == ((-735, -710, 1, 1, 1, 0), (-355, -340, 1, 0, 1, 0))
