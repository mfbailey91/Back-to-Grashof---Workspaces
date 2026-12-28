"""Balanced bounding boxes for complete triangle-pair enumeration."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations

from .predicates import Face, FloatPoint, Points


@dataclass(frozen=True)
class Box:
    low: FloatPoint
    high: FloatPoint

    def overlaps(self, other: Box) -> bool:
        return all(self.low[i] <= other.high[i] and other.low[i] <= self.high[i] for i in range(3))


def enclosing(boxes: list[Box]) -> Box:
    return Box(
        (min(b.low[0] for b in boxes), min(b.low[1] for b in boxes), min(b.low[2] for b in boxes)),
        (
            max(b.high[0] for b in boxes),
            max(b.high[1] for b in boxes),
            max(b.high[2] for b in boxes),
        ),
    )


@dataclass(frozen=True)
class Node:
    box: Box
    count: int
    ids: tuple[int, ...] = ()
    children: tuple[Node, Node] | None = None


def tree(ids: list[int], boxes: dict[int, Box]) -> Node:
    bound = enclosing([boxes[i] for i in ids])
    if len(ids) <= 8:
        return Node(bound, len(ids), tuple(ids))
    axis = max(range(3), key=lambda dim: bound.high[dim] - bound.low[dim])
    ids.sort(key=lambda i: boxes[i].low[axis] / 2 + boxes[i].high[axis] / 2)
    middle = len(ids) // 2
    return Node(bound, len(ids), children=(tree(ids[:middle], boxes), tree(ids[middle:], boxes)))


def across(a: Node, b: Node, boxes: dict[int, Box]) -> Iterator[tuple[int, int]]:
    if not a.box.overlaps(b.box):
        return
    if a.children and (not b.children or a.count >= b.count):
        for child in a.children:
            yield from across(child, b, boxes)
    elif b.children:
        for child in b.children:
            yield from across(a, child, boxes)
    else:
        for i in a.ids:
            for j in b.ids:
                if boxes[i].overlaps(boxes[j]):
                    yield (i, j) if i < j else (j, i)


def within(node: Node, boxes: dict[int, Box]) -> Iterator[tuple[int, int]]:
    if node.children:
        a, b = node.children
        yield from within(a, boxes)
        yield from within(b, boxes)
        yield from across(a, b, boxes)
    else:
        for i, j in combinations(node.ids, 2):
            if boxes[i].overlaps(boxes[j]):
                yield (i, j) if i < j else (j, i)


def candidates(points: Points, faces: dict[int, Face]) -> Iterator[tuple[int, int]]:
    boxes = {
        face_id: enclosing([Box(points.bounds[i], points.bounds[i]) for i in face])
        for face_id, face in faces.items()
    }
    if boxes:
        yield from within(tree(list(boxes), boxes), boxes)
