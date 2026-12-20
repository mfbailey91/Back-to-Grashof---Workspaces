"""Mechanism-aligned numerical slabs for the reviewed five-stop URU profile."""

from __future__ import annotations

import heapq
import math
import time
from collections import deque
from dataclasses import dataclass, replace
from typing import Literal

from .cylindrical import (
    AngularLeaf,
    CellResult,
    CylindricalCell,
    CylindricalSweep,
    Interval,
    TileResult,
    _abs_interval,
    _union,
    periodic_sum,
)
from .strips import StripCover, StripTile, _close_circle, _meet, _tile, _width

METHOD = "02d2-cylindrical-b2-v1"
_LATERAL_GUARD = 1e-10


@dataclass(frozen=True, slots=True)
class LateralSupport:
    status: Literal["BOUNDED", "OUT", "UNSUPPORTED"]
    source_halfwidth: float | None
    minimum_wrist: float
    maximum_wrist: float
    exterior_distance: float
    interior_distance: float


def _wrist_bounds(lengths: tuple[float, float, float]) -> Interval:
    a, b, _ = lengths
    # Stable through equal proximal lengths, unlike a squared difference
    # formed from the cosine recurrence. The legal elbow lies in (0, pi).
    def width(q: float) -> float:
        return math.hypot(a - b, 2 * math.sqrt(a * b) * math.cos(math.radians(q) / 2))

    return width(145), width(15)


def lateral_support(sweep: CylindricalSweep, domain: CylindricalCell) -> LateralSupport:
    """Bound the two signed local support lobes using the elbow distance shell.

    The exterior expression is monotone decreasing in the positive wrist
    radius on its positive side. The interior expression is increasing when
    the wrist radius exceeds c, which is an explicit precondition here.
    Widening and normalized arithmetic are numerical guards rather than
    directed interval certificates.
    """
    if not sweep.supported:
        return LateralSupport("UNSUPPORTED", None, 0.0, 0.0, 0.0, 0.0)
    scale = sweep.scale
    a, b, c = (length / scale for length in sweep.lengths)
    wlo, whi = _wrist_bounds((a, b, c))
    g = _LATERAL_GUARD
    wl, wu = max(0.0, wlo - g), whi + g
    zlo, zhi = (z / scale for z in _abs_interval(*domain.height))
    rlo, rhi = (r / scale for r in domain.radius)
    rho_lo = max(0.0, math.hypot(rlo, zlo) - g)
    rho_hi = math.hypot(rhi, zhi) + g
    reported_wrist = wlo * scale, whi * scale
    if rho_lo > wu + c + g or rho_hi < wl - c - g:
        return LateralSupport("OUT", None, *reported_wrist, 0.0, 0.0)
    exterior = max(0.0, (rho_lo**2 - (c + g)**2 - wu**2) / (2 * wu) - g)
    interior = 0.0
    if wl > c + g:
        interior = max(0.0, (wl**2 + max(c - g, 0.0)**2 - rho_hi**2) / (2 * wl) - g)
    lateral = math.sqrt(max(0.0, (c + g)**2 - max(exterior, interior)**2)) + g
    limit = math.asin(min(1.0, lateral / max(rlo - g, g))) if rlo > g else math.pi / 2
    return LateralSupport("BOUNDED", limit, *reported_wrist, exterior * scale, interior * scale)


@dataclass(frozen=True, slots=True)
class B2Options:
    support_bounds: bool = True
    anchors: bool = True
    caps: tuple[int, ...] = (96, 192, 384)
    paired: bool = True
    balance_root: bool = False
    fair_every: int = 4
    event_surface: bool = False
    max_depth: int = 32
    radial_shift: float = 0.0
    height_shift: float = 0.0
    resolution: int = 52

    def __post_init__(self) -> None:
        if not self.caps or self.caps[0] < 1 or tuple(sorted(set(self.caps))) != self.caps:
            raise ValueError("angular caps must be strictly increasing positive integers")
        if self.fair_every < 0 or self.max_depth < 0 or self.resolution < 2:
            raise ValueError("invalid B2 schedule")
        if any(not math.isfinite(x) or not 0 <= x < 1 for x in
               (self.radial_shift, self.height_shift)):
            raise ValueError("phase offsets must be fractional grid steps")


@dataclass(frozen=True, slots=True)
class B2Build:
    cover: StripCover
    options: B2Options
    local_calls: int
    quick_rejections: int
    angular_restarts: int
    restart_calls: int
    paired_splits: int
    fair_pops: int
    queue_seconds: float
    elapsed_seconds: float


