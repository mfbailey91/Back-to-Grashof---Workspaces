"""Independent Work 02D Cartesian cell experiments.

Every cell is formally OPEN. IN and OUT below are guarded numerical tests
of whole cells using analytical sufficient conditions. Arithmetic and
trigonometric endpoints are not yet audited outward enclosures.
"""

from __future__ import annotations

import heapq
import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, TypeAlias, cast

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import least_squares

from ..limited_a_position import _independent_position
from ..limits import LimitProfile, LockedAngle, Unrestricted
from ..source import fk, task_jacobian

XYZ: TypeAlias = tuple[float, float, float]
Angles: TypeAlias = tuple[float, float, float, float, float]
Interval: TypeAlias = tuple[float, float]
JointBox: TypeAlias = tuple[Interval, ...]
Status: TypeAlias = Literal["IN", "OUT", "OPEN", "UNSUPPORTED"]
VERSION = "uru-02d-cartesian-v1"


def make_profile(stops_degrees: tuple[Interval | None, ...]) -> LimitProfile:
    """Create named source domains from five closed actuator intervals."""
    return LimitProfile.from_degrees(
        family="A", name="02D Cartesian experiment", intervals=stops_degrees,
    )


@dataclass(frozen=True, slots=True)
class Box:
    lower: XYZ
    upper: XYZ

    def __post_init__(self) -> None:
        if len(self.lower) != 3 or len(self.upper) != 3:
            raise ValueError("expected three Cartesian coordinates")
        for lo, hi in zip(self.lower, self.upper, strict=True):
            if not math.isfinite(lo) or not math.isfinite(hi) or lo > hi:
                raise ValueError("expected finite ordered Cartesian bounds")

    @classmethod
    def around(cls, point: XYZ, half_width: float) -> Box:
        if not math.isfinite(half_width) or half_width < 0:
            raise ValueError("Cartesian half-width must be finite and nonnegative")
        return cls(
            cast(XYZ, tuple(x - half_width for x in point)),
            cast(XYZ, tuple(x + half_width for x in point)),
        )

    @property
    def center(self) -> XYZ:
        return cast(XYZ, tuple(lo / 2 + hi / 2 for lo, hi in zip(
            self.lower, self.upper, strict=True,
        )))

    @property
    def widths(self) -> XYZ:
        return cast(XYZ, tuple(hi - lo for lo, hi in zip(self.lower, self.upper, strict=True)))

    @property
    def half_diagonal(self) -> float:
        return math.hypot(*self.widths) / 2

    @property
    def volume(self) -> float:
        return math.prod(self.widths)

    def contains(self, point: XYZ) -> bool:
        return all(lo <= x <= hi for lo, hi, x in zip(self.lower, self.upper, point, strict=True))

    def split(self) -> tuple[Box, Box] | None:
        axis = max(range(3), key=self.widths.__getitem__)
        midpoint = self.center[axis]
        if not self.lower[axis] < midpoint < self.upper[axis]:
            return None
        first, second = list(self.upper), list(self.lower)
        first[axis] = second[axis] = midpoint
        return Box(self.lower, cast(XYZ, tuple(first))), Box(cast(XYZ, tuple(second)), self.upper)


@dataclass(frozen=True, slots=True)
class Seed:
    q: Angles
    position: XYZ
    source: str
    joint_box: JointBox


@dataclass(frozen=True, slots=True)
class Inclusion:
    joints: tuple[int, int, int]
    half_width: XYZ
    slack: XYZ
    contraction: float
    production_error: float
    independent_error: float


@dataclass(frozen=True, slots=True)
class FreeWrist:
    near_q: Angles
    far_q: Angles
    near_distance: float
    far_distance: float
    margin: float


@dataclass(frozen=True, slots=True)
class JointBoxExit:
    box_id: str
    parent: str | None
    bounds: JointBox
    reason: str


@dataclass(frozen=True, slots=True)
class CellResult:
    status: Status
    reason: str
    witness: Seed | None = None
    inclusion: Inclusion | None = None
    free_wrist: FreeWrist | None = None
    joint_boxes: int = 0
    excluded_joint_boxes: int = 0
    pending_joint_boxes: int = 0
    max_joint_depth: int = 0
    inverse_attempts: int = 0
    joint_box_exits: tuple[JointBoxExit, ...] = ()
    formal_status: Literal["OPEN"] = "OPEN"
    evidence_scope: str = "guarded binary64 cell estimate"
    inverse_failures: int = 0
    source_attempts: tuple[tuple[str, int], ...] = ()
    contraction_attempts: int = 0


