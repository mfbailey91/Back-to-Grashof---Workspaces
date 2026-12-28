"""The signed angular bound must cover all authored closed branches."""
from __future__ import annotations

from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f1.angular_boxes import angular_box_rule, verify_angular_box
from grashof_workspace.pointing_families.uru_02f1.cache import Prepared
from grashof_workspace.pointing_families.uru_02f1.request import physical_input

CASE = {"abc": ["31/20", "7/5", "1/20"], "p": [-1.4212725283566519, 0.8217397734611097, 1.519121016472102],
        "stops": [[-113, 75], [-130, 108], [37, 171], [-150, 75], [-117, 109]]}


def sealed(record):
    return {**record, "sha256": digest({k: v for k, v in record.items() if k != "sha256"})}


def test_asymmetric_coverage_and_corrupt_closed_tree() -> None:
    q = physical_input(CASE)
    preparation = Prepared.build(q)
    certificate = angular_box_rule(q, preparation)
    assert certificate and certificate["status"] == "NO"
    assert verify_angular_box(q, preparation, certificate)
    for corruption in ("leaf","path","motivation","budget","status"):
        changed = deepcopy(certificate)
        if corruption == "leaf":
            changed["leaves"].pop()
        elif corruption == "path":
            changed["leaves"][0][1] += "2"
        elif corruption == "motivation":
            changed["leaves"][0][-1] = "invalid"
        elif corruption == "budget":
            changed["max_boxes"] = 0
        else:
            changed["status"] = "OPEN"
        assert not verify_angular_box(q, preparation, sealed(changed))


def test_lifted_turn_shift_and_calibration() -> None:
    modified = {**CASE, "stops": [[lo+360, hi+360] for lo, hi in CASE["stops"]]}
    q, moved = physical_input(CASE), physical_input(modified)
    prepared, other = Prepared.build(q), Prepared.build(moved)
    original, shift = angular_box_rule(q, prepared), angular_box_rule(moved, other)
    assert original and shift and original["leaves"] == shift["leaves"]
    assert verify_angular_box(moved, other, shift)
    forged = sealed({**original, "request_id": moved.identity, "prepared_key": other.key})
    assert verify_angular_box(moved, other, forged)
    assert not verify_angular_box(moved, other, original)
    reflected = {**CASE, "stops": [[20-hi,20-lo] for lo,hi in CASE["stops"]],
                 "angles": {"signs": [-1]*5, "offsets": [20]*5}}
    moved = physical_input(reflected)
    prepared = Prepared.build(moved)
    certificate = angular_box_rule(moved, prepared)
    assert certificate and original["leaves"] == certificate["leaves"]
    assert verify_angular_box(moved, prepared, certificate)


@pytest.mark.parametrize(("x", "e", "h", "v"), [
    (3,0,0,0), (3,0,180,180), (3,0,-180,-180), (1,140,0,180),
])
def test_real_locked_or_collapsed_pose_is_never_excluded(x,e,h,v) -> None:
    q = physical_input({"abc": [1,1,1], "p": [x,0,0],
                        "stops": [[0,0],[0,0],[e,e],[h,h],[v,v]]})
    assert angular_box_rule(q, Prepared.build(q), max_boxes=96, max_depth=10) is None


def test_exact_inclusion_of_normalized_terminal_lane() -> None:
    q = physical_input({**CASE, "abc": [0.00155,0.0014,0.00005],
                        "p": [v/1000 for v in CASE["p"]]})
    preparation = Prepared.build(q)
    certificate = angular_box_rule(q, preparation)
    assert certificate and verify_angular_box(q, preparation, certificate)
