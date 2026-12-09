"""Evidence types and strict verification for SF4 global accounting.

The vocabulary deliberately separates existential discovery, finite numerical
domain audits and complete specimen-domain certificates.  A backend cannot turn
an unsuccessful seed search into an empty-domain result merely by choosing a
different status string: :func:`verify_global_accounting` checks the complete
partition and evidence contract independently.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from typing import Any

SCHEMA_VERSION = "sf4_global_accounting_v1"
MECHANISM_PROVENANCE = "mechanism_explorer_only"


class EvidenceScope(str, Enum):
    DISCOVERY_ONLY = "DISCOVERY_ONLY"
    NUMERICAL_DOMAIN_AUDIT = "NUMERICAL_DOMAIN_AUDIT"
    SPECIMEN_DOMAIN_CERTIFIED = "SPECIMEN_DOMAIN_CERTIFIED"


class DomainOutcome(str, Enum):
    FEASIBLE = "FEASIBLE"
    EMPTY = "EMPTY"
    UNRESOLVED = "UNRESOLVED"


class RegionDisposition(str, Enum):
    EXCLUDED = "EXCLUDED"
    COVERED = "COVERED"
    UNRESOLVED = "UNRESOLVED"


@dataclass(frozen=True, slots=True)
class BackendIdentity:
    name: str
    version: str
    method: str
    certifying: bool

    def __post_init__(self) -> None:
        for field_name in ("name", "version", "method"):
            if not str(getattr(self, field_name)).strip():
                raise ValueError(f"backend {field_name} must be non-empty")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "version": self.version,
            "method": self.method,
            "certifying": self.certifying,
        }


Bounds = tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class DomainRegion:
    """One node in an inspectable binary domain partition.

    Internal nodes have exactly two children and no disposition.  Leaf nodes
    have exactly one of EXCLUDED/COVERED/UNRESOLVED.  The verifier checks that
    child boxes exactly bisect their parent; it does not trust a caller-supplied
    ``partition_complete`` flag.
    """

    region_id: str
    parent_id: str | None
    bounds: Bounds
    children: tuple[str, ...] = ()
    disposition: RegionDisposition | None = None
    proof_kind: str | None = None
    artifact_sha256: str | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        if not self.region_id.strip():
            raise ValueError("region_id must be non-empty")
        if not self.bounds:
            raise ValueError("region bounds must be non-empty")
        for lower, upper in self.bounds:
            if not math.isfinite(lower) or not math.isfinite(upper) or lower >= upper:
                raise ValueError("region bounds must be finite with lower < upper")
        if self.children:
            if len(self.children) != 2 or len(set(self.children)) != 2:
                raise ValueError("an internal partition node requires two distinct children")
            if self.disposition is not None:
                raise ValueError("an internal partition node cannot have a disposition")
        elif self.disposition is None:
            raise ValueError("a partition leaf requires a disposition")
        if self.disposition in (RegionDisposition.EXCLUDED, RegionDisposition.COVERED):
            if self.proof_kind is None or not self.proof_kind.strip():
                raise ValueError("excluded/covered leaves require a proof kind")
            _validate_sha256(self.artifact_sha256, field="artifact_sha256")
        if (
            self.disposition is RegionDisposition.UNRESOLVED
            and (self.reason is None or not self.reason.strip())
        ):
            raise ValueError("unresolved leaves require a reason")

    @property
    def is_leaf(self) -> bool:
        return not self.children

    def to_json_dict(self) -> dict[str, object]:
        return {
            "region_id": self.region_id,
            "parent_id": self.parent_id,
            "bounds": [list(bound) for bound in self.bounds],
            "children": list(self.children),
            "disposition": None if self.disposition is None else self.disposition.value,
            "proof_kind": self.proof_kind,
            "artifact_sha256": self.artifact_sha256,
            "reason": self.reason,
        }


@dataclass(frozen=True, slots=True)
class WitnessEvidence:
    witness_id: str
    source: str
    coordinates: tuple[float, float, float, float, float, float, float]
    physical_state_sha256: str
    fast_residual_norm: float
    independent_residual_norm: float
    fast_rank: int
    independent_rank: int

    def __post_init__(self) -> None:
        if not self.witness_id.strip() or not self.source.strip():
            raise ValueError("witness identity/source must be non-empty")
        if any(not math.isfinite(value) for value in self.coordinates):
            raise ValueError("witness coordinates must be finite")
        _validate_sha256(self.physical_state_sha256, field="physical_state_sha256")
        for field_name in ("fast_residual_norm", "independent_residual_norm"):
            value = float(getattr(self, field_name))
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{field_name} must be finite and nonnegative")
        if self.fast_rank < 0 or self.independent_rank < 0:
            raise ValueError("witness ranks must be nonnegative")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "witness_id": self.witness_id,
            "source": self.source,
            "coordinates": list(self.coordinates),
            "physical_state_sha256": self.physical_state_sha256,
            "fast_residual_norm": self.fast_residual_norm,
            "independent_residual_norm": self.independent_residual_norm,
            "fast_rank": self.fast_rank,
            "independent_rank": self.independent_rank,
        }


@dataclass(frozen=True, slots=True)
class ComponentEdgeEvidence:
    edge_id: str
    node_a: str
    node_b: str
    evidence_kind: str
    artifact_sha256: str

    def __post_init__(self) -> None:
        for field_name in ("edge_id", "node_a", "node_b", "evidence_kind"):
            if not str(getattr(self, field_name)).strip():
                raise ValueError(f"component edge {field_name} must be non-empty")
        if self.node_a == self.node_b:
            raise ValueError("component edge endpoints must differ")
        if self.evidence_kind == "BOX_ADJACENCY_ONLY":
            raise ValueError("box adjacency alone is not component evidence")
        _validate_sha256(self.artifact_sha256, field="artifact_sha256")

    def to_json_dict(self) -> dict[str, str]:
        return {
            "edge_id": self.edge_id,
            "node_a": self.node_a,
            "node_b": self.node_b,
            "evidence_kind": self.evidence_kind,
            "artifact_sha256": self.artifact_sha256,
        }


@dataclass(frozen=True, slots=True)
class GlobalAccountingRecord:
    geometry_sha256: str
    intrinsic_sha256: str
    domain_sha256: str
    backend: BackendIdentity
    evidence_scope: EvidenceScope
    outcome: DomainOutcome
    regions: tuple[DomainRegion, ...]
    witnesses: tuple[WitnessEvidence, ...] = ()
    candidate_component_count: int | None = None
    certified_component_count: int | None = None
    component_graph_complete: bool = False
    component_edges: tuple[ComponentEdgeEvidence, ...] = ()
    unresolved_obligations: tuple[str, ...] = ()
    no_assembly: bool = False
    provenance: str = MECHANISM_PROVENANCE
    accepted_for_reconstruction: bool = False
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        for field_name in ("geometry_sha256", "intrinsic_sha256", "domain_sha256"):
            _validate_sha256(str(getattr(self, field_name)), field=field_name)
        if not self.regions:
            raise ValueError("global accounting requires a domain-region ledger")
        if self.candidate_component_count is not None and self.candidate_component_count < 0:
            raise ValueError("candidate_component_count must be nonnegative")
        if self.certified_component_count is not None and self.certified_component_count < 0:
            raise ValueError("certified_component_count must be nonnegative")
        if any(not item.strip() for item in self.unresolved_obligations):
            raise ValueError("unresolved obligations must be non-empty strings")
        if self.provenance != MECHANISM_PROVENANCE:
            raise ValueError("SF4 global records must remain mechanism_explorer_only")
        if self.accepted_for_reconstruction:
            raise ValueError("SF4 global records cannot be accepted for reconstruction")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported global-accounting schema {self.schema_version!r}")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "geometry_sha256": self.geometry_sha256,
            "intrinsic_sha256": self.intrinsic_sha256,
            "domain_sha256": self.domain_sha256,
            "backend": self.backend.to_json_dict(),
            "evidence_scope": self.evidence_scope.value,
            "outcome": self.outcome.value,
            "regions": [region.to_json_dict() for region in self.regions],
            "witnesses": [witness.to_json_dict() for witness in self.witnesses],
            "candidate_component_count": self.candidate_component_count,
            "certified_component_count": self.certified_component_count,
            "component_graph_complete": self.component_graph_complete,
            "component_edges": [edge.to_json_dict() for edge in self.component_edges],
            "unresolved_obligations": list(self.unresolved_obligations),
            "no_assembly": self.no_assembly,
            "provenance": self.provenance,
            "accepted_for_reconstruction": self.accepted_for_reconstruction,
        }


@dataclass(frozen=True, slots=True)
class AccountingVerification:
    valid: bool
    specimen_domain_certified: bool
    no_assembly_supported: bool
    errors: tuple[str, ...]


def verify_global_accounting(
    record: GlobalAccountingRecord,
    *,
    expected_geometry_sha256: str | None = None,
    expected_intrinsic_sha256: str | None = None,
    expected_domain_sha256: str | None = None,
) -> AccountingVerification:
    """Verify evidence structure without trusting backend status fields."""

    errors: list[str] = []
    if (
        expected_geometry_sha256 is not None
        and record.geometry_sha256 != expected_geometry_sha256
    ):
        errors.append("stale or mismatched geometry hash")
    if (
        expected_intrinsic_sha256 is not None
        and record.intrinsic_sha256 != expected_intrinsic_sha256
    ):
        errors.append("stale or mismatched intrinsic geometry hash")
    if expected_domain_sha256 is not None and record.domain_sha256 != expected_domain_sha256:
        errors.append("stale or mismatched domain hash")
    by_id = {region.region_id: region for region in record.regions}
    if len(by_id) != len(record.regions):
        errors.append("duplicate region ids")
    roots = tuple(region for region in record.regions if region.parent_id is None)
    if len(roots) != 1:
        errors.append("ledger must contain exactly one root region")
    for region in record.regions:
        if region.parent_id is not None:
            parent = by_id.get(region.parent_id)
            if parent is None:
                errors.append(f"region {region.region_id} references a missing parent")
            elif region.region_id not in parent.children:
                errors.append(f"region {region.region_id} is absent from its parent children")
        for child_id in region.children:
            child = by_id.get(child_id)
            if child is None:
                errors.append(f"region {region.region_id} references missing child {child_id}")
            elif child.parent_id != region.region_id:
                errors.append(f"child {child_id} has an inconsistent parent")
        if len(region.children) == 2:
            children = tuple(by_id.get(child_id) for child_id in region.children)
            if all(child is not None for child in children):
                first = children[0]
                second = children[1]
                if first is not None and second is not None:
                    errors.extend(_partition_errors(region, first, second))

    if roots:
        reached = _reachable_region_ids(roots[0].region_id, by_id)
        missing = set(by_id) - reached
        if missing:
            errors.append(f"unreachable ledger regions: {sorted(missing)}")

    leaves = tuple(region for region in record.regions if region.is_leaf)
    unresolved = tuple(
        region for region in leaves if region.disposition is RegionDisposition.UNRESOLVED
    )
    if record.evidence_scope is EvidenceScope.DISCOVERY_ONLY:
        if record.no_assembly or record.outcome is DomainOutcome.EMPTY:
            errors.append("discovery-only evidence cannot support an empty-domain claim")
        if record.certified_component_count is not None or record.component_graph_complete:
            errors.append("discovery-only evidence cannot certify component completeness")
    if (
        record.evidence_scope is EvidenceScope.NUMERICAL_DOMAIN_AUDIT
        and (record.no_assembly or record.certified_component_count is not None)
    ):
        errors.append("a numerical domain audit cannot issue certified global claims")
    if record.evidence_scope is EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED:
        if not record.backend.certifying:
            errors.append("specimen-domain certification requires a certifying backend")
        if unresolved:
            errors.append("specimen-domain certification cannot retain unresolved leaves")
        if record.unresolved_obligations:
            errors.append("specimen-domain certification cannot retain open obligations")
        if record.outcome is DomainOutcome.UNRESOLVED:
            errors.append("specimen-domain certification requires a resolved domain outcome")

    if record.outcome is DomainOutcome.FEASIBLE and not record.witnesses:
        errors.append("feasible outcome requires an independently checked witness")
    if (
        record.evidence_scope is EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED
        and record.outcome is DomainOutcome.FEASIBLE
    ):
        if not any(region.disposition is RegionDisposition.COVERED for region in leaves):
            errors.append("certified feasible domain requires at least one covered solution region")
        if record.certified_component_count is None or record.certified_component_count < 1:
            errors.append("certified feasible domain requires a positive component count")
        if not record.component_graph_complete:
            errors.append("certified feasible domain requires a complete component graph")
    if record.outcome is DomainOutcome.EMPTY:
        if not record.no_assembly:
            errors.append("empty outcome must explicitly carry no_assembly=true")
        if record.witnesses:
            errors.append("an empty-domain record cannot contain a feasible witness")
    if record.no_assembly:
        if record.evidence_scope is not EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED:
            errors.append("no_assembly requires specimen-domain certified evidence")
        if record.outcome is not DomainOutcome.EMPTY:
            errors.append("no_assembly requires an EMPTY outcome")
        if any(region.disposition is not RegionDisposition.EXCLUDED for region in leaves):
            errors.append("no_assembly requires every ledger leaf to be excluded")
        if record.certified_component_count != 0 or not record.component_graph_complete:
            errors.append("certified empty domain requires a complete zero-component graph")

    if record.certified_component_count is not None:
        if record.evidence_scope is not EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED:
            errors.append("certified component counts require specimen-domain evidence")
        if not record.component_graph_complete:
            errors.append("certified component counts require a complete component graph")
    if record.component_graph_complete and record.certified_component_count is None:
        errors.append("a complete component graph requires a certified component count")

    valid = not errors
    certified = (
        valid
        and record.evidence_scope is EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED
        and not unresolved
        and not record.unresolved_obligations
    )
    return AccountingVerification(
        valid=valid,
        specimen_domain_certified=certified,
        no_assembly_supported=certified and record.no_assembly,
        errors=tuple(errors),
    )


def _partition_errors(
    parent: DomainRegion,
    first: DomainRegion,
    second: DomainRegion,
) -> list[str]:
    if len(parent.bounds) != len(first.bounds) or len(parent.bounds) != len(second.bounds):
        return [f"children of {parent.region_id} have the wrong dimension"]
    differing: list[int] = []
    for index, (parent_bound, left_bound, right_bound) in enumerate(
        zip(parent.bounds, first.bounds, second.bounds, strict=True)
    ):
        if left_bound == right_bound == parent_bound:
            continue
        differing.append(index)
    if len(differing) != 1:
        return [f"children of {parent.region_id} do not form one binary split"]
    axis = differing[0]
    left, right = sorted((first.bounds[axis], second.bounds[axis]))
    parent_bound = parent.bounds[axis]
    if left[0] != parent_bound[0] or right[1] != parent_bound[1] or left[1] != right[0]:
        return [f"children of {parent.region_id} leave a gap or overlap"]
    for index in range(len(parent.bounds)):
        if index == axis:
            continue
        if first.bounds[index] != parent.bounds[index] or second.bounds[index] != parent.bounds[index]:
            return [f"children of {parent.region_id} alter nonsplit bounds"]
    return []


def _reachable_region_ids(start: str, by_id: dict[str, DomainRegion]) -> set[str]:
    reached: set[str] = set()
    pending = [start]
    while pending:
        region_id = pending.pop()
        if region_id in reached or region_id not in by_id:
            continue
        reached.add(region_id)
        pending.extend(by_id[region_id].children)
    return reached


def _validate_sha256(value: str | None, *, field: str) -> None:
    if value is None or len(value) != 64:
        raise ValueError(f"{field} must be a 64-character SHA-256 digest")
    try:
        int(value, 16)
    except ValueError as exc:
        raise ValueError(f"{field} must be hexadecimal") from exc


def accounting_json_dict(value: GlobalAccountingRecord) -> dict[str, Any]:
    """Typed helper retained for exporters without weakening record validation."""

    return value.to_json_dict()


__all__ = [
    "AccountingVerification",
    "BackendIdentity",
    "Bounds",
    "ComponentEdgeEvidence",
    "DomainOutcome",
    "DomainRegion",
    "EvidenceScope",
    "GlobalAccountingRecord",
    "RegionDisposition",
    "WitnessEvidence",
    "accounting_json_dict",
    "verify_global_accounting",
]