@dataclass(frozen=True, slots=True)
class Leaf:
    cell_id: str
    parent: str | None
    cell: Box
    result: CellResult


@dataclass(frozen=True, slots=True)
class SegmentProbe:
    parameter: float
    point: XYZ
    status: Status


@dataclass(frozen=True, slots=True)
class TransitionBracket:
    left: SegmentProbe
    right: SegmentProbe
    probes: tuple[SegmentProbe, ...]
    physical_width: float
    exit_reason: str
    scope: str = "opposite-state bracket; intermediate transitions unresolved"


def _validate(lengths: XYZ, profile: LimitProfile) -> None:
    if (
        len(lengths) != 3 or not all(math.isfinite(x) for x in lengths)
        or min(lengths[:2]) <= 0 or lengths[2] < 0 or not math.isfinite(sum(lengths))
    ):
        raise ValueError("expected positive proximal lengths and nonnegative terminal length")
    if profile.family != "A" or len(profile.joints) != 5:
        raise ValueError("Cartesian prototype expects five Family A sources")


def _domains(profile: LimitProfile) -> tuple[JointBox, ...]:
    domains: list[tuple[Interval, ...]] = []
    for joint in profile.joints:
        source = joint.source_domain()
        if isinstance(source, Unrestricted):
            domains.append(((-math.pi, math.pi),))
        elif isinstance(source, LockedAngle):
            domains.append(((source.value, source.value),))
        else:
            domains.append(tuple((part.lower, part.upper) for part in source.components))
    return tuple(itertools.product(*domains))


def _point(lengths: XYZ, q: Angles) -> XYZ:
    return cast(XYZ, tuple(float(x) for x in fk("A", lengths, q).position))


def _radical_inverse(value: int, base: int) -> float:
    result, place = 0.0, 1 / base
    while value:
        value, digit = divmod(value, base)
        result += digit * place
        place /= base
    return result


def forward_seeds(lengths: XYZ, profile: LimitProfile, count: int = 96) -> tuple[Seed, ...]:
    """Deterministic FK-only seeds cycling through the lifted domain components."""
    _validate(lengths, profile)
    if count < 0:
        raise ValueError("seed count must be nonnegative")
    domains = _domains(profile)
    seeds = []
    fractions = tuple(itertools.product((0.002, 0.998), repeat=5))
    for index in range(count):
        box = domains[index % len(domains)]
        draw = index // len(domains)
        if draw == 0:
            fraction: tuple[float, ...] = (0.5,) * 5
            source = "box-center"
        elif draw <= len(fractions):
            fraction = fractions[draw - 1]
            source = "stop-biased"
        else:
            fraction = tuple(_radical_inverse(draw, base) for base in (2, 3, 5, 7, 11))
            source = "halton"
        q = cast(Angles, tuple(lo + (hi - lo) * t for (lo, hi), t in zip(
            box, fraction, strict=True,
        )))
        if profile.admits_literal(q):
            seeds.append(Seed(q, _point(lengths, q), source, box))
    return tuple(seeds)


def _guard(lengths: XYZ, cell: Box, box: JointBox) -> float:
    magnitude = max(sum(lengths), math.hypot(*cell.center), cell.half_diagonal)
    angle_factor = max(1.0, *(abs(q) for pair in box for q in pair))
    return 128.0 * math.ulp(magnitude) * angle_factor


