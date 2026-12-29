"""Verify D, Do, physical pairing, and unresolved paired differences."""

import runpy
from pathlib import Path

import numpy as np
import pytest

MODULE = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts"/"pointing_06z_analysis.py"))


def test_d_direction_denominator_and_do_preserve_roll_unknowns():
    roll = np.zeros((3,12),dtype=np.uint8)
    roll[0,0] = 1
    roll[0,1:4] = 2
    roll[1,4:8] = 2
    heading = np.array((1,2,0),dtype=np.uint8)
    values = MODULE["metrics"](roll,heading)
    d = values["D"]
    do = values["Do"]
    assert (d["yes"],d["open"],d["denominator"]) == (1,1,3)
    assert (do["yes"],do["open"],do["denominator"]) == (1,7,36)
    assert d["upper_pct"] == 200/3
    assert do["upper_pct"] == 200/9
    assert values["sampled_heading"] == d


def test_heading_yes_cannot_fill_any_unknown_roll_bins():
    roll = np.full((2,12),2,dtype=np.uint8)
    heading = np.ones(2,dtype=np.uint8)
    values = MODULE["metrics"](roll,heading)
    assert values["sampled_heading"]["lower_pct"] == 100
    assert values["Do"]["lower_pct"] == values["D"]["lower_pct"] == 0
    assert values["Do"]["upper_pct"] == values["D"]["upper_pct"] == 100


def test_paired_bootstrap_moves_whole_voxel_triplets():
    observations = [(0,-2,1),(10,4,15),(-4,-5,0)]
    summary = MODULE["clustered_deltas"](observations,4096,603199)
    assert summary == MODULE["clustered_deltas"](observations,4096,603199)
    assert summary["voxel_pairs"] == 3
    assert summary["witness_difference_pp"] == 2
    assert summary["compatible_difference_pp"] == [-1,16/3]
    assert summary["voxel_bootstrap"]["witness_difference_95_pct"] == [-4,10]
    assert summary["voxel_bootstrap"]["compatible_difference_outer_95_pct"] == [-5,15]
    assert MODULE["clustered_deltas"](observations[:1],1000,1234)["voxel_bootstrap"] is None


def test_independent_tensor_receipt_must_match_counts_and_exact_bytes():
    grade = np.array([0,1,0,2,1,0],dtype=np.uint8)
    science = {"tensor_sha256":"source-sha","cases":[{},{}]}
    verified = {"tensor_sha256":"source-sha","cases":2,"requests":3,"witnesses":2}
    MODULE["check_readback"](verified,science,grade)
    for key in verified:
        with pytest.raises(ValueError,match="independent readback"):
            MODULE["check_readback"](dict(verified, **{key:"wrong"}),science,grade)


def _toy_roster():
    return {"stage":"06Z","physical_id":"shape-id","tasks":["center","surface"],"roll_deg":list(range(0,360,30)),
            "inward_exact_unit_directions":[[f"{2*n}/{1+n*n}", "0", f"{1-n*n}/{1+n*n}"] for n in range(200)],"tools":{
                "118":{"grid":[{"center_mm":[100,0,350],"stratum":"interior","index":0}],
                       "population_counts":{"interior":12}},
            },"auxiliary_centers":[{"center_mm":[0,0,"1805/4"],"stratum":"non-grid-axis","index":0}]}


def test_exact_matched_task_identity_and_one_named_voxel_outside_bootstrap():
    roster = _toy_roster()
    items = []
    for task in MODULE["TASKS"]:
        for voxel in [*roster["tools"]["118"]["grid"],*roster["auxiliary_centers"]]:
            identity = MODULE["case_identity"]("shape-id",118,task,voxel)
            items.append({"tool":118,"task":task,"voxel":voxel,"case_id":identity})
    science = {"stage":"06Z","physical_id":"shape-id","grade_codes":MODULE["CODES"],
               "methods":list(MODULE["METHODS"]),"cases":items,"sha256":"synthetic",
               "solid_angle_bounds":[{"lower_sr":"0","upper_sr":"4*pi"}]*len(items)}
    MODULE["validate_identity"](roster,science)
    forged = [dict(row) for row in items]
    forged[0]["voxel"] = dict(forged[0]["voxel"], center_mm=[101,0,350])
    with pytest.raises(ValueError,match="physical"):
        MODULE["validate_identity"](roster,dict(science,cases=forged))
    grade = np.full((4,2,200,12),2,dtype=np.uint8)
    head = grade[...,0]
    body = MODULE["analysis"](roster,science,grade,head,1000)
    assert len(body["cases"]) == 4
    assert len(body["paired_voxel_differences"]) == 1
    assert all(row["unvisited_voxels"] == 11 for row in body["strata"])
    assert all(row["voxel_pairs"] == 1 and row["voxel_bootstrap"] is None for row in body["contrast_groups"])
    assert all(row["compatible_difference_pp"] == [-100,100] for row in body["contrast_groups"])


def test_disagreement_preserves_orientation_and_exact_indices():
    roll = np.array([[[[1,0,2]],[[2,0,1]]]],dtype=np.uint8)
    head = np.array([[[1],[2]]],dtype=np.uint8)
    result = MODULE["disagreements"](roll,head,[{"case_id":"x"}])
    assert result["heading_matrix"][1][2] == 1
    assert result["pose_matrix"][1][2] == result["pose_matrix"][2][1] == 1
    assert result["rows"][0]["pose_delta"] == [[0,0,1,2],[0,2,2,1]]
