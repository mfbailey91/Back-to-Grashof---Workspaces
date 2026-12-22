"""Strict Work 02 evidence records for physically limited Family A.

The record deliberately separates analytical reference calculations, measured
motion returns, and new numerical inverse/FK estimates.  Work 02.1--02.3 run
no physical continuation study, so the measured category is required to say
``NOT_RUN`` and to contain no return records.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TypeAlias, cast

from .records import canonical_digest

WORK02_SCHEMA = "pointing_program_02_uru_limits_v1"

JsonScalar: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]
FrozenJsonValue: TypeAlias = JsonScalar | tuple["FrozenJsonValue", ...] | Mapping[
    str, "FrozenJsonValue"
]
FrozenJsonObject: TypeAlias = Mapping[str, FrozenJsonValue]

_HEX_40 = re.compile(r"[0-9a-f]{40}")
_HEX_64 = re.compile(r"[0-9a-f]{64}")
_STATUSES = frozenset({"FULL", "PARTIAL", "NONE", "UNKNOWN", "YES", "NO"})
_SUPPORT = {
    "FULL": "containment",
    "PARTIAL": "inclusion_and_exclusion",
    "NONE": "global_exclusion",
    "UNKNOWN": "unresolved",
    "YES": "constructive_witness",
    "NO": "global_exclusion",
}


def _freeze(value: object, path: str) -> FrozenJsonValue:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must contain finite numbers")
        return value
    if isinstance(value, (tuple, list)):
        return tuple(_freeze(item, f"{path}[{index}]") for index, item in enumerate(value))
    if isinstance(value, Mapping):
        result: dict[str, FrozenJsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path} keys must be strings")
            result[key] = _freeze(item, f"{path}.{key}")
        return MappingProxyType(result)
    raise TypeError(f"{path} contains non-JSON value {type(value).__name__}")


def _thaw(value: FrozenJsonValue) -> JsonValue:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


def _mapping(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{path} must be an object")
    return cast(Mapping[str, object], value)


def _items(value: object, path: str) -> tuple[object, ...]:
    if not isinstance(value, (tuple, list)):
        raise TypeError(f"{path} must be an array")
    return tuple(value)


def _fields(value: Mapping[str, object], required: set[str], path: str) -> None:
    missing = sorted(required - set(value))
    extra = sorted(set(value) - required)
    if missing or extra:
        raise ValueError(f"{path} fields mismatch: missing={missing}, extra={extra}")


def _text(value: object, path: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{path} must be a nonempty string")
    return value


def _number(value: object, path: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{path} must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{path} must be finite")
    return result


def _vector(value: object, size: int, path: str) -> tuple[float, ...]:
    items = _items(value, path)
    if len(items) != size:
        raise ValueError(f"{path} must contain {size} numbers")
    return tuple(_number(item, f"{path}[{index}]") for index, item in enumerate(items))


def _validate_profiles(metadata: Mapping[str, object]) -> dict[str, str]:
    profiles: dict[str, str] = {}
    for index, raw in enumerate(_items(metadata["profiles"], "metadata.profiles")):
        path = f"metadata.profiles[{index}]"
        item = _mapping(raw, path)
        _fields(item, {"id", "digest", "payload"}, path)
        profile_id = _text(item["id"], f"{path}.id")
        digest = _text(item["digest"], f"{path}.digest")
        if _HEX_64.fullmatch(digest) is None:
            raise ValueError(f"{path}.digest must be a lowercase SHA-256")
        payload = _mapping(item["payload"], f"{path}.payload")
        if canonical_digest(payload) != digest:
            raise ValueError(f"{path}.digest does not bind its payload")
        if profile_id in profiles:
            raise ValueError(f"{path}.id is duplicated")
        profiles[profile_id] = digest
    if not profiles:
        raise ValueError("metadata.profiles must not be empty")
    return profiles


def _validate_queries(metadata: Mapping[str, object], profiles: Mapping[str, str]) -> set[str]:
    queries: set[str] = set()
    for index, raw in enumerate(_items(metadata["queries"], "metadata.queries")):
        path = f"metadata.queries[{index}]"
        item = _mapping(raw, path)
        required = {"id", "kind", "profile_id", "profile_digest", "lengths", "target"}
        optional = {"direction"}
        missing = required - set(item)
        extra = set(item) - required - optional
        if missing or extra:
            raise ValueError(f"{path} fields mismatch: missing={sorted(missing)}, extra={sorted(extra)}")
        query_id = _text(item["id"], f"{path}.id")
        kind = _text(item["kind"], f"{path}.kind")
        if kind not in {"direction", "sphere"}:
            raise ValueError(f"{path}.kind must be direction or sphere")
        if (kind == "direction") != ("direction" in item):
            raise ValueError(f"{path} direction payload does not match its kind")
        profile_id = _text(item["profile_id"], f"{path}.profile_id")
        if profile_id not in profiles or item["profile_digest"] != profiles[profile_id]:
            raise ValueError(f"{path} has a stale profile identity")
        lengths = _vector(item["lengths"], 3, f"{path}.lengths")
        if lengths[0] <= 0 or lengths[1] <= 0 or lengths[2] < 0:
            raise ValueError(f"{path}.lengths are not a valid URU geometry")
        _vector(item["target"], 3, f"{path}.target")
        if "direction" in item:
            direction = _vector(item["direction"], 3, f"{path}.direction")
            if not math.isclose(sum(value * value for value in direction), 1.0, abs_tol=1e-12):
                raise ValueError(f"{path}.direction must be a unit vector")
        if query_id in queries:
            raise ValueError(f"{path}.id is duplicated")
        queries.add(query_id)
    if not queries:
        raise ValueError("metadata.queries must not be empty")
    return queries


def _validate_cases(value: object, category: str, queries: set[str]) -> set[str]:
    section = _mapping(value, category)
    _fields(section, {"category", "cases", "claim_boundary"}, category)
    if section["category"] != category:
        raise ValueError(f"{category}.category is swapped")
    _text(section["claim_boundary"], f"{category}.claim_boundary")
    identifiers: set[str] = set()
    covered_queries: set[str] = set()
    for index, raw in enumerate(_items(section["cases"], f"{category}.cases")):
        path = f"{category}.cases[{index}]"
        case = _mapping(raw, path)
        required = {"id", "query_id", "status", "method", "support", "payload"}
        _fields(case, required, path)
        case_id = _text(case["id"], f"{path}.id")
        if case_id in identifiers:
            raise ValueError(f"{path}.id is duplicated")
        identifiers.add(case_id)
        if case["query_id"] not in queries:
            raise ValueError(f"{path}.query_id is stale")
        query_id = case["query_id"]
        if query_id in covered_queries:
            raise ValueError(f"{path}.query_id is duplicated within {category}")
        covered_queries.add(query_id)
        status = _text(case["status"], f"{path}.status")
        if status not in _STATUSES:
            raise ValueError(f"{path}.status is unsupported")
        _text(case["method"], f"{path}.method")
        support = _mapping(case["support"], f"{path}.support")
        if support.get("kind") != _SUPPORT[status]:
            raise ValueError(f"{path}.support does not justify {status}")
        if len(support) < 2:
            raise ValueError(f"{path}.support must contain decision-specific evidence")
        _mapping(case["payload"], f"{path}.payload")
    return covered_queries


def _validate_measured(value: object) -> None:
    path = "measured_returns"
    measured = _mapping(value, path)
    _fields(measured, {"category", "status", "returns", "reason", "claim_boundary"}, path)
    if measured["category"] != path:
        raise ValueError(f"{path}.category is swapped")
    if measured["status"] != "NOT_RUN":
        raise ValueError(f"{path}.status must be NOT_RUN for Work 02.1--02.3")
    if _items(measured["returns"], f"{path}.returns"):
        raise ValueError(f"{path}.returns must be empty when the study was not run")
    _text(measured["reason"], f"{path}.reason")
    _text(measured["claim_boundary"], f"{path}.claim_boundary")


@dataclass(frozen=True, slots=True)
class PointingLimitRecord:
    """Immutable validated Work 02 record with canonical JSON round-trip."""

    metadata: FrozenJsonObject
    reference_calculations: FrozenJsonObject
    measured_returns: FrozenJsonObject
    new_numerical_estimates: FrozenJsonObject
    schema: str = WORK02_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != WORK02_SCHEMA:
            raise ValueError(f"schema must be {WORK02_SCHEMA}")
        metadata = _mapping(self.metadata, "metadata")
        _fields(
            metadata,
            {
                "reviewed_head",
                "physical_model",
                "profiles",
                "queries",
                "scope",
                "implemented_steps",
                "excluded_steps",
                "history_actions",
            },
            "metadata",
        )
        head = _text(metadata["reviewed_head"], "metadata.reviewed_head")
        if _HEX_40.fullmatch(head) is None:
            raise ValueError("metadata.reviewed_head must be a lowercase Git SHA")
        model = _mapping(metadata["physical_model"], "metadata.physical_model")
        _fields(model, {"family", "architecture", "axes", "units", "collision_model"}, "metadata.physical_model")
        if model["family"] != "A" or model["architecture"] != "URU":
            raise ValueError("metadata.physical_model must describe Family A URU")
        if tuple(_items(model["axes"], "metadata.physical_model.axes")) != tuple("zyyzy"):
            raise ValueError("metadata.physical_model.axes must be z,y,y,z,y")
        units = _mapping(model["units"], "metadata.physical_model.units")
        if units != {"length": "common", "angle": "rad"}:
            raise ValueError("metadata.physical_model.units are unsupported")
        if model["collision_model"] != "omitted":
            raise ValueError("Work 02 record must state that collisions are omitted")
        profiles = _validate_profiles(metadata)
        queries = _validate_queries(metadata, profiles)
        _text(metadata["scope"], "metadata.scope")
        if tuple(_items(metadata["implemented_steps"], "metadata.implemented_steps")) != (
            "02.1",
            "02.2",
            "02.3",
        ):
            raise ValueError("metadata.implemented_steps must be 02.1--02.3")
        if set(_items(metadata["excluded_steps"], "metadata.excluded_steps")) != {"02.4", "02.5"}:
            raise ValueError("metadata.excluded_steps must retain 02.4 and 02.5")
        history = _mapping(metadata["history_actions"], "metadata.history_actions")
        _fields(history, {"commit", "merge", "push"}, "metadata.history_actions")
        if any(history.values()):
            raise ValueError("Work 02 evidence must not claim history actions")
        reference_queries = _validate_cases(
            self.reference_calculations, "reference_calculations", queries
        )
        _validate_measured(self.measured_returns)
        numerical_queries = _validate_cases(
            self.new_numerical_estimates, "new_numerical_estimates", queries
        )
        overlap = reference_queries & numerical_queries
        if overlap:
            raise ValueError(
                "each query must occur in exactly one evidence category; "
                f"duplicated={sorted(overlap)}"
            )
        missing_queries = queries - reference_queries - numerical_queries
        if missing_queries:
            raise ValueError(
                "query coverage is incomplete; make every skipped query explicit: "
                f"missing={sorted(missing_queries)}"
            )

    @classmethod
    def create(
        cls,
        *,
        metadata: Mapping[str, object],
        reference_calculations: Mapping[str, object],
        measured_returns: Mapping[str, object],
        new_numerical_estimates: Mapping[str, object],
    ) -> PointingLimitRecord:
        return cls(
            cast(FrozenJsonObject, _freeze(metadata, "metadata")),
            cast(FrozenJsonObject, _freeze(reference_calculations, "reference_calculations")),
            cast(FrozenJsonObject, _freeze(measured_returns, "measured_returns")),
            cast(FrozenJsonObject, _freeze(new_numerical_estimates, "new_numerical_estimates")),
        )

    @classmethod
    def from_json(cls, payload: str) -> PointingLimitRecord:
        raw = json.loads(payload)
        root = _mapping(raw, "record")
        _fields(
            root,
            {
                "schema",
                "metadata",
                "reference_calculations",
                "measured_returns",
                "new_numerical_estimates",
            },
            "record",
        )
        if root["schema"] != WORK02_SCHEMA:
            raise ValueError(f"schema must be {WORK02_SCHEMA}")
        return cls.create(
            metadata=_mapping(root["metadata"], "metadata"),
            reference_calculations=_mapping(root["reference_calculations"], "reference_calculations"),
            measured_returns=_mapping(root["measured_returns"], "measured_returns"),
            new_numerical_estimates=_mapping(root["new_numerical_estimates"], "new_numerical_estimates"),
        )

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "schema": self.schema,
            "metadata": _thaw(self.metadata),
            "reference_calculations": _thaw(self.reference_calculations),
            "measured_returns": _thaw(self.measured_returns),
            "new_numerical_estimates": _thaw(self.new_numerical_estimates),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), allow_nan=False, indent=2, sort_keys=True) + "\n"

    @property
    def digest(self) -> str:
        return canonical_digest(cast(Mapping[str, object], self.to_dict()))
