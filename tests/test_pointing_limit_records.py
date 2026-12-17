"""Strict Work 02 record round-trip and adversarial validation tests."""

import copy
import json
import math

import pytest

from grashof_workspace.pointing_program import (
    WORK02_SCHEMA,
    PointingLimitRecord,
    canonical_digest,
)


def _payload() -> dict[str, object]:
    profile = {
        "schema": "pointing_physical_limit_profile_v1",
        "name": "worked",
        "family": "A",
        "model_revision": "pointing_families_source_v1",
        "joints": [
            {"name": f"q{index}", "order": index, "unit": "rad", "domain": {"kind": "unrestricted"}, "calibration_sign": 1, "calibration_zero": 0.0}
            for index in range(1, 6)
        ],
    }
    digest = canonical_digest(profile)
    return {
        "schema": WORK02_SCHEMA,
        "metadata": {
            "reviewed_head": "c48dfd9ef38c2e7bb345f313b107a472b17e2d2a",
            "physical_model": {
                "family": "A",
                "architecture": "URU",
                "axes": ["z", "y", "y", "z", "y"],
                "units": {"length": "common", "angle": "rad"},
                "collision_model": "omitted",
            },
            "profiles": [{"id": "worked", "digest": digest, "payload": profile}],
            "queries": [
                {
                    "id": "worked-sphere",
                    "kind": "sphere",
                    "profile_id": "worked",
                    "profile_digest": digest,
                    "lengths": [1.0, 1.0, 0.25],
                    "target": [1.0, 0.0, 0.0],
                },
                {
                    "id": "alternate-direction",
                    "kind": "direction",
                    "profile_id": "worked",
                    "profile_digest": digest,
                    "lengths": [1.0, 1.0, 0.25],
                    "target": [1.25, 0.0, 0.0],
                    "direction": [1.0, 0.0, 0.0],
                },
            ],
            "scope": "Work 02.1--02.3 source decisions only.",
            "implemented_steps": ["02.1", "02.2", "02.3"],
            "excluded_steps": ["02.4", "02.5"],
            "history_actions": {"commit": False, "merge": False, "push": False},
        },
        "reference_calculations": {
            "category": "reference_calculations",
            "cases": [
                {
                    "id": "worked-full",
                    "query_id": "worked-sphere",
                    "status": "FULL",
                    "method": "two-stop containment",
                    "support": {"kind": "containment", "inequality": "both closed containments hold"},
                    "payload": {"radial_contained": True, "bearings_contained": True},
                }
            ],
            "claim_boundary": "Exact only for the structured two-stop theorem.",
        },
        "measured_returns": {
            "category": "measured_returns",
            "status": "NOT_RUN",
            "returns": [],
            "reason": "Work 02.5 physical motion study is separate.",
            "claim_boundary": "No trace, component, return, or path claim.",
        },
        "new_numerical_estimates": {
            "category": "new_numerical_estimates",
            "cases": [
                {
                    "id": "alternate-wrist",
                    "query_id": "alternate-direction",
                    "status": "YES",
                    "method": "regular all-branch inverse",
                    "support": {"kind": "constructive_witness", "source_angles": [0, -math.pi / 3, 2 * math.pi / 3, math.pi, -2 * math.pi / 3]},
                    "payload": {"position_residual": 1e-16, "direction_residual": 2e-16},
                }
            ],
            "claim_boundary": "Pointwise witnesses are not a global sphere certificate.",
        },
    }


def test_round_trip_is_immutable_and_canonical() -> None:
    payload = _payload()
    record = PointingLimitRecord.from_json(json.dumps(payload))
    assert record.schema == WORK02_SCHEMA
    assert PointingLimitRecord.from_json(record.to_json()).to_json() == record.to_json()
    assert len(record.digest) == 64
    with pytest.raises(TypeError):
        record.metadata["scope"] = "mutated"  # type: ignore[index]


@pytest.mark.parametrize(
    ("mutation", "match"),
    [
        (lambda value: value.update(schema="unsupported_v9"), "schema"),
        (lambda value: value["metadata"].update(reviewed_head="bad"), "Git SHA"),
        (lambda value: value["metadata"]["physical_model"].update(axes=["z"] * 5), "axes"),
        (lambda value: value["metadata"].update(excluded_steps=["02.4"]), "excluded_steps"),
        (lambda value: value["metadata"]["profiles"][0].update(digest="0" * 64), "does not bind"),
        (lambda value: value["metadata"]["queries"][0].update(profile_digest="0" * 64), "stale profile"),
        (lambda value: value["metadata"]["queries"][1].update(direction=[2, 0, 0]), "unit vector"),
        (lambda value: value["reference_calculations"].update(category="measured_returns"), "swapped"),
        (lambda value: value["reference_calculations"]["cases"][0]["support"].update(kind="global_exclusion"), "does not justify"),
        (lambda value: value["measured_returns"].update(status="PASS"), "NOT_RUN"),
        (lambda value: value["measured_returns"].update(returns=[{"id": "invented"}]), "must be empty"),
        (lambda value: value["new_numerical_estimates"]["cases"][0]["payload"].update(position_residual=math.nan), "finite"),
    ],
)
def test_adversarial_records_fail(mutation, match: str) -> None:
    payload = copy.deepcopy(_payload())
    mutation(payload)
    with pytest.raises((TypeError, ValueError), match=match):
        PointingLimitRecord.from_json(json.dumps(payload))


def test_stale_query_and_empty_support_fail() -> None:
    stale = _payload()
    stale["new_numerical_estimates"]["cases"][0]["query_id"] = "missing"  # type: ignore[index]
    with pytest.raises(ValueError, match="stale"):
        PointingLimitRecord.from_json(json.dumps(stale))

    empty = _payload()
    empty["new_numerical_estimates"]["cases"][0]["support"] = {"kind": "constructive_witness"}  # type: ignore[index]
    with pytest.raises(ValueError, match="decision-specific"):
        PointingLimitRecord.from_json(json.dumps(empty))


def test_every_declared_query_requires_exactly_one_category_case() -> None:
    missing = _payload()
    missing["reference_calculations"]["cases"] = []  # type: ignore[index]
    with pytest.raises(ValueError, match="query coverage"):
        PointingLimitRecord.from_json(json.dumps(missing))

    duplicated = _payload()
    duplicate = copy.deepcopy(duplicated["reference_calculations"]["cases"][0])  # type: ignore[index]
    duplicate["id"] = "worked-full-copy"
    duplicated["new_numerical_estimates"]["cases"].append(duplicate)  # type: ignore[index]
    with pytest.raises(ValueError, match="exactly one evidence category"):
        PointingLimitRecord.from_json(json.dumps(duplicated))
