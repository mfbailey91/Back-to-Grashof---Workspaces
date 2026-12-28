"""Typed, versioned evidence records for the pointing program.

The historical Work 01 record is intentionally read with its original, small
structural contract. Work 01A records use a stricter v2 contract that binds a
physical experiment to its decisions, support, provenance, and artifacts.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import TypeAlias, cast

JsonScalar: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonScalar | list["JsonValue"] | dict[str, "JsonValue"]
JsonObject: TypeAlias = dict[str, JsonValue]
FrozenJsonValue: TypeAlias = JsonScalar | tuple["FrozenJsonValue", ...] | Mapping[
    str, "FrozenJsonValue"
]
FrozenJsonObject: TypeAlias = Mapping[str, FrozenJsonValue]

WORK01_V1_SCHEMA = "pointing_program_01_uru_methods_v1"
WORK01A_V2_SCHEMA = "pointing_program_01a_uru_hardening_v2"

_V1_FIELDS = frozenset(
    {
        "schema",
        "reference_calculations",
        "measured_returns",
        "new_numerical_estimates",
    }
)
_V2_FIELDS = _V1_FIELDS | {"metadata"}
_SCHEMA = re.compile(r"pointing_program_[a-z0-9]+(?:_[a-z0-9]+)*_v[1-9][0-9]*")
_HEX_40 = re.compile(r"[0-9a-f]{40}")
_HEX_64 = re.compile(r"[0-9a-f]{64}")
_SET_QUERY_STATUSES = frozenset({"FULL", "PARTIAL", "NONE", "UNKNOWN"})
_DIRECTION_STATUSES = frozenset({"YES", "NO", "UNKNOWN"})


def _frozen_json(value: object, path: str) -> FrozenJsonValue:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} must contain finite JSON numbers")
        return value
    if isinstance(value, (list, tuple)):
        return tuple(_frozen_json(item, f"{path}[{index}]") for index, item in enumerate(value))
    if isinstance(value, Mapping):
        result: dict[str, FrozenJsonValue] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"{path} keys must be strings")
            result[key] = _frozen_json(item, f"{path}.{key}")
        return MappingProxyType(result)
    raise TypeError(f"{path} contains non-JSON value {type(value).__name__}")


def _object(value: object, path: str) -> FrozenJsonObject:
    result = _frozen_json(value, path)
    if not isinstance(result, Mapping):
        raise TypeError(f"{path} must be a JSON object")
    return result


def _thawed_json(value: FrozenJsonValue) -> JsonValue:
    if isinstance(value, Mapping):
        return {key: _thawed_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thawed_json(item) for item in value]
    return value


def _canonical_bytes(value: Mapping[str, object]) -> bytes:
    frozen = _object(value, "canonical payload")
    return json.dumps(
        _thawed_json(frozen),
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")


def canonical_digest(value: Mapping[str, object]) -> str:
    """Return the v2 SHA-256 digest of a canonical JSON object."""

    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _mapping(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{path} must be an object")
    for key in value:
        if not isinstance(key, str):
            raise TypeError(f"{path} keys must be strings")
    return cast(Mapping[str, object], value)


def _items(value: object, path: str, *, nonempty: bool = False) -> tuple[object, ...]:
    if not isinstance(value, (list, tuple)):
        raise TypeError(f"{path} must be an array")
    result = tuple(cast(tuple[object, ...] | list[object], value))
    if nonempty and not result:
        raise ValueError(f"{path} must not be empty")
    return result


def _fields(
    value: Mapping[str, object],
    required: frozenset[str],
    path: str,
    *,
    optional: frozenset[str] = frozenset(),
) -> None:
    missing = sorted(required - set(value))
    extra = sorted(set(value) - required - optional)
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


def _sha256(value: object, path: str) -> str:
    if not isinstance(value, str) or _HEX_64.fullmatch(value) is None:
        raise ValueError(f"{path} must be a lowercase SHA-256 digest")
    return value


def _safe_relative_path(value: object, path: str) -> str:
    result = _text(value, path)
    pure = PurePosixPath(result)
    if pure.is_absolute() or ".." in pure.parts or result in {".", ""}:
        raise ValueError(f"{path} must be a safe repository-relative path")
    return result


def _identifier(value: object, path: str) -> str:
    result = _text(value, path)
    if any(character.isspace() for character in result):
        raise ValueError(f"{path} must not contain whitespace")
    return result


def _unit_vector(value: object, path: str) -> tuple[float, float, float]:
    vector = _vector(value, 3, path)
    norm_squared = sum(component * component for component in vector)
    if not math.isclose(norm_squared, 1.0, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"{path} must be a unit vector")
    return cast(tuple[float, float, float], vector)


def _json_equal(left: object, right: object) -> bool:
    left_mapping = {"value": cast(FrozenJsonValue, left)}
    right_mapping = {"value": cast(FrozenJsonValue, right)}
    return _canonical_bytes(left_mapping) == _canonical_bytes(right_mapping)


def _validate_physical_model(value: object) -> None:
    path = "metadata.physical_model"
    model = _mapping(value, path)
    required = frozenset(
        {
            "family",
            "architecture",
            "axes",
            "centers",
            "frame",
            "units",
            "ordered_links",
            "ideal_joint_domain",
            "collision_assumptions",
        }
    )
    _fields(model, required, path)
    if model["family"] != "A" or model["architecture"] != "URU":
        raise ValueError(f"{path} must describe Family A URU")

    centers: set[str] = set()
    for index, raw_center in enumerate(_items(model["centers"], f"{path}.centers", nonempty=True)):
        center_path = f"{path}.centers[{index}]"
        center = _mapping(raw_center, center_path)
        _fields(center, frozenset({"id", "role"}), center_path)
        center_id = _identifier(center["id"], f"{center_path}.id")
        _text(center["role"], f"{center_path}.role")
        if center_id in centers:
            raise ValueError(f"{center_path}.id is duplicated")
        centers.add(center_id)

    axes = _items(model["axes"], f"{path}.axes", nonempty=True)
    if len(axes) != 5:
        raise ValueError(f"{path}.axes must contain the five ordered URU axes")
    axis_ids: set[str] = set()
    for index, raw_axis in enumerate(axes):
        axis_path = f"{path}.axes[{index}]"
        axis = _mapping(raw_axis, axis_path)
        _fields(axis, frozenset({"id", "center_role", "axis_home"}), axis_path)
        axis_id = _identifier(axis["id"], f"{axis_path}.id")
        center_role = _identifier(axis["center_role"], f"{axis_path}.center_role")
        _unit_vector(axis["axis_home"], f"{axis_path}.axis_home")
        if axis_id in axis_ids:
            raise ValueError(f"{axis_path}.id is duplicated")
        if center_role not in centers:
            raise ValueError(f"{axis_path}.center_role names an unknown center")
        axis_ids.add(axis_id)

    frame = _mapping(model["frame"], f"{path}.frame")
    _fields(frame, frozenset({"id", "handedness", "basis"}), f"{path}.frame")
    _identifier(frame["id"], f"{path}.frame.id")
    if frame["handedness"] != "right":
        raise ValueError(f"{path}.frame.handedness must be right")
    basis_items = _items(frame["basis"], f"{path}.frame.basis")
    if len(basis_items) != 3:
        raise ValueError(f"{path}.frame.basis must have three rows")
    basis = tuple(
        _unit_vector(row, f"{path}.frame.basis[{index}]")
        for index, row in enumerate(basis_items)
    )
    for first in range(3):
        for second in range(first):
            dot = sum(basis[first][item] * basis[second][item] for item in range(3))
            if not math.isclose(dot, 0.0, rel_tol=0.0, abs_tol=1e-12):
                raise ValueError(f"{path}.frame.basis must be orthonormal")
    determinant = (
        basis[0][0] * (basis[1][1] * basis[2][2] - basis[1][2] * basis[2][1])
        - basis[0][1] * (basis[1][0] * basis[2][2] - basis[1][2] * basis[2][0])
        + basis[0][2] * (basis[1][0] * basis[2][1] - basis[1][1] * basis[2][0])
    )
    if not math.isclose(determinant, 1.0, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"{path}.frame.basis must be right-handed")

    units = _mapping(model["units"], f"{path}.units")
    _fields(units, frozenset({"length", "angle"}), f"{path}.units")
    _text(units["length"], f"{path}.units.length")
    if units["angle"] != "rad":
        raise ValueError(f"{path}.units.angle must be rad")

    links = _items(model["ordered_links"], f"{path}.ordered_links", nonempty=True)
    if len(links) != 3:
        raise ValueError(f"{path}.ordered_links must contain a, b, and c in order")
    link_ids: set[str] = set()
    for index, raw_link in enumerate(links):
        link_path = f"{path}.ordered_links[{index}]"
        link = _mapping(raw_link, link_path)
        _fields(link, frozenset({"id", "from_center", "to_center"}), link_path)
        link_id = _identifier(link["id"], f"{link_path}.id")
        start = _identifier(link["from_center"], f"{link_path}.from_center")
        end = _identifier(link["to_center"], f"{link_path}.to_center")
        if link_id in link_ids:
            raise ValueError(f"{link_path}.id is duplicated")
        if start not in centers or end not in centers:
            raise ValueError(f"{link_path} names an unknown center")
        link_ids.add(link_id)

    domain = _mapping(model["ideal_joint_domain"], f"{path}.ideal_joint_domain")
    _fields(domain, frozenset({"kind", "period_rad"}), f"{path}.ideal_joint_domain")
    if domain["kind"] != "unlimited_revolute":
        raise ValueError(f"{path}.ideal_joint_domain.kind must be unlimited_revolute")
    period = _number(domain["period_rad"], f"{path}.ideal_joint_domain.period_rad")
    if not math.isclose(period, math.tau, rel_tol=0.0, abs_tol=1e-12):
        raise ValueError(f"{path}.ideal_joint_domain.period_rad must be 2*pi")
    _text(model["collision_assumptions"], f"{path}.collision_assumptions")


@dataclass(frozen=True)
class _MetadataIndex:
    profiles: Mapping[str, Mapping[str, object]]
    sections: Mapping[str, Mapping[str, object]]
    experiments: Mapping[str, Mapping[str, object]]


def _validate_metadata(value: FrozenJsonObject) -> _MetadataIndex:
    path = "metadata"
    metadata = _mapping(value, path)
    required = frozenset(
        {
            "physical_model",
            "geometry_digest",
            "profiles",
            "sections",
            "experiments",
            "question",
            "scope",
            "provenance",
        }
    )
    _fields(metadata, required, path)
    _validate_physical_model(metadata["physical_model"])
    physical_model = _mapping(metadata["physical_model"], f"{path}.physical_model")
    geometry_digest = _sha256(metadata["geometry_digest"], f"{path}.geometry_digest")
    if geometry_digest != canonical_digest(physical_model):
        raise ValueError(f"{path}.geometry_digest does not match the physical model")
    _text(metadata["question"], f"{path}.question")
    _text(metadata["scope"], f"{path}.scope")

    provenance = _mapping(metadata["provenance"], f"{path}.provenance")
    _fields(provenance, frozenset({"producer_commit", "producer_files"}), f"{path}.provenance")
    commit = provenance["producer_commit"]
    if not isinstance(commit, str) or _HEX_40.fullmatch(commit) is None:
        raise ValueError(f"{path}.provenance.producer_commit must be a 40-digit Git object ID")
    producer_paths: set[str] = set()
    for index, raw_file in enumerate(
        _items(provenance["producer_files"], f"{path}.provenance.producer_files", nonempty=True)
    ):
        file_path = f"{path}.provenance.producer_files[{index}]"
        producer = _mapping(raw_file, file_path)
        _fields(producer, frozenset({"path", "sha256"}), file_path)
        name = _safe_relative_path(producer["path"], f"{file_path}.path")
        _sha256(producer["sha256"], f"{file_path}.sha256")
        if name in producer_paths:
            raise ValueError(f"{file_path}.path is duplicated")
        producer_paths.add(name)

    profiles: dict[str, Mapping[str, object]] = {}
    for index, raw_profile in enumerate(
        _items(metadata["profiles"], f"{path}.profiles", nonempty=True)
    ):
        profile_path = f"{path}.profiles[{index}]"
        profile = _mapping(raw_profile, profile_path)
        _fields(
            profile,
            frozenset({"id", "geometry_digest", "link_lengths", "target", "digest"}),
            profile_path,
        )
        profile_id = _identifier(profile["id"], f"{profile_path}.id")
        if profile_id in profiles:
            raise ValueError(f"{profile_path}.id is duplicated")
        if _sha256(profile["geometry_digest"], f"{profile_path}.geometry_digest") != geometry_digest:
            raise ValueError(f"{profile_path}.geometry_digest is stale")
        link_lengths = _vector(profile["link_lengths"], 3, f"{profile_path}.link_lengths")
        if any(length < 0.0 for length in link_lengths):
            raise ValueError(f"{profile_path}.link_lengths must be nonnegative")
        _vector(profile["target"], 3, f"{profile_path}.target")
        expected = canonical_digest(
            {
                "geometry_digest": geometry_digest,
                "link_lengths": _thawed_json(
                    cast(FrozenJsonValue, profile["link_lengths"])
                ),
                "target": _thawed_json(cast(FrozenJsonValue, profile["target"])),
            }
        )
        if _sha256(profile["digest"], f"{profile_path}.digest") != expected:
            raise ValueError(f"{profile_path}.digest does not match its profile")
        profiles[profile_id] = profile

    sections: dict[str, Mapping[str, object]] = {}
    for index, raw_section in enumerate(
        _items(metadata["sections"], f"{path}.sections", nonempty=True)
    ):
        section_path = f"{path}.sections[{index}]"
        section = _mapping(raw_section, section_path)
        _fields(
            section,
            frozenset(
                {"id", "profile_id", "profile_digest", "plane_id", "lambda_rad", "digest"}
            ),
            section_path,
        )
        section_id = _identifier(section["id"], f"{section_path}.id")
        if section_id in sections:
            raise ValueError(f"{section_path}.id is duplicated")
        profile_id = _identifier(section["profile_id"], f"{section_path}.profile_id")
        if profile_id not in profiles:
            raise ValueError(f"{section_path}.profile_id is unknown")
        profile_digest = _sha256(section["profile_digest"], f"{section_path}.profile_digest")
        if profile_digest != profiles[profile_id]["digest"]:
            raise ValueError(f"{section_path}.profile_digest is stale")
        plane_id = _identifier(section["plane_id"], f"{section_path}.plane_id")
        _number(section["lambda_rad"], f"{section_path}.lambda_rad")
        expected = canonical_digest(
            {
                "profile_digest": profile_digest,
                "plane_id": plane_id,
                "lambda_rad": cast(FrozenJsonValue, section["lambda_rad"]),
            }
        )
        if _sha256(section["digest"], f"{section_path}.digest") != expected:
            raise ValueError(f"{section_path}.digest does not match its section")
        sections[section_id] = section

    experiments: dict[str, Mapping[str, object]] = {}
    for index, raw_experiment in enumerate(
        _items(metadata["experiments"], f"{path}.experiments", nonempty=True)
    ):
        experiment_path = f"{path}.experiments[{index}]"
        experiment = _mapping(raw_experiment, experiment_path)
        _fields(
            experiment,
            frozenset(
                {
                    "id",
                    "profile_id",
                    "profile_digest",
                    "section_id",
                    "section_digest",
                    "plane_id",
                    "target",
                    "requested_direction",
                }
            ),
            experiment_path,
        )
        experiment_id = _identifier(experiment["id"], f"{experiment_path}.id")
        if experiment_id in experiments:
            raise ValueError(f"{experiment_path}.id is duplicated")
        profile_id = _identifier(experiment["profile_id"], f"{experiment_path}.profile_id")
        section_id = _identifier(experiment["section_id"], f"{experiment_path}.section_id")
        if profile_id not in profiles or section_id not in sections:
            raise ValueError(f"{experiment_path} refers to an unknown profile or section")
        profile = profiles[profile_id]
        section = sections[section_id]
        if section["profile_id"] != profile_id:
            raise ValueError(f"{experiment_path}.section_id belongs to a different profile")
        if experiment["profile_digest"] != profile["digest"]:
            raise ValueError(f"{experiment_path}.profile_digest is stale")
        if experiment["section_digest"] != section["digest"]:
            raise ValueError(f"{experiment_path}.section_digest is stale")
        if experiment["plane_id"] != section["plane_id"]:
            raise ValueError(f"{experiment_path}.plane_id is stale")
        _vector(experiment["target"], 3, f"{experiment_path}.target")
        if not _json_equal(experiment["target"], profile["target"]):
            raise ValueError(f"{experiment_path}.target does not match its profile")
        _unit_vector(experiment["requested_direction"], f"{experiment_path}.requested_direction")
        experiments[experiment_id] = experiment

    return _MetadataIndex(profiles, sections, experiments)


def _validate_pose(value: object, path: str) -> None:
    pose = _mapping(value, path)
    _fields(
        pose,
        frozenset({"q_rad", "position", "direction", "position_error", "direction_error"}),
        path,
    )
    q = _items(pose["q_rad"], f"{path}.q_rad")
    if len(q) != 5:
        raise ValueError(f"{path}.q_rad must contain five URU joint angles")
    for index, angle in enumerate(q):
        _number(angle, f"{path}.q_rad[{index}]")
    _vector(pose["position"], 3, f"{path}.position")
    _unit_vector(pose["direction"], f"{path}.direction")
    for name in ("position_error", "direction_error"):
        if _number(pose[name], f"{path}.{name}") < 0.0:
            raise ValueError(f"{path}.{name} must be nonnegative")


def _validate_artifact_ref(
    value: object, path: str, artifact_ids: frozenset[str]
) -> None:
    reference = _mapping(value, path)
    _fields(reference, frozenset({"artifact_id", "pointer"}), path)
    artifact_id = _identifier(reference["artifact_id"], f"{path}.artifact_id")
    if artifact_id not in artifact_ids:
        raise ValueError(f"{path}.artifact_id is unknown")
    pointer = _text(reference["pointer"], f"{path}.pointer")
    if not pointer.startswith("/"):
        raise ValueError(f"{path}.pointer must be an absolute JSON pointer")


def _validate_witness(
    value: object,
    path: str,
    query_kind: str,
    query_id: str,
    artifact_ids: frozenset[str],
) -> None:
    witness = _mapping(value, path)
    _fields(
        witness,
        frozenset({"id", "query_kind", "query_id"}),
        path,
        optional=frozenset({"pose", "artifact_ref"}),
    )
    _identifier(witness["id"], f"{path}.id")
    if witness["query_kind"] != query_kind or witness["query_id"] != query_id:
        raise ValueError(f"{path} is bound to the wrong query")
    evidence_fields = {name for name in ("pose", "artifact_ref") if name in witness}
    if len(evidence_fields) != 1:
        raise ValueError(f"{path} needs exactly one pose or artifact_ref")
    if "pose" in witness:
        _validate_pose(witness["pose"], f"{path}.pose")
    else:
        _validate_artifact_ref(witness["artifact_ref"], f"{path}.artifact_ref", artifact_ids)


def _validate_exclusion(value: object, path: str, query_kind: str, query_id: str) -> None:
    exclusion = _mapping(value, path)
    _fields(exclusion, frozenset({"query_kind", "query_id", "inequality"}), path)
    if exclusion["query_kind"] != query_kind or exclusion["query_id"] != query_id:
        raise ValueError(f"{path} is bound to the wrong query")
    _text(exclusion["inequality"], f"{path}.inequality")


def _validate_support(
    value: object,
    path: str,
    status: str,
    query_kind: str,
    query_id: str,
    fraction_bounds: tuple[float, float],
    artifact_ids: frozenset[str],
) -> None:
    support = _mapping(value, path)
    support_kind = _text(support.get("kind"), f"{path}.kind")
    if status == "YES":
        if support_kind not in {"witness", "constructive_lift"}:
            raise ValueError(f"{path}.kind does not support YES")
        _fields(support, frozenset({"kind", "witness"}), path)
        _validate_witness(support["witness"], f"{path}.witness", query_kind, query_id, artifact_ids)
    elif status == "NO":
        if support_kind != "global_exclusion":
            raise ValueError(f"{path}.kind does not support NO")
        _fields(support, frozenset({"kind", "exclusion"}), path)
        _validate_exclusion(support["exclusion"], f"{path}.exclusion", query_kind, query_id)
    elif status == "PARTIAL":
        if support_kind != "inclusion_and_exclusion":
            raise ValueError(f"{path}.kind does not support PARTIAL")
        _fields(support, frozenset({"kind", "inclusion", "exclusion"}), path)
        _validate_witness(
            support["inclusion"], f"{path}.inclusion", query_kind, query_id, artifact_ids
        )
        _validate_exclusion(support["exclusion"], f"{path}.exclusion", query_kind, query_id)
    elif status in {"FULL", "NONE"}:
        expected_kind = "containment" if status == "FULL" else "disjointness"
        if support_kind != expected_kind:
            raise ValueError(f"{path}.kind does not support {status}")
        _fields(support, frozenset({"kind", "query_kind", "query_id", "inequality"}), path)
        if support["query_kind"] != query_kind or support["query_id"] != query_id:
            raise ValueError(f"{path} is bound to the wrong query")
        _text(support["inequality"], f"{path}.inequality")
    else:
        if support_kind != "unresolved_inequality":
            raise ValueError(f"{path}.kind does not support UNKNOWN")
        _fields(
            support,
            frozenset({"kind", "query_kind", "query_id", "inequality", "bounds"}),
            path,
        )
        if support["query_kind"] != query_kind or support["query_id"] != query_id:
            raise ValueError(f"{path} is bound to the wrong query")
        _text(support["inequality"], f"{path}.inequality")
        bounds = _vector(support["bounds"], 2, f"{path}.bounds")
        if bounds != fraction_bounds:
            raise ValueError(f"{path}.bounds do not match the decision bounds")


def _validate_intervals(value: object, path: str, status: str) -> None:
    intervals = _items(value, path)
    previous_end = -math.inf
    for index, raw_interval in enumerate(intervals):
        interval_path = f"{path}[{index}]"
        interval = _mapping(raw_interval, interval_path)
        _fields(
            interval,
            frozenset({"start_rad", "end_rad", "start_inclusive", "end_inclusive"}),
            interval_path,
        )
        start = _number(interval["start_rad"], f"{interval_path}.start_rad")
        end = _number(interval["end_rad"], f"{interval_path}.end_rad")
        if not isinstance(interval["start_inclusive"], bool) or not isinstance(
            interval["end_inclusive"], bool
        ):
            raise TypeError(f"{interval_path} inclusivity flags must be booleans")
        if start < 0.0 or end > math.tau or start > end:
            raise ValueError(f"{interval_path} has invalid ordered endpoints")
        if start < previous_end:
            raise ValueError(f"{path} must be ordered and nonoverlapping")
        if start == end and not (interval["start_inclusive"] and interval["end_inclusive"]):
            raise ValueError(f"{interval_path} singleton must be closed")
        previous_end = end
    if status == "NONE" and intervals:
        raise ValueError(f"{path} must be empty for NONE")
    if status == "FULL":
        if len(intervals) != 1:
            raise ValueError(f"{path} must contain one full-turn interval for FULL")
        full = _mapping(intervals[0], f"{path}[0]")
        if not (
            _number(full["start_rad"], f"{path}[0].start_rad") == 0.0
            and math.isclose(
                _number(full["end_rad"], f"{path}[0].end_rad"),
                math.tau,
                rel_tol=0.0,
                abs_tol=1e-12,
            )
            and full["start_inclusive"] is True
            and full["end_inclusive"] is True
        ):
            raise ValueError(f"{path} does not encode the closed full turn")
    if status == "PARTIAL" and not intervals:
        raise ValueError(f"{path} must retain the partial closed set")


def _validate_decisions(
    value: object,
    path: str,
    metadata: _MetadataIndex,
    artifact_ids: frozenset[str],
) -> None:
    decisions = _items(value, path, nonempty=True)
    decision_ids: set[str] = set()
    seen_queries: set[tuple[str, str]] = set()
    for index, raw_decision in enumerate(decisions):
        decision_path = f"{path}[{index}]"
        decision = _mapping(raw_decision, decision_path)
        _fields(
            decision,
            frozenset({"id", "query_kind", "query_id", "status", "fraction_bounds", "support"}),
            decision_path,
            optional=frozenset({"intervals"}),
        )
        decision_id = _identifier(decision["id"], f"{decision_path}.id")
        query_kind = _text(decision["query_kind"], f"{decision_path}.query_kind")
        query_id = _identifier(decision["query_id"], f"{decision_path}.query_id")
        status = _text(decision["status"], f"{decision_path}.status")
        if decision_id in decision_ids:
            raise ValueError(f"{decision_path}.id is duplicated")
        query = (query_kind, query_id)
        if query in seen_queries:
            raise ValueError(f"{decision_path} duplicates the {query_kind} query {query_id}")
        if query_kind == "sphere":
            valid_ids = metadata.profiles
            valid_statuses = _SET_QUERY_STATUSES
        elif query_kind == "section":
            valid_ids = metadata.sections
            valid_statuses = _SET_QUERY_STATUSES
        elif query_kind == "direction":
            valid_ids = metadata.experiments
            valid_statuses = _DIRECTION_STATUSES
        else:
            raise ValueError(f"{decision_path}.query_kind is unsupported")
        if query_id not in valid_ids:
            raise ValueError(f"{decision_path}.query_id is stale or unknown")
        if status not in valid_statuses:
            raise ValueError(f"{decision_path}.status is invalid for {query_kind}")
        bounds = _vector(decision["fraction_bounds"], 2, f"{decision_path}.fraction_bounds")
        if not (0.0 <= bounds[0] <= bounds[1] <= 1.0):
            raise ValueError(f"{decision_path}.fraction_bounds must be ordered in [0,1]")
        if status in {"YES", "FULL"} and bounds != (1.0, 1.0):
            raise ValueError(f"{decision_path}.fraction_bounds contradict {status}")
        if status in {"NO", "NONE"} and bounds != (0.0, 0.0):
            raise ValueError(f"{decision_path}.fraction_bounds contradict {status}")
        if status == "PARTIAL" and bounds[0] >= 1.0:
            raise ValueError(f"{decision_path}.fraction_bounds contradict PARTIAL")
        if query_kind == "section":
            if "intervals" not in decision:
                raise ValueError(f"{decision_path}.intervals are required for a section")
            _validate_intervals(decision["intervals"], f"{decision_path}.intervals", status)
        elif "intervals" in decision:
            raise ValueError(f"{decision_path}.intervals only apply to section queries")
        _validate_support(
            decision["support"],
            f"{decision_path}.support",
            status,
            query_kind,
            query_id,
            cast(tuple[float, float], bounds),
            artifact_ids,
        )
        decision_ids.add(decision_id)
        seen_queries.add(query)

    expected_queries = (
        {("sphere", profile_id) for profile_id in metadata.profiles}
        | {("section", section_id) for section_id in metadata.sections}
        | {("direction", experiment_id) for experiment_id in metadata.experiments}
    )
    if seen_queries != expected_queries:
        missing = sorted(expected_queries - seen_queries)
        extra = sorted(seen_queries - expected_queries)
        raise ValueError(f"{path} query coverage mismatch: missing={missing}, extra={extra}")


def _validate_artifact_catalog(value: object) -> frozenset[str]:
    path = "new_numerical_estimates.artifacts"
    artifact_ids: set[str] = set()
    for index, raw_artifact in enumerate(_items(value, path, nonempty=True)):
        artifact_path = f"{path}[{index}]"
        artifact = _mapping(raw_artifact, artifact_path)
        _fields(artifact, frozenset({"id", "path", "sha256", "schema"}), artifact_path)
        artifact_id = _identifier(artifact["id"], f"{artifact_path}.id")
        _safe_relative_path(artifact["path"], f"{artifact_path}.path")
        _sha256(artifact["sha256"], f"{artifact_path}.sha256")
        _identifier(artifact["schema"], f"{artifact_path}.schema")
        if artifact_id in artifact_ids:
            raise ValueError(f"{artifact_path}.id is duplicated")
        artifact_ids.add(artifact_id)
    return frozenset(artifact_ids)


def _validate_measured_returns(value: FrozenJsonObject, metadata: _MetadataIndex) -> None:
    path = "measured_returns"
    measured = _mapping(value, path)
    _fields(
        measured,
        frozenset(
            {"category", "source", "receipts", "rays", "measured_scope", "claim_boundary"}
        ),
        path,
    )
    if measured["category"] != path:
        raise ValueError(f"{path}.category is swapped or invalid")
    _text(measured["measured_scope"], f"{path}.measured_scope")
    _text(measured["claim_boundary"], f"{path}.claim_boundary")
    source = _mapping(measured["source"], f"{path}.source")
    _fields(source, frozenset({"path", "sha256"}), f"{path}.source")
    _safe_relative_path(source["path"], f"{path}.source.path")
    _sha256(source["sha256"], f"{path}.source.sha256")

    receipts: dict[str, str] = {}
    for index, raw_receipt in enumerate(
        _items(measured["receipts"], f"{path}.receipts", nonempty=True)
    ):
        receipt_path = f"{path}.receipts[{index}]"
        receipt = _mapping(raw_receipt, receipt_path)
        _fields(receipt, frozenset({"id", "sha256"}), receipt_path)
        receipt_id = _identifier(receipt["id"], f"{receipt_path}.id")
        digest = _sha256(receipt["sha256"], f"{receipt_path}.sha256")
        if receipt_id in receipts:
            raise ValueError(f"{receipt_path}.id is duplicated")
        receipts[receipt_id] = digest

    ray_ids: set[str] = set()
    for index, raw_ray in enumerate(_items(measured["rays"], f"{path}.rays", nonempty=True)):
        ray_path = f"{path}.rays[{index}]"
        ray = _mapping(raw_ray, ray_path)
        _fields(
            ray,
            frozenset(
                {
                    "id",
                    "section_id",
                    "receipt_id",
                    "receipt_sha256",
                    "sample_count",
                    "scope",
                }
            ),
            ray_path,
        )
        ray_id = _identifier(ray["id"], f"{ray_path}.id")
        section_id = _identifier(ray["section_id"], f"{ray_path}.section_id")
        receipt_id = _identifier(ray["receipt_id"], f"{ray_path}.receipt_id")
        receipt_digest = _sha256(ray["receipt_sha256"], f"{ray_path}.receipt_sha256")
        sample_count = ray["sample_count"]
        if isinstance(sample_count, bool) or not isinstance(sample_count, int) or sample_count <= 0:
            raise ValueError(f"{ray_path}.sample_count must be a positive integer")
        _text(ray["scope"], f"{ray_path}.scope")
        if ray_id in ray_ids:
            raise ValueError(f"{ray_path}.id is duplicated")
        if section_id not in metadata.sections:
            raise ValueError(f"{ray_path}.section_id is unknown")
        if receipt_id not in receipts or receipts[receipt_id] != receipt_digest:
            raise ValueError(f"{ray_path} is not bound to its original receipt hash")
        ray_ids.add(ray_id)


def _validate_v2(
    metadata: FrozenJsonObject,
    reference_calculations: FrozenJsonObject,
    measured_returns: FrozenJsonObject,
    new_numerical_estimates: FrozenJsonObject,
) -> None:
    metadata_index = _validate_metadata(metadata)

    estimates_path = "new_numerical_estimates"
    estimates = _mapping(new_numerical_estimates, estimates_path)
    _fields(
        estimates,
        frozenset({"category", "decisions", "artifacts", "claim_boundary"}),
        estimates_path,
    )
    if estimates["category"] != estimates_path:
        raise ValueError(f"{estimates_path}.category is swapped or invalid")
    _text(estimates["claim_boundary"], f"{estimates_path}.claim_boundary")
    artifact_ids = _validate_artifact_catalog(estimates["artifacts"])

    reference_path = "reference_calculations"
    reference = _mapping(reference_calculations, reference_path)
    _fields(
        reference,
        frozenset({"category", "decisions", "derivation"}),
        reference_path,
    )
    if reference["category"] != reference_path:
        raise ValueError(f"{reference_path}.category is swapped or invalid")
    _text(reference["derivation"], f"{reference_path}.derivation")

    _validate_decisions(
        reference["decisions"], f"{reference_path}.decisions", metadata_index, artifact_ids
    )
    _validate_decisions(
        estimates["decisions"], f"{estimates_path}.decisions", metadata_index, artifact_ids
    )
    _validate_measured_returns(measured_returns, metadata_index)


def _artifact_entries(record: PointingExperimentRecord) -> Iterator[Mapping[str, object]]:
    estimates = _mapping(record.new_numerical_estimates, "new_numerical_estimates")
    for raw_artifact in _items(estimates["artifacts"], "new_numerical_estimates.artifacts"):
        yield _mapping(raw_artifact, "new_numerical_estimates.artifacts[]")


def _witnesses(record: PointingExperimentRecord) -> Iterator[Mapping[str, object]]:
    for category_name, category in (
        ("reference_calculations", record.reference_calculations),
        ("new_numerical_estimates", record.new_numerical_estimates),
    ):
        decisions = _mapping(category, category_name)["decisions"]
        for raw_decision in _items(decisions, f"{category_name}.decisions"):
            decision = _mapping(raw_decision, f"{category_name}.decisions[]")
            support = _mapping(decision["support"], f"{category_name}.support")
            if support["kind"] in {"witness", "constructive_lift"}:
                yield _mapping(support["witness"], f"{category_name}.support.witness")
            elif support["kind"] == "inclusion_and_exclusion":
                yield _mapping(support["inclusion"], f"{category_name}.support.inclusion")


def _resolve_json_pointer(document: object, pointer: str) -> object:
    current = document
    for raw_token in pointer.split("/")[1:]:
        token = raw_token.replace("~1", "/").replace("~0", "~")
        if isinstance(current, dict):
            if token not in current:
                raise ValueError(f"artifact JSON pointer {pointer!r} is missing")
            current = current[token]
        elif isinstance(current, list):
            if token == "-" or not token.isdigit():
                raise ValueError(f"artifact JSON pointer {pointer!r} has an invalid index")
            index = int(token)
            if index >= len(current):
                raise ValueError(f"artifact JSON pointer {pointer!r} is out of range")
            current = current[index]
        else:
            raise TypeError(f"artifact JSON pointer {pointer!r} traverses a scalar")
    return current


def _validate_artifact_pose_query(
    pointed: Mapping[str, object],
    witness: Mapping[str, object],
    metadata: _MetadataIndex,
) -> None:
    """Re-evaluate an artifact pose against the physical query it supports."""

    query_kind = cast(str, witness["query_kind"])
    query_id = cast(str, witness["query_id"])
    expected_direction: tuple[float, float, float] | None = None
    section: Mapping[str, object] | None = None
    if query_kind == "direction":
        experiment = metadata.experiments[query_id]
        profile_id = cast(str, experiment["profile_id"])
        expected_direction = cast(
            tuple[float, float, float],
            _vector(experiment["requested_direction"], 3, "artifact physical query direction"),
        )
    elif query_kind == "sphere":
        profile_id = query_id
    elif query_kind == "section":
        section = metadata.sections[query_id]
        profile_id = cast(str, section["profile_id"])
    else:  # The structural validator rejects this first; retain a local guard.
        raise ValueError(f"artifact witness {witness['id']} has an unsupported physical query")

    profile = metadata.profiles[profile_id]
    lengths = cast(
        tuple[float, float, float],
        _vector(profile["link_lengths"], 3, "artifact physical query lengths"),
    )
    target = cast(
        tuple[float, float, float],
        _vector(profile["target"], 3, "artifact physical query target"),
    )
    q = _vector(pointed["q_rad"], 5, "artifact physical query q_rad")

    if "profile_id" in pointed and pointed["profile_id"] != profile_id:
        raise ValueError(f"artifact witness {witness['id']} is bound to the wrong physical query")
    for field, expected in (("lengths", lengths), ("p", target)):
        if field in pointed:
            recorded = _vector(pointed[field], 3, f"artifact physical query {field}")
            if recorded != expected:
                raise ValueError(
                    f"artifact witness {witness['id']} is bound to the wrong physical query"
                )
    if expected_direction is not None and "d" in pointed:
        recorded_direction = _vector(pointed["d"], 3, "artifact physical query d")
        if recorded_direction != expected_direction:
            raise ValueError(
                f"artifact witness {witness['id']} is bound to the wrong physical query"
            )

    # Import locally so the evidence schema remains lightweight for historical v1 reads.
    from grashof_workspace.pointing_families.source import fk as source_fk

    pose = source_fk("A", lengths, q)
    position = tuple(float(value) for value in pose.position)
    direction = tuple(float(value) for value in pose.direction)
    recorded_position = _vector(pointed["position"], 3, "artifact physical query position")
    recorded_direction = _vector(pointed["direction"], 3, "artifact physical query direction")
    scale = max(1.0, sum(lengths), math.dist((0.0, 0.0, 0.0), target))
    pose_tolerance = 1e-12 * scale
    query_tolerance = 1e-10 * scale
    if math.dist(position, recorded_position) > pose_tolerance:
        raise ValueError(f"artifact witness {witness['id']} fails source FK position replay")
    if math.dist(direction, recorded_direction) > 1e-12:
        raise ValueError(f"artifact witness {witness['id']} fails source FK direction replay")
    if math.dist(position, target) > query_tolerance:
        raise ValueError(f"artifact witness {witness['id']} does not answer its physical query")
    if expected_direction is not None and math.dist(direction, expected_direction) > 1e-10:
        raise ValueError(f"artifact witness {witness['id']} does not answer its physical query")
    if section is not None:
        angle = _number(section["lambda_rad"], "artifact physical query lambda_rad")
        plane_residual = -math.sin(angle) * direction[0] + math.cos(angle) * direction[1]
        if abs(plane_residual) > 1e-10:
            raise ValueError(f"artifact witness {witness['id']} does not lie in its physical query")


@dataclass(frozen=True)
class PointingExperimentRecord:
    """A record separating analytical, measured, and newly estimated evidence."""

    schema: str
    reference_calculations: FrozenJsonObject
    measured_returns: FrozenJsonObject
    new_numerical_estimates: FrozenJsonObject
    metadata: FrozenJsonObject | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.schema, str) or _SCHEMA.fullmatch(self.schema) is None:
            raise ValueError("schema must be a versioned pointing_program identifier")
        if self.schema not in {WORK01_V1_SCHEMA, WORK01A_V2_SCHEMA}:
            raise ValueError(f"unsupported pointing-program schema: {self.schema}")
        object.__setattr__(
            self,
            "reference_calculations",
            _object(self.reference_calculations, "reference_calculations"),
        )
        object.__setattr__(
            self, "measured_returns", _object(self.measured_returns, "measured_returns")
        )
        object.__setattr__(
            self,
            "new_numerical_estimates",
            _object(self.new_numerical_estimates, "new_numerical_estimates"),
        )
        if self.schema == WORK01_V1_SCHEMA:
            if self.metadata is not None:
                raise ValueError("historical v1 records must not contain metadata")
            return
        if self.metadata is None:
            raise ValueError("Work 01A v2 records require metadata")
        frozen_metadata = _object(self.metadata, "metadata")
        object.__setattr__(self, "metadata", frozen_metadata)
        _validate_v2(
            frozen_metadata,
            self.reference_calculations,
            self.measured_returns,
            self.new_numerical_estimates,
        )

    @classmethod
    def from_mapping(cls, value: Mapping[str, object]) -> PointingExperimentRecord:
        schema = value.get("schema")
        if not isinstance(schema, str):
            raise TypeError("schema must be a versioned pointing_program identifier")
        if _SCHEMA.fullmatch(schema) is None:
            raise ValueError("schema must be a versioned pointing_program identifier")
        if schema == WORK01_V1_SCHEMA:
            expected_fields = _V1_FIELDS
        elif schema == WORK01A_V2_SCHEMA:
            expected_fields = _V2_FIELDS
        else:
            raise ValueError(f"unsupported pointing-program schema: {schema}")
        missing = sorted(expected_fields - set(value))
        extra = sorted(set(value) - expected_fields)
        if missing or extra:
            raise ValueError(f"Record fields mismatch: missing={missing}, extra={extra}")
        return cls(
            schema=schema,
            reference_calculations=_object(
                value["reference_calculations"], "reference_calculations"
            ),
            measured_returns=_object(value["measured_returns"], "measured_returns"),
            new_numerical_estimates=_object(
                value["new_numerical_estimates"], "new_numerical_estimates"
            ),
            metadata=(
                _object(value["metadata"], "metadata") if schema == WORK01A_V2_SCHEMA else None
            ),
        )

    @classmethod
    def from_json(cls, text: str) -> PointingExperimentRecord:
        value = json.loads(text)
        if not isinstance(value, dict):
            raise TypeError("Experiment record must be a JSON object")
        return cls.from_mapping(cast(Mapping[str, object], value))

    def to_mapping(self) -> dict[str, object]:
        result: dict[str, object] = {
            "schema": self.schema,
            "reference_calculations": _thawed_json(self.reference_calculations),
            "measured_returns": _thawed_json(self.measured_returns),
            "new_numerical_estimates": _thawed_json(self.new_numerical_estimates),
        }
        if self.metadata is not None:
            result["metadata"] = _thawed_json(self.metadata)
        return result

    def to_json(self) -> str:
        return json.dumps(self.to_mapping(), indent=2, sort_keys=True, allow_nan=False) + "\n"

    def validate_artifacts(self, root: Path) -> None:
        """Verify v2 artifact paths, hashes, schemas, and witness pointers."""

        if self.schema == WORK01_V1_SCHEMA:
            return
        root_path = root.resolve(strict=True)
        artifacts: dict[str, object] = {}
        for artifact in _artifact_entries(self):
            artifact_id = cast(str, artifact["id"])
            relative = cast(str, artifact["path"])
            candidate = (root_path / relative).resolve(strict=True)
            try:
                candidate.relative_to(root_path)
            except ValueError as error:
                raise ValueError(f"artifact {artifact_id} escapes the validation root") from error
            if not candidate.is_file():
                raise ValueError(f"artifact {artifact_id} is not a regular file")
            raw = candidate.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            if digest != artifact["sha256"]:
                raise ValueError(f"artifact {artifact_id} checksum mismatch")
            try:
                document = json.loads(raw)
            except (UnicodeDecodeError, json.JSONDecodeError) as error:
                raise ValueError(f"artifact {artifact_id} is not valid JSON") from error
            if not isinstance(document, dict) or document.get("schema") != artifact["schema"]:
                raise ValueError(f"artifact {artifact_id} schema mismatch")
            artifacts[artifact_id] = document

        measured = _mapping(self.measured_returns, "measured_returns")
        source = _mapping(measured["source"], "measured_returns.source")
        source_path = (root_path / cast(str, source["path"])).resolve(strict=True)
        try:
            source_path.relative_to(root_path)
        except ValueError as error:
            raise ValueError("measured source escapes the validation root") from error
        if not source_path.is_file():
            raise ValueError("measured source is not a regular file")
        if hashlib.sha256(source_path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("measured source checksum mismatch")

        if self.metadata is None:
            raise ValueError("Work 01A artifact validation requires metadata")
        metadata = _validate_metadata(self.metadata)

        for witness in _witnesses(self):
            if "artifact_ref" not in witness:
                continue
            reference = _mapping(witness["artifact_ref"], "witness.artifact_ref")
            artifact_id = cast(str, reference["artifact_id"])
            pointed = _resolve_json_pointer(
                artifacts[artifact_id], cast(str, reference["pointer"])
            )
            if not isinstance(pointed, dict) or pointed.get("id") != witness["id"]:
                raise ValueError(f"artifact witness identity mismatch for {witness['id']}")
            try:
                pose_payload = {
                    name: pointed[name]
                    for name in (
                        "q_rad",
                        "position",
                        "direction",
                        "position_error",
                        "direction_error",
                    )
                }
            except KeyError as error:
                raise ValueError(f"artifact witness {witness['id']} has no pose data") from error
            _validate_pose(pose_payload, f"artifact witness {witness['id']}.pose")
            _validate_artifact_pose_query(pointed, witness, metadata)
