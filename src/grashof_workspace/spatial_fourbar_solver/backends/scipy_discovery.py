"""Deterministic Sobol assembly discovery with explicitly non-global scope."""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass

import numpy as np
import scipy
from scipy.optimize import least_squares
from scipy.stats import qmc

from grashof_workspace.spatial_experiments.l5_behavior_atlas.models import (
    canonical_json_sha256,
)

from ..assembly import (
    PhysicalState,
    ReducedProblem,
    certify_polygon_exclusion,
    lift_reduced_coordinates,
    physical_state,
    physical_state_distance,
    reduced_global_problem,
)
from ..constraints import FastLoopProblem, IndependentBodyProblem
from ..corpus import physical_domain_payload
from ..derivatives import rank_summary
from ..models import SpatialFourBarGeometry
from ..physical_domain import declared_domain_bounds, select_admissible_seed_lift
from .base import (
    BackendIdentity,
    DomainOutcome,
    DomainRegion,
    EvidenceScope,
    GlobalAccountingRecord,
    RegionDisposition,
    WitnessEvidence,
    verify_global_accounting,
)


@dataclass(frozen=True, slots=True)
class DiscoverySettings:
    program_seed: int = 20261208
    sobol_power: int = 3
    maximum_function_evaluations: int = 300
    reduced_residual_tolerance: float = 1e-9
    fast_residual_tolerance: float = 1e-8
    independent_residual_tolerance: float = 1e-8
    state_translation_tolerance: float = 1e-7
    state_rotation_tolerance: float = 1e-7

    def __post_init__(self) -> None:
        if self.program_seed < 0 or self.sobol_power < 0:
            raise ValueError("discovery seeds/powers must be nonnegative")
        if self.maximum_function_evaluations <= 0:
            raise ValueError("maximum_function_evaluations must be positive")
        for field_name in (
            "reduced_residual_tolerance",
            "fast_residual_tolerance",
            "independent_residual_tolerance",
            "state_translation_tolerance",
            "state_rotation_tolerance",
        ):
            value = float(getattr(self, field_name))
            if not math.isfinite(value) or value <= 0.0:
                raise ValueError(f"{field_name} must be finite and positive")

    def to_json_dict(self) -> dict[str, object]:
        return {
            "program_seed": self.program_seed,
            "sobol_power": self.sobol_power,
            "maximum_function_evaluations": self.maximum_function_evaluations,
            "reduced_residual_tolerance": self.reduced_residual_tolerance,
            "fast_residual_tolerance": self.fast_residual_tolerance,
            "independent_residual_tolerance": self.independent_residual_tolerance,
            "state_translation_tolerance": self.state_translation_tolerance,
            "state_rotation_tolerance": self.state_rotation_tolerance,
        }


@dataclass(frozen=True, slots=True)
class DiscoveryAttempt:
    attempt_id: str
    source: str
    driver_index: int
    converged: bool
    reduced_residual_norm: float
    reason: str


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    accounting: GlobalAccountingRecord
    attempts: tuple[DiscoveryAttempt, ...]
    raw_candidate_count: int
    deduplicated_witness_count: int


@dataclass(frozen=True, slots=True)
class _Candidate:
    coordinates: tuple[float, float, float, float, float, float, float]
    state: PhysicalState
    fast_residual_norm: float
    independent_residual_norm: float
    fast_rank: int
    independent_rank: int
    source: str


