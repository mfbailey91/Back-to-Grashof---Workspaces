"""Finite angular sets with explicit endpoint ownership and one physical seam."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import pairwise
from math import isfinite, tau
from typing import Literal

Kind = Literal["EMPTY", "FINITE", "ARCS", "FULL"]


class AngularPrecisionError(ValueError):
    """An endpoint cannot be represented without changing the circular set."""


@dataclass(frozen=True, order=True, slots=True)
class Interval:
    lo: float
    hi: float
    left_closed: bool = True
    right_closed: bool = True

    def contains(self, value: float) -> bool:
        return (self.lo < value < self.hi
                or value == self.lo and self.left_closed
                or value == self.hi and self.right_closed)


def canonical(intervals: Iterable[Interval]) -> tuple[Interval, ...]:
    rows: list[Interval] = []
    for item in sorted(intervals):
        if item.lo == item.hi and not (item.left_closed and item.right_closed):
            continue
        if not rows:
            rows.append(item)
            continue
        old = rows[-1]
        if item.lo > old.hi or item.lo == old.hi and not (item.left_closed or old.right_closed):
            rows.append(item)
        else:
            end = max(old.hi, item.hi)
            rows[-1] = Interval(old.lo, end,
                                old.left_closed or item.lo == old.lo and item.left_closed,
                                (old.hi == end and old.right_closed)
                                or (item.hi == end and item.right_closed))
    return tuple(rows)


def wrap(item: Interval) -> tuple[Interval, ...]:
    lo, hi = item.lo, item.hi
    if not isfinite(lo) or not isfinite(hi) or hi < lo:
        raise ValueError("expected finite forward endpoints for a circular interval")
    width = hi-lo
    start = lo % tau
    # A tiny negative endpoint can round to tau. Keeping an empty gap at the
    # seam would change its meaning, so such an arc needs a wider enclosure.
    if start == tau:
        raise AngularPrecisionError("left endpoint rounds onto the angular seam")
    if width == 0:
        return (Interval(start, start, item.left_closed, item.right_closed),)
    if width > tau or width == tau and (item.left_closed or item.right_closed):
        return (Interval(0., tau),)
    if width == tau:
        return ((Interval(0.,tau,False,False),) if start == 0 else
                (Interval(0.,start,True,False), Interval(start,tau,False,True)))
    end = hi % tau
    if end == tau:
        raise AngularPrecisionError("right endpoint rounds onto the angular seam")
    if end == start:
        raise AngularPrecisionError("positive arc collapsed at its left endpoint")
    if end > start:
        return (Interval(start, end, item.left_closed, item.right_closed),)
    if end == 0:
        return (Interval(start,tau,item.left_closed,item.right_closed),)
    return (Interval(start, tau, item.left_closed, True),
            Interval(0., end, True, item.right_closed))


@dataclass(frozen=True, slots=True)
class AngleSet:
    intervals: tuple[Interval, ...] = ()

    @classmethod
    def from_arcs(cls, arcs: Iterable[tuple[float, float]]) -> AngleSet:
        return cls(canonical(piece for lo, hi in arcs for piece in wrap(Interval(lo, hi))))

    @classmethod
    def empty(cls) -> AngleSet:
        return cls()

    @classmethod
    def full(cls) -> AngleSet:
        return cls((Interval(0., tau),))

    @classmethod
    def singleton(cls, angle: float) -> AngleSet:
        return cls.from_arcs(((angle, angle),))

    @property
    def arcs(self) -> tuple[tuple[float, float], ...]:
        return tuple((piece.lo, piece.hi) for piece in self.intervals)

    @property
    def measure(self) -> float:
        return sum(piece.hi-piece.lo for piece in self.intervals)

    @property
    def pieces(self) -> int:
        count = len(self.intervals)
        if count > 1 and self.intervals[0].lo == 0 and self.intervals[-1].hi == tau and self.contains(0):
            return count-1
        return count

    @property
    def kind(self) -> Kind:
        if not self.intervals:
            return "EMPTY"
        if self.arcs == ((0., tau),) and self.contains(0):
            return "FULL"
        if all(piece.lo == piece.hi for piece in self.intervals):
            return "FINITE"
        return "ARCS"

    def contains(self, angle: float, tolerance: float = 0) -> bool:
        if not isfinite(angle) or not isfinite(tolerance) or tolerance < 0:
            return False
        a = angle % tau
        if a == tau:
            # Mathematical reduction is strictly below tau; quotient rounding
            # alone is insufficient to admit a seam contact.
            return any(piece.lo < tau and piece.hi == tau for piece in self.intervals) or (
                tolerance > 0 and self.contains(0, tolerance))
        if any(piece.contains(a) or a == 0 and piece.contains(tau) for piece in self.intervals):
            return True
        if tolerance == 0:
            return False
        # This margin is for comparing replays, never for constructing an image.
        return any(
            min(abs(a-edge), tau-abs(a-edge)) <= tolerance
            for piece in self.intervals for edge in (piece.lo, piece.hi)
        )

    def _combine(self, other: AngleSet, operation: Callable[[bool, bool], bool]) -> AngleSet:
        cuts = sorted({0., tau, *(edge for row in (*self.intervals, *other.intervals)
                                  for edge in (row.lo, row.hi))})
        points = {x: operation(self.contains(x), other.contains(x)) for x in cuts}
        pieces = [Interval(x, x) for x in cuts[:-1] if points[x]]
        for a, b in pairwise(cuts):
            inside_left = any(piece.lo <= a and b <= piece.hi for piece in self.intervals)
            inside_right = any(piece.lo <= a and b <= piece.hi for piece in other.intervals)
            if operation(inside_left, inside_right):
                pieces.append(Interval(a, b, points[a], points[b]))
        return AngleSet(canonical(pieces))

    def union(self, other: AngleSet) -> AngleSet:
        return self._combine(other, lambda a,b: a or b)

    def intersection(self, other: AngleSet) -> AngleSet:
        return self._combine(other, lambda a,b: a and b)

    def complement(self) -> AngleSet:
        return self._combine(AngleSet.empty(), lambda a,_: not a)

    def translated(self, angle: float) -> AngleSet:
        if self.kind == "FULL":
            return self
        return AngleSet(canonical(piece for old in self.intervals for piece in
                                  wrap(Interval(old.lo+angle, old.hi+angle,
                                                old.left_closed, old.right_closed))))

    def reflected(self) -> AngleSet:
        return AngleSet(canonical(piece for old in self.intervals for piece in
                                  wrap(Interval(-old.hi, -old.lo,
                                                old.right_closed, old.left_closed))))
