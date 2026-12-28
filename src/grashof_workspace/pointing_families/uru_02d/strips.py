"""B1 numerical reconstruction by tiling radius and height before sweeping yaw.

The existing 02D kernel bounds an entire local source tile. Sweeping its angular
unions once gives a world estimate for that tile, independent of target queries.
No guarded estimate in this module establishes a formal cell classification.
"""

from __future__ import annotations

import heapq
import math
from bisect import bisect_right
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Literal

from ..limited_a_position import PositionWitness
from ..source import Lengths
from .cylindrical import (
    CylindricalCell,
    CylindricalSweep,
    Interval,
    Point,
    _cell_angular_tol,
    _union,
)

Arcs = tuple[Interval, ...]
Status = Literal["IN", "OUT", "OPEN", "UNSUPPORTED", "CONFLICT", "OUTSIDE_DOMAIN"]
METHOD = "02d1-cylindrical-base-tiles-v1"


def _meet(a: Arcs, b: Arcs) -> Arcs:
    """Intersect two sorted closed unions, including singleton contacts."""
    result = []
    i = j = 0
    while i < len(a) and j < len(b):
        lo, hi = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if lo <= hi:
            result.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return _union(result)


def _width(arcs: Arcs) -> float:
    return math.fsum(hi - lo for lo, hi in arcs)


def _contains(arcs: Arcs, angle: float) -> bool:
    return any(lo <= angle <= hi for lo, hi in arcs)


def _close_circle(arcs: Arcs, azimuth: Interval) -> Arcs:
    """Represent a closed seam contact at both copies of the same angle."""
    seam, end = azimuth
    if not arcs:
        return arcs
    starts_at_seam = arcs[0][0] == seam
    ends_at_seam = arcs[-1][1] == end
    if starts_at_seam and not ends_at_seam:
        return (*arcs, (end, end))
    if ends_at_seam and not starts_at_seam:
        return ((seam, seam), *arcs)
    return arcs


@dataclass(frozen=True, slots=True)
class StripTile:
    """An evaluated base tile and its retained numerical bounds.

    The three source unions are the local angular evidence from this tile.
    World unions may also inherit evidence from the parent.
    """

    node: int
    parent: int | None
    radius: Interval
    height: Interval
    source_inner: Arcs
    source_outer: Arcs
    source_open: Arcs
    inner: Arcs
    outer: Arcs
    evaluations: int
    reasons: tuple[str, ...]
    depth: int = 0
    children: tuple[int, ...] = ()
    formal_status: Literal["OPEN"] = "OPEN"

    @property
    def base_measure(self) -> float:
        """Integrate the cylindrical radial factor once, before angular width."""
        a, b = self.radius
        z_lo, z_hi = self.height
        return (b - a) * (a + b) / 2 * (z_hi - z_lo if z_lo < z_hi else 1.0)

    @property
    def open_measure(self) -> float:
        return self.base_measure * max(0.0, _width(self.outer) - _width(self.inner))

    @property
    def ambiguous(self) -> bool:
        return self.inner != self.outer