class SciPySobolDiscoveryBackend:
    """Find candidate assemblies without issuing completeness or empty claims."""

    @property
    def identity(self) -> BackendIdentity:
        return BackendIdentity(
            name="scipy_sobol_reduced_discovery",
            version=scipy.__version__,
            method="fixed-driver Sobol solves on exact reduced cut-joint equations",
            certifying=False,
        )

    def account(
        self,
        geometry: SpatialFourBarGeometry,
        *,
        settings: DiscoverySettings | None = None,
    ) -> DiscoveryResult:
        actual_settings = DiscoverySettings() if settings is None else settings
        problem = reduced_global_problem(geometry)
        dimension = problem.ambient_dimension
        seed = _stable_sobol_seed(geometry, actual_settings)
        sampler = qmc.Sobol(d=dimension, scramble=True, seed=seed)
        unit_samples = sampler.random_base2(m=actual_settings.sobol_power)
        samples = [np.zeros(dimension, dtype=float)]
        samples.extend(np.asarray(2.0 * math.pi * row - math.pi, dtype=float) for row in unit_samples)

        attempts: list[DiscoveryAttempt] = []
        candidates: list[_Candidate] = []
        for attempt_index, initial in enumerate(samples):
            driver = attempt_index % dimension
            source = "planted_zero" if attempt_index == 0 else "sobol_fixed_driver"
            reduced, converged, residual_norm, reason = _solve_fixed_driver(
                problem,
                initial,
                driver_index=driver,
                settings=actual_settings,
            )
            attempts.append(
                DiscoveryAttempt(
                    attempt_id=f"attempt-{attempt_index:04d}",
                    source=source,
                    driver_index=driver,
                    converged=converged,
                    reduced_residual_norm=residual_norm,
                    reason=reason,
                )
            )
            if not converged:
                continue
            candidate = _verified_candidate(
                geometry,
                problem,
                reduced,
                source=source,
                settings=actual_settings,
            )
            if candidate is not None:
                candidates.append(candidate)

        deduplicated = _deduplicate_candidates(candidates, settings=actual_settings)
        witnesses = tuple(
            WitnessEvidence(
                witness_id=f"witness-{index:04d}",
                source=item.source,
                coordinates=item.coordinates,
                physical_state_sha256=item.state.state_sha256,
                fast_residual_norm=item.fast_residual_norm,
                independent_residual_norm=item.independent_residual_norm,
                fast_rank=item.fast_rank,
                independent_rank=item.independent_rank,
            )
            for index, item in enumerate(deduplicated)
        )
        domain = physical_domain_payload(geometry)
        limited_domain = any(
            coordinate.physical_limit is not None
            for joint in geometry.joints
            for coordinate in joint.coordinates
        )
        record = GlobalAccountingRecord(
            geometry_sha256=geometry.geometry_sha256,
            intrinsic_sha256=geometry.intrinsic_sha256,
            domain_sha256=canonical_json_sha256(domain),
            backend=self.identity,
            evidence_scope=EvidenceScope.DISCOVERY_ONLY,
            outcome=DomainOutcome.FEASIBLE if witnesses else DomainOutcome.UNRESOLVED,
            regions=(
                DomainRegion(
                    region_id="declared-physical-domain" if limited_domain else "full-periodic-domain",
                    parent_id=None,
                    bounds=declared_domain_bounds(geometry),
                    disposition=RegionDisposition.UNRESOLVED,
                    reason="Sobol/local discovery does not cover or exclude the full domain",
                ),
            ),
            witnesses=witnesses,
            candidate_component_count=None,
            certified_component_count=None,
            component_graph_complete=False,
            unresolved_obligations=(
                "whole-domain branch-and-prune coverage not executed",
                "component connectivity and separation not certified",
            ) + (
                (
                    (
                        "limited-domain candidates are admission-filtered; constrained search "
                        "and additional nonperiodic lifts are not covered"
                    ),
                )
                if limited_domain else ()
            ),
            no_assembly=False,
        )
        verification = verify_global_accounting(record)
        if not verification.valid:
            raise AssertionError(f"invalid discovery accounting: {verification.errors}")
        return DiscoveryResult(
            accounting=record,
            attempts=tuple(attempts),
            raw_candidate_count=len(candidates),
            deduplicated_witness_count=len(deduplicated),
        )


def certified_polygon_exclusion_accounting(
    geometry: SpatialFourBarGeometry,
) -> GlobalAccountingRecord:
    """Issue a certified empty record only from the global polygon proof."""

    certificate = certify_polygon_exclusion(geometry)
    if certificate is None:
        raise ValueError("geometry has no certified center-distance exclusion")
    domain = physical_domain_payload(geometry)
    record = GlobalAccountingRecord(
        geometry_sha256=geometry.geometry_sha256,
        intrinsic_sha256=geometry.intrinsic_sha256,
        domain_sha256=canonical_json_sha256(domain),
        backend=BackendIdentity(
            name="sf4_exact_polygon_exclusion",
            version="1",
            method="exact binary-rational distance enclosures and polygon inequality",
            certifying=True,
        ),
        evidence_scope=EvidenceScope.SPECIMEN_DOMAIN_CERTIFIED,
        outcome=DomainOutcome.EMPTY,
        regions=(
            DomainRegion(
                region_id=(
                    "declared-physical-domain"
                    if any(
                        coordinate.physical_limit is not None
                        for joint in geometry.joints
                        for coordinate in joint.coordinates
                    )
                    else "full-periodic-domain"
                ),
                parent_id=None,
                bounds=declared_domain_bounds(geometry),
                disposition=RegionDisposition.EXCLUDED,
                proof_kind=certificate.proof_kind,
                artifact_sha256=certificate.certificate_sha256,
            ),
        ),
        witnesses=(),
        candidate_component_count=0,
        certified_component_count=0,
        component_graph_complete=True,
        unresolved_obligations=(),
        no_assembly=True,
    )
    verification = verify_global_accounting(record)
    if not verification.no_assembly_supported:
        raise AssertionError(f"invalid exclusion accounting: {verification.errors}")
    return record


