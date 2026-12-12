"""Deterministic SF4 geometry corpus construction and held-out freezing.

The held-out bank is selected only by geometry-domain predicates fixed in
``configs/sf4/corpus_v1.json``.  No behavior label or solver outcome participates
in selection.  Every accepted specimen is serialized in full; the SHA-derived
seed is provenance, not a substitute for the geometry record.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import numpy as np

from grashof_workspace.spatial4bar_explorer.closure import closure_jacobian
from grashof_workspace.spatial4bar_explorer.geometry import (
    SpatialFourBarGeometry as ReferenceGeometry,
)
from grashof_workspace.spatial4bar_explorer.geometry import (
    canonical_geometry,
    distance,
    perturb_geometry,
)
from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import (
    canonical_json_sha256,
    canonical_json_text,
)

from .geometry import adapt_reference_geometry
from .models import NumericalSearchBox, SpatialFourBarGeometry

CORPUS_SCHEMA_VERSION = "sf4_frozen_corpus_manifest_v1"
CASE_SCHEMA_VERSION = "sf4_frozen_geometry_case_v1"
CORPUS_ID = "sf4_regular_planted_v1"
PROGRAM_SEED = 20261208
HELDOUT_PER_FAMILY = 64
MAX_ATTEMPTS = 64
CENTER_PERTURBATION_FRACTION = 0.12
FRAME_PERTURBATION_DEGREES = 12.0
MIN_LENGTH_RATIO = 0.25
MAX_LENGTH_RATIO = 4.0
RANK_RELATIVE_TOLERANCE = 1e-8


class CorpusSplit(str, Enum):
    PILOT = "pilot"
    CALIBRATION = "calibration"
    DEVELOPMENT = "development"
    HELDOUT = "heldout"
    STRESS = "stress"


SPLIT_COUNTS: dict[CorpusSplit, int] = {
    CorpusSplit.PILOT: 2,
    CorpusSplit.CALIBRATION: 24,
    CorpusSplit.DEVELOPMENT: 128,
    CorpusSplit.HELDOUT: HELDOUT_PER_FAMILY,
    CorpusSplit.STRESS: 32,
}


@dataclass(frozen=True, slots=True)
class CorpusCase:
    case_id: str
    family: OrderedFamily
    split: CorpusSplit
    case_index: int
    seed: int
    accepted_attempt: int
    rejected_attempts: tuple[str, ...]
    geometry: SpatialFourBarGeometry
    physical_domain: dict[str, object]

    @property
    def domain_sha256(self) -> str:
        return canonical_json_sha256(self.physical_domain)

    def case_payload(self) -> dict[str, object]:
        return {
            "schema_version": CASE_SCHEMA_VERSION,
            "corpus_id": CORPUS_ID,
            "case_id": self.case_id,
            "family": self.family.value,
            "split": self.split.value,
            "case_index": self.case_index,
            "program_seed": PROGRAM_SEED,
            "candidate_seed": self.seed,
            "accepted_attempt": self.accepted_attempt,
            "rejected_attempts": list(self.rejected_attempts),
            "known_witness": {
                "kind": "planted_q_zero",
                "coordinates": [0.0] * 7,
                "claim_scope": "feasible_witness_not_component_completeness",
            },
            "geometry_sha256": self.geometry.geometry_sha256,
            "intrinsic_sha256": self.geometry.intrinsic_sha256,
            "domain_sha256": self.domain_sha256,
            "physical_domain": self.physical_domain,
            "geometry": self.geometry.to_json_dict(),
            "selection_independent_of_behavior": True,
            "provenance": "mechanism_explorer_only",
            "accepted_for_reconstruction": False,
        }


@dataclass(frozen=True, slots=True)
class FrozenCorpusSummary:
    case_count: int
    family_counts: dict[str, int]
    corpus_content_sha256: str
    domain_content_sha256: str
    total_rejected_attempts: int


def stable_case_seed(
    family: OrderedFamily,
    split: CorpusSplit,
    case_index: int,
    *,
    attempt: int = 0,
) -> int:
    """Map the declared identity to a stable unsigned 64-bit seed."""

    if case_index < 0:
        raise ValueError("case_index must be nonnegative")
    if attempt < 0:
        raise ValueError("attempt must be nonnegative")
    key = (
        f"{CORPUS_ID}|{PROGRAM_SEED}|{family.value}|{split.value}|"
        f"{case_index:04d}|{attempt:04d}"
    )
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    return int.from_bytes(digest[:8], byteorder="big", signed=False)


def case_id(family: OrderedFamily, split: CorpusSplit, case_index: int) -> str:
    if case_index < 0:
        raise ValueError("case_index must be nonnegative")
    return f"sf4-{family.value.lower()}-{split.value}-{case_index:03d}"


def generate_regular_case(
    family: OrderedFamily,
    split: CorpusSplit,
    case_index: int,
) -> CorpusCase:
    """Generate one deterministic regular planted specimen.

    The filter uses only the pre-existing all-six loop kernel at the known
    witness.  It does not inspect winding, continuation, assembly discovery, or
    any held-out outcome from the new SF4 solver.
    """

    identifier = case_id(family, split, case_index)
    base = canonical_geometry(family)
    rejection_reasons: list[str] = []
    for attempt in range(MAX_ATTEMPTS):
        seed = stable_case_seed(family, split, case_index, attempt=attempt)
        reference = perturb_geometry(
            base,
            seed=seed,
            center_scale=CENTER_PERTURBATION_FRACTION * base.reference_length,
            angle_scale_deg=FRAME_PERTURBATION_DEGREES,
        )
        reason = _regularity_rejection(reference)
        if reason is not None:
            rejection_reasons.append(reason)
            continue
        planted = adapt_reference_geometry(reference, geometry_id=identifier)
        geometry = planted.geometry
        physical_domain = physical_domain_payload(geometry)
        return CorpusCase(
            case_id=identifier,
            family=family,
            split=split,
            case_index=case_index,
            seed=seed,
            accepted_attempt=attempt,
            rejected_attempts=tuple(rejection_reasons),
            geometry=geometry,
            physical_domain=physical_domain,
        )
    counts = Counter(rejection_reasons)
    raise RuntimeError(
        f"failed to draw {identifier} after {MAX_ATTEMPTS} attempts; "
        f"rejections={dict(counts)}"
    )


def physical_domain_payload(geometry: SpatialFourBarGeometry) -> dict[str, object]:
    coordinates = [
        coordinate.to_json_dict()
        for joint in geometry.joints
        for coordinate in joint.coordinates
    ]
    return {
        "record_kind": "sf4_physical_domain_v1",
        "coordinate_count": 7,
        "coordinates": coordinates,
        "joint_limits_distinct_from_search_box": True,
        "numerical_search_box": NumericalSearchBox.for_geometry(geometry).to_json_dict(),
        "self_collision_modeled": False,
        "compliance_modeled": False,
    }


def build_frozen_heldout_cases() -> tuple[CorpusCase, ...]:
    return tuple(
        generate_regular_case(family, CorpusSplit.HELDOUT, index)
        for family in OrderedFamily
        for index in range(HELDOUT_PER_FAMILY)
    )


def write_frozen_heldout(repo_root: Path) -> FrozenCorpusSummary:
    """Materialize or resume the deterministic held-out freeze.

    Existing byte-identical files are retained.  A differing file is never
    overwritten; this makes consultation or accidental mutation visible.
    """

    root = repo_root.resolve()
    cases = build_frozen_heldout_cases()
    manifest_records: list[dict[str, object]] = []
    total_rejected = 0
    for item in cases:
        relative_path = Path("configs/sf4/corpus_v1/heldout") / item.family.value.lower() / (
            f"heldout_{item.case_index:03d}.json"
        )
        payload = item.case_payload()
        case_text = canonical_json_text(payload) + "\n"
        _write_absent_or_identical(root / relative_path, case_text)
        case_file_sha256 = hashlib.sha256(case_text.encode("utf-8")).hexdigest()
        total_rejected += len(item.rejected_attempts)
        manifest_records.append(
            {
                "case_id": item.case_id,
                "family": item.family.value,
                "split": item.split.value,
                "case_index": item.case_index,
                "candidate_seed": item.seed,
                "accepted_attempt": item.accepted_attempt,
                "rejected_attempt_count": len(item.rejected_attempts),
                "path": relative_path.as_posix(),
                "case_file_sha256": case_file_sha256,
                "geometry_sha256": item.geometry.geometry_sha256,
                "intrinsic_sha256": item.geometry.intrinsic_sha256,
                "domain_sha256": item.domain_sha256,
                "symmetry_orbit_id": item.geometry.intrinsic_sha256,
            }
        )

    corpus_content_sha256 = canonical_json_sha256(manifest_records)
    domain_content_sha256 = canonical_json_sha256(
        [record["domain_sha256"] for record in manifest_records]
    )
    manifest_payload: dict[str, object] = {
        "schema_version": CORPUS_SCHEMA_VERSION,
        "corpus_id": CORPUS_ID,
        "created_date": "2026-12-08",
        "program_seed": PROGRAM_SEED,
        "split": CorpusSplit.HELDOUT.value,
        "seed_derivation": "stable_sha256_of_program_family_split_case_attempt",
        "distribution": {
            "name": CORPUS_ID,
            "kind": "bounded_regular_planted_assembly_engineering_distribution",
            "length_ratio_bounds": [MIN_LENGTH_RATIO, MAX_LENGTH_RATIO],
            "ideal_orthogonal_universal_axes": True,
            "behavior_independent_selection": True,
            "claim_excludes_all_mathematical_spatial_four_bars": True,
        },
        "split_policy": {
            "symmetry_relatives_share_split": True,
            "no_relatives_generated_in_this_freeze": True,
            "heldout_not_for_fitting_or_selection": True,
            "all_cases_remain_in_denominator": True,
        },
        "case_count": len(manifest_records),
        "cases_per_family": HELDOUT_PER_FAMILY,
        "family_counts": {
            family.value: sum(1 for record in manifest_records if record["family"] == family.value)
            for family in OrderedFamily
        },
        "total_rejected_attempts": total_rejected,
        "corpus_content_sha256": corpus_content_sha256,
        "domain_content_sha256": domain_content_sha256,
        "cases": manifest_records,
        "provenance": "mechanism_explorer_only",
        "accepted_for_reconstruction": False,
    }
    manifest_text = canonical_json_text(manifest_payload) + "\n"
    _write_absent_or_identical(
        root / "configs/sf4/corpus_v1/heldout_manifest.json",
        manifest_text,
    )
    return FrozenCorpusSummary(
        case_count=len(manifest_records),
        family_counts={family.value: HELDOUT_PER_FAMILY for family in OrderedFamily},
        corpus_content_sha256=corpus_content_sha256,
        domain_content_sha256=domain_content_sha256,
        total_rejected_attempts=total_rejected,
    )


def verify_frozen_heldout(repo_root: Path) -> FrozenCorpusSummary:
    root = repo_root.resolve()
    manifest_path = root / "configs/sf4/corpus_v1/heldout_manifest.json"
    payload = _load_object(manifest_path)
    if payload.get("schema_version") != CORPUS_SCHEMA_VERSION:
        raise ValueError("unsupported or missing frozen corpus schema")
    raw_cases = payload.get("cases")
    if not isinstance(raw_cases, list):
        raise TypeError("manifest cases must be an array")
    if len(raw_cases) != HELDOUT_PER_FAMILY * len(tuple(OrderedFamily)):
        raise ValueError("frozen held-out manifest must retain all 384 cases")

    family_counts: Counter[str] = Counter()
    geometry_hashes: set[str] = set()
    intrinsic_hashes: set[str] = set()
    verified_records: list[dict[str, object]] = []
    total_rejected = 0
    for raw_record in raw_cases:
        if not isinstance(raw_record, dict):
            raise TypeError("manifest case records must be objects")
        record = _string_key_object(raw_record)
        relative_path = _required_string(record, "path")
        case_path = root / relative_path
        case_text = case_path.read_text(encoding="utf-8")
        file_hash = hashlib.sha256(case_text.encode("utf-8")).hexdigest()
        if file_hash != _required_string(record, "case_file_sha256"):
            raise ValueError(f"case file hash mismatch: {relative_path}")
        case_payload = _load_object(case_path)
        raw_geometry = case_payload.get("geometry")
        if not isinstance(raw_geometry, dict):
            raise TypeError(f"case geometry must be an object: {relative_path}")
        geometry = SpatialFourBarGeometry.from_json_dict(_string_key_object(raw_geometry))
        if geometry.geometry_sha256 != _required_string(record, "geometry_sha256"):
            raise ValueError(f"geometry hash mismatch: {relative_path}")
        if geometry.intrinsic_sha256 != _required_string(record, "intrinsic_sha256"):
            raise ValueError(f"intrinsic hash mismatch: {relative_path}")
        raw_domain = case_payload.get("physical_domain")
        if not isinstance(raw_domain, dict):
            raise TypeError(f"case physical_domain must be an object: {relative_path}")
        domain = _string_key_object(raw_domain)
        if canonical_json_sha256(domain) != _required_string(record, "domain_sha256"):
            raise ValueError(f"domain hash mismatch: {relative_path}")
        family = _required_string(record, "family")
        family_counts[family] += 1
        geometry_hashes.add(geometry.geometry_sha256)
        intrinsic_hashes.add(geometry.intrinsic_sha256)
        rejected_count = record.get("rejected_attempt_count")
        if isinstance(rejected_count, bool) or not isinstance(rejected_count, int):
            raise TypeError("rejected_attempt_count must be an integer")
        total_rejected += rejected_count
        verified_records.append(record)

    expected_count = len(raw_cases)
    if len(geometry_hashes) != expected_count or len(intrinsic_hashes) != expected_count:
        raise ValueError("held-out geometries must be intrinsically distinct")
    expected_family_counts = {family.value: HELDOUT_PER_FAMILY for family in OrderedFamily}
    if dict(family_counts) != expected_family_counts:
        raise ValueError(f"held-out family counts mismatch: {dict(family_counts)}")
    corpus_hash = canonical_json_sha256(verified_records)
    domain_hash = canonical_json_sha256(
        [record["domain_sha256"] for record in verified_records]
    )
    if corpus_hash != _required_string(payload, "corpus_content_sha256"):
        raise ValueError("corpus content hash mismatch")
    if domain_hash != _required_string(payload, "domain_content_sha256"):
        raise ValueError("domain content hash mismatch")
    return FrozenCorpusSummary(
        case_count=expected_count,
        family_counts=expected_family_counts,
        corpus_content_sha256=corpus_hash,
        domain_content_sha256=domain_hash,
        total_rejected_attempts=total_rejected,
    )


def _regularity_rejection(reference: ReferenceGeometry) -> str | None:
    # The concrete type is the archival SpatialFourBarGeometry.  Keeping the
    # helper private avoids exporting the planted input as the SF4 geometry API.
    lengths = [
        distance(reference.joints[link.joint_a].center, reference.joints[link.joint_b].center)
        for link in reference.links
    ]
    if min(lengths) <= 1e-6:
        return "nonpositive_or_tiny_link"
    ratio = max(lengths) / min(lengths)
    if ratio < MIN_LENGTH_RATIO or ratio > MAX_LENGTH_RATIO:
        return "length_ratio_outside_declared_bounds"
    jacobian = closure_jacobian(reference, np.zeros(7, dtype=float))
    singular_values = np.linalg.svd(jacobian, compute_uv=False)
    if singular_values.size != 6 or not np.all(np.isfinite(singular_values)):
        return "invalid_witness_jacobian"
    threshold = RANK_RELATIVE_TOLERANCE * float(singular_values[0])
    rank = int(np.count_nonzero(singular_values > threshold))
    if rank != 6:
        return "rank_deficient_witness"
    return None


def _write_absent_or_identical(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        existing = path.read_text(encoding="utf-8")
        if existing != text:
            raise FileExistsError(f"refusing to overwrite a differing frozen file: {path}")
        return
    path.write_text(text, encoding="utf-8")


def _load_object(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"expected a JSON object: {path}")
    return _string_key_object(value)


def _string_key_object(value: dict[object, object]) -> dict[str, object]:
    if any(not isinstance(key, str) for key in value):
        raise TypeError("JSON object keys must be strings")
    return {str(key): item for key, item in value.items()}


def _required_string(payload: dict[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string")
    return value


__all__ = [
    "CASE_SCHEMA_VERSION",
    "CORPUS_ID",
    "CORPUS_SCHEMA_VERSION",
    "HELDOUT_PER_FAMILY",
    "PROGRAM_SEED",
    "SPLIT_COUNTS",
    "CorpusCase",
    "CorpusSplit",
    "FrozenCorpusSummary",
    "build_frozen_heldout_cases",
    "case_id",
    "generate_regular_case",
    "physical_domain_payload",
    "stable_case_seed",
    "verify_frozen_heldout",
    "write_frozen_heldout",
]