def free_wrist_cell(lengths: XYZ, profile: LimitProfile, cell: Box) -> CellResult:
    """Use connected wrist-center images with two attained distances."""
    _validate(lengths, profile)
    if lengths[2] == 0 or not all(
        isinstance(joint.domain, Unrestricted) for joint in profile.joints[3:]
    ):
        return CellResult("UNSUPPORTED", "free-wrist test requires a positive free terminal link")
    p = cell.center
    wrist_lengths = (lengths[0], lengths[1], 0.0)
    for box in _domains(profile):
        draws = tuple((lo, lo / 2 + hi / 2, hi) for lo, hi in box[:3])
        samples: list[tuple[float, Angles]] = []
        for q1, q2, q3 in itertools.product(*draws):
            q: Angles = (q1, q2, q3, 0, 0)
            if profile.admits_literal(q):
                production = _point(wrist_lengths, q)
                error = math.dist(production, _independent_position(wrist_lengths, q))
                if error <= _guard(lengths, cell, box):
                    samples.append((math.dist(p, production), q))
        if not samples:
            continue
        near, far = min(samples), max(samples)
        margin = min(lengths[2] - near[0], far[0] - lengths[2]) - _guard(lengths, cell, box)
        if margin > cell.half_diagonal:
            return CellResult(
                "IN", "free-wrist connected distance and cell margin",
                free_wrist=FreeWrist(near[1], far[1], near[0], far[0], margin),
            )
    return CellResult("OPEN", "free-wrist witness pair did not enclose the cell")


def _downstream(lengths: XYZ) -> Angles:
    return sum(lengths), sum(lengths), sum(lengths[1:]), lengths[2], lengths[2]


def _distance_to_box(point: XYZ, cell: Box) -> float:
    return math.hypot(*(max(lo - x, 0.0, x - hi)
                        for lo, hi, x in zip(cell.lower, cell.upper, point, strict=True)))


def _interval_add(a: Interval, b: Interval) -> Interval:
    return a[0] + b[0], a[1] + b[1]


def _interval_product(a: Interval, b: Interval) -> Interval:
    values = (a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1])
    return min(values), max(values)


def _interval_scale(value: float, pair: Interval) -> Interval:
    return _interval_product((value, value), pair)


def _cos(pair: Interval) -> Interval:
    lo, hi = pair
    if hi - lo >= math.tau or max(abs(lo), abs(hi)) > 2**20:
        return -1.0, 1.0
    left, right = math.cos(lo), math.cos(hi)
    pad = 32 * math.ulp(max(abs(lo), abs(hi), math.tau))
    bottom = -1.0 if math.ceil((lo - pad - math.pi) / math.tau) <= (
        (hi + pad - math.pi) / math.tau
    ) else min(left, right)
    top = 1.0 if math.ceil((lo - pad) / math.tau) <= (hi + pad) / math.tau else max(left, right)
    return bottom, top


def _sin(pair: Interval) -> Interval:
    return _cos((pair[0] - math.pi / 2, pair[1] - math.pi / 2))


def _position_enclosure(lengths: XYZ, box: JointBox) -> tuple[Interval, Interval, Interval]:
    """Coordinate dependency enclosure independent of the cylindrical solver."""
    a, b, c = lengths
    q1, q2, q3, q4, q5 = box
    q23 = _interval_add(q2, q3)
    c23, s23 = _cos(q23), _sin(q23)
    tool_forward = _interval_product(_cos(q4), _cos(q5))
    forearm = _interval_add((b, b), _interval_scale(c, tool_forward))
    tool_side = _interval_scale(c, _interval_product(_sin(q4), _cos(q5)))
    tool_pitch = _interval_scale(-c, _sin(q5))
    h = _interval_add(_interval_scale(a, _cos(q2)), _interval_product(c23, forearm))
    h = _interval_add(h, _interval_product(s23, tool_pitch))
    z = _interval_add(_interval_scale(-a, _sin(q2)), _interval_product(
        (-s23[1], -s23[0]), forearm,
    ))
    z = _interval_add(z, _interval_product(c23, tool_pitch))
    c1, s1 = _cos(q1), _sin(q1)
    return (
        _interval_add(_interval_product(c1, h), _interval_product((-s1[1], -s1[0]), tool_side)),
        _interval_add(_interval_product(s1, h), _interval_product(c1, tool_side)),
        z,
    )


