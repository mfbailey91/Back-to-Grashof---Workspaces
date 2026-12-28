"""Numerical cylindrical cell estimates for the reviewed five-stop URU profile.

The local four-joint problem is evaluated at reference yaw zero. Candidate
position arcs are subsequently swept through the permitted independent yaw.
The cell arguments are geometric bounds evaluated with binary64 guards.
Every tile retains a formal full angular outer cover until directed arithmetic
and the predicates are certified. Point YES requires both existing FK replays.
"""

from __future__ import annotations

import math
from collections import deque
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from typing import Literal

import numpy as np

from ..limited_a_position import PositionWitness, _verified_witness
from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle, Unrestricted
from ..source import Lengths

Interval = tuple[float, float]
Point = tuple[float, float, float]
Decision = Literal["IN", "OUT", "OPEN", "UNSUPPORTED"]
_SHOULDER = (math.radians(-135), math.radians(120))
_ELBOW = (math.radians(15), math.radians(145))
_WRIST = (math.radians(-165), math.radians(165))
_SIN = math.sin(_ELBOW[0])
_COS = math.cos(_ELBOW[0])
_GUARD = 2e-12
METHOD = "02d-cylindrical-guarded-v1"


def _interval(value: Interval) -> None:
    if not all(map(math.isfinite, value)) or value[1] < value[0]:
        raise ValueError("expected a finite ordered interval")


def _lift(angle: float, bounds: Interval) -> float | None:
    value = angle + math.tau * math.ceil((bounds[0] - angle) / math.tau)
    return value if bounds[0] <= value <= bounds[1] else None


def _union(arcs: Iterable[Interval]) -> tuple[Interval, ...]:
    merged: list[Interval] = []
    for lower, upper in sorted(arcs):
        if merged and lower <= merged[-1][1]:
            merged[-1] = merged[-1][0], max(merged[-1][1], upper)
        else:
            merged.append((lower, upper))
    return tuple(merged)


def periodic_sum(arcs: Iterable[Interval], yaw: Interval, *, seam: float = -math.pi) -> tuple[Interval, ...]:
    """Sum every source arc with yaw, then take the closed periodic union."""
    _interval(yaw)
    if not math.isfinite(seam):
        raise ValueError("seam must be finite")
    end = seam + math.tau
    pieces: list[Interval] = []
    for arc in arcs:
        _interval(arc)
        width = (arc[1] - arc[0]) + (yaw[1] - yaw[0])
        if width >= math.tau:
            return ((seam, end),)
        start = seam + (arc[0] + yaw[0] - seam) % math.tau
        stop = start + width
        if stop > end:
            pieces.extend(((start, end), (seam, seam + (stop - end))))
        else:
            pieces.append((start, stop))
    return _union(pieces)


@dataclass(frozen=True, slots=True)
class CylindricalCell:
    radius: Interval
    height: Interval
    azimuth: Interval

    def __post_init__(self) -> None:
        for value in (self.radius, self.height, self.azimuth):
            _interval(value)
        if self.radius[0] < 0 or self.azimuth[1] - self.azimuth[0] > math.tau + 1e-12:
            raise ValueError("radius must be nonnegative and azimuth at most one turn")

    @property
    def distance_diameter(self) -> float:
        """Upper diameter for the cylindrical coordinates in physical units."""
        return (
            self.radius[1] - self.radius[0] + self.height[1] - self.height[0]
            + self.radius[1] * (self.azimuth[1] - self.azimuth[0])
        )

    def split(self) -> tuple[CylindricalCell, CylindricalCell]:
        """Split the largest physical span, including angular arc length."""
        widths = (
            self.radius[1] - self.radius[0],
            self.height[1] - self.height[0],
            self.radius[1] * (self.azimuth[1] - self.azimuth[0]),
        )
        field = ("radius", "height", "azimuth")[widths.index(max(widths))]
        lower, upper = getattr(self, field)
        mid = (lower + upper) / 2
        if not lower < mid < upper:
            raise ValueError("cell cannot be split at binary64 precision")
        return replace(self, **{field: (lower, mid)}), replace(self, **{field: (mid, upper)})