class _Kernel(CylindricalSweep):
    def __init__(self, model: CylindricalSweep, options: B2Options):
        super().__init__(model.lengths, model.profile)
        self.options = options
        self.quick_rejections = 0

    def uses_fast_anchors(self, radius: Interval, budget: int) -> bool:
        return (self.options.support_bounds and self.options.anchors
                and budget >= 8 and budget == self.options.caps[0]
                and radius[0] > 1.16 * self.lengths[-1])

    def tile(
        self,
        radius: Interval,
        height: Interval,
        *,
        budget: int = 8192,
        angular_tol: float = math.radians(.001),
        seam: float = -math.pi,
    ) -> TileResult:
        root = CylindricalCell(radius, height, (seam, seam + math.tau))
        support = lateral_support(self, root)
        if not self.supported or radius[1] == 0:
            return super().tile(radius, height, budget=budget, angular_tol=angular_tol, seam=seam)
        if budget < 8 or not self.options.support_bounds:
            return super().tile(radius, height, budget=budget, angular_tol=angular_tol, seam=seam)
        if support.status == "OUT":
            self.quick_rejections += 1
            return TileResult((), (), (), (), (root.azimuth,), (), 1, (), False)
        width = support.source_halfwidth
        assert width is not None
        return self._half_lobes(root, width, budget, angular_tol)

    def _half_lobes(
        self, root: CylindricalCell, width: float, budget: int, tolerance: float,
    ) -> TileResult:
        """Use the two legal local signs. The proof reflects q4 through J = 0."""
        seam = root.azimuth[0]
        assert self.yaw is not None
        inner: list[Interval] = []
        remainder: list[Interval] = []
        pending: deque[tuple[float, Interval]] = deque()
        evaluations = 0
        # Fast anchors sample the guarded support extent. An unsuccessful
        # singleton never removes an interval from the outer cover.
        fast = self.uses_fast_anchors(root.radius, budget)

        def mirrored(center: float, arc: Interval) -> tuple[Interval, Interval]:
            return ((center - arc[1], center - arc[0]), (center + arc[0], center + arc[1]))

        def test(center: float, arc: Interval) -> CellResult:
            nonlocal evaluations
            cell = replace(root, azimuth=(center + arc[0], center + arc[1]))
            result = self.local_cell(cell)
            evaluations += result.evaluations
            return result

        def classify(center: float, arc: Interval, result: CellResult) -> None:
            if result.decision == "IN":
                inner.extend(mirrored(center, arc))
            elif result.decision != "OUT":
                pending.append((center, arc))

        for center in (0.0, math.pi):
            arc = (0.0, width)
            result = test(center, arc)
            classify(center, arc, result)
            if result.decision != "OPEN" or not self.options.anchors:
                continue
            # Both anchors are world-seam independent, including the small-r
            # charts. The interior fractional probes improve swept coverage.
            probes = (0.0, .98, .85, .55, .3) if fast else (0.0, .85)
            for fraction in probes:
                if evaluations >= budget:
                    break
                alpha = fraction * width
                if test(center, (alpha, alpha)).decision == "IN":
                    inner.extend(mirrored(center, (alpha, alpha)))
                    if fraction:
                        break
        if not fast:
            while pending and evaluations < budget:
                center, (lo, hi) = pending.popleft()
                mid = lo + (hi - lo) / 2
                if hi - lo <= tolerance or not lo < mid < hi:
                    remainder.extend(mirrored(center, (lo, hi)))
                    continue
                # Never lose the unprocessed half after a budget check.
                if budget - evaluations < 2:
                    pending.appendleft((center, (lo, hi)))
                    break
                for arc in ((lo, mid), (mid, hi)):
                    classify(center, arc, test(center, arc))
        resolved_guard = _union(remainder)
        for center, arc in pending:
            remainder.extend(mirrored(center, arc))
        open_arcs = _union(remainder)
        lower = _union(inner)
        upper = _union((*inner, *remainder))
        flags = []
        if resolved_guard or (fast and open_arcs):
            flags.append(AngularLeaf(
                "g", None, root, CellResult("OPEN", "guarded support remainder", 1),
            ))
        if pending and not fast:
            flags.append(AngularLeaf(
                "a", None, root, CellResult("OPEN", "angular cell budget exhausted", 0),
            ))
        return TileResult(
            lower, upper, periodic_sum(lower, self.yaw, seam=seam),
            periodic_sum(upper, self.yaw, seam=seam), (root.azimuth,),
            tuple(flags), evaluations, open_arcs, False,
        )


