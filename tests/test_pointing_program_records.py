"""Validate the historical Work 01 record and the strict Work 01A boundary."""

import copy
import hashlib
import json
import math
import shutil
import subprocess
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import pytest

from grashof_workspace.pointing_program import (
    WORK01_V1_SCHEMA,
    WORK01A_V2_SCHEMA,
    PointingExperimentRecord,
    canonical_digest,
)

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "docs/paper/interactive/pointing_lab/check_uru_methods.cjs"
EXPORT_V2 = (
    ROOT
    / "docs/paper/interactive/pointing_lab/export_uru_hardening_record.cjs"
)
HISTORICAL_V1 = (
    ROOT
    / "results/pointing_program/01_uru_methods/2026-12-16_work01/data/uru-methods.json"
)


def _write_json(path: Path, value: object) -> str:
    path.write_text(
        json.dumps(value, allow_nan=False, separators=(",", ":"), sort_keys=True) + "\n"
    )
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _witness(witness_id: str, query_kind: str, query_id: str, pointer: str) -> dict[str, Any]:
    return {
        "id": witness_id,
        "query_kind": query_kind,
        "query_id": query_id,
        "artifact_ref": {"artifact_id": "poses", "pointer": pointer},
    }


def _valid_v2(tmp_path: Path) -> dict[str, Any]:
    poses = {
        "schema": "pointing_pose_set_v1",
        "poses": [
            {
                "id": "sphere-inside",
                "q_rad": [2.498091544796509, 0, 0, -2.498091544796509, 0],
                "position": [0, 0.75, 0],
                "direction": [1, 0, 0],
                "position_error": 0,
                "direction_error": 0,
            },
            {
                "id": "direction-plus-x",
                "q_rad": [2.498091544796509, 0, 0, -2.498091544796509, 0],
                "position": [0, 0.75, 0],
                "direction": [1, 0, 0],
                "position_error": 1e-16,
                "direction_error": 1e-16,
            },
        ],
    }
    pose_hash = _write_json(tmp_path / "poses.json", poses)
    source_hash = _write_json(
        tmp_path / "measured.json",
        {"schema": "measured_return_fixture_v1", "ray_ids": ["ray-t2-positive"]},
    )

    physical_model = {
        "family": "A",
        "architecture": "URU",
        "centers": [
            {"id": "shoulder", "role": "universal center"},
            {"id": "elbow", "role": "revolute center"},
            {"id": "wrist", "role": "universal center"},
            {"id": "tool", "role": "tool point"},
        ],
        "axes": [
            {"id": "q1", "center_role": "shoulder", "axis_home": [0, 0, 1]},
            {"id": "q2", "center_role": "shoulder", "axis_home": [0, 1, 0]},
            {"id": "q3", "center_role": "elbow", "axis_home": [0, 1, 0]},
            {"id": "q4", "center_role": "wrist", "axis_home": [0, 0, 1]},
            {"id": "q5", "center_role": "wrist", "axis_home": [0, 1, 0]},
        ],
        "frame": {
            "id": "world",
            "handedness": "right",
            "basis": [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
        },
        "units": {"length": "common", "angle": "rad"},
        "ordered_links": [
            {"id": "a", "from_center": "shoulder", "to_center": "elbow"},
            {"id": "b", "from_center": "elbow", "to_center": "wrist"},
            {"id": "c", "from_center": "wrist", "to_center": "tool"},
        ],
        "ideal_joint_domain": {"kind": "unlimited_revolute", "period_rad": math.tau},
        "collision_assumptions": "Rigid links; collisions are not modeled.",
    }
    geometry_digest = canonical_digest(physical_model)
    target = [0, 0.75, 0]
    profile_digest = canonical_digest(
        {
            "geometry_digest": geometry_digest,
            "link_lengths": [1, 0.25, 1],
            "target": target,
        }
    )
    section_digest = canonical_digest(
        {
            "profile_digest": profile_digest,
            "plane_id": "lambda-0",
            "lambda_rad": 0,
        }
    )
    metadata = {
        "physical_model": physical_model,
        "geometry_digest": geometry_digest,
        "profiles": [
            {
                "id": "c2-profile",
                "geometry_digest": geometry_digest,
                "link_lengths": [1, 0.25, 1],
                "target": target,
                "digest": profile_digest,
            }
        ],
        "sections": [
            {
                "id": "c2-section-0",
                "profile_id": "c2-profile",
                "profile_digest": profile_digest,
                "plane_id": "lambda-0",
                "lambda_rad": 0,
                "digest": section_digest,
            }
        ],
        "experiments": [
            {
                "id": "c2-request-plus-x",
                "profile_id": "c2-profile",
                "profile_digest": profile_digest,
                "section_id": "c2-section-0",
                "section_digest": section_digest,
                "plane_id": "lambda-0",
                "target": target,
                "requested_direction": [1, 0, 0],
            }
        ],
        "question": "Which ideal directions and selected phases are feasible?",
        "scope": "Unrestricted Family A analytical predicate and finite physical witnesses.",
        "provenance": {
            "producer_commit": "c" * 40,
            "producer_files": [
                {
                    "path": "docs/paper/interactive/pointing_lab/pointing_math.js",
                    "sha256": "d" * 64,
                }
            ],
        },
    }
    decisions = [
        {
            "id": "sphere-c2",
            "query_kind": "sphere",
            "query_id": "c2-profile",
            "status": "PARTIAL",
            "fraction_bounds": [0.49, 0.51],
            "support": {
                "kind": "inclusion_and_exclusion",
                "inclusion": _witness(
                    "sphere-inside", "sphere", "c2-profile", "/poses/0"
                ),
                "exclusion": {
                    "query_kind": "sphere",
                    "query_id": "c2-profile",
                    "inequality": "L > 2c(p dot d) for the saved excluded direction",
                },
            },
        },
        {
            "id": "section-c2",
            "query_kind": "section",
            "query_id": "c2-section-0",
            "status": "FULL",
            "fraction_bounds": [1, 1],
            "intervals": [
                {
                    "start_rad": 0,
                    "end_rad": math.tau,
                    "start_inclusive": True,
                    "end_inclusive": True,
                }
            ],
            "support": {
                "kind": "containment",
                "query_kind": "section",
                "query_id": "c2-section-0",
                "inequality": "The closed attainable scalar interval is contained in [L,U].",
            },
        },
        {
            "id": "direction-c2",
            "query_kind": "direction",
            "query_id": "c2-request-plus-x",
            "status": "YES",
            "fraction_bounds": [1, 1],
            "support": {
                "kind": "constructive_lift",
                "witness": _witness(
                    "direction-plus-x",
                    "direction",
                    "c2-request-plus-x",
                    "/poses/1",
                ),
            },
        },
    ]
    return {
        "schema": WORK01A_V2_SCHEMA,
        "metadata": metadata,
        "reference_calculations": {
            "category": "reference_calculations",
            "decisions": copy.deepcopy(decisions),
            "derivation": "Exact authored decimals evaluated with rational shell inequalities.",
        },
        "measured_returns": {
            "category": "measured_returns",
            "source": {"path": "measured.json", "sha256": source_hash},
            "receipts": [{"id": "receipt-t2", "sha256": "a" * 64}],
            "rays": [
                {
                    "id": "ray-t2-positive",
                    "section_id": "c2-section-0",
                    "receipt_id": "receipt-t2",
                    "receipt_sha256": "a" * 64,
                    "sample_count": 585,
                    "scope": "One saved returned numerical ray only.",
                }
            ],
            "measured_scope": "Preserved saved rays; no component-coverage inference.",
            "claim_boundary": "A sampled return is not a global certificate.",
        },
        "new_numerical_estimates": {
            "category": "new_numerical_estimates",
            "decisions": copy.deepcopy(decisions),
            "artifacts": [
                {
                    "id": "poses",
                    "path": "poses.json",
                    "sha256": pose_hash,
                    "schema": "pointing_pose_set_v1",
                }
            ],
            "claim_boundary": "Residuals verify only the finite saved witnesses.",
        },
    }


def _add_second_plane(value: dict[str, Any]) -> None:
    metadata = cast(dict[str, Any], value["metadata"])
    profile = cast(list[dict[str, Any]], metadata["profiles"])[0]
    section_digest = canonical_digest(
        {
            "profile_digest": profile["digest"],
            "plane_id": "lambda-pi-over-2",
            "lambda_rad": math.pi / 2,
        }
    )
    cast(list[dict[str, Any]], metadata["sections"]).append(
        {
            "id": "c2-section-90",
            "profile_id": "c2-profile",
            "profile_digest": profile["digest"],
            "plane_id": "lambda-pi-over-2",
            "lambda_rad": math.pi / 2,
            "digest": section_digest,
        }
    )
    cast(list[dict[str, Any]], metadata["experiments"]).append(
        {
            "id": "c2-request-minus-x",
            "profile_id": "c2-profile",
            "profile_digest": profile["digest"],
            "section_id": "c2-section-90",
            "section_digest": section_digest,
            "plane_id": "lambda-pi-over-2",
            "target": profile["target"],
            "requested_direction": [-1, 0, 0],
        }
    )
    for category_name in ("reference_calculations", "new_numerical_estimates"):
        category = cast(dict[str, Any], value[category_name])
        decisions = cast(list[dict[str, Any]], category["decisions"])
        decisions.extend(
            [
                {
                    "id": f"{category_name}-section-90",
                    "query_kind": "section",
                    "query_id": "c2-section-90",
                    "status": "NONE",
                    "fraction_bounds": [0, 0],
                    "intervals": [],
                    "support": {
                        "kind": "disjointness",
                        "query_kind": "section",
                        "query_id": "c2-section-90",
                        "inequality": "The closed attainable interval is disjoint from [L,U].",
                    },
                },
                {
                    "id": f"{category_name}-direction-minus-x",
                    "query_kind": "direction",
                    "query_id": "c2-request-minus-x",
                    "status": "NO",
                    "fraction_bounds": [0, 0],
                    "support": {
                        "kind": "global_exclusion",
                        "exclusion": {
                            "query_kind": "direction",
                            "query_id": "c2-request-minus-x",
                            "inequality": "The specified wrist radius exceeds the outer shell.",
                        },
                    },
                },
            ]
        )


def test_record_rejects_missing_categories_and_nonfinite_values() -> None:
    with pytest.raises(ValueError, match="missing"):
        PointingExperimentRecord.from_mapping({"schema": WORK01_V1_SCHEMA})
    with pytest.raises(ValueError, match="finite"):
        PointingExperimentRecord.from_mapping(
            {
                "schema": WORK01_V1_SCHEMA,
                "reference_calculations": {"bad": float("nan")},
                "measured_returns": {},
                "new_numerical_estimates": {},
            }
        )
    with pytest.raises(ValueError, match="schema"):
        PointingExperimentRecord("unversioned", {}, {}, {})
    with pytest.raises(ValueError, match="schema"):
        PointingExperimentRecord("pointing_program_", {}, {}, {})
    with pytest.raises(ValueError, match="finite"):
        PointingExperimentRecord(WORK01_V1_SCHEMA, {"bad": float("nan")}, {}, {})
    record = PointingExperimentRecord(WORK01_V1_SCHEMA, {"fixed": {}}, {}, {})
    with pytest.raises(TypeError):
        cast(dict[str, object], record.reference_calculations)["later"] = {}
    nested = cast(dict[str, object], record.reference_calculations["fixed"])
    with pytest.raises(TypeError):
        nested["later"] = True


def test_historical_v1_file_remains_readable_and_semantically_round_trips() -> None:
    raw = json.loads(HISTORICAL_V1.read_text())
    record = PointingExperimentRecord.from_mapping(raw)

    assert record.schema == WORK01_V1_SCHEMA
    assert record.metadata is None
    assert json.loads(record.to_json()) == raw
    record.validate_artifacts(ROOT)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for UI record replay")
def test_uru_methods_ui_record_round_trips_through_typed_model(tmp_path: Path) -> None:
    output = tmp_path / "uru-methods.json"
    subprocess.run(["node", str(CHECK), str(output)], cwd=ROOT, check=True,
                   capture_output=True, text=True, timeout=20)
    raw = json.loads(output.read_text())
    record = PointingExperimentRecord.from_mapping(raw)

    assert record.schema == WORK01_V1_SCHEMA
    opening = record.reference_calculations["opening"]
    assert isinstance(opening, Mapping)
    sphere = opening["sphere"]
    assert isinstance(sphere, Mapping)
    assert sphere["area_fraction"] == pytest.approx(8 / 9)
    assert record.measured_returns["claim_boundary"] == (
        "Stored returned rays are branch measurements, not global component certificates."
    )
    assert record.new_numerical_estimates["claim_boundary"] == (
        "Residuals verify these finite witnesses only."
    )
    assert json.loads(record.to_json()) == raw


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is needed for UI record replay")
def test_uru_hardening_js_v2_record_and_artifacts_round_trip(tmp_path: Path) -> None:
    record_path = tmp_path / "uru-hardening-v2.json"
    pose_path = tmp_path / "uru-hardening-poses.json"
    measured_path = tmp_path / "uru-hardening-measured.json"
    completed = subprocess.run(
        [
            "node",
            str(EXPORT_V2),
            str(record_path),
            str(pose_path),
            str(measured_path),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert "4 profiles, 7 poses, 2 measured rays" in completed.stdout

    raw = json.loads(record_path.read_text())
    record = PointingExperimentRecord.from_mapping(raw)
    record.validate_artifacts(tmp_path)
    assert json.loads(record.to_json()) == raw

    metadata = cast(dict[str, Any], raw["metadata"])
    profiles = {
        item["id"]: item
        for item in cast(list[dict[str, Any]], metadata["profiles"])
    }
    assert profiles["c1-profile"]["link_lengths"] == [1, 0.25, 1]
    assert profiles["opening-profile"]["link_lengths"] == [1, 0.8, 0.3]
    opening_experiments = [
        item
        for item in cast(list[dict[str, Any]], metadata["experiments"])
        if item["profile_id"] == "opening-profile"
    ]
    assert len({item["profile_digest"] for item in opening_experiments}) == 1
    assert len({item["section_digest"] for item in opening_experiments}) == 2

    reference = cast(dict[str, Any], raw["reference_calculations"])
    decisions = {
        (item["query_kind"], item["query_id"]): item
        for item in cast(list[dict[str, Any]], reference["decisions"])
    }
    assert decisions[("sphere", "c1-profile")]["status"] == "PARTIAL"
    assert decisions[("sphere", "c1-profile")]["fraction_bounds"] == pytest.approx(
        [1 / 3, 1 / 3]
    )
    assert decisions[("sphere", "opening-profile")]["fraction_bounds"] == pytest.approx(
        [8 / 9, 8 / 9]
    )
    assert decisions[("section", "c1-section-0")]["status"] == "FULL"
    assert decisions[("section", "opening-section-0")]["status"] == "PARTIAL"
    assert decisions[("section", "opening-section-pi-over-2")]["status"] == "FULL"
    assert decisions[("direction", "opening-request-plus-x")]["status"] == "NO"
    assert decisions[("direction", "opening-request-plus-y")]["status"] == "YES"

    measured = cast(dict[str, Any], raw["measured_returns"])
    receipt_hashes = {
        item["id"]: item["sha256"]
        for item in cast(list[dict[str, Any]], measured["receipts"])
    }
    assert receipt_hashes == {
        "receipt-t2": "83d0c545c20abd0f1b393419736f51e25649237ae537417e57202dcdfa4bf285",
        "receipt-t5": "9e66e33caad63821445db84faa00ed06e52ea890d4e818d9bff95f69c7583b5f",
    }
    rays = cast(list[dict[str, Any]], measured["rays"])
    assert [(ray["section_id"], ray["sample_count"]) for ray in rays] == [
        ("t2-saved-section", 585),
        ("t5-saved-section", 579),
    ]
    pose_artifact = json.loads(pose_path.read_text())
    assert pose_artifact["schema"] == "pointing_pose_set_v1"
    assert len(pose_artifact["poses"]) == 7


def test_v2_record_round_trips_and_validates_artifacts(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    record = PointingExperimentRecord.from_mapping(raw)

    assert record.schema == WORK01A_V2_SCHEMA
    assert record.metadata is not None
    assert json.loads(record.to_json()) == raw
    record.validate_artifacts(tmp_path)
    with pytest.raises(TypeError):
        cast(dict[str, object], record.metadata)["later"] = {}


def test_v2_plane_change_shares_geometry_profile_and_sphere_result(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    _add_second_plane(raw)
    record = PointingExperimentRecord.from_mapping(raw)
    record.validate_artifacts(tmp_path)

    metadata = cast(dict[str, Any], raw["metadata"])
    experiments = cast(list[dict[str, Any]], metadata["experiments"])
    assert experiments[0]["profile_digest"] == experiments[1]["profile_digest"]
    decisions = cast(
        list[dict[str, Any]],
        cast(dict[str, Any], raw["reference_calculations"])["decisions"],
    )
    assert sum(decision["query_kind"] == "sphere" for decision in decisions) == 1

    duplicate = copy.deepcopy(decisions[0])
    duplicate["id"] = "duplicate-sphere"
    decisions.append(duplicate)
    with pytest.raises(ValueError, match="duplicates the sphere query"):
        PointingExperimentRecord.from_mapping(raw)


@pytest.mark.parametrize(
    ("corruption", "message"),
    [
        ("swapped-categories", "fields mismatch"),
        ("empty-decisions", "must not be empty"),
        ("impossible-fraction", "ordered in"),
        ("geometry-digest", "geometry_digest"),
        ("stale-plane", "plane_id is stale"),
        ("missing-inclusion", "missing"),
        ("wrong-witness-query", "wrong query"),
        ("receipt-hash", "original receipt hash"),
        ("noninclusive-singleton", "singleton must be closed"),
        ("missing-unknown-bounds", "missing"),
        ("bad-provenance", "Git object ID"),
        ("path-traversal", "safe repository-relative"),
        ("nonfinite", "finite"),
    ],
)
def test_v2_rejects_adversarial_structural_records(
    tmp_path: Path, corruption: str, message: str
) -> None:
    raw = _valid_v2(tmp_path)
    reference = cast(dict[str, Any], raw["reference_calculations"])
    decisions = cast(list[dict[str, Any]], reference["decisions"])
    metadata = cast(dict[str, Any], raw["metadata"])
    estimates = cast(dict[str, Any], raw["new_numerical_estimates"])
    measured = cast(dict[str, Any], raw["measured_returns"])

    if corruption == "swapped-categories":
        raw["reference_calculations"], raw["measured_returns"] = (
            raw["measured_returns"],
            raw["reference_calculations"],
        )
    elif corruption == "empty-decisions":
        reference["decisions"] = []
    elif corruption == "impossible-fraction":
        decisions[0]["fraction_bounds"] = [-0.1, 1.1]
    elif corruption == "geometry-digest":
        metadata["geometry_digest"] = "0" * 64
    elif corruption == "stale-plane":
        cast(list[dict[str, Any]], metadata["experiments"])[0]["plane_id"] = "old-plane"
    elif corruption == "missing-inclusion":
        cast(dict[str, Any], decisions[0]["support"]).pop("inclusion")
    elif corruption == "wrong-witness-query":
        cast(dict[str, Any], cast(dict[str, Any], decisions[0]["support"])["inclusion"])[
            "query_id"
        ] = "c2-section-0"
    elif corruption == "receipt-hash":
        cast(list[dict[str, Any]], measured["rays"])[0]["receipt_sha256"] = "b" * 64
    elif corruption == "noninclusive-singleton":
        decisions[1]["status"] = "PARTIAL"
        decisions[1]["fraction_bounds"] = [0, 0.1]
        decisions[1]["intervals"] = [
            {
                "start_rad": 1,
                "end_rad": 1,
                "start_inclusive": True,
                "end_inclusive": False,
            }
        ]
        decisions[1]["support"] = {
            "kind": "inclusion_and_exclusion",
            "inclusion": _witness(
                "sphere-inside", "section", "c2-section-0", "/poses/0"
            ),
            "exclusion": {
                "query_kind": "section",
                "query_id": "c2-section-0",
                "inequality": "Excluded elsewhere.",
            },
        }
    elif corruption == "missing-unknown-bounds":
        decisions[2]["status"] = "UNKNOWN"
        decisions[2]["fraction_bounds"] = [0, 1]
        decisions[2]["support"] = {
            "kind": "unresolved_inequality",
            "query_kind": "direction",
            "query_id": "c2-request-plus-x",
            "inequality": "The bounded comparison straddles zero.",
        }
    elif corruption == "bad-provenance":
        cast(dict[str, Any], metadata["provenance"])["producer_commit"] = "not-a-commit"
    elif corruption == "path-traversal":
        cast(list[dict[str, Any]], estimates["artifacts"])[0]["path"] = "../poses.json"
    elif corruption == "nonfinite":
        cast(list[dict[str, Any]], metadata["profiles"])[0]["target"][0] = float("nan")
    else:
        raise AssertionError(f"Unhandled corruption {corruption}")

    with pytest.raises((TypeError, ValueError), match=message):
        PointingExperimentRecord.from_mapping(raw)


@pytest.mark.parametrize(
    "schema",
    [
        "pointing_program_01_uru_methods_v2",
        "pointing_program_01a_uru_hardening_v3",
        "pointing_program_other_v1",
    ],
)
def test_record_rejects_unsupported_versions(tmp_path: Path, schema: str) -> None:
    raw = _valid_v2(tmp_path)
    raw["schema"] = schema
    with pytest.raises(ValueError, match="unsupported"):
        PointingExperimentRecord.from_mapping(raw)


def test_v2_unknown_retains_inequality_and_matching_bounds(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    for category_name in ("reference_calculations", "new_numerical_estimates"):
        category = cast(dict[str, Any], raw[category_name])
        direction = cast(list[dict[str, Any]], category["decisions"])[2]
        direction["status"] = "UNKNOWN"
        direction["fraction_bounds"] = [0.2, 0.8]
        direction["support"] = {
            "kind": "unresolved_inequality",
            "query_kind": "direction",
            "query_id": "c2-request-plus-x",
            "inequality": "The rounded projection enclosure straddles the shell boundary.",
            "bounds": [0.2, 0.8],
        }

    PointingExperimentRecord.from_mapping(raw).validate_artifacts(tmp_path)


def test_v2_artifact_checksum_and_broken_link_fail(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    record = PointingExperimentRecord.from_mapping(raw)
    (tmp_path / "poses.json").write_text("{}\n")
    with pytest.raises(ValueError, match="checksum mismatch"):
        record.validate_artifacts(tmp_path)

    raw = _valid_v2(tmp_path)
    record = PointingExperimentRecord.from_mapping(raw)
    (tmp_path / "poses.json").unlink()
    with pytest.raises(FileNotFoundError):
        record.validate_artifacts(tmp_path)


def test_v2_artifact_schema_pointer_and_witness_identity_fail(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    estimates = cast(dict[str, Any], raw["new_numerical_estimates"])
    artifact = cast(list[dict[str, Any]], estimates["artifacts"])[0]
    pose_path = tmp_path / "poses.json"
    document = json.loads(pose_path.read_text())
    document["schema"] = "wrong_schema"
    artifact["sha256"] = _write_json(pose_path, document)
    record = PointingExperimentRecord.from_mapping(raw)
    with pytest.raises(ValueError, match="schema mismatch"):
        record.validate_artifacts(tmp_path)

    raw = _valid_v2(tmp_path)
    reference = cast(dict[str, Any], raw["reference_calculations"])
    support = cast(
        dict[str, Any],
        cast(list[dict[str, Any]], reference["decisions"])[0]["support"],
    )
    cast(dict[str, Any], support["inclusion"])["artifact_ref"]["pointer"] = "/poses/99"
    record = PointingExperimentRecord.from_mapping(raw)
    with pytest.raises(ValueError, match="out of range"):
        record.validate_artifacts(tmp_path)

    raw = _valid_v2(tmp_path)
    estimates = cast(dict[str, Any], raw["new_numerical_estimates"])
    artifact = cast(list[dict[str, Any]], estimates["artifacts"])[0]
    document = json.loads((tmp_path / "poses.json").read_text())
    document["poses"][0]["id"] = "different-witness"
    artifact["sha256"] = _write_json(tmp_path / "poses.json", document)
    record = PointingExperimentRecord.from_mapping(raw)
    with pytest.raises(ValueError, match="witness identity mismatch"):
        record.validate_artifacts(tmp_path)

    raw = _valid_v2(tmp_path)
    estimates = cast(dict[str, Any], raw["new_numerical_estimates"])
    artifact = cast(list[dict[str, Any]], estimates["artifacts"])[0]
    document = json.loads((tmp_path / "poses.json").read_text())
    del document["poses"][0]["q_rad"]
    artifact["sha256"] = _write_json(tmp_path / "poses.json", document)
    record = PointingExperimentRecord.from_mapping(raw)
    with pytest.raises(ValueError, match="has no pose data"):
        record.validate_artifacts(tmp_path)


def test_v2_artifact_pose_is_bound_to_its_physical_query(tmp_path: Path) -> None:
    record_path = tmp_path / "uru-hardening-v2.json"
    pose_path = tmp_path / "uru-hardening-poses.json"
    measured_path = tmp_path / "uru-hardening-measured.json"
    subprocess.run(
        ["node", str(EXPORT_V2), str(record_path), str(pose_path), str(measured_path)],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        timeout=20,
    )
    raw = json.loads(record_path.read_text())
    for category_name in ("reference_calculations", "new_numerical_estimates"):
        category = cast(dict[str, Any], raw[category_name])
        decisions = cast(list[dict[str, Any]], category["decisions"])
        support_by_query = {
            decision["query_id"]: cast(dict[str, Any], decision["support"])
            for decision in decisions
            if decision["query_kind"] == "direction"
        }
        opening = cast(dict[str, Any], support_by_query["opening-request-plus-y"]["witness"])
        c1 = cast(dict[str, Any], support_by_query["c1-request-plus-x"]["witness"])
        opening["id"] = c1["id"]
        opening["artifact_ref"] = copy.deepcopy(c1["artifact_ref"])

    with pytest.raises(ValueError, match="physical query"):
        PointingExperimentRecord.from_mapping(raw).validate_artifacts(tmp_path)


def test_v2_partial_singleton_may_have_exact_zero_measure(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    for category_name in ("reference_calculations", "new_numerical_estimates"):
        category = cast(dict[str, Any], raw[category_name])
        decisions = cast(list[dict[str, Any]], category["decisions"])
        section = next(item for item in decisions if item["query_kind"] == "section")
        section["status"] = "PARTIAL"
        section["fraction_bounds"] = [0, 0]
        section["intervals"] = [
            {
                "start_rad": 1,
                "end_rad": 1,
                "start_inclusive": True,
                "end_inclusive": True,
            }
        ]
        section["support"] = {
            "kind": "inclusion_and_exclusion",
            "inclusion": _witness(
                "sphere-inside", "section", "c2-section-0", "/poses/0"
            ),
            "exclusion": {
                "query_kind": "section",
                "query_id": "c2-section-0",
                "inequality": "Only one closed equality contact is included.",
            },
        }

    record = PointingExperimentRecord.from_mapping(raw)
    record.validate_artifacts(tmp_path)


def test_v2_measured_source_checksum_fails(tmp_path: Path) -> None:
    raw = _valid_v2(tmp_path)
    record = PointingExperimentRecord.from_mapping(raw)
    (tmp_path / "measured.json").write_text('{"changed":true}\n')
    with pytest.raises(ValueError, match="measured source checksum mismatch"):
        record.validate_artifacts(tmp_path)