def _solve_fixed_driver(
    problem: ReducedProblem,
    initial: np.ndarray,
    *,
    driver_index: int,
    settings: DiscoverySettings,
) -> tuple[np.ndarray, bool, float, str]:
    dimension = problem.ambient_dimension
    if initial.shape != (dimension,):
        raise ValueError("initial reduced seed has the wrong dimension")
    free = tuple(index for index in range(dimension) if index != driver_index)
    fixed = float(initial[driver_index])

    def assemble(values: np.ndarray) -> np.ndarray:
        point = np.empty(dimension, dtype=float)
        point[driver_index] = fixed
        point[np.asarray(free, dtype=int)] = values
        return point

    def residual(values: np.ndarray) -> np.ndarray:
        return np.asarray(problem.residual(assemble(values)), dtype=float)

    solved = least_squares(
        residual,
        initial[np.asarray(free, dtype=int)],
        method="trf",
        max_nfev=settings.maximum_function_evaluations,
        ftol=1e-12,
        xtol=1e-12,
        gtol=1e-12,
    )
    point = _wrap_angles(assemble(np.asarray(solved.x, dtype=float)))
    residual_norm = float(np.linalg.norm(np.asarray(problem.residual(point))))
    converged = bool(
        solved.success
        and math.isfinite(residual_norm)
        and residual_norm <= settings.reduced_residual_tolerance
    )
    reason = "accepted_reduced_root" if converged else f"local_solve:{solved.status}:{solved.message}"
    return point, converged, residual_norm, reason


def _verified_candidate(
    geometry: SpatialFourBarGeometry,
    problem: ReducedProblem,
    reduced: np.ndarray,
    *,
    source: str,
    settings: DiscoverySettings,
) -> _Candidate | None:
    lifted = lift_reduced_coordinates(problem, reduced)
    admitted = select_admissible_seed_lift(geometry, lifted)
    if admitted is None:
        return None
    # Keep the original unrestricted convention, but preserve physical lifts and
    # never turn an inadmissible nonperiodic coordinate into a valid one by wrap.
    q_values = _wrap_angles(np.asarray(lifted, dtype=float))
    for index, coordinate in enumerate(
        coordinate for joint in geometry.joints for coordinate in joint.coordinates
    ):
        if coordinate.physical_limit is not None or not coordinate.periodic:
            q_values[index] = admitted[index]
    fast = FastLoopProblem(geometry)
    independent = IndependentBodyProblem(geometry)
    fast_residual = float(np.linalg.norm(fast.residual(q_values)))
    pose_vector = independent.pose_vector_from_coordinates(q_values)
    independent_residual = float(np.linalg.norm(independent.residual(pose_vector)))
    if (
        not math.isfinite(fast_residual)
        or not math.isfinite(independent_residual)
        or fast_residual > settings.fast_residual_tolerance
        or independent_residual > settings.independent_residual_tolerance
    ):
        return None
    fast_rank = rank_summary(fast.jacobian(q_values)).rank
    independent_rank = rank_summary(independent.jacobian(pose_vector)).rank
    coordinates = tuple(float(value) for value in q_values)
    return _Candidate(
        coordinates=(
            coordinates[0],
            coordinates[1],
            coordinates[2],
            coordinates[3],
            coordinates[4],
            coordinates[5],
            coordinates[6],
        ),
        state=physical_state(geometry, q_values),
        fast_residual_norm=fast_residual,
        independent_residual_norm=independent_residual,
        fast_rank=fast_rank,
        independent_rank=independent_rank,
        source=source,
    )


def _deduplicate_candidates(
    candidates: list[_Candidate],
    *,
    settings: DiscoverySettings,
) -> tuple[_Candidate, ...]:
    ordered = sorted(
        candidates,
        key=lambda item: (
            item.fast_residual_norm + item.independent_residual_norm,
            item.coordinates,
        ),
    )
    retained: list[_Candidate] = []
    for candidate in ordered:
        duplicate = False
        for existing in retained:
            distance = physical_state_distance(candidate.state, existing.state)
            if (
                distance.maximum_translation_over_reference
                <= settings.state_translation_tolerance
                and distance.maximum_rotation_rad <= settings.state_rotation_tolerance
                and distance.maximum_universal_phase_rad <= settings.state_rotation_tolerance
                and distance.maximum_intermediate_rotation_rad
                <= settings.state_rotation_tolerance
            ):
                duplicate = True
                break
        if not duplicate:
            retained.append(candidate)
    return tuple(retained)


def _stable_sobol_seed(
    geometry: SpatialFourBarGeometry,
    settings: DiscoverySettings,
) -> int:
    payload = (
        f"sf4-sobol-discovery|{settings.program_seed}|{geometry.geometry_sha256}|"
        f"{canonical_json_sha256(settings.to_json_dict())}"
    )
    return int.from_bytes(hashlib.sha256(payload.encode("utf-8")).digest()[:4], "big")


def _wrap_angles(values: np.ndarray) -> np.ndarray:
    return np.asarray(np.arctan2(np.sin(values), np.cos(values)), dtype=float)


__all__ = [
    "DiscoveryAttempt",
    "DiscoveryResult",
    "DiscoverySettings",
    "SciPySobolDiscoveryBackend",
    "certified_polygon_exclusion_accounting",
]