@dataclass(frozen=True, slots=True)
class StripCover:
    nodes: tuple[StripTile, ...]
    formal_outer: CylindricalCell
    yaw: Interval | None
    role: Literal["section", "slab"]
    divisions: int | None
    radial_shift: float
    angular_budget: int
    max_evaluations: int | None
    lengths: Lengths
    profile_digest: str
    method: str = METHOD
    certified: Literal[False] = False

    @property
    def leaves(self) -> tuple[StripTile, ...]:
        return tuple(tile for tile in self.nodes if not tile.children)

    @property
    def evaluations(self) -> int:
        return sum(node.evaluations for node in self.nodes)

    @property
    def estimated_inner(self) -> float:
        return math.fsum(node.base_measure * _width(node.inner) for node in self.leaves)

    @property
    def estimated_outer(self) -> float:
        return math.fsum(node.base_measure * _width(node.outer) for node in self.leaves)

    @property
    def conflicts(self) -> int:
        return sum("CONFLICT" in tile.reasons for tile in self.nodes)

    def tile_at(self, point: Point) -> StripTile | None:
        """Use half-open base ownership with closed bounds on the domain rim."""
        x, y, z = point
        r = math.hypot(x, y)
        (a, b), (lo, hi) = self.formal_outer.radius, self.formal_outer.height
        if not (a <= r <= b and lo <= z <= hi):
            return None
        if self.divisions is not None:
            index = bisect_right(self.nodes, r, key=lambda tile: tile.radius[0]) - 1
            return self.nodes[index]
        tile = self.nodes[0]
        while tile.children:
            left, right = (self.nodes[index] for index in tile.children)
            if r >= right.radius[0] and z >= right.height[0]:
                tile = right
            else:
                tile = left
        return tile

    def lookup(self, point: Point) -> Status:
        tile = self.tile_at(point)
        if tile is None:
            return "OUTSIDE_DOMAIN"
        if "CONFLICT" in tile.reasons:
            return "CONFLICT"
        if "UNSUPPORTED" in tile.reasons:
            return "UNSUPPORTED"
        if point[0] == 0.0 and point[1] == 0.0:
            # The local azimuth is immaterial at the common physical axis.
            return "IN" if tile.inner else "OPEN" if tile.outer else "OUT"
        seam, end = self.formal_outer.azimuth
        theta = seam + (math.atan2(point[1], point[0]) - seam) % math.tau
        angles = (theta, end) if theta == seam else (theta,)
        if any(_contains(tile.inner, angle) for angle in angles):
            return "IN"
        return "OPEN" if any(_contains(tile.outer, angle) for angle in angles) else "OUT"

    def replay(self, sweep: CylindricalSweep, point: Point) -> PositionWitness | None:
        """Recover a legal yaw lift from an originating arc and run both FK checks."""
        if (
            self.lookup(point) != "IN"
            or self.yaw is None
            or sweep.yaw != self.yaw
            or sweep.lengths != self.lengths
            or sweep.profile.digest != self.profile_digest
        ):
            return None
        tile = self.tile_at(point)
        theta = math.atan2(point[1], point[0])
        radius = math.hypot(*point[:2])
        height = point[2]
        yaw_l, yaw_h = self.yaw
        while tile is not None:
            for a, b in tile.source_inner:
                first = math.ceil((a + yaw_l - theta) / math.tau)
                last = math.floor((b + yaw_h - theta) / math.tau)
                for turn in range(first, last + 1):
                    lifted = theta + turn * math.tau
                    lo, hi = max(a, lifted - yaw_h), min(b, lifted - yaw_l)
                    if lo > hi:
                        continue
                    for alpha in ((lo + hi) / 2, lo, hi):
                        cell = CylindricalCell((radius, radius), (height, height), (alpha, alpha))
                        local = sweep.local_cell(cell)
                        if local.bracket is None:
                            continue
                        yaw = min(yaw_h, max(yaw_l, lifted - alpha))
                        witnesses = sweep._witnesses(point, yaw, alpha, local.bracket)
                        if witnesses:
                            return witnesses[0]
            tile = self.nodes[tile.parent] if tile.parent is not None else None
        # The axis has no distinguished canonical angle. B0 explicitly handles it.
        return sweep.point(point).witness if radius == 0.0 else None


def _tile(
    sweep: CylindricalSweep,
    domain: CylindricalCell,
    budget: int,
    node: int,
    parent: StripTile | None = None,
) -> StripTile:
    seam = domain.azimuth[0]
    local = sweep.tile(domain.radius, domain.height, budget=budget, seam=seam,
                       angular_tol=_cell_angular_tol(domain))
    inner, outer = local.limited_inner, local.limited_outer
    reasons = []
    if not sweep.supported:
        reasons.append("UNSUPPORTED")
    else:
        if any(leaf.result.evaluations == 0 for leaf in local.leaves):
            reasons.append("ANGULAR_BUDGET")
        if any(leaf.result.decision == "OPEN" and leaf.result.evaluations for leaf in local.leaves):
            reasons.append("NUMERICAL_GUARD")
        if parent is not None:
            # Parent and child can describe the same contact using opposite
            # seam copies. Close both circles before set intersections.
            azimuth = domain.azimuth
            inner = _close_circle(_union((*parent.inner, *inner)), azimuth)
            outer = _meet(_close_circle(parent.outer, azimuth), _close_circle(outer, azimuth))
        if _meet(inner, outer) != inner:
            inner, outer = (), (domain.azimuth,)
            reasons.append("CONFLICT")
        if inner != outer:
            reasons.append("PARTIAL_COVER")
    return StripTile(node, None if parent is None else parent.node, domain.radius, domain.height,
                     local.local_inner, local.local_outer, local.local_open, inner, outer,
                     local.evaluations, tuple(reasons), 0 if parent is None else parent.depth + 1)