@dataclass(frozen=True, slots=True)
class DistanceRange:
    shoulder: Interval
    elbow: Interval
    nearest: Interval  # q2, q3
    farthest: Interval
    minimum: float
    maximum: float


@dataclass(frozen=True, slots=True)
class CellResult:
    decision: Decision
    reason: str
    evaluations: int = 1
    bracket: DistanceRange | None = None
    source_azimuth: Interval | None = None
    fixed_yaw: float | None = None
    formal_status: Literal["OPEN"] = "OPEN"


@dataclass(frozen=True, slots=True)
class AngularLeaf:
    id: str
    parent_id: str | None
    cell: CylindricalCell
    result: CellResult


@dataclass(frozen=True, slots=True)
class TileResult:
    local_inner: tuple[Interval, ...]
    local_outer: tuple[Interval, ...]
    limited_inner: tuple[Interval, ...]
    limited_outer: tuple[Interval, ...]
    formal_upper: tuple[Interval, ...]
    leaves: tuple[AngularLeaf, ...]
    evaluations: int
    local_open: tuple[Interval, ...]
    axis: bool
    certified: bool = False
    method: str = METHOD


@dataclass(frozen=True, slots=True)
class PointResult:
    decision: Decision
    reason: str
    evaluations: int
    witness: PositionWitness | None = None
    wrist_sheets: tuple[PositionWitness, ...] = ()


@dataclass(frozen=True, slots=True)
class TraceSpan:
    parameter: Interval
    leaf: AngularLeaf


@dataclass(frozen=True, slots=True)
class Transition:
    parameter: Interval
    before: Decision
    after: Decision
    scope: str = "opposite guarded cell estimates enclose a candidate crossing"


@dataclass(frozen=True, slots=True)
class TraceResult:
    spans: tuple[TraceSpan, ...]
    inner: tuple[Interval, ...]
    outer: tuple[Interval, ...]
    transitions: tuple[Transition, ...]
    evaluations: int
    formal_outer: Interval


@dataclass(frozen=True, slots=True)
class CoverResult:
    leaves: tuple[AngularLeaf, ...]
    tiles_evaluated: int
    angular_evaluations: int
    formal_outer: CylindricalCell


def _shoulder_arcs(horizontal: float, z: float, threshold: float) -> tuple[Interval, ...]:
    rho = math.hypot(horizontal, z)
    if threshold >= rho:
        return (_SHOULDER,)
    if threshold < -rho:
        return ()
    angle = math.acos(threshold / rho)
    start = math.atan2(-z, horizontal) + angle
    width = math.tau - 2.0 * angle
    first = math.ceil((_SHOULDER[0] - start - width) / math.tau)
    last = math.floor((_SHOULDER[1] - start) / math.tau)
    return tuple(
        (max(_SHOULDER[0], start + turn * math.tau), min(_SHOULDER[1], start + turn * math.tau + width))
        for turn in range(first, last + 1)
    )


def _wrist_center(a: float, b: float, shoulder: float, elbow: float) -> tuple[float, float]:
    return (
        a * math.cos(shoulder) + b * math.cos(shoulder + elbow),
        a * math.sin(shoulder) + b * math.sin(shoulder + elbow),
    )


