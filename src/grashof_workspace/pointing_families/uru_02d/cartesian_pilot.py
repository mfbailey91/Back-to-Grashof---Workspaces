"""Target-independent 3D Cartesian discovery with a retained full partition."""

from __future__ import annotations

import heapq
from collections import Counter
from dataclasses import dataclass
from math import dist, isfinite
from typing import Literal, cast

from ..limits import LimitProfile
from .cartesian import XYZ, Box, CellResult, Leaf, Seed, evaluate_cell, forward_seeds


@dataclass(frozen=True)
class CartesianCover:
    leaves: tuple[Leaf, ...]
    evaluated: int
    seeds: int
    fits: int
    fit_failures: int
    joint_boxes: int
    unresolved_joint_boxes: int
    scope: str = "floating-point guarded estimates; formal cells remain OPEN"
    source_attempts: tuple[tuple[str, int], ...] = ()
    accepted_sources: tuple[tuple[str, int], ...] = ()
    contraction_attempts: int = 0

    def lookup(self, point: XYZ) -> Literal["IN", "OUT", "OPEN"]:
        votes = {leaf.result.status for leaf in self.leaves if leaf.cell.contains(point)}
        if votes == {"IN"}:
            return "IN"
        if votes == {"OUT"}:
            return "OUT"
        return "OPEN"

    def counts(self) -> dict[str, int]:
        return dict(Counter(leaf.result.status for leaf in self.leaves))


@dataclass(frozen=True)
class Pending:
    box: Box
    parent: str | None
    depth: int
    occupants: tuple[Seed, ...]


def scout(
    lengths: XYZ, profile: LimitProfile, domain: Box, *, cells: int,
    joint_boxes: int, fits: int, seed_count: int, depth_limit: int = 39,
    balanced: bool = False, grid_step: float | None = None, grid_phase: XYZ = (0, 0, 0),
) -> CartesianCover:
    """Search the full domain using FK seeds only to order work and start the inverse."""
    if min(cells, joint_boxes, fits, seed_count, depth_limit) < 0:
        raise ValueError("expected nonnegative pilot quotas")
    if grid_step is not None and (not isfinite(grid_step) or grid_step <= 0 or any(
        not isfinite(value) or not 0 <= value < 1 for value in grid_phase
    )):
        raise ValueError("invalid phased grid")
    seeds = forward_seeds(lengths, profile, seed_count)
    active: dict[str, Pending] = {}
    spatial: list[tuple[float, int, str]] = []
    directed: list[tuple[float, int, str]] = []
    seed_loads = dict(Counter(seed.source for seed in seeds))
    source_order = sorted(seed_loads)
    source_attempts: Counter[str] = Counter()
    accepted_sources: Counter[str] = Counter()

    def enqueue(key: str, record: Pending) -> None:
        active[key] = record
        heapq.heappush(spatial, (float(record.depth), record.depth, key))
        if record.occupants:
            distinct = {seed.source for seed in record.occupants}
            priority = sum(1.0 / seed_loads[source] for source in distinct)
            # One deep path cannot consume the whole directed queue. The first
            # sub-cell without a resident seed continues in the spatial queue.
            heapq.heappush(directed, (-priority / (1 + record.depth), record.depth, key))

    enqueue("c", Pending(domain, None, 0, tuple(s for s in seeds if domain.contains(s.position))))
    leaves: list[Leaf] = []
    evaluated = total_fits = fit_failures = total_boxes = pending_boxes = contractions = 0
    while active and evaluated < cells:
        queue = directed if evaluated % 4 and directed else spatial
        while queue and queue[0][-1] not in active:
            heapq.heappop(queue)
        if not queue:
            queue = spatial
            while queue and queue[0][-1] not in active:
                heapq.heappop(queue)
        key = heapq.heappop(queue)[-1]
        record = active.pop(key)
        # Nearby bank seeds may start the inversion even when none lie in the
        # cell. Neither seed presence nor absence alone decides a box.
        ranked = sorted(seeds, key=lambda seed: dist(seed.position, record.box.center))
        if balanced and source_order:
            rotation = evaluated % len(source_order)
            kinds = source_order[rotation:] + source_order[:rotation]
            leaders = [next(seed for seed in ranked if seed.source == kind) for kind in kinds]
            ranked = leaders + [seed for seed in ranked if seed not in leaders]
        nearby = tuple(ranked[:fits])
        result = evaluate_cell(lengths, profile, record.box, joint_budget=joint_boxes,
                               seeds=nearby, inverse_attempt_budget=fits,
                               preserve_seed_order=balanced)
        evaluated += 1
        total_fits += result.inverse_attempts
        fit_failures += result.inverse_failures
        total_boxes += result.joint_boxes
        pending_boxes += result.pending_joint_boxes
        contractions += result.contraction_attempts
        source_attempts.update(dict(result.source_attempts))
        if result.status == "IN":
            accepted_sources[result.witness.source if result.witness else "free-wrist"] += 1
        children = (split(record.box, grid_step, grid_phase)
                    if result.status == "OPEN" and record.depth < depth_limit
                    else None)
        if children is None:
            leaves.append(Leaf(key, record.parent, record.box, result))
            continue
        for index, child in enumerate(children):
            occupants = tuple(s for s in record.occupants if child.contains(s.position))
            enqueue(f"{key}.{index}", Pending(child, key, record.depth + 1, occupants))
    leaves.extend(
        Leaf(key, item.parent, item.box, CellResult("OPEN", "unvisited target cell"))
        for key, item in active.items()
    )
    return CartesianCover(tuple(sorted(leaves, key=lambda leaf: leaf.cell_id)),
                          evaluated, len(seeds), total_fits, fit_failures, total_boxes, pending_boxes,
                          source_attempts=tuple(sorted(source_attempts.items())),
                          accepted_sources=tuple(sorted(accepted_sources.items())),
                          contraction_attempts=contractions)


def split(box: Box, step: float | None, phase: XYZ) -> tuple[Box, Box] | None:
    if step is None:
        return box.split()
    axis = max(range(3), key=box.widths.__getitem__)
    middle = box.center[axis]
    cut = (round(middle/step-phase[axis])+phase[axis])*step
    if not box.lower[axis] + step/4 < cut < box.upper[axis] - step/4:
        return box.split()
    upper, lower = list(box.upper), list(box.lower)
    upper[axis] = lower[axis] = cut
    return Box(box.lower, cast(XYZ, tuple(upper))), Box(cast(XYZ, tuple(lower)), box.upper)