def _evaluate(
    kernel: _Kernel, cell: CylindricalCell, cap: int, node: int, parent: StripTile | None = None,
) -> StripTile:
    result = _tile(kernel, cell, cap, node, parent)
    if "NUMERICAL_GUARD" in result.reasons and kernel.uses_fast_anchors(cell.radius, cap):
        # The whole unresolved lobe remains in the outer arcs. These base
        # tiles deferred angular subdivision, so the guard was not exhausted.
        reasons = tuple("ANCHOR_REMAINDER" if reason == "NUMERICAL_GUARD" else reason
                        for reason in result.reasons)
        return replace(result, reasons=reasons)
    return result


def _bisect(
    cell: CylindricalCell, domain: CylindricalCell, axis: str, options: B2Options,
) -> tuple[CylindricalCell, CylindricalCell] | None:
    interval: Interval = getattr(cell, axis)
    lo, hi = interval
    center = lo + (hi - lo) / 2
    origin_lo, origin_hi = getattr(domain, axis)
    shift = options.radial_shift if axis == "radius" else options.height_shift
    step = 2.07 * domain.radius[1] / options.resolution
    # Interior endpoints are already shifted. At a fixed physical rim only
    # the underlying, unclipped dyadic grid is translated.
    rims = int(lo == origin_lo) + int(hi == origin_hi)
    center = min(hi, center + rims * shift * step / 2)
    if not lo < center < hi:
        return None
    return replace(cell, **{axis: (lo, center)}), replace(cell, **{axis: (center, hi)})


