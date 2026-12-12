"""SF4-owned adaptive continuation with physical evidence contracts.

The numerical corrector and tangent construction reuse the shared V06H3
engine, but return, event, and ray-accounting policy is owned here. Both signed
rays are always retained and coordinate proximity alone is never a return.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import Enum
from typing import cast

import numpy as np
from numpy.typing import NDArray

from grashof_workspace.spatial4bar_explorer.geometry import JointKind
from grashof_workspace.spatial_experiments.branch_continuation import (
    BranchStep,
    ImplicitBranchProblem,
    branch_tangent,
    correct_pseudo_arclength,
    wrap_state,
)
from grashof_workspace.spatial_experiments.implicit_manifold import wrapped_delta

from .constraints import FastLoopProblem, IndependentBodyProblem, coordinate_slices
from .derivatives import rank_summary
from .geometry import BodyPose
from .physical_domain import (
    PhysicalDomainError,
    physical_domain_violations,
    select_admissible_seed_lift,
)

Array = NDArray[np.float64]


class SeedStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    CORRECTOR_FAILED = "CORRECTOR_FAILED"
    PHYSICAL_SINGULAR = "PHYSICAL_SINGULAR"
    CHART_TRANSITION_REQUIRED = "CHART_TRANSITION_REQUIRED"
    INDEPENDENT_AUDIT_FAILED = "INDEPENDENT_AUDIT_FAILED"
    INVALID = "INVALID"


class TerminationReason(str, Enum):
    RETURNED_PHYSICAL = "RETURNED_PHYSICAL"
    JOINT_LIMIT = "JOINT_LIMIT"
    SINGULAR_NEIGHBORHOOD = "SINGULAR_NEIGHBORHOOD"
    CHART_TRANSITION_REQUIRED = "CHART_TRANSITION_REQUIRED"
    CORRECTOR_BUDGET = "CORRECTOR_BUDGET"
    STEP_FLOOR = "STEP_FLOOR"
    RAY_BUDGET = "RAY_BUDGET"
    INVALID_SEED = "INVALID_SEED"
    INDEPENDENT_AUDIT_FAILED = "INDEPENDENT_AUDIT_FAILED"
    PHYSICAL_DOMAIN_FAILED = "PHYSICAL_DOMAIN_FAILED"


class EventKind(str, Enum):
    TURNING_A = "TURNING_A"
    TURNING_B = "TURNING_B"
    JOINT_LIMIT = "JOINT_LIMIT"
    S_CHART_TRANSITION_REQUIRED = "S_CHART_TRANSITION_REQUIRED"
    SINGULAR_BRACKET = "SINGULAR_BRACKET"
    NEAR_RETURN_REJECTED = "NEAR_RETURN_REJECTED"
    PHYSICAL_RETURN = "PHYSICAL_RETURN"
    PHYSICAL_DOMAIN_REJECTED = "PHYSICAL_DOMAIN_REJECTED"


@dataclass(frozen=True, slots=True)
class SF4ContinuationSettings:
    initial_step: float = 0.04
    minimum_step: float = 1e-5
    maximum_step: float = 0.1
    maximum_steps_per_ray: int = 512
    newton_max_iterations: int = 25
    maximum_step_reductions: int = 8
    maximum_tangent_rotation_rad: float = 0.5
    augmented_condition_limit: float = 1e12
    maximum_correction_to_step_ratio: float = 2.0
    easy_steps_before_growth: int = 4
    growth_factor: float = 1.5
    shrink_factor: float = 0.5
    singular_value_absolute_threshold: float = 1e-8
    event_localization_tolerance: float = 1e-8
    s_chart_transition_abs_cos_pitch_min: float = 0.1
    corrector_residual_tolerance: float = 1e-10
    corrector_gauge_tolerance: float = 1e-10
    independent_translation_tolerance: float = 1e-8
    independent_angular_tolerance: float = 1e-8
    physical_return_tolerance: float = 1e-6
    return_minimum_arclength: float = 1.5
    return_minimum_abs_tangent_dot: float = 0.99
    require_section_crossing: bool = True
    section_localization_tolerance: float = 1e-8

    def __post_init__(self) -> None:
        positive = (
            self.initial_step,
            self.minimum_step,
            self.maximum_step,
            self.maximum_tangent_rotation_rad,
            self.augmented_condition_limit,
            self.maximum_correction_to_step_ratio,
            self.growth_factor,
            self.shrink_factor,
            self.singular_value_absolute_threshold,
            self.event_localization_tolerance,
            self.s_chart_transition_abs_cos_pitch_min,
            self.corrector_residual_tolerance,
            self.corrector_gauge_tolerance,
            self.independent_translation_tolerance,
            self.independent_angular_tolerance,
            self.physical_return_tolerance,
            self.return_minimum_arclength,
            self.return_minimum_abs_tangent_dot,
            self.section_localization_tolerance,
        )
        if any(not math.isfinite(value) or value <= 0.0 for value in positive):
            raise ValueError("continuation settings must be finite and positive")
        if self.minimum_step > self.initial_step or self.initial_step > self.maximum_step:
            raise ValueError("continuation steps must satisfy minimum <= initial <= maximum")
        if self.maximum_steps_per_ray <= 0 or self.newton_max_iterations <= 0:
            raise ValueError("continuation iteration budgets must be positive")
        if self.maximum_step_reductions < 0 or self.easy_steps_before_growth <= 0:
            raise ValueError("invalid continuation adaptation counts")
        if self.growth_factor <= 1.0 or not 0.0 < self.shrink_factor < 1.0:
            raise ValueError("growth must exceed one and shrink must lie in (0, 1)")
        if not 0.0 < self.return_minimum_abs_tangent_dot <= 1.0:
            raise ValueError("return tangent threshold must lie in (0, 1]")
        if not 0.0 < self.s_chart_transition_abs_cos_pitch_min < 1.0:
            raise ValueError("S chart cosine threshold must lie in (0, 1)")

    @classmethod
    def from_solver_config(cls, payload: Mapping[str, object]) -> SF4ContinuationSettings:
        continuation = _mapping(payload.get("continuation"), path="continuation")
        cycle = _mapping(payload.get("cycle_return"), path="cycle_return")
        residuals = _mapping(payload.get("residuals"), path="residuals")
        return cls(
            initial_step=_number(continuation, "initial_step"),
            minimum_step=_number(continuation, "minimum_step"),
            maximum_step=_number(continuation, "maximum_step"),
            maximum_steps_per_ray=_integer(continuation, "maximum_steps_per_ray"),
            newton_max_iterations=_integer(continuation, "newton_max_iterations"),
            maximum_step_reductions=_integer(continuation, "maximum_step_reductions"),
            maximum_tangent_rotation_rad=_number(continuation, "maximum_tangent_rotation_rad"),
            augmented_condition_limit=_number(continuation, "augmented_condition_limit"),
            maximum_correction_to_step_ratio=_number(continuation, "maximum_correction_to_step_ratio"),
            easy_steps_before_growth=_integer(continuation, "easy_steps_before_growth"),
            growth_factor=_number(continuation, "growth_factor"),
            shrink_factor=_number(continuation, "shrink_factor"),
            singular_value_absolute_threshold=_number(continuation, "singular_value_absolute_threshold"),
            event_localization_tolerance=_number(continuation, "event_localization_tolerance"),
            s_chart_transition_abs_cos_pitch_min=_number(continuation, "s_chart_transition_abs_cos_pitch_min"),
            corrector_residual_tolerance=_number(residuals, "corrector_norm_max"),
            corrector_gauge_tolerance=_number(residuals, "corrector_norm_max"),
            independent_translation_tolerance=_number(residuals, "translation_over_reference_length_max"),
            independent_angular_tolerance=_number(residuals, "rotation_or_joint_axis_rad_max"),
            physical_return_tolerance=_number(cycle, "normalized_physical_state_max"),
            return_minimum_arclength=_number(cycle, "minimum_arclength"),
            return_minimum_abs_tangent_dot=_number(cycle, "minimum_abs_tangent_dot"),
            require_section_crossing=_boolean(cycle, "require_section_crossing"),
            section_localization_tolerance=_number(cycle, "section_localization_tolerance"),
        )


@dataclass(frozen=True, slots=True)
class SeedCorrection:
    status: SeedStatus
    initial_coordinates: tuple[float, ...]
    coordinates: tuple[float, ...] | None
    initial_residual_norm: float
    final_residual_norm: float
    iterations: int
    reason: str | None


@dataclass(frozen=True, slots=True)
class IndependentPointAudit:
    maximum_normalized_translation_error: float
    maximum_angular_constraint_error: float
    maximum_quaternion_norm_error: float
    residual_norm: float
    revolute_orientation_hemisphere_ok: bool


@dataclass(frozen=True, slots=True)
class PhysicalStateDistance:
    maximum_normalized_translation: float
    maximum_rotation_rad: float
    maximum_u_cross_rotation_rad: float

    @property
    def maximum(self) -> float:
        return max(
            self.maximum_normalized_translation,
            self.maximum_rotation_rad,
            self.maximum_u_cross_rotation_rad,
        )


@dataclass(frozen=True, slots=True)
class SF4BranchPoint:
    arclength: float
    coordinates: tuple[float, ...]
    lifted_coordinates: tuple[float, ...]
    tangent: tuple[float, ...]
    step_size: float
    newton_iterations: int
    fast_residual_norm: float
    smallest_singular_value: float
    independent_audit: IndependentPointAudit


@dataclass(frozen=True, slots=True)
class StepRejection:
    attempted_step_size: float
    reason: str
    residual_norm: float
    correction_norm: float
    candidate_coordinates: tuple[float, ...] | None


@dataclass(frozen=True, slots=True)
class ContinuationEvent:
    kind: EventKind
    arclength: float
    coordinates: tuple[float, ...]
    details: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class SF4RayTrace:
    direction: int
    points: tuple[SF4BranchPoint, ...]
    rejections: tuple[StepRejection, ...]
    events: tuple[ContinuationEvent, ...]
    termination: TerminationReason
    returned: bool

    @property
    def accepted_arclength(self) -> float:
        return self.points[-1].arclength if self.points else 0.0


@dataclass(frozen=True, slots=True)
class SF4ComponentTrace:
    problem_id: str
    geometry_sha256: str
    seed: SeedCorrection
    seed_tangent: tuple[float, ...] | None
    rays: tuple[SF4RayTrace, SF4RayTrace]
    settings: SF4ContinuationSettings

    @property
    def returned(self) -> bool:
        return any(ray.returned for ray in self.rays)


@dataclass(frozen=True, slots=True)
class OverlapEvidence:
    left_point_count: int
    right_point_count: int
    left_covered_fraction: float
    right_covered_fraction: float
    tolerance: float
    minimum_coverage: float = 0.8

    @property
    def mutually_recovered(self) -> bool:
        return (
            self.left_covered_fraction >= self.minimum_coverage
            and self.right_covered_fraction >= self.minimum_coverage
        )


@dataclass(frozen=True, slots=True)
class _PhysicalSamples:
    translations: Array
    rotations: Array
    u_cross_rotations: Array

    @property
    def count(self) -> int:
        return int(self.translations.shape[0])


@dataclass(frozen=True, slots=True)
class RefinementEvidence:
    divisors: tuple[int, ...]
    traces: tuple[SF4ComponentTrace, ...]
    return_labels_stable: bool
    termination_labels_stable: bool


@dataclass(frozen=True, slots=True)
class _StepOutcome:
    coordinates: Array | None
    tangent: Array
    step: BranchStep | None
    rejections: tuple[StepRejection, ...]


@dataclass(frozen=True, slots=True)
class _SingularEndpointEvidence:
    coordinates: tuple[float, ...]
    fast_rank: int
    fast_sigma_min: float
    fast_residual_norm: float
    independent_body_rank: int


@dataclass(frozen=True, slots=True)
class _SingularBracketEvidence:
    initial_left_coordinates: tuple[float, ...]
    initial_right_coordinates: tuple[float, ...]
    left: _SingularEndpointEvidence
    right: _SingularEndpointEvidence
    initial_width: float
    width: float
    iterations: int
    localization: str


def correct_arbitrary_seed(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    seed: Sequence[float] | Array,
    settings: SF4ContinuationSettings,
) -> SeedCorrection:
    initial = _array(seed).reshape(-1)
    initial_tuple = tuple(float(value) for value in initial)
    if initial.shape != (7,) or not np.all(np.isfinite(initial)):
        return SeedCorrection(SeedStatus.INVALID, initial_tuple, None, float("inf"), float("inf"), 0, "seed must contain seven finite coordinates")
    seed_lift = select_admissible_seed_lift(
        problem.geometry, initial, tolerance=settings.event_localization_tolerance
    )
    if seed_lift is None:
        return SeedCorrection(
            SeedStatus.INVALID, initial_tuple, None, float("inf"), float("inf"), 0,
            "seed has no admissible representative in the declared physical joint limits",
        )
    limited_indices = tuple(
        index
        for index, coordinate in enumerate(
            coordinate for joint in problem.geometry.joints for coordinate in joint.coordinates
        )
        if coordinate.physical_limit is not None
    )
    q = _array(wrap_state(initial, problem.periodic_coordinates))
    for index in limited_indices:
        q[index] = seed_lift[index]
    initial_norm = float(np.linalg.norm(problem.residual(q)))
    iterations = 0
    for iterations in range(settings.newton_max_iterations + 1):
        violations = physical_domain_violations(
            problem.geometry, q, tolerance=settings.event_localization_tolerance
        )
        if violations:
            return SeedCorrection(
                SeedStatus.CORRECTOR_FAILED, initial_tuple,
                tuple(float(value) for value in q), initial_norm,
                float(np.linalg.norm(problem.residual(q))), iterations,
                "seed projection left the physical domain: " + "; ".join(violations),
            )
        residual = _array(problem.residual(q))
        residual_norm = float(np.linalg.norm(residual))
        if not math.isfinite(residual_norm):
            return SeedCorrection(SeedStatus.INVALID, initial_tuple, None, initial_norm, residual_norm, iterations, "non-finite fast residual")
        jacobian = _array(problem.jacobian(q))
        if _s_chart_joint_ids(problem, q, settings):
            body_vector = independent.pose_vector_from_coordinates(q)
            body_rank = rank_summary(
                independent.jacobian(body_vector, step=1e-6)
            ).rank
            if body_rank == 20:
                return SeedCorrection(
                    SeedStatus.CHART_TRANSITION_REQUIRED,
                    initial_tuple,
                    tuple(float(value) for value in q),
                    initial_norm,
                    residual_norm,
                    iterations,
                    "S Euler chart is near its seam while the independent physical body rank is regular",
                )
        if rank_summary(jacobian).rank != 6:
            status, reason = _rank_loss_status(problem, independent, q, settings)
            return SeedCorrection(status, initial_tuple, tuple(float(value) for value in q), initial_norm, residual_norm, iterations, reason)
        if residual_norm <= settings.corrector_residual_tolerance:
            audit = _independent_audit(independent, q)
            if not _audit_passes(audit, settings):
                return SeedCorrection(SeedStatus.INDEPENDENT_AUDIT_FAILED, initial_tuple, tuple(float(value) for value in q), initial_norm, residual_norm, iterations, "corrected seed failed the independent body audit")
            return SeedCorrection(SeedStatus.ACCEPTED, initial_tuple, tuple(float(value) for value in q), initial_norm, residual_norm, iterations, None)
        correction: Array = _array(np.linalg.lstsq(jacobian, -residual, rcond=None)[0])
        candidate = q + correction
        q = _array(wrap_state(candidate, problem.periodic_coordinates))
        for index in limited_indices:
            q[index] = candidate[index]
    final_norm = float(np.linalg.norm(problem.residual(q)))
    return SeedCorrection(SeedStatus.CORRECTOR_FAILED, initial_tuple, tuple(float(value) for value in q), initial_norm, final_norm, iterations, "minimum-norm seed projection exhausted its Newton budget")


def trace_component(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    seed: Sequence[float] | Array,
    settings: SF4ContinuationSettings | None = None,
) -> SF4ComponentTrace:
    policy = settings or SF4ContinuationSettings()
    correction = correct_arbitrary_seed(problem, independent, seed, policy)
    return _trace_corrected_component(problem, independent, correction, policy)


def _trace_corrected_component(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    correction: SeedCorrection,
    policy: SF4ContinuationSettings,
) -> SF4ComponentTrace:
    """Trace a seed already corrected and independently checked on this target."""
    if correction.status is not SeedStatus.ACCEPTED or correction.coordinates is None:
        empty = SF4RayTrace(1, (), (), (), TerminationReason.INVALID_SEED, False)
        return SF4ComponentTrace(problem.problem_id, problem.geometry.geometry_sha256, correction, None, (empty, replace(empty, direction=-1)), policy)
    q0 = _array(correction.coordinates)
    try:
        tangent = _array(branch_tangent(_shared_problem(problem), q0))
    except ValueError as error:
        failed = replace(correction, status=SeedStatus.PHYSICAL_SINGULAR, reason=str(error))
        empty = SF4RayTrace(1, (), (), (), TerminationReason.INVALID_SEED, False)
        return SF4ComponentTrace(problem.problem_id, problem.geometry.geometry_sha256, failed, None, (empty, replace(empty, direction=-1)), policy)
    pivot = int(np.argmax(np.abs(tangent)))
    if float(tangent[pivot]) < 0.0:
        tangent = -tangent
    rays = (
        _trace_ray(problem, independent, q0, tangent, 1, policy),
        _trace_ray(problem, independent, q0, tangent, -1, policy),
    )
    return SF4ComponentTrace(problem.problem_id, problem.geometry.geometry_sha256, correction, tuple(float(value) for value in tangent), rays, policy)


def _trace_ray(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    seed: Array,
    seed_tangent: Array,
    direction: int,
    settings: SF4ContinuationSettings,
) -> SF4RayTrace:
    q_current = seed.copy()
    lifted_current = seed.copy()
    tangent_current = seed_tangent.copy()
    arclength = 0.0
    step_size = direction * settings.initial_step
    seed_point = _branch_point(
        problem,
        independent,
        arclength,
        seed,
        seed,
        seed_tangent,
        0.0,
        0,
        settings,
    )
    points: list[SF4BranchPoint] = [seed_point]
    rejections: list[StepRejection] = []
    events: list[ContinuationEvent] = []
    seed_poses = problem.reconstruct_body_poses(seed)
    left_seed = False
    easy_steps = 0
    previous_section = 0.0
    previous_designated = _designated_tangent_values(problem, tangent_current)

    for _ in range(settings.maximum_steps_per_ray):
        outcome = _take_configured_step(
            problem,
            q_current,
            tangent_current,
            step_size,
            settings,
        )
        rejections.extend(outcome.rejections)
        if outcome.coordinates is None or outcome.step is None:
            last = outcome.rejections[-1] if outcome.rejections else None
            if last is not None and last.reason == "singular_candidate":
                candidate = (
                    q_current
                    if last.candidate_coordinates is None
                    else _array(last.candidate_coordinates)
                )
                chart_ids = _s_chart_joint_ids(problem, candidate, settings)
                body_rank = _independent_body_rank(independent, candidate)
                if chart_ids and body_rank == 20:
                    events.append(
                        _event(
                            EventKind.S_CHART_TRANSITION_REQUIRED,
                            arclength,
                            candidate,
                            joint_ids=",".join(chart_ids),
                            body_rank=str(body_rank),
                            reason=(
                                "S Euler chart is near its seam while the "
                                "independent physical body rank is regular"
                            ),
                        )
                    )
                    termination = TerminationReason.CHART_TRANSITION_REQUIRED
                else:
                    bracket = _localize_singular_bracket(
                        problem,
                        independent,
                        q_current,
                        candidate,
                        settings,
                    )
                    right = _array(bracket.right.coordinates)
                    events.append(
                        _event(
                            EventKind.SINGULAR_BRACKET,
                            arclength
                            + float(
                                np.linalg.norm(
                                    wrapped_delta(
                                        right,
                                        q_current,
                                        problem.periodic_coordinates,
                                    )
                                )
                            ),
                            right,
                            classification=_singular_bracket_classification(bracket),
                            localization=bracket.localization,
                            localization_iterations=str(bracket.iterations),
                            initial_left_coordinates=_format_coordinates(
                                bracket.initial_left_coordinates
                            ),
                            initial_right_coordinates=_format_coordinates(
                                bracket.initial_right_coordinates
                            ),
                            left_coordinates=_format_coordinates(
                                bracket.left.coordinates
                            ),
                            right_coordinates=_format_coordinates(
                                bracket.right.coordinates
                            ),
                            initial_bracket_width=f"{bracket.initial_width:.17g}",
                            bracket_width=f"{bracket.width:.17g}",
                            target_width=(
                                f"{settings.event_localization_tolerance:.17g}"
                            ),
                            singular_value_threshold=(
                                f"{settings.singular_value_absolute_threshold:.17g}"
                            ),
                            left_fast_rank=str(bracket.left.fast_rank),
                            right_fast_rank=str(bracket.right.fast_rank),
                            left_fast_sigma_min=(
                                f"{bracket.left.fast_sigma_min:.17g}"
                            ),
                            right_fast_sigma_min=(
                                f"{bracket.right.fast_sigma_min:.17g}"
                            ),
                            left_fast_residual_norm=(
                                f"{bracket.left.fast_residual_norm:.17g}"
                            ),
                            right_fast_residual_norm=(
                                f"{bracket.right.fast_residual_norm:.17g}"
                            ),
                            left_independent_body_rank=(
                                str(bracket.left.independent_body_rank)
                            ),
                            right_independent_body_rank=(
                                str(bracket.right.independent_body_rank)
                            ),
                            left_s_chart_joint_ids=",".join(
                                _s_chart_joint_ids(
                                    problem,
                                    _array(bracket.left.coordinates),
                                    settings,
                                )
                            ),
                            right_s_chart_joint_ids=",".join(
                                _s_chart_joint_ids(problem, right, settings)
                            ),
                            reason=_singular_bracket_reason(bracket),
                        )
                    )
                    termination = TerminationReason.SINGULAR_NEIGHBORHOOD
            elif last is not None and abs(last.attempted_step_size) < settings.minimum_step:
                termination = TerminationReason.STEP_FLOOR
            else:
                termination = TerminationReason.CORRECTOR_BUDGET
            return SF4RayTrace(
                direction,
                tuple(points),
                tuple(rejections),
                tuple(events),
                termination,
                False,
            )

        q_next = _array(outcome.coordinates)
        tangent_next = _array(outcome.tangent)
        wrapped_step = wrapped_delta(q_next, q_current, problem.periodic_coordinates)
        lifted_next = lifted_current + wrapped_step
        actual_step = float(np.linalg.norm(wrapped_step))
        next_arclength = arclength + actual_step

        limit = _first_limit_crossing(problem, lifted_current, lifted_next)
        if limit is not None:
            coordinate_index, boundary = limit
            localized = _localize_fixed_coordinate(
                problem,
                lifted_current,
                lifted_next,
                coordinate_index,
                boundary,
                settings,
            )
            localized_tangent = _array(
                branch_tangent(
                    _shared_problem(problem), localized, previous=tangent_current
                )
            )
            localized_lift = lifted_current + wrapped_delta(
                localized, lifted_current, problem.periodic_coordinates
            )
            try:
                point = _branch_point(
                    problem,
                    independent,
                    next_arclength,
                    _array(wrap_state(localized, problem.periodic_coordinates)),
                    localized_lift,
                    localized_tangent,
                    outcome.step.step_size,
                    outcome.step.newton_iterations,
                    settings,
                )
            except PhysicalDomainError as error:
                rejections.append(
                    StepRejection(
                        outcome.step.step_size,
                        "physical_domain_failed",
                        outcome.step.constraint_residual,
                        outcome.step.correction_norm,
                        tuple(float(value) for value in localized),
                    )
                )
                events.append(
                    _event(
                        EventKind.PHYSICAL_DOMAIN_REJECTED,
                        arclength,
                        localized,
                        reason=str(error),
                    )
                )
                return SF4RayTrace(
                    direction,
                    tuple(points),
                    tuple(rejections),
                    tuple(events),
                    TerminationReason.PHYSICAL_DOMAIN_FAILED,
                    False,
                )
            points.append(point)
            coordinate_name = problem.geometry.coordinate_names[coordinate_index]
            events.append(
                _event(
                    EventKind.JOINT_LIMIT,
                    point.arclength,
                    _array(point.coordinates),
                    coordinate=coordinate_name,
                    boundary=f"{boundary:.17g}",
                )
            )
            return SF4RayTrace(
                direction,
                tuple(points),
                tuple(rejections),
                tuple(events),
                TerminationReason.JOINT_LIMIT,
                False,
            )

        try:
            point = _branch_point(
                problem,
                independent,
                next_arclength,
                q_next,
                lifted_next,
                tangent_next,
                outcome.step.step_size,
                outcome.step.newton_iterations,
                settings,
            )
        except ValueError as error:
            domain_failed = isinstance(error, PhysicalDomainError)
            rejections.append(
                StepRejection(
                    outcome.step.step_size,
                    "physical_domain_failed" if domain_failed else "independent_audit_failed",
                    outcome.step.constraint_residual,
                    outcome.step.correction_norm,
                    tuple(float(value) for value in q_next),
                )
            )
            events.append(
                _event(
                    (
                        EventKind.PHYSICAL_DOMAIN_REJECTED
                        if domain_failed else EventKind.SINGULAR_BRACKET
                    ),
                    arclength,
                    q_next,
                    reason=str(error),
                )
            )
            return SF4RayTrace(
                direction,
                tuple(points),
                tuple(rejections),
                tuple(events),
                (
                    TerminationReason.PHYSICAL_DOMAIN_FAILED
                    if domain_failed else TerminationReason.INDEPENDENT_AUDIT_FAILED
                ),
                False,
            )

        chart_ids = _s_chart_joint_ids(problem, q_next, settings)
        if chart_ids:
            body_vector = independent.pose_vector_from_coordinates(q_next)
            body_rank = rank_summary(independent.jacobian(body_vector, step=1e-6)).rank
            if body_rank == 20:
                points.append(point)
                events.append(
                    _event(
                        EventKind.S_CHART_TRANSITION_REQUIRED,
                        next_arclength,
                        q_next,
                        joint_ids=",".join(chart_ids),
                        body_rank=str(body_rank),
                        physical_endpoint="false",
                    )
                )
                return SF4RayTrace(
                    direction,
                    tuple(points),
                    tuple(rejections),
                    tuple(events),
                    TerminationReason.CHART_TRANSITION_REQUIRED,
                    False,
                )

        current_designated = _designated_tangent_values(problem, tangent_next)
        for axis, old_value, new_value, event_kind in (
            ("a", previous_designated[0], current_designated[0], EventKind.TURNING_A),
            ("b", previous_designated[1], current_designated[1], EventKind.TURNING_B),
        ):
            if old_value * new_value < 0.0:
                events.append(
                    _event(
                        event_kind,
                        next_arclength,
                        q_next,
                        axis=axis,
                        derivative_before=f"{old_value:.17g}",
                        derivative_after=f"{new_value:.17g}",
                        localization="accepted_step_bracket",
                    )
                )

        distance = _physical_distance_from_poses(
            problem,
            seed_poses,
            problem.reconstruct_body_poses(q_next),
            seed,
            q_next,
        )
        if distance.maximum > 10.0 * settings.physical_return_tolerance:
            left_seed = True
        section = float(
            np.dot(
                seed_tangent,
                wrapped_delta(q_next, seed, problem.periodic_coordinates),
            )
        )
        crossed_section = (
            abs(previous_section) > settings.section_localization_tolerance
            and previous_section * section <= 0.0
        )
        return_candidate = (
            left_seed
            and next_arclength >= settings.return_minimum_arclength
            and distance.maximum <= 0.2
            and (crossed_section or not settings.require_section_crossing)
        )
        if return_candidate:
            localization_failed = False
            try:
                localized = _localize_seed_section(
                    problem,
                    q_next,
                    seed,
                    seed_tangent,
                    settings,
                )
            except ValueError:
                localized = q_next
                localization_failed = True
            localized_tangent = _array(
                branch_tangent(
                    _shared_problem(problem), localized, previous=tangent_next
                )
            )
            localized_distance = physical_state_distance(problem, seed, localized)
            tangent_dot = abs(float(np.dot(seed_tangent, localized_tangent)))
            localized_section = abs(
                float(
                    np.dot(
                        seed_tangent,
                        wrapped_delta(
                            localized, seed, problem.periodic_coordinates
                        ),
                    )
                )
            )
            audit = _independent_audit(independent, localized)
            return_lift = lifted_next + wrapped_delta(
                localized, q_next, problem.periodic_coordinates
            )
            accepted_return = (
                not localization_failed
                and not physical_domain_violations(
                    problem.geometry,
                    return_lift,
                    tolerance=settings.event_localization_tolerance,
                )
                and localized_distance.maximum <= settings.physical_return_tolerance
                and tangent_dot >= settings.return_minimum_abs_tangent_dot
                and localized_section <= settings.section_localization_tolerance
                and float(np.linalg.norm(problem.residual(localized)))
                <= settings.corrector_residual_tolerance
                and _audit_passes(audit, settings)
            )
            if accepted_return:
                return_point = _branch_point(
                    problem,
                    independent,
                    next_arclength,
                    localized,
                    return_lift,
                    localized_tangent,
                    outcome.step.step_size,
                    outcome.step.newton_iterations,
                    settings,
                )
                points.extend((point, return_point))
                events.append(
                    _event(
                        EventKind.PHYSICAL_RETURN,
                        next_arclength,
                        localized,
                        physical_distance=f"{localized_distance.maximum:.17g}",
                        u_cross_distance=(
                            f"{localized_distance.maximum_u_cross_rotation_rad:.17g}"
                        ),
                        tangent_dot=f"{tangent_dot:.17g}",
                        section=f"{localized_section:.17g}",
                    )
                )
                return SF4RayTrace(
                    direction,
                    tuple(points),
                    tuple(rejections),
                    tuple(events),
                    TerminationReason.RETURNED_PHYSICAL,
                    True,
                )
            events.append(
                _event(
                    EventKind.NEAR_RETURN_REJECTED,
                    next_arclength,
                    localized,
                    physical_distance=f"{localized_distance.maximum:.17g}",
                    u_cross_distance=(
                        f"{localized_distance.maximum_u_cross_rotation_rad:.17g}"
                    ),
                    tangent_dot=f"{tangent_dot:.17g}",
                    section=f"{localized_section:.17g}",
                    localization=("failed" if localization_failed else "converged"),
                )
            )

        points.append(point)
        q_current = q_next
        lifted_current = lifted_next
        tangent_current = tangent_next
        arclength = next_arclength
        previous_section = section
        previous_designated = current_designated
        if (
            abs(outcome.step.step_size) >= 0.99 * abs(step_size)
            and outcome.step.correction_norm
            <= 0.25 * abs(outcome.step.step_size)
        ):
            easy_steps += 1
            if easy_steps >= settings.easy_steps_before_growth:
                step_size = direction * min(
                    settings.maximum_step,
                    abs(step_size) * settings.growth_factor,
                )
                easy_steps = 0
        else:
            easy_steps = 0
            if outcome.step.newton_iterations > 8:
                step_size = direction * max(
                    settings.minimum_step,
                    abs(step_size) * settings.shrink_factor,
                )

    return SF4RayTrace(
        direction,
        tuple(points),
        tuple(rejections),
        tuple(events),
        TerminationReason.RAY_BUDGET,
        False,
    )


def _take_configured_step(
    problem: FastLoopProblem,
    coordinates: Array,
    tangent: Array,
    signed_step: float,
    settings: SF4ContinuationSettings,
) -> _StepOutcome:
    sign = 1.0 if signed_step > 0.0 else -1.0
    base_magnitude = abs(signed_step)
    rejections: list[StepRejection] = []
    for reduction in range(settings.maximum_step_reductions + 1):
        magnitude = base_magnitude * settings.shrink_factor**reduction
        if magnitude < settings.minimum_step:
            rejections.append(
                StepRejection(sign * magnitude, "step_floor", math.inf, math.inf, None)
            )
            break
        attempted = sign * magnitude
        predictor = _array(
            wrap_state(
                coordinates + attempted * tangent,
                problem.periodic_coordinates,
            )
        )
        correction = correct_pseudo_arclength(
            _shared_problem(problem),
            predictor,
            tangent,
            max_iter=settings.newton_max_iterations,
            residual_tol=settings.corrector_residual_tolerance,
            gauge_tol=settings.corrector_gauge_tolerance,
        )
        candidate = None if correction.x is None else _array(correction.x)
        if not correction.accepted or candidate is None:
            rejections.append(
                _step_rejection(attempted, "corrector_failed", correction, candidate)
            )
            continue
        if correction.correction_norm > settings.maximum_correction_to_step_ratio * magnitude:
            rejections.append(
                _step_rejection(attempted, "large_correction", correction, candidate)
            )
            continue
        if (
            correction.condition_number is not None
            and correction.condition_number > settings.augmented_condition_limit
        ):
            rejections.append(
                _step_rejection(attempted, "ill_conditioned", correction, candidate)
            )
            continue
        report = rank_summary(problem.jacobian(candidate))
        smallest = report.singular_values[-1] if report.singular_values else 0.0
        if report.rank != 6 or smallest <= settings.singular_value_absolute_threshold:
            rejections.append(
                _step_rejection(attempted, "singular_candidate", correction, candidate)
            )
            continue
        try:
            next_tangent = _array(
                branch_tangent(
                    _shared_problem(problem), candidate, previous=tangent
                )
            )
        except ValueError:
            rejections.append(
                _step_rejection(attempted, "singular_candidate", correction, candidate)
            )
            continue
        alignment = float(np.clip(np.dot(tangent, next_tangent), -1.0, 1.0))
        rotation = math.acos(alignment)
        if rotation > settings.maximum_tangent_rotation_rad:
            rejections.append(
                _step_rejection(attempted, "tangent_rotation", correction, candidate)
            )
            continue
        actual = float(
            np.linalg.norm(
                wrapped_delta(candidate, coordinates, problem.periodic_coordinates)
            )
        )
        accepted = BranchStep(
            s=sign * actual,
            x_pred=correction.x_pred,
            x=tuple(float(value) for value in candidate),
            constraint_residual=correction.constraint_residual,
            gauge_residual=correction.gauge_residual,
            correction_norm=correction.correction_norm,
            step_size=attempted,
            newton_iterations=correction.newton_iterations,
            condition_number=correction.condition_number,
            rank=report.rank,
            nullity=report.nullity,
            tangent_alignment=alignment,
            accepted=True,
            rejection_reason=None,
        )
        return _StepOutcome(candidate, next_tangent, accepted, tuple(rejections))
    return _StepOutcome(None, tangent, None, tuple(rejections))


def _step_rejection(
    attempted: float,
    reason: str,
    correction: BranchStep,
    candidate: Array | None,
) -> StepRejection:
    return StepRejection(
        attempted,
        reason,
        correction.constraint_residual,
        correction.correction_norm,
        None if candidate is None else tuple(float(value) for value in candidate),
    )


def _branch_point(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    arclength: float,
    coordinates: Array,
    lifted_coordinates: Array,
    tangent: Array,
    step_size: float,
    newton_iterations: int,
    settings: SF4ContinuationSettings,
) -> SF4BranchPoint:
    violations = physical_domain_violations(
        problem.geometry, lifted_coordinates, tolerance=settings.event_localization_tolerance
    )
    if violations:
        raise PhysicalDomainError("accepted point outside physical domain: " + "; ".join(violations))
    audit = _independent_audit(independent, coordinates)
    if not _audit_passes(audit, settings):
        raise ValueError(
            "independent audit exceeds declared tolerances: "
            f"translation={audit.maximum_normalized_translation_error:.3e}, "
            f"angular={audit.maximum_angular_constraint_error:.3e}"
        )
    report = rank_summary(problem.jacobian(coordinates))
    smallest = report.singular_values[-1] if report.singular_values else 0.0
    return SF4BranchPoint(
        arclength=arclength,
        coordinates=tuple(float(value) for value in coordinates),
        lifted_coordinates=tuple(float(value) for value in lifted_coordinates),
        tangent=tuple(float(value) for value in tangent),
        step_size=step_size,
        newton_iterations=newton_iterations,
        fast_residual_norm=float(np.linalg.norm(problem.residual(coordinates))),
        smallest_singular_value=smallest,
        independent_audit=audit,
    )


def _independent_audit(
    independent: IndependentBodyProblem,
    coordinates: Array,
) -> IndependentPointAudit:
    pose_vector = independent.pose_vector_from_coordinates(coordinates)
    report = independent.error_report(pose_vector)
    return IndependentPointAudit(
        maximum_normalized_translation_error=report.maximum_normalized_translation_error,
        maximum_angular_constraint_error=report.maximum_angular_constraint_error,
        maximum_quaternion_norm_error=report.maximum_quaternion_norm_error,
        residual_norm=report.residual_norm,
        revolute_orientation_hemisphere_ok=report.revolute_orientation_hemisphere_ok,
    )


def _audit_passes(
    audit: IndependentPointAudit,
    settings: SF4ContinuationSettings,
) -> bool:
    values = (
        audit.maximum_normalized_translation_error,
        audit.maximum_angular_constraint_error,
        audit.maximum_quaternion_norm_error,
        audit.residual_norm,
    )
    return (
        all(math.isfinite(value) for value in values)
        and audit.maximum_normalized_translation_error
        <= settings.independent_translation_tolerance
        and audit.maximum_angular_constraint_error
        <= settings.independent_angular_tolerance
        and audit.maximum_quaternion_norm_error
        <= settings.independent_angular_tolerance
        and audit.revolute_orientation_hemisphere_ok
    )


def physical_state_distance(
    problem: FastLoopProblem,
    left_coordinates: Sequence[float] | Array,
    right_coordinates: Sequence[float] | Array,
) -> PhysicalStateDistance:
    left = problem.reconstruct_body_poses(_array(left_coordinates))
    right = problem.reconstruct_body_poses(_array(right_coordinates))
    return _physical_distance_from_poses(
        problem,
        left,
        right,
        _array(left_coordinates),
        _array(right_coordinates),
    )


def _physical_distance_from_poses(
    problem: FastLoopProblem,
    left: tuple[BodyPose, BodyPose, BodyPose, BodyPose],
    right: tuple[BodyPose, BodyPose, BodyPose, BodyPose],
    left_coordinates: Array,
    right_coordinates: Array,
) -> PhysicalStateDistance:
    right_by_id = {pose.body_id: pose for pose in right}
    translations: list[float] = []
    rotations: list[float] = []
    for left_pose in left:
        right_pose = right_by_id[left_pose.body_id]
        translation_left = np.asarray(left_pose.world_from_body.translation, dtype=float)
        translation_right = np.asarray(right_pose.world_from_body.translation, dtype=float)
        translations.append(
            float(np.linalg.norm(translation_right - translation_left))
            / problem.geometry.reference_length
        )
        rotation_left = np.asarray(left_pose.world_from_body.rotation, dtype=float)
        rotation_right = np.asarray(right_pose.world_from_body.rotation, dtype=float)
        rotations.append(_rotation_distance(rotation_left, rotation_right))
    left_crosses = _u_cross_rotations(problem, left, left_coordinates)
    right_crosses = _u_cross_rotations(problem, right, right_coordinates)
    cross_distances = tuple(
        _rotation_distance(left_cross, right_cross)
        for left_cross, right_cross in zip(left_crosses, right_crosses, strict=True)
    )
    return PhysicalStateDistance(
        max(translations),
        max(rotations),
        max(cross_distances, default=0.0),
    )


def _u_cross_rotations(
    problem: FastLoopProblem,
    poses: tuple[BodyPose, BodyPose, BodyPose, BodyPose],
    coordinates: Array,
) -> tuple[Array, ...]:
    pose_by_id = {pose.body_id: pose.world_from_body for pose in poses}
    q = np.asarray(coordinates, dtype=float).reshape(7)
    rotations: list[Array] = []
    for joint, coordinate_slice in zip(
        problem.geometry.joints,
        coordinate_slices(problem.geometry),
        strict=True,
    ):
        if joint.kind is not JointKind.U:
            continue
        body_rotation = np.asarray(
            pose_by_id[joint.body_a].rotation,
            dtype=float,
        )
        attachment_rotation = np.asarray(joint.attachment_a.rotation, dtype=float)
        first_angle = float(q[coordinate_slice.start])
        rotations.append(
            np.asarray(
                body_rotation @ attachment_rotation @ _rotation_x(first_angle),
                dtype=np.float64,
            )
        )
    return tuple(rotations)


def _rotation_x(angle: float) -> Array:
    sine, cosine = math.sin(angle), math.cos(angle)
    return np.asarray(
        ((1.0, 0.0, 0.0), (0.0, cosine, -sine), (0.0, sine, cosine)),
        dtype=np.float64,
    )


def _rotation_distance(left: Array, right: Array) -> float:
    relative = np.asarray(left, dtype=float).T @ np.asarray(right, dtype=float)
    cosine = float(np.clip(0.5 * (np.trace(relative) - 1.0), -1.0, 1.0))
    skew = np.asarray(
        (
            relative[2, 1] - relative[1, 2],
            relative[0, 2] - relative[2, 0],
            relative[1, 0] - relative[0, 1],
        ),
        dtype=float,
    )
    return math.atan2(0.5 * float(np.linalg.norm(skew)), cosine)


def _rank_loss_status(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    coordinates: Array,
    settings: SF4ContinuationSettings,
) -> tuple[SeedStatus, str]:
    chart_ids = _s_chart_joint_ids(problem, coordinates, settings)
    body_rank = _independent_body_rank(independent, coordinates)
    if chart_ids and body_rank == 20:
        return (
            SeedStatus.CHART_TRANSITION_REQUIRED,
            "S Euler chart is near its seam while the independent physical body rank is regular",
        )
    return (
        SeedStatus.PHYSICAL_SINGULAR,
        f"fast rank loss with independent body rank {body_rank}",
    )


def _independent_body_rank(
    independent: IndependentBodyProblem,
    coordinates: Array,
) -> int:
    pose_vector = independent.pose_vector_from_coordinates(coordinates)
    return rank_summary(independent.jacobian(pose_vector, step=1e-6)).rank


def _localize_singular_bracket(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    accepted_left: Array,
    corrected_right: Array,
    settings: SF4ContinuationSettings,
) -> _SingularBracketEvidence:
    left = _array(wrap_state(accepted_left, problem.periodic_coordinates))
    right = _array(wrap_state(corrected_right, problem.periodic_coordinates))
    initial_left = tuple(float(value) for value in left)
    initial_right = tuple(float(value) for value in right)
    initial_width = _singular_bracket_width(problem, left, right)
    left_rank, left_sigma = _fast_rank_and_sigma(problem, left)
    right_rank, right_sigma = _fast_rank_and_sigma(problem, right)
    left_regular = _is_regular_singular_endpoint(
        left_rank,
        left_sigma,
        settings,
    )
    right_regular = _is_regular_singular_endpoint(
        right_rank,
        right_sigma,
        settings,
    )
    localization = "invalid_initial_bracket"
    iterations = 0
    if left_regular and not right_regular:
        localization = "iteration_budget"
        maximum_iterations = max(32, 2 * settings.newton_max_iterations)
        for _ in range(maximum_iterations):
            width = _singular_bracket_width(problem, left, right)
            if width <= settings.event_localization_tolerance:
                localization = "converged"
                break
            chord = wrapped_delta(right, left, problem.periodic_coordinates)
            predictor = _array(
                wrap_state(left + 0.5 * chord, problem.periodic_coordinates)
            )
            correction = correct_pseudo_arclength(
                _shared_problem(problem),
                predictor,
                chord,
                max_iter=settings.newton_max_iterations,
                residual_tol=settings.corrector_residual_tolerance,
                gauge_tol=settings.corrector_gauge_tolerance,
            )
            iterations += 1
            if not correction.accepted or correction.x is None:
                localization = "corrector_failed"
                break
            midpoint = _array(correction.x)
            from_left = wrapped_delta(
                midpoint,
                left,
                problem.periodic_coordinates,
            )
            left_distance = float(np.linalg.norm(from_left))
            right_distance = _singular_bracket_width(problem, midpoint, right)
            fraction = float(np.dot(from_left, chord) / np.dot(chord, chord))
            if (
                not math.isfinite(fraction)
                or not 0.0 < fraction < 1.0
                or left_distance >= width
                or right_distance >= width
            ):
                localization = "corrector_left_bracket"
                break
            midpoint_rank, midpoint_sigma = _fast_rank_and_sigma(problem, midpoint)
            if _is_regular_singular_endpoint(
                midpoint_rank,
                midpoint_sigma,
                settings,
            ):
                left = midpoint
            else:
                right = midpoint
            if _singular_bracket_width(problem, left, right) >= width:
                localization = "no_bracket_contraction"
                break
        final_width = _singular_bracket_width(problem, left, right)
        if final_width <= settings.event_localization_tolerance:
            localization = "converged"
    left_evidence = _singular_endpoint_evidence(problem, independent, left)
    right_evidence = _singular_endpoint_evidence(problem, independent, right)
    return _SingularBracketEvidence(
        initial_left_coordinates=initial_left,
        initial_right_coordinates=initial_right,
        left=left_evidence,
        right=right_evidence,
        initial_width=initial_width,
        width=_singular_bracket_width(problem, left, right),
        iterations=iterations,
        localization=localization,
    )


def _singular_endpoint_evidence(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    coordinates: Array,
) -> _SingularEndpointEvidence:
    fast_rank, fast_sigma = _fast_rank_and_sigma(problem, coordinates)
    return _SingularEndpointEvidence(
        coordinates=tuple(float(value) for value in coordinates),
        fast_rank=fast_rank,
        fast_sigma_min=fast_sigma,
        fast_residual_norm=float(np.linalg.norm(problem.residual(coordinates))),
        independent_body_rank=_independent_body_rank(independent, coordinates),
    )


def _fast_rank_and_sigma(
    problem: FastLoopProblem,
    coordinates: Array,
) -> tuple[int, float]:
    report = rank_summary(problem.jacobian(coordinates))
    sigma = report.singular_values[-1] if report.singular_values else 0.0
    return report.rank, sigma


def _is_regular_singular_endpoint(
    fast_rank: int,
    fast_sigma_min: float,
    settings: SF4ContinuationSettings,
) -> bool:
    return (
        fast_rank == 6
        and fast_sigma_min > settings.singular_value_absolute_threshold
    )


def _singular_bracket_width(
    problem: FastLoopProblem,
    left: Array,
    right: Array,
) -> float:
    return float(
        np.linalg.norm(wrapped_delta(right, left, problem.periodic_coordinates))
    )


def _singular_bracket_classification(bracket: _SingularBracketEvidence) -> str:
    if bracket.right.fast_rank != 6:
        return "fast_rank_loss_candidate"
    if bracket.localization == "invalid_initial_bracket":
        return "unbracketed_tangent_failure"
    return "numerical_singular_value_threshold"


def _singular_bracket_reason(bracket: _SingularBracketEvidence) -> str:
    if bracket.right.fast_rank != 6:
        return (
            "fast rank loss candidate with independent body rank "
            f"{bracket.right.independent_body_rank}"
        )
    if bracket.localization != "invalid_initial_bracket":
        return (
            "fast singular-value threshold crossing; a numerical threshold "
            "alone does not certify a physical singularity"
        )
    return (
        "singular-candidate rejection did not establish a regular-to-near-"
        "singular threshold bracket"
    )


def _format_coordinates(coordinates: Sequence[float]) -> str:
    return ",".join(f"{value:.17g}" for value in coordinates)


def _s_chart_joint_ids(
    problem: FastLoopProblem,
    coordinates: Array,
    settings: SF4ContinuationSettings,
) -> tuple[str, ...]:
    q = np.asarray(coordinates, dtype=float).reshape(7)
    result: list[str] = []
    for joint, coordinate_slice in zip(
        problem.geometry.joints,
        coordinate_slices(problem.geometry),
        strict=True,
    ):
        if joint.kind is JointKind.S:
            pitch = float(q[coordinate_slice.start + 1])
            if abs(math.cos(pitch)) < settings.s_chart_transition_abs_cos_pitch_min:
                result.append(joint.joint_id)
    return tuple(result)


def _designated_tangent_values(
    problem: FastLoopProblem,
    tangent: Array,
) -> tuple[float, float]:
    index = {
        name: coordinate_index
        for coordinate_index, name in enumerate(problem.geometry.coordinate_names)
    }
    axes = problem.geometry.designated_axes
    return (
        axes[0].sign * float(tangent[index[axes[0].coordinate_name]]),
        axes[1].sign * float(tangent[index[axes[1].coordinate_name]]),
    )


def _first_limit_crossing(
    problem: FastLoopProblem,
    left: Array,
    right: Array,
) -> tuple[int, float] | None:
    coordinates = tuple(
        coordinate
        for joint in problem.geometry.joints
        for coordinate in joint.coordinates
    )
    candidates: list[tuple[float, int, float]] = []
    for index, coordinate in enumerate(coordinates):
        limit = coordinate.physical_limit
        if limit is None:
            continue
        for boundary, outside_sign in ((limit.lower, -1.0), (limit.upper, 1.0)):
            left_value = float(left[index] - boundary)
            right_value = float(right[index] - boundary)
            crossed = left_value * right_value < 0.0
            reached = right_value == 0.0 and left_value != 0.0
            departed_outward = left_value == 0.0 and outside_sign * right_value > 0.0
            if crossed or reached or departed_outward:
                denominator = abs(left_value) + abs(right_value)
                fraction = 0.0 if denominator == 0.0 else abs(left_value) / denominator
                candidates.append((fraction, index, boundary))
    if not candidates:
        return None
    _, index, boundary = min(candidates)
    return index, boundary


def _localize_fixed_coordinate(
    problem: FastLoopProblem,
    left: Array,
    right: Array,
    index: int,
    boundary: float,
    settings: SF4ContinuationSettings,
) -> Array:
    denominator = float(right[index] - left[index])
    fraction = 0.5 if denominator == 0.0 else (boundary - float(left[index])) / denominator
    q = left + float(np.clip(fraction, 0.0, 1.0)) * (right - left)
    q[index] = boundary
    row = np.zeros(7, dtype=float)
    row[index] = 1.0
    for _ in range(settings.newton_max_iterations):
        residual = np.concatenate((problem.residual(q), (q[index] - boundary,)))
        if float(np.linalg.norm(residual)) <= settings.event_localization_tolerance:
            return q
        augmented = np.vstack((problem.jacobian(q), row))
        correction, *_ = np.linalg.lstsq(augmented, -residual, rcond=None)
        q += correction
    raise ValueError("joint-limit localization exhausted its Newton budget")


def _localize_seed_section(
    problem: FastLoopProblem,
    start: Array,
    seed: Array,
    seed_tangent: Array,
    settings: SF4ContinuationSettings,
) -> Array:
    q = _array(start).copy()
    for iteration in range(settings.newton_max_iterations + 1):
        section = float(
            np.dot(
                seed_tangent,
                wrapped_delta(q, seed, problem.periodic_coordinates),
            )
        )
        fast = problem.residual(q)
        residual = np.concatenate((fast, (section,)))
        residual_norm = float(np.linalg.norm(residual))
        if (
            residual_norm <= settings.section_localization_tolerance
            and float(np.linalg.norm(fast)) <= settings.corrector_residual_tolerance
        ):
            return _array(wrap_state(q, problem.periodic_coordinates))
        if iteration == settings.newton_max_iterations:
            break
        augmented = np.vstack((problem.jacobian(q), seed_tangent))
        correction: Array = _array(np.linalg.lstsq(augmented, -residual, rcond=None)[0])
        q = _array(wrap_state(q + correction, problem.periodic_coordinates))
    raise ValueError(
        "section localization exhausted its Newton budget with residual "
        f"{residual_norm:.3e}"
    )


def _event(
    kind: EventKind,
    arclength: float,
    coordinates: Array,
    **details: str,
) -> ContinuationEvent:
    return ContinuationEvent(
        kind,
        arclength,
        tuple(float(value) for value in coordinates),
        tuple(sorted(details.items())),
    )


def compare_trace_overlap(
    problem: FastLoopProblem,
    left: SF4ComponentTrace,
    right: SF4ComponentTrace,
    *,
    tolerance: float = 1e-4,
    minimum_coverage: float = 0.8,
) -> OverlapEvidence:
    left_coordinates = tuple(
        point.coordinates for ray in left.rays for point in ray.points
    )
    right_coordinates = tuple(
        point.coordinates for ray in right.rays for point in ray.points
    )
    return compare_physical_coordinate_sets(
        problem,
        left_coordinates,
        right_coordinates,
        tolerance=tolerance,
        minimum_coverage=minimum_coverage,
    )


def compare_physical_coordinate_sets(
    problem: FastLoopProblem,
    left_coordinates: Sequence[Sequence[float]],
    right_coordinates: Sequence[Sequence[float]],
    *,
    tolerance: float = 1e-4,
    minimum_coverage: float = 0.8,
) -> OverlapEvidence:
    """Compare every supplied state against the other physical-state set."""

    if not math.isfinite(tolerance) or tolerance <= 0.0:
        raise ValueError("overlap tolerance must be finite and positive")
    if not math.isfinite(minimum_coverage) or not 0.0 < minimum_coverage <= 1.0:
        raise ValueError("minimum overlap coverage must lie in (0, 1]")
    left_points = _physical_samples_from_coordinates(problem, left_coordinates)
    right_points = _physical_samples_from_coordinates(problem, right_coordinates)
    left_fraction = _covered_fraction(problem, left_points, right_points, tolerance)
    right_fraction = _covered_fraction(problem, right_points, left_points, tolerance)
    return OverlapEvidence(
        left_points.count,
        right_points.count,
        left_fraction,
        right_fraction,
        tolerance,
        minimum_coverage,
    )


def verify_reversal_overlap(
    problem: FastLoopProblem,
    trace: SF4ComponentTrace,
    *,
    tolerance: float = 1e-4,
    minimum_coverage: float = 0.8,
) -> OverlapEvidence:
    positive = replace(trace, rays=(trace.rays[0], trace.rays[0]))
    negative = replace(trace, rays=(trace.rays[1], trace.rays[1]))
    return compare_trace_overlap(
        problem,
        positive,
        negative,
        tolerance=tolerance,
        minimum_coverage=minimum_coverage,
    )


def retrace_from_point(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    trace: SF4ComponentTrace,
    *,
    ray_index: int,
    point_index: int,
    settings: SF4ContinuationSettings | None = None,
) -> SF4ComponentTrace:
    if ray_index not in (0, 1):
        raise ValueError("ray_index must be 0 or 1")
    point = trace.rays[ray_index].points[point_index]
    return trace_component(
        problem,
        independent,
        point.coordinates,
        settings or trace.settings,
    )


def refinement_settings(
    settings: SF4ContinuationSettings, divisor: int
) -> SF4ContinuationSettings:
    if divisor <= 0:
        raise ValueError("refinement divisors must be positive")
    return replace(
        settings,
        initial_step=settings.initial_step / divisor,
        maximum_step=settings.maximum_step / divisor,
        maximum_steps_per_ray=settings.maximum_steps_per_ray * divisor,
    )


def run_refinement_schedule(
    problem: FastLoopProblem,
    independent: IndependentBodyProblem,
    seed: Sequence[float] | Array,
    settings: SF4ContinuationSettings,
    *,
    divisors: Sequence[int] = (1, 2, 4),
) -> RefinementEvidence:
    parsed = tuple(int(value) for value in divisors)
    if not parsed or any(value <= 0 for value in parsed):
        raise ValueError("refinement divisors must be positive")
    traces = tuple(
        trace_component(problem, independent, seed, refinement_settings(settings, divisor))
        for divisor in parsed
    )
    return RefinementEvidence(
        divisors=parsed,
        traces=traces,
        return_labels_stable=len({trace.returned for trace in traces}) == 1,
        termination_labels_stable=(
            len(
                {
                    tuple(ray.termination for ray in trace.rays)
                    for trace in traces
                }
            )
            == 1
        ),
    )


def _physical_samples_from_coordinates(
    problem: FastLoopProblem,
    coordinates: Sequence[Sequence[float]],
) -> _PhysicalSamples:
    values = tuple(coordinates)
    if not values:
        u_count = sum(joint.kind is JointKind.U for joint in problem.geometry.joints)
        return _PhysicalSamples(
            np.empty((0, 4, 3), dtype=np.float64),
            np.empty((0, 4, 3, 3), dtype=np.float64),
            np.empty((0, u_count, 3, 3), dtype=np.float64),
        )
    translations: list[Array] = []
    rotations: list[Array] = []
    crosses: list[Array] = []
    for state_coordinates in values:
        q = _array(state_coordinates)
        poses = problem.reconstruct_body_poses(q)
        translations.append(
            np.asarray(
                [pose.world_from_body.translation for pose in poses],
                dtype=np.float64,
            )
        )
        rotations.append(
            np.asarray(
                [pose.world_from_body.rotation for pose in poses],
                dtype=np.float64,
            )
        )
        crosses.append(np.asarray(_u_cross_rotations(problem, poses, q), dtype=np.float64))
    return _PhysicalSamples(
        np.stack(translations),
        np.stack(rotations),
        np.stack(crosses),
    )


def _covered_fraction(
    problem: FastLoopProblem,
    source: _PhysicalSamples,
    target: _PhysicalSamples,
    tolerance: float,
) -> float:
    if source.count == 0 or target.count == 0:
        return 0.0
    covered = 0
    for index in range(source.count):
        translation = np.max(
            np.linalg.norm(
                target.translations - source.translations[index],
                axis=2,
            ),
            axis=1,
        ) / problem.geometry.reference_length
        rotation = _maximum_rotation_distance(
            source.rotations[index],
            target.rotations,
        )
        cross = _maximum_rotation_distance(
            source.u_cross_rotations[index],
            target.u_cross_rotations,
        )
        nearest = float(np.min(np.maximum(np.maximum(translation, rotation), cross)))
        if nearest <= tolerance:
            covered += 1
    return covered / source.count


def _maximum_rotation_distance(left: Array, right: Array) -> Array:
    if left.shape[0] == 0:
        return np.zeros(right.shape[0], dtype=np.float64)
    relative = np.einsum(
        "bij,mbjk->mbik",
        np.swapaxes(left, 1, 2),
        right,
    )
    cosine = np.clip(
        0.5 * (np.trace(relative, axis1=2, axis2=3) - 1.0),
        -1.0,
        1.0,
    )
    skew = np.stack(
        (
            relative[:, :, 2, 1] - relative[:, :, 1, 2],
            relative[:, :, 0, 2] - relative[:, :, 2, 0],
            relative[:, :, 1, 0] - relative[:, :, 0, 1],
        ),
        axis=2,
    )
    angles = np.arctan2(0.5 * np.linalg.norm(skew, axis=2), cosine)
    return np.max(angles, axis=1)


def _array(values: object) -> Array:
    return np.asarray(values, dtype=np.float64)


def _shared_problem(problem: FastLoopProblem) -> ImplicitBranchProblem:
    # NumPy scalar dtype variance prevents mypy from recognizing the otherwise
    # exact structural protocol implemented by FastLoopProblem.
    return cast(ImplicitBranchProblem, problem)


def _mapping(value: object, *, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"{path} must be an object")
    if any(not isinstance(key, str) for key in value):
        raise TypeError(f"{path} keys must be strings")
    return cast(Mapping[str, object], value)


def _number(payload: Mapping[str, object], key: str) -> float:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{key} must be a number")
    parsed = float(value)
    if not math.isfinite(parsed):
        raise ValueError(f"{key} must be finite")
    return parsed


def _integer(payload: Mapping[str, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer")
    return value


def _boolean(payload: Mapping[str, object], key: str) -> bool:
    value = payload.get(key)
    if not isinstance(value, bool):
        raise TypeError(f"{key} must be a boolean")
    return value


__all__ = [
    "ContinuationEvent",
    "EventKind",
    "IndependentPointAudit",
    "OverlapEvidence",
    "PhysicalStateDistance",
    "RefinementEvidence",
    "SF4BranchPoint",
    "SF4ComponentTrace",
    "SF4ContinuationSettings",
    "SF4RayTrace",
    "SeedCorrection",
    "SeedStatus",
    "StepRejection",
    "TerminationReason",
    "compare_physical_coordinate_sets",
    "compare_trace_overlap",
    "correct_arbitrary_seed",
    "physical_state_distance",
    "retrace_from_point",
    "run_refinement_schedule",
    "trace_component",
    "verify_reversal_overlap",
]