def _exclude(
    lengths: XYZ, domains: tuple[JointBox, ...], cell: Box, budget: int,
    record_joint_boxes: bool = False,
) -> CellResult:
    reach = _downstream(lengths)
    pending = [(box, 0, str(i)) for i, box in reversed(tuple(enumerate(domains)))]
    visited, discarded, unresolved, max_depth = 0, 0, 0, 0
    exits: list[JointBoxExit] = []

    def record(box_id: str, box: JointBox, reason: str) -> None:
        if record_joint_boxes:
            parent, separator, _ = box_id.rpartition(".")
            exits.append(JointBoxExit(box_id, parent if separator else None, box, reason))

    while pending and visited < budget:
        box, depth, box_id = pending.pop()
        visited += 1
        max_depth = max(depth, max_depth)
        angles = cast(Angles, tuple(lo / 2 + hi / 2 for lo, hi in box))
        contributions = tuple(r * max(q - lo, hi - q) for r, q, (lo, hi) in zip(
            reach, angles, box, strict=True,
        ))
        guard = _guard(lengths, cell, box)
        intervals = _position_enclosure(lengths, box)
        if any(hi + guard < target_lo or lo - guard > target_hi
               for (lo, hi), target_lo, target_hi in zip(
                   intervals, cell.lower, cell.upper, strict=True,
               )):
            discarded += 1
            record(box_id, box, "coordinate enclosure misses cell")
            continue
        if _distance_to_box(_point(lengths, angles), cell) > sum(contributions) + guard:
            discarded += 1
            record(box_id, box, "downstream Lipschitz enclosure misses cell")
            continue
        axis = max(range(5), key=contributions.__getitem__)
        lo, hi = box[axis]
        midpoint = angles[axis]
        if not lo < midpoint < hi:
            unresolved += 1
            record(box_id, box, "unresolved contact")
            continue
        pending.extend([
            (box[:axis] + ((midpoint, hi),) + box[axis + 1:], depth + 1, f"{box_id}.1"),
            (box[:axis] + ((lo, midpoint),) + box[axis + 1:], depth + 1, f"{box_id}.0"),
        ])
    for box, _, box_id in pending:
        record(box_id, box, "joint-box budget")
    open_boxes = len(pending) + unresolved
    if open_boxes:
        return CellResult(
            "OPEN", "joint-box budget or unresolved contact", joint_boxes=visited,
            excluded_joint_boxes=discarded, pending_joint_boxes=open_boxes, max_joint_depth=max_depth,
            joint_box_exits=tuple(exits),
        )
    return CellResult(
        "OUT", "all lifted joint boxes miss the target cell", joint_boxes=visited,
        excluded_joint_boxes=discarded, max_joint_depth=max_depth,
        joint_box_exits=tuple(exits),
    )


class _NonfiniteTrial(Exception):
    """The bounded numerical proposal step cannot produce a finite state."""


def _fit(lengths: XYZ, seed: Seed, target: XYZ) -> Angles | None:
    """Independent bounded positional least squares from a legal FK seed."""
    box = seed.joint_box
    moving = [i for i, (lo, hi) in enumerate(box) if lo < hi]
    if len(moving) < 3:
        return seed.q
    low, high = (np.array([box[i][side] for i in moving]) for side in (0, 1))
    base = np.array(seed.q)
    target_array = np.array(target)
    scale = sum(lengths)

    def state(q: NDArray[np.float64]) -> NDArray[np.float64]:
        if not np.isfinite(q).all():
            raise _NonfiniteTrial
        candidate = base.copy()
        candidate[moving] = q
        return candidate

    def pose(q: NDArray[np.float64]) -> NDArray[np.float64]:
        return np.asarray((fk("A", lengths, state(q)).position - target_array) / scale,
                          dtype=np.float64)

    def jac(q: NDArray[np.float64]) -> NDArray[np.float64]:
        return task_jacobian(fk("A", lengths, state(q)))[:3, moving] / scale

    try:
        with np.errstate(invalid="raise", divide="raise", over="raise"):
            result = least_squares(
                pose, base[moving], jac=jac, bounds=(low, high), ftol=None, gtol=1e-12,
                xtol=1e-13, max_nfev=70,
            )
            return cast(Angles, tuple(float(q) for q in state(result.x)))
    except (_NonfiniteTrial, FloatingPointError, np.linalg.LinAlgError):
        return None