def _range(a: float, b: float, point: Point, shoulder: Interval) -> DistanceRange:
    h, j, z = point
    v = -z
    candidates: list[tuple[float, Interval]] = []

    def add(pitch: float, elbow: float) -> None:
        x, y = _wrist_center(a, b, pitch, elbow)
        candidates.append((math.hypot(h - x, j, v - y), (pitch, elbow)))

    # The four edges are circles in the meridian plane. Each contributes
    # endpoints and any in-arc minimum or maximum of distance.
    for elbow in _ELBOW:
        offset = math.atan2(b * math.sin(elbow), a + b * math.cos(elbow))
        closest = math.atan2(v, h) - offset
        for pitch in shoulder:
            add(pitch, elbow)
        for angle in (closest, closest + math.pi):
            pitch_value = _lift(angle, shoulder)
            if pitch_value is not None:
                add(pitch_value, elbow)
    for pitch in shoulder:
        closest = math.atan2(v - a * math.sin(pitch), h - a * math.cos(pitch)) - pitch
        for angle in (closest, closest + math.pi):
            elbow_value = _lift(angle, _ELBOW)
            if elbow_value is not None:
                add(pitch, elbow_value)

    # The positive elbow lies strictly inside (0,pi), where the planar map
    # is regular. An interior distance critical point must hit the meridian
    # target itself and is a minimum.
    cosine = ((h * h + v * v) - a * a - b * b) / (2 * a * b)
    if math.cos(_ELBOW[1]) <= cosine <= math.cos(_ELBOW[0]):
        elbow = math.acos(cosine)
        pitch_value = _lift(math.atan2(v, h) - math.atan2(b * math.sin(elbow), a + b * cosine), shoulder)
        if pitch_value is not None:
            add(pitch_value, elbow)
    nearest = min(candidates)
    farthest = max(candidates)
    return DistanceRange(shoulder, _ELBOW, nearest[1], farthest[1], nearest[0], farthest[0])


def _abs_interval(lower: float, upper: float) -> Interval:
    return (0.0 if lower <= 0 <= upper else min(abs(lower), abs(upper)), max(abs(lower), abs(upper)))


def _j_bounds(radius: Interval, azimuth: Interval) -> Interval:
    low, high = sorted((math.sin(azimuth[0]), math.sin(azimuth[1])))
    if _lift(math.pi / 2, azimuth) is not None:
        high = 1.0
    if _lift(-math.pi / 2, azimuth) is not None:
        low = -1.0
    low_abs, high_abs = _abs_interval(low, high)
    return max(0.0, radius[0] * low_abs - _GUARD), radius[1] * high_abs + _GUARD


def _f_bounds(lateral: Interval, terminal: float) -> Interval:
    def value(j: float) -> float:
        return max(j * _COS / _SIN, math.sqrt(max(0.0, (terminal * _COS) ** 2 - j * j)))

    values = value(lateral[0]), value(lateral[1])
    minimum = min(values)
    switch = terminal * _SIN * _COS
    if lateral[0] <= switch <= lateral[1]:
        minimum = min(minimum, value(switch))
    return minimum, max(values)


def _profile_yaw(profile: LimitProfile) -> Interval | None:
    if profile.family != "A" or len(profile.joints) != 5:
        return None
    domains = tuple(joint.source_domain() for joint in profile.joints)
    for domain, expected in zip(domains[1:], (_SHOULDER, _ELBOW, _WRIST, _WRIST), strict=True):
        if not isinstance(domain, LiftedIntervalSet) or len(domain.components) != 1:
            return None
        component = domain.components[0]
        lift = round((component.lower - expected[0]) / math.tau) * math.tau
        tolerance = 0.0 if lift == 0 else 8 * math.ulp(max(1.0, abs(component.lower), abs(component.upper)))
        if tolerance > 1e-10:
            return None
        if (abs(component.lower - (expected[0] + lift)) > tolerance
                or abs(component.upper - (expected[1] + lift)) > tolerance):
            return None
    yaw = domains[0]
    if isinstance(yaw, Unrestricted):
        return -math.pi, math.pi
    if isinstance(yaw, LockedAngle):
        value = math.remainder(yaw.value, math.tau)
        return value, value
    if len(yaw.components) == 1:
        lower = math.remainder(yaw.components[0].lower, math.tau)
        width = min(math.tau, yaw.components[0].upper - yaw.components[0].lower)
        return lower, lower + width
    return None