def _make_domain(radius: Interval, height: Interval, seam: float) -> CylindricalCell:
    return CylindricalCell(radius, height, (seam, seam + math.tau))


def uniform_strips(
    sweep: CylindricalSweep,
    height: float,
    *,
    divisions: int,
    radial_shift: float = 0.0,
    seam: float = -math.pi,
    angular_budget: int = 96,
) -> StripCover:
    """Reproduce the shifted, clipped fixed-height development strip comparison."""
    if divisions < 1 or angular_budget < 1 or not 0 <= radial_shift < 1:
        raise ValueError("expected positive quotas and a fractional radial shift in [0, 1)")
    domain = _make_domain((0.0, sweep.scale), (height, height), seam)
    edges = [0.0, *((i + radial_shift) * sweep.scale / divisions
                    for i in range(divisions) if i + radial_shift > 0.0), sweep.scale]
    nodes = tuple(
        _tile(sweep, replace(domain, radius=(a, b)), angular_budget, index)
        for index, (a, b) in enumerate(pairwise(edges))
    )
    return StripCover(nodes, domain, sweep.yaw, "section", divisions, radial_shift,
                      angular_budget, None, sweep.lengths, sweep.profile.digest)


def _split(domain: CylindricalCell) -> tuple[CylindricalCell, CylindricalCell] | None:
    axis = "radius" if (domain.radius[1] - domain.radius[0] >=
                        domain.height[1] - domain.height[0]) else "height"
    lo, hi = getattr(domain, axis)
    mid = lo + (hi - lo) / 2
    if not lo < mid < hi:
        return None
    return replace(domain, **{axis: (lo, mid)}), replace(domain, **{axis: (mid, hi)})


def adaptive_tiles(
    sweep: CylindricalSweep,
    radius: Interval,
    height: Interval,
    *,
    max_evaluations: int,
    seam: float = -math.pi,
    angular_budget: int = 96,
    max_depth: int = 32,
) -> StripCover:
    """Use complete radial/height tiles and reserve work for both children.

    Refinement is ordered by world uncertainty after periodic union. An
    unresolved singleton still enters the queue. Every successful split keeps
    the parent's intervals behind both child estimates.
    """
    if max_evaluations < 0 or angular_budget < 1 or max_depth < 0:
        raise ValueError("invalid evaluation budget or subdivision depth")
    domain = _make_domain(radius, height, seam)
    role: Literal["section", "slab"] = "section" if height[0] == height[1] else "slab"
    if max_evaluations:
        root = _tile(sweep, domain, min(angular_budget, max_evaluations), 0)
    else:
        root = StripTile(0, None, radius, height, (), (domain.azimuth,), (), (),
                         (domain.azimuth,), 0, ("UNVISITED",))
    nodes = [root]
    queue: list[tuple[float, int, int]] = []
    spent = root.evaluations

    def enqueue(tile: StripTile) -> None:
        if tile.ambiguous and not any(flag in tile.reasons for flag in
                                      ("CONFLICT", "UNSUPPORTED", "UNVISITED")):
            priority = max(tile.open_measure, math.ulp(math.tau) * tile.base_measure)
            heapq.heappush(queue, (-priority, tile.depth, tile.node))

    enqueue(root)
    while queue:
        _, _, index = heapq.heappop(queue)
        parent = nodes[index]
        subdomain = replace(domain, radius=parent.radius, height=parent.height)
        children = _split(subdomain)
        if children is None:
            nodes[index] = replace(parent, reasons=(*parent.reasons, "PRECISION_LIMIT"))
        elif parent.depth >= max_depth:
            nodes[index] = replace(parent, reasons=(*parent.reasons, "DEPTH_LIMIT"))
        elif max_evaluations - spent < 2 * angular_budget:
            nodes[index] = replace(parent, reasons=(*parent.reasons, "BASE_BUDGET"))
        else:
            left, right = (
                _tile(sweep, child, angular_budget, len(nodes) + offset, parent)
                for offset, child in enumerate(children)
            )
            spent += left.evaluations + right.evaluations
            nodes[index] = replace(parent, children=(left.node, right.node))
            nodes.extend((left, right))
            enqueue(left)
            enqueue(right)
    return StripCover(tuple(nodes), domain, sweep.yaw, role, None, 0.0,
                      angular_budget, max_evaluations, sweep.lengths, sweep.profile.digest)