def _enclose_inclusion(
    lengths: XYZ, profile: LimitProfile, cell: Box, seed: Seed,
) -> Inclusion | None:
    """Contraction enclosure over three active joints and the entire target cell.

    A mixed second derivative of FK has norm bounded by the total length
    downstream of its later joint. Each link term uses rotations and inserted
    unit-norm skew operators, so that bound applies over the entire joint box.
    """
    if not profile.admits_literal(seed.q):
        return None
    pose = fk("A", lengths, seed.q)
    independent_error = math.dist(_independent_position(lengths, seed.q), cell.center)
    error_vector = pose.position - cell.center
    error = float(np.linalg.norm(error_vector))
    if max(independent_error, error) > 2e-10 * sum(lengths):
        return None
    jac = task_jacobian(pose)[:3]
    reach = _downstream(lengths)
    margins = tuple(min(q - lo, hi - q) for q, (lo, hi) in zip(
        seed.q, seed.joint_box, strict=True,
    ))
    roundoff = _guard(lengths, cell, seed.joint_box)
    half_target = np.array(cell.widths) / 2
    for choice in itertools.combinations(range(5), 3):
        if any(margins[i] <= 0 for i in choice):
            continue
        subjac = jac[:, choice]
        if np.linalg.cond(subjac) > 1e5:
            continue
        inverse = np.linalg.inv(subjac)
        row_norm = np.linalg.norm(inverse, axis=1)
        translation = np.abs(inverse @ error_vector) + np.abs(inverse) @ half_target
        translation += row_norm * roundoff
        defect = np.abs(np.eye(3) - inverse @ subjac) + 128 * math.ulp(1.0)
        derivative = np.array([[reach[max(i, j)] for j in choice] for i in choice])
        for h_max in (0.1, 0.03, 0.01, 0.003, 0.001, 0.0003, 0.0001, 0.00003):
            h = np.array([min(0.5 * margins[i], h_max) for i in choice])
            moved = row_norm * float(h @ derivative @ h)
            slack = h - (translation + defect @ h + moved)
            contraction = float(np.max((defect @ h + moved) / h))
            if np.all(slack > 0) and contraction < 1:
                legal_endpoints = all(
                    profile.joints[i].admits_literal(seed.q[i] + sign * float(delta))
                    for i, delta in zip(choice, h, strict=True) for sign in (-1, 1)
                )
                if not legal_endpoints:
                    continue
                return Inclusion(
                    choice, cast(XYZ, tuple(map(float, h))),
                    cast(XYZ, tuple(map(float, slack))), contraction, error, independent_error,
                )
    return None


def evaluate_cell(
    lengths: XYZ, profile: LimitProfile, cell: Box, *, joint_budget: int = 256,
    seed_count: int = 96, seeds: tuple[Seed, ...] | None = None,
    inverse_attempt_budget: int = 24, record_joint_boxes: bool = False,
    preserve_seed_order: bool = False,
) -> CellResult:
    """Try inclusion and exclusion independently of any ring classification."""
    _validate(lengths, profile)
    if min(joint_budget, seed_count, inverse_attempt_budget) < 0:
        raise ValueError("budgets must be nonnegative")
    domains = _domains(profile)
    free_wrist = free_wrist_cell(lengths, profile, cell)
    if free_wrist.status == "IN":
        return free_wrist
    evidence = forward_seeds(lengths, profile, seed_count) if seeds is None else seeds
    eligible = [seed for seed in evidence if seed.joint_box in domains and all(
        lo <= q <= hi for q, (lo, hi) in zip(seed.q, seed.joint_box, strict=True)
    )]
    nearest = (eligible if preserve_seed_order else sorted(
        eligible, key=lambda seed: math.dist(seed.position, cell.center),
    ))[:inverse_attempt_budget]
    attempts = fit_failures = contractions = 0
    sources: dict[str, int] = {}
    known_point: Seed | None = None
    for seed in nearest:
        attempts += 1
        sources[seed.source] = sources.get(seed.source, 0) + 1
        q = _fit(lengths, seed, cell.center)
        if q is None:
            fit_failures += 1
            continue
        fitted = Seed(q, _point(lengths, q), f"bounded inverse from {seed.source}", seed.joint_box)
        contractions += 1
        inclusion = _enclose_inclusion(lengths, profile, cell, fitted)
        if inclusion is not None:
            return CellResult(
                "IN", "strict parameterized contraction in a legal joint box",
                witness=fitted, inclusion=inclusion, inverse_attempts=attempts,
                inverse_failures=fit_failures,
                source_attempts=tuple(sorted(sources.items())), contraction_attempts=contractions,
            )
        if profile.admits_literal(fitted.q) and cell.contains(fitted.position) and math.dist(
            fitted.position, _independent_position(lengths, fitted.q),
        ) <= _guard(lengths, cell, seed.joint_box):
            known_point = fitted
    exclusion = _exclude(lengths, domains, cell, joint_budget, record_joint_boxes)
    if known_point is not None and exclusion.status == "OUT":
        return CellResult(
            "OPEN", "enclosure contradicts a legal forward witness",
            witness=known_point, inverse_attempts=attempts,
            inverse_failures=fit_failures,
            joint_boxes=exclusion.joint_boxes, excluded_joint_boxes=exclusion.excluded_joint_boxes,
            max_joint_depth=exclusion.max_joint_depth, joint_box_exits=exclusion.joint_box_exits,
            source_attempts=tuple(sorted(sources.items())), contraction_attempts=contractions,
        )
    return CellResult(
        exclusion.status, exclusion.reason, witness=known_point, inverse_attempts=attempts,
        inverse_failures=fit_failures,
        source_attempts=tuple(sorted(sources.items())), contraction_attempts=contractions,
        joint_boxes=exclusion.joint_boxes, excluded_joint_boxes=exclusion.excluded_joint_boxes,
        pending_joint_boxes=exclusion.pending_joint_boxes, max_joint_depth=exclusion.max_joint_depth,
        joint_box_exits=exclusion.joint_box_exits,
    )