class CylindricalSweep:
    """Independent adaptive estimates for standard Family A position reach."""

    def __init__(self, lengths: Lengths, profile: LimitProfile):
        self.lengths = lengths
        self.profile = profile
        self.yaw = _profile_yaw(profile)
        self.scale = sum(lengths)
        self.supported = (all(math.isfinite(value) and value > 0 for value in lengths)
                          and self.yaw is not None and math.isfinite(self.scale))

    def local_cell(self, cell: CylindricalCell) -> CellResult:
        """Estimate a whole local cell at reference yaw zero."""
        if not self.supported:
            return CellResult("UNSUPPORTED", "requires positive links and the reviewed four local stops", 0)
        a, b, c = (value / self.scale for value in self.lengths)
        radius = cell.radius[0] / self.scale, cell.radius[1] / self.scale
        height = cell.height[0] / self.scale, cell.height[1] / self.scale
        radial_lo = math.hypot(radius[0], _abs_interval(*height)[0])
        if radial_lo > 1 + _GUARD:
            return CellResult("OUT", "entire cell beyond total link length")
        radial_hi = math.hypot(radius[1], _abs_interval(*height)[1])
        if not math.isfinite(radial_hi) or min(a, b, c) < 1e-12:
            return CellResult("OPEN", "cell or link ratio outside guarded arithmetic range")
        azimuth = cell.azimuth
        j_range = _j_bounds(radius, azimuth)
        if j_range[0] > c + _GUARD:
            return CellResult("OUT", "entire lateral interval beyond terminal reach")
        r0 = (radius[0] + radius[1]) / 2
        alpha = (azimuth[0] + azimuth[1]) / 2
        z0 = (height[0] + height[1]) / 2
        point = r0 * math.cos(alpha), r0 * math.sin(alpha), z0
        # The radial/angular term comes from
        # |r e(a) - r0 e(a0)|² = (r-r0)² + 4 r r0 sin²((a-a0)/2).
        delta = math.hypot(
            (radius[1] - radius[0]) / 2,
            (height[1] - height[0]) / 2,
            2 * math.sqrt(radius[1] * r0) * math.sin((azimuth[1] - azimuth[0]) / 4),
        ) + _GUARD
        f_lo, f_hi = _f_bounds(j_range, c)
        constant = a * a - b * b - c * c
        g_lo = (radial_lo**2 + constant + 2 * b * f_lo - _GUARD) / (2 * a)
        g_hi = (radial_hi**2 + constant + 2 * b * f_hi + _GUARD) / (2 * a)

        outer = _shoulder_arcs(point[0], z0, g_hi + delta)
        for arc in outer:
            bounds = _range(a, b, point, arc)
            if bounds.minimum - delta <= c <= bounds.maximum + delta:
                break
        else:
            return CellResult("OUT", "every outer shoulder rectangle misses terminal distance")

        inner = _shoulder_arcs(point[0], z0, g_lo - delta)
        for arc in inner:
            bounds = _range(a, b, point, arc)
            if bounds.minimum + delta <= c <= bounds.maximum - delta:
                bounds = replace(bounds, minimum=bounds.minimum * self.scale, maximum=bounds.maximum * self.scale)
                return CellResult("IN", "one inner shoulder rectangle brackets distance throughout", bracket=bounds)
        return CellResult("OPEN", "no guarded whole-cell decision")

    def tile(
        self,
        radius: Interval,
        height: Interval,
        *,
        budget: int = 8192,
        angular_tol: float = math.radians(0.001),
        seam: float = -math.pi,
    ) -> TileResult:
        """Partition a base tile into source azimuth bands and sweep each union."""
        _budget(budget, angular_tol)
        full = ((seam, seam + math.tau),)
        root = CylindricalCell(radius, height, full[0])
        axis = radius[1] == 0
        pending = deque([("a", root)])
        leaves: list[AngularLeaf] = []
        evaluations = 0
        while pending:
            identity, cell = pending.popleft()
            if evaluations >= budget:
                result = CellResult("OPEN", "angular cell budget exhausted", 0)
            else:
                result = self.local_cell(cell)
                evaluations += result.evaluations
                if result.decision == "OPEN" and not axis and _angular_split(cell, angular_tol):
                    pending.extend(zip((identity + "0", identity + "1"), _split_azimuth(cell), strict=True))
                    continue
            leaves.append(AngularLeaf(identity, identity[:-1] or None, cell, result))
        leaf_tuple = tuple(sorted(leaves, key=lambda leaf: leaf.cell.azimuth))
        inner = _union(leaf.cell.azimuth for leaf in leaf_tuple if leaf.result.decision == "IN")
        outer = _union(leaf.cell.azimuth for leaf in leaf_tuple if leaf.result.decision != "OUT")
        open_arcs = _union(leaf.cell.azimuth for leaf in leaf_tuple if leaf.result.decision == "OPEN")
        yaw = self.yaw if self.yaw is not None else (0.0, math.tau)
        return TileResult(
            inner, outer, periodic_sum(inner, yaw, seam=seam), periodic_sum(outer, yaw, seam=seam),
            full, leaf_tuple, evaluations, open_arcs, axis,
        )

    def world_cell(
        self, cell: CylindricalCell, *, budget: int = 8192, angular_tol: float = math.radians(0.001),
    ) -> CellResult:
        """Evaluate against varying legal yaw without sampling world corners."""
        _budget(budget, angular_tol)
        if self.yaw is None or not self.supported:
            return self.local_cell(cell)
        theta_l, theta_h = cell.azimuth
        yaw_l, yaw_h = self.yaw
        local_l = theta_l - yaw_h
        local_h = min(local_l + math.tau, theta_h - yaw_l)
        if cell.radius[1] == 0:
            result = self.local_cell(replace(cell, azimuth=(0.0, 0.0)))
            return replace(result, source_azimuth=(0.0, 0.0))
        pending = deque([replace(cell, azimuth=(local_l, local_h))])
        evaluations = 0
        undecided = False
        inside: list[Interval] = []
        # A fixed physical endpoint lift can cover an entire world cell.
        # These cheap inclusion probes give the yaw crease a chance before
        # searching the rest of the angular domain. Exclusion still requires
        # covering all possible local azimuths.
        if yaw_l < yaw_h and theta_h - theta_l <= math.pi / 4 and budget >= 8:
            for yaw in (yaw_l, yaw_h):
                source_azimuth = theta_l - yaw, theta_h - yaw
                result = self.local_cell(replace(cell, azimuth=source_azimuth))
                evaluations += 1
                if result.decision == "IN":
                    return replace(result, evaluations=evaluations, source_azimuth=source_azimuth, fixed_yaw=yaw)
        while pending and evaluations < budget:
            local = pending.popleft()
            result = self.local_cell(local)
            evaluations += 1
            if result.decision == "OUT":
                continue
            lower, upper = local.azimuth
            if result.decision == "IN":
                if lower + yaw_l <= theta_l and theta_h <= upper + yaw_h:
                    return replace(result, evaluations=evaluations, source_azimuth=local.azimuth)
                inside.append(local.azimuth)
            elif _angular_split(local, angular_tol):
                pending.extend(_split_azimuth(local))
            else:
                undecided = True
        if inside:
            # A union can cover a world cell even when no single source leaf
            # covers it. A single world point still has one source leaf.
            swept = periodic_sum(inside, self.yaw, seam=theta_l)
            if swept[0][0] == theta_l and swept[0][1] >= theta_h:
                return CellResult("IN", "union of swept inner cells covers world cell", evaluations)
        if pending or undecided or inside:
            return CellResult("OPEN", "yaw search retained open or partly covered cells", evaluations)
        return CellResult("OUT", "all possible local azimuth cells excluded by guarded tests", evaluations)

    def cover(
        self,
        root: CylindricalCell,
        *,
        budget: int = 511,
        angular_budget: int = 96,
        max_depth: int = 12,
    ) -> CoverResult:
        """Adapt in three cylindrical coordinates with an explicit retained outer box."""
        _budget(budget, 1.0)
        if angular_budget < 1 or max_depth < 0:
            raise ValueError("invalid angular budget or cell depth")
        pending = deque([("c", root)])
        leaves: list[AngularLeaf] = []
        tiles = evaluations = 0
        while pending:
            identity, cell = pending.popleft()
            if tiles == budget:
                result = CellResult("OPEN", "tile budget exhausted", 0)
            else:
                tiles += 1
                result = self.world_cell(cell, budget=angular_budget, angular_tol=_cell_angular_tol(cell))
                evaluations += result.evaluations
                if result.decision == "OPEN" and len(identity) <= max_depth:
                    try:
                        children = cell.split()
                    except ValueError:
                        result = replace(result, reason="tile cannot split at binary64 precision")
                    else:
                        pending.extend(zip((identity + "0", identity + "1"), children, strict=True))
                        continue
            leaves.append(AngularLeaf(identity, identity[:-1] or None, cell, result))
        return CoverResult(tuple(sorted(leaves, key=lambda leaf: leaf.id)), tiles, evaluations, root)

    def trace(
        self,
        parameter: Interval,
        *,
        radius_at_zero: float,
        height_at_zero: float,
        radial_slope: float,
        vertical_slope: float,
        azimuth: float,
        budget: int = 2048,
        angular_budget: int = 512,
        tolerance: float = 1e-5,
    ) -> TraceResult:
        """Search a fixed azimuth cut with affine radius and height, using whole cells."""
        _interval(parameter)
        _budget(budget, tolerance)
        if angular_budget < 1:
            raise ValueError("invalid angular budget")
        pending = deque([("s", parameter)])
        spans: list[TraceSpan] = []
        tiles = evaluations = 0
        while pending:
            identity, (lo, hi) = pending.popleft()
            r0, r1 = radius_at_zero + radial_slope * lo, radius_at_zero + radial_slope * hi
            z0, z1 = height_at_zero + vertical_slope * lo, height_at_zero + vertical_slope * hi
            cell = CylindricalCell((min(r0, r1), max(r0, r1)), (min(z0, z1), max(z0, z1)), (azimuth, azimuth))
            if tiles == budget:
                result = CellResult("OPEN", "section budget exhausted", 0)
            else:
                tiles += 1
                result = self.world_cell(cell, budget=angular_budget, angular_tol=_cell_angular_tol(cell))
                evaluations += result.evaluations
                mid = (lo + hi) / 2
                if result.decision == "OPEN" and hi - lo > tolerance and lo < mid < hi:
                    pending.extend(((identity + "0", (lo, mid)), (identity + "1", (mid, hi))))
                    continue
            spans.append(TraceSpan((lo, hi), AngularLeaf(identity, identity[:-1] or None, cell, result)))
        ordered = tuple(sorted(spans, key=lambda span: span.parameter))
        inner = _union(span.parameter for span in ordered if span.leaf.result.decision == "IN")
        outer = _union(span.parameter for span in ordered if span.leaf.result.decision != "OUT")
        return TraceResult(ordered, inner, outer, _transitions(ordered), evaluations, parameter)

    def point(self, target: Sequence[float], *, budget: int = 8192) -> PointResult:
        """Recover both admissible wrist lifts and replay each in source and POE FK."""
        x, y, z = target
        if not all(map(math.isfinite, (x, y, z))):
            raise ValueError("expected three finite point coordinates")
        radius = math.hypot(x, y)
        theta = math.atan2(y, x)
        cell = CylindricalCell((radius, radius), (z, z), (theta, theta))
        result = self.world_cell(cell, budget=budget, angular_tol=math.radians(0.00001))
        if result.decision != "IN":
            return PointResult(result.decision, result.reason, result.evaluations)
        if result.source_azimuth is None or self.yaw is None:
            return PointResult("OPEN", "point has no source arc", result.evaluations)
        if result.fixed_yaw is not None:
            yaw = result.fixed_yaw
        elif radius == 0:
            yaw = (self.yaw[0] + self.yaw[1]) / 2
        else:
            alpha_lo = max(result.source_azimuth[0], theta - self.yaw[1])
            alpha_hi = min(result.source_azimuth[1], theta - self.yaw[0])
            if alpha_lo > alpha_hi:
                return PointResult("OPEN", "periodic arc needs endpoint replay", result.evaluations)
            yaw = min(self.yaw[1], max(self.yaw[0], theta - (alpha_lo + alpha_hi) / 2))
        alpha = theta - yaw if radius else 0.0
        fixed = self.local_cell(replace(cell, azimuth=(alpha, alpha)))
        if fixed.bracket is None:
            return PointResult("OPEN", "selected yaw lost its guarded distance bracket", result.evaluations + 1)
        witnesses = self._witnesses((x, y, z), yaw, alpha, fixed.bracket)
        if not witnesses:
            return PointResult("OPEN", "neither wrist sheet passed both FK replays", result.evaluations + 1)
        return PointResult("IN", "valid physical position witness", result.evaluations + 1, witnesses[0], witnesses)

    def _witnesses(
        self, target: Point, yaw: float, alpha: float, bracket: DistanceRange,
    ) -> tuple[PositionWitness, ...]:
        a, b, c = self.lengths
        radius = math.hypot(target[0], target[1])
        h, j, z = radius * math.cos(alpha), radius * math.sin(alpha), target[2]
        t_lo, t_hi = 0.0, 1.0
        p0, e0 = bracket.nearest
        p1, e1 = bracket.farthest
        for _ in range(60):
            mid = (t_lo + t_hi) / 2
            pitch = p0 + (p1 - p0) * mid
            elbow = e0 + (e1 - e0) * mid
            wrist_x, wrist_y = _wrist_center(a, b, pitch, elbow)
            dx, dz = h - wrist_x, z + wrist_y
            if math.hypot(dx, j, dz) < c:
                t_lo = mid
            else:
                t_hi = mid
        total = pitch + elbow
        u = dx * math.cos(total) - dz * math.sin(total)
        v = dx * math.sin(total) + dz * math.cos(total)
        q4 = math.atan2(j, u)
        q5 = math.atan2(-v, math.hypot(u, j))
        witnesses: list[PositionWitness] = []
        for sheet, (wrist_yaw, wrist_pitch) in enumerate(((q4, q5), (q4 + math.pi, math.pi - q5))):
            witness = _verified_witness(
                self.lengths, np.asarray(target), self.profile,
                (yaw, pitch, elbow, wrist_yaw, wrist_pitch), f"{METHOD}-w{sheet}",
            )
            if witness is not None and max(
                witness.production_position_error, witness.independent_position_error,
            ) <= 1e-10 * self.scale:
                witnesses.append(witness)
        return tuple(witnesses)


