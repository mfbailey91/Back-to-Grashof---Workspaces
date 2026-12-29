from copy import deepcopy

import numpy as np
import pytest

from grashof_workspace.pointing_families.lwr06k import mdh, pose_ik, screws


def test_target_retains_roll_and_real_moved_seed_converges():
    source = (42, -35, 78, 81, -31, 69, -127)
    expected = screws.forward(source, tool_mm=143)
    starts = (
        pose_ik.Start("SOURCE_CONTROL", "near", (40, -32, 75, 82, -33, 66, -120)),
        pose_ik.Start("SOURCE_CONTROL", "wrong-roll", (42, -35, 78, 81, -31, 69, -85)),
    )
    record = pose_ik.full_pose_ik(expected.tip, expected.rotation, 143, starts)
    assert record["status"] == "WITNESSED"
    assert all(a["nfev"] > 0 and a["status"] == "WITNESSED" for a in record["attempts"])
    assert record["attempts"][1]["initial_fk"]["tip_error_mm"] < 1e-8
    assert record["attempts"][1]["initial_fk"]["direction_chord"] < 1e-10
    assert record["attempts"][1]["initial_fk"]["rotation_chord"] > 0.7
    assert pose_ik.reopen_pose_ik(record, expected.tip, expected.rotation, 143, starts) == record


def test_closed_stop_witness_and_strict_roll_stop_rejection():
    source = (170, -120, 130, 119, 160, 90, -170)
    expected = screws.forward(source, tool_mm=40)
    starts = (pose_ik.Start("SOURCE_CONTROL", "stop", source),)
    receipt = pose_ik.full_pose_ik(expected.tip, expected.rotation, 40, starts)
    attempt = receipt["attempts"][0]
    assert attempt["termination"] == "INITIAL_FK_WITNESS"
    assert attempt["closed_contacts"] == [[1, "UPPER"], [2, "LOWER"], [7, "LOWER"]]
    assert receipt["status"] == "WITNESSED"
    with pytest.raises(ValueError, match="initialization outside"):
        pose_ik.full_pose_ik(expected.tip, expected.rotation, 40, (
            pose_ik.Start("SOURCE_CONTROL", "beyond", (*source[:-1], -170.000001)),
        ))


def test_registered_seeds_stable_distinct_and_unvisited_is_only_open():
    bank = pose_ik.forward_seed_bank(40, 87612, 24)
    target = (1000, 0, 0)
    rotation = np.eye(3)
    starts = pose_ik.registered_starts("x", target, rotation, 40, bank)
    assert starts == pose_ik.registered_starts("x", target, rotation, 40, bank)
    assert len({start.seed_id for start in starts}) == len(starts) == 7
    assert len({start.q_deg for start in starts}) == len(starts)
    assert all(mdh.legal(s.q_deg) for s in starts)
    assert {s.source for s in starts} == {"JOINT_ZERO", "NEARBY_FORWARD_BANK", "UNIFORM_JOINT_DRAW"}
    other = pose_ik.registered_starts("y", target, rotation, 40, bank)
    assert starts[:4] == other[:4] and starts[4:] != other[4:]
    saved = pose_ik.full_pose_ik(target, rotation, 40, starts, max_nfev=2)
    assert saved["status"] == "OPEN" and len(saved["attempts"]) == 7
    assert all(a["status"] == "OPEN" and a["nfev"] <= 2 for a in saved["attempts"])
    assert pose_ik.reopen_pose_ik(saved, target, rotation, 40, starts) == saved


def test_full_pose_receipt_rejects_phase_and_changed_fk_even_replayed():
    source = (33, -30, 15, 81, 131, 69, 127)
    expected = screws.forward(source)
    starts = (pose_ik.Start("SOURCE_CONTROL", "home-case", source),)
    saved = pose_ik.full_pose_ik(expected.tip, expected.rotation, 118, starts)
    mutation = deepcopy(saved)
    mutation["attempts"][0]["q_deg"][-1] = 120
    with pytest.raises(ValueError, match="physical readback"):
        pose_ik.reopen_pose_ik(mutation, expected.tip, expected.rotation, 118, starts)
    phase_changed = expected.rotation @ mdh.rotation_z(30.)
    with pytest.raises(ValueError, match="target identity"):
        pose_ik.reopen_pose_ik(saved, expected.tip, phase_changed, 118, starts)
    with pytest.raises(ValueError, match="proper rotation"):
        pose_ik.full_pose_ik(expected.tip, expected.rotation @ np.diag((-1, 1, 1)), 118, starts)


def test_discordance_selector_preserves_parent_outcomes_and_strata():
    from scripts.pointing_06z_pose_replay import select

    cases = [
        {"case_id":"early", "tool":40, "task":"center", "voxel":{"stratum":"interior"}},
        {"case_id":"late", "tool":40, "task":"center", "voxel":{"stratum":"interior"}},
        {"case_id":"surface", "tool":40, "task":"surface", "voxel":{"stratum":"interior"}},
    ]
    grades = np.array([
        [[[1, 2, 1, 2, 0]], [[2, 1, 1, 2, 0]]],
        [[[1, 1, 1, 2, 0]], [[2, 1, 1, 2, 0]]],
        [[[1, 2, 1, 2, 0]], [[0, 1, 1, 2, 0]]],
    ], dtype=np.uint8)
    rows = select(cases, grades)
    reference = next(r for r in rows if r["kind"] == "reference-open")
    assert reference["case_id"] == "early" and reference["roll_index"] == 0
    assert reference["population"] == 2 and reference["parent_grades"] == ["YES", "OPEN"]
    seen = {(r["kind"],r["task"]) for r in rows}
    assert ("reduction-open","center") in seen and ("reduction-open","surface") in seen
    assert ("reference-contradiction","surface") in seen
    assert ("matching-exclusion","center") in seen and ("matching-witness","surface") in seen


def test_full_matrix_jacobian_matches_central_difference():
    q = np.array([33., -30., 15., 81., 131., 69., 127.])
    scale = 908.
    target = np.array([100., 40., 80.])
    frame = np.eye(3)
    geometric = pose_ik._pose_jacobian(mdh.forward(q), scale)
    step = 1e-4
    measured = np.column_stack([
        (pose_ik._pose_terms(mdh.forward(q + dv), target, frame, scale)
         - pose_ik._pose_terms(mdh.forward(q - dv), target, frame, scale))/(2*step)
        for dv in step*np.eye(7)
    ])
    assert np.max(np.abs(geometric-measured)) < 5e-12