def explore(
    lengths: XYZ, profile: LimitProfile, domain: Box, *, max_depth: int = 4,
    cell_budget: int = 16, joint_budget: int = 128, seed_count: int = 96,
) -> tuple[Leaf, ...]:
    """Priority subdivision whose leaves partition the target box interior."""
    if max_depth < 0 or cell_budget < 0:
        raise ValueError("budgets must be nonnegative")
    seeds = forward_seeds(lengths, profile, seed_count)
    stop_seeds = tuple(seed for seed in seeds if seed.source == "stop-biased")

    def stop_distance(cell: Box) -> float:
        return min((_distance_to_box(seed.position, cell) for seed in stop_seeds), default=0.0)

    pending: list[tuple[float, float, str, str | None, int, Box]] = [
        (-max(domain.widths), stop_distance(domain), "0", None, 0, domain),
    ]
    leaves: list[Leaf] = []
    visited = 0
    while pending and visited < cell_budget:
        _, _, key, parent, depth, cell = heapq.heappop(pending)
        visited += 1
        result = evaluate_cell(lengths, profile, cell, joint_budget=joint_budget, seeds=seeds)
        children = cell.split() if result.status == "OPEN" and depth < max_depth else None
        if children is None:
            leaves.append(Leaf(key, parent, cell, result))
            continue
        for index, child in enumerate(children):
            heapq.heappush(pending, (
                -max(child.widths), stop_distance(child), f"{key}.{index}", key, depth + 1, child,
            ))
    for _, _, key, parent, _, cell in pending:
        leaves.append(Leaf(key, parent, cell, CellResult("OPEN", "target-cell-budget")))
    return tuple(sorted(leaves, key=lambda leaf: leaf.cell_id))


def bisect_transition(
    start: XYZ, end: XYZ, start_status: Status, end_status: Status,
    evaluate: Callable[[XYZ], Status], *, max_probes: int, tolerance: float,
) -> TransitionBracket:
    """Narrow an observed opposite-state segment and retain all attempted probes."""
    if {start_status, end_status} != {"IN", "OUT"}:
        raise ValueError("requires opposite IN and OUT endpoint evidence")
    if max_probes < 0 or not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("invalid transition budget or tolerance")
    length = math.dist(start, end)
    if not 0 < length < math.inf:
        raise ValueError("expected distinct finite transition endpoints")
    left, right = SegmentProbe(0, start, start_status), SegmentProbe(1, end, end_status)
    probes: list[SegmentProbe] = []
    reason = "probe budget"
    while len(probes) < max_probes and (right.parameter - left.parameter) * length > tolerance:
        parameter = (left.parameter + right.parameter) / 2
        if parameter in (left.parameter, right.parameter):
            reason = "binary64 resolution"
            break
        point = cast(XYZ, tuple(a + (b - a) * parameter for a, b in zip(start, end, strict=True)))
        probe = SegmentProbe(parameter, point, evaluate(point))
        probes.append(probe)
        if probe.status == left.status:
            left = probe
        elif probe.status == right.status:
            right = probe
        else:
            reason = "undecided midpoint"
            break
    width = (right.parameter - left.parameter) * length
    if width <= tolerance:
        reason = "requested width reached"
    return TransitionBracket(left, right, tuple(probes), width, reason)