def build_b2(
    sweep: CylindricalSweep,
    *,
    evaluations: int,
    seam: float = -math.pi,
    options: B2Options | None = None,
) -> B2Build:
    """Build a complete target-blind partition; no fixture is a constructor input."""
    settings = options or B2Options()
    if evaluations < 0:
        raise ValueError("work allowance is nonnegative")
    start = time.monotonic()
    kernel = _Kernel(sweep, settings)
    s = sweep.scale
    domain = CylindricalCell((0., s), (-s, s), (seam, seam + math.tau))
    root_cap = settings.caps[0]
    if evaluations:
        root = _evaluate(kernel, domain, min(root_cap, evaluations), 0)
    else:
        root = StripTile(0, None, domain.radius, domain.height, (), (domain.azimuth,), (),
                         (), (domain.azimuth,), 0, ("UNVISITED",))
    nodes = [root]
    # The replacement budget is accounted per nodal evaluation. A restart
    # keeps prior evidence and charges every repeated call.
    cap_index = {0: 0}
    queued: dict[int, int] = {}
    mass: list[tuple[float, int, int, int]] = []
    events: list[tuple[float, int, int, int]] = []
    spent = root.evaluations
    pushed = popped = paired = fair = retries = repeated = 0
    queue_s = 0.0
    ratio = tuple(length / s for length in sweep.lengths) if sweep.supported else (0., 0., 0.)
    _, wmax_normalized = _wrist_bounds((ratio[0], ratio[1], ratio[2]))
    wmax = wmax_normalized * s
    c = sweep.lengths[-1]

    def queue(tile: StripTile) -> None:
        nonlocal pushed
        if not tile.ambiguous or any(reason in tile.reasons for reason in
                                     ("UNVISITED", "UNSUPPORTED", "CONFLICT")):
            return
        priority = max(tile.open_measure, math.ulp(math.tau) * tile.base_measure)
        pushed += 1
        generation = pushed
        queued[tile.node] = generation
        key = (-priority, tile.depth, tile.node, generation)
        heapq.heappush(mass, key)
        lo, hi = tile.radius
        zlo, zhi = _abs_interval(*tile.height)
        thickness = hi - lo + tile.height[1] - tile.height[0]
        # Finish thin critical bands as a separate queue. The main queue
        # remains pure residual world volume; it has no gap-width penalty.
        outer_event = (math.hypot(lo, zlo) <= wmax + c and
                       math.hypot(hi, zhi) + 2 * thickness >= wmax + c)
        axis_event = lo <= c <= hi or lo == 0.
        gap = _width(tile.outer) - _width(tile.inner)
        if outer_event or axis_event or (0.0 <= gap < math.pi / 10):
            bonus = 4 if outer_event else 2 if axis_event else 1
            event_priority = priority * bonus
            if settings.event_surface and outer_event and thickness > 0.0:
                # The event budget follows the shell footprint after its
                # radial thickness shrinks. The main heap still uses volume.
                event_priority *= min(32.0, c / thickness)
            heapq.heappush(events, (-event_priority, tile.depth, tile.node, generation))

    def pop(heap: list[tuple[float, int, int, int]]) -> int | None:
        while heap:
            _, _, node, token = heapq.heappop(heap)
            if queued.get(node) == token:
                del queued[node]
                return node
        return None

    queue(root)
    while queued:
        tick = time.monotonic()
        event_turn = settings.fair_every and (popped + 1) % settings.fair_every == 0
        node = pop(events) if event_turn else None
        if node is None:
            node = pop(mass)
        else:
            fair += 1
        queue_s += time.monotonic() - tick
        if node is None:
            break
        parent = nodes[node]
        tile = replace(domain, radius=parent.radius, height=parent.height)
        popped += 1
        level = cap_index[node]
        if (level + 1 < len(settings.caps)
                and "ANGULAR_BUDGET" in parent.reasons
                and tile.radius[1] - tile.radius[0] + tile.height[1] - tile.height[0] < .15 * s
                and evaluations - spent >= settings.caps[level + 1]):
            raw = _evaluate(kernel, tile, settings.caps[level + 1], node)
            spent += raw.evaluations
            retries += 1
            repeated += raw.evaluations
            angular = tile.azimuth
            inner = _close_circle(_union((*parent.inner, *raw.inner)), angular)
            outer = _meet(_close_circle(parent.outer, angular), _close_circle(raw.outer, angular))
            if _meet(inner, outer) != inner:
                inner, outer = (), (angular,)
                raw = replace(raw, reasons=(*raw.reasons, "CONFLICT"))
            parent = replace(raw, parent=parent.parent, depth=parent.depth,
                             source_inner=_union((*parent.source_inner, *raw.source_inner)),
                             inner=inner, outer=outer, evaluations=parent.evaluations + raw.evaluations)
            nodes[node] = parent
            cap_index[node] = level + 1
            if not parent.ambiguous or "CONFLICT" in parent.reasons:
                continue
            if parent.depth + 1 < settings.max_depth and level + 2 < len(settings.caps):
                tick = time.monotonic()
                queue(parent)
                queue_s += time.monotonic() - tick
                continue
        axis = "radius" if parent.radius[1] - parent.radius[0] >= (
            parent.height[1] - parent.height[0]) else "height"
        halves = _bisect(tile, domain, axis, settings)
        other = "height" if axis == "radius" else "radius"
        pair_tiles = tuple(_bisect(half, domain, other, settings) for half in halves) if (
            halves and settings.paired and parent.depth + 2 <= settings.max_depth
            and (node != 0 or not settings.balance_root)
        ) else ()
        groups = [pair for pair in pair_tiles if pair is not None]
        need_pair = len(groups) == 2
        reserve = (4 if need_pair else 2) * root_cap
        reason = ("DEPTH_LIMIT" if parent.depth >= settings.max_depth else
                  "PRECISION_LIMIT" if halves is None else
                  "BASE_BUDGET" if evaluations - spent < reserve else "")
        if reason:
            nodes[node] = replace(parent, reasons=(*parent.reasons, reason))
            continue
        assert halves is not None
        first = len(nodes)
        new_tiles: list[StripTile] = []
        if need_pair:
            paired += 1
            # Binary lineage nodes are only links to the already funded
            # grandchildren. They are never returned as unresolved leaves.
            for i, half in enumerate(halves):
                middle = first + i
                j = first + 2 + 2 * i
                nodes.append(replace(parent, node=middle, parent=node, radius=half.radius,
                                     height=half.height, source_inner=(), source_outer=(),
                                     source_open=(), depth=parent.depth + 1, evaluations=0,
                                     reasons=("PAIRED_LINEAGE",), children=(j, j + 1)))
            for i, pair in enumerate(groups):
                lineage = nodes[first + i]
                new_tiles.extend(_evaluate(kernel, child, root_cap, first + 2 + 2 * i + j, lineage)
                                 for j, child in enumerate(pair))
        else:
            new_tiles.extend(_evaluate(kernel, item, root_cap, first + i, parent)
                             for i, item in enumerate(halves))
        nodes[node] = replace(parent, children=(first, first + 1))
        tick = time.monotonic()
        for item in new_tiles:
            nodes.append(item)
            spent += item.evaluations
            cap_index[item.node] = 0
            queue(item)
        queue_s += time.monotonic() - tick
    cover = StripCover(tuple(nodes), domain, kernel.yaw, "slab", None, settings.radial_shift,
                      root_cap, evaluations, kernel.lengths, kernel.profile.digest, method=METHOD)
    assert spent == cover.evaluations
    return B2Build(cover, settings, spent - kernel.quick_rejections, kernel.quick_rejections,
                   retries, repeated, paired, fair, queue_s, time.monotonic() - start)