def _budget(budget: int, angular_tol: float) -> None:
    if budget < 1 or not math.isfinite(angular_tol) or angular_tol <= 0:
        raise ValueError("need a positive budget and angular tolerance")


def _angular_split(cell: CylindricalCell, tolerance: float) -> bool:
    lo, hi = cell.azimuth
    return hi - lo > tolerance and lo < (lo + hi) / 2 < hi


def _split_azimuth(cell: CylindricalCell) -> tuple[CylindricalCell, CylindricalCell]:
    lo, hi = cell.azimuth
    mid = (lo + hi) / 2
    return replace(cell, azimuth=(lo, mid)), replace(cell, azimuth=(mid, hi))


def _cell_angular_tol(cell: CylindricalCell) -> float:
    relative_width = (cell.radius[1] - cell.radius[0] + cell.height[1] - cell.height[0]) / max(
        cell.radius[1], 1e-200,
    )
    return max(math.radians(0.00001), min(math.radians(20), relative_width / 8))


def _transitions(spans: tuple[TraceSpan, ...]) -> tuple[Transition, ...]:
    events: list[Transition] = []
    previous: TraceSpan | None = None
    for span in spans:
        decision = span.leaf.result.decision
        if decision not in ("IN", "OUT"):
            continue
        if previous is not None and previous.leaf.result.decision != decision:
            events.append(Transition(
                (previous.parameter[1], span.parameter[0]), previous.leaf.result.decision, decision,
            ))
        previous = span
    return tuple(events)
