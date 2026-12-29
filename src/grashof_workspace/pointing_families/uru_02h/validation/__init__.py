"""Index topology and exact-coordinate geometric gates for closed triangle meshes."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from itertools import pairwise

from .broadphase import candidates
from .predicates import (
    Coordinate,
    Exact,
    Face,
    Points,
    as_face,
    as_point,
    cross,
    dot,
    interpolate,
    intersection,
    normal,
    projected_membership,
    subtract,
)


@dataclass(frozen=True)
class Issue:
    kind: str
    faces: tuple[int, ...] = ()
    vertices: tuple[int, ...] = ()
    point: tuple[str, ...] = ()
    ancestry: tuple[str, ...] = ()


@dataclass(frozen=True)
class Shell:
    first_face: int
    face_count: int
    euler: int
    signed_volume: str
    depth: int | None


@dataclass(frozen=True)
class Audit:
    verdict: str
    issues: tuple[Issue, ...]
    shells: tuple[Shell, ...]
    candidate_pairs: int
    checked_faces: int
    mesh_sha256: str
    ancestry_sha256: str | None
    stage: str | None


def _mesh_digest(points: Points, faces: Iterable[Face]) -> str:
    digest = hashlib.sha256(b"uru-02h exact indexed mesh v1\n")
    for p in points.exact:
        digest.update((",".join(map(str, p)) + "\n").encode("ascii"))
    digest.update(b"faces\n")
    for face in faces:
        digest.update((",".join(map(str, face)) + "\n").encode("ascii"))
    return digest.hexdigest()


def mesh_digest(vertices: Sequence[Sequence[Coordinate]], faces: Sequence[Sequence[int]]) -> str:
    return _mesh_digest(Points(vertices), (as_face(face, len(vertices)) for face in faces))


def _pair(points: Points, first: Face, second: Face, a: int, b: int) -> Issue | None:
    if set(first) == set(second):
        return Issue("duplicate-face", (a, b))
    contact = intersection(points, first, second)
    if contact is None:
        return None
    return Issue(contact.kind, (a, b), point=tuple(map(str, contact.point)))


def inspect_pair(
    vertices: Sequence[Sequence[Coordinate]],
    faces: Sequence[Sequence[int]],
    first: int,
    second: int,
) -> Issue | None:
    """Replay one pair exactly, using zero-based source IDs and literal wire coordinates."""
    if not (0 <= first < len(faces) and 0 <= second < len(faces) and first != second):
        raise ValueError("distinct existing face IDs required")
    points = Points(vertices)
    a, b = as_face(faces[first], len(vertices)), as_face(faces[second], len(vertices))
    for face_id, face in ((first, a), (second, b)):
        if not any(normal(points.triangle(face))):
            return Issue("collapsed-face", (face_id,), face)
    return _pair(points, a, b, first, second)


def _connected(root: int, graph: dict[int, list[int]]) -> set[int]:
    pending = [root]
    seen = {root}
    while pending:
        for next_id in graph.get(pending.pop(), []):
            if next_id not in seen:
                seen.add(next_id)
                pending.append(next_id)
    return seen


def _links(closed_faces: dict[int, Face]) -> tuple[list[Issue], list[set[int]]]:
    edge_uses: dict[tuple[int, int], list[tuple[int, bool]]] = defaultdict(list)
    vertex_links: dict[int, dict[int, list[int]]] = defaultdict(lambda: defaultdict(list))
    neighbors: dict[int, list[int]] = defaultdict(list)
    for face_id, (a, b, c) in closed_faces.items():
        for p, q, r in ((a, b, c), (b, c, a), (c, a, b)):
            key = (p, q) if p < q else (q, p)
            edge_uses[key].append((face_id, p < q))
            vertex_links[p][q].append(r)
            vertex_links[p][r].append(q)
    issues = []
    for edge, uses in edge_uses.items():
        ids = tuple(face for face, _ in uses)
        if len(uses) != 2:
            issues.append(Issue("edge-incidence", ids, edge))
        elif uses[0][1] == uses[1][1]:
            issues.append(Issue("edge-winding", ids, edge))
        for a, b in pairwise(ids):
            neighbors[a].append(b)
            neighbors[b].append(a)
    for vertex, graph in vertex_links.items():
        if any(len(adjacent) != 2 for adjacent in graph.values()) or len(
            _connected(next(iter(graph)), graph)
        ) != len(graph):
            issues.append(Issue("bad-vertex-link", vertices=(vertex,)))
    roots = set(closed_faces)
    groups = []
    for face_id in closed_faces:
        if face_id in roots:
            group = _connected(face_id, neighbors)
            roots.difference_update(group)
            groups.append(group)
    return issues, groups


def _ray_parity(p: Exact, triangles: list[tuple[Exact, Exact, Exact]]) -> bool | None:
    """Exact shell containment, changing ray on edge/vertex/plane coincidences."""
    for k in range(1, 65):
        ray = Fraction(1), Fraction(k), Fraction(k * k + 1)
        parity = False
        for tri in triangles:
            n = normal(tri)
            rate, offset = dot(n, ray), dot(n, subtract(tri[0], p))
            if not rate:
                if not offset:
                    break
                continue
            if offset / rate <= 0:
                continue
            q = interpolate(p, (p[0] + ray[0], p[1] + ray[1], p[2] + ray[2]), offset / rate)
            axis = max(range(3), key=lambda axis: abs(n[axis]))
            inside, strict = projected_membership(q, tri, axis)
            if inside and not strict:
                break
            parity ^= strict
        else:
            return parity
    return None


def _shells(
    points: Points, faces: dict[int, Face], groups: list[set[int]], safe_to_nest: bool
) -> tuple[list[Shell], list[Issue]]:
    parts = [[points.triangle(faces[i]) for i in sorted(group)] for group in groups]
    shells, issues = [], []
    for j, (group, part) in enumerate(zip(groups, parts, strict=True)):
        first = min(group)
        indices = [faces[i] for i in group]
        vertex_count = len({v for triangle in indices for v in triangle})
        edge_count = len(
            {tuple(sorted((u, v))) for a, b, c in indices for u, v in ((a, b), (b, c), (c, a))}
        )
        volume = sum((dot(a, cross(b, c)) for a, b, c in part), Fraction(0)) / 6
        depth = None
        if safe_to_nest:
            containments = [
                _ray_parity(part[0][0], other) for i, other in enumerate(parts) if i != j
            ]
            if None in containments:
                issues.append(Issue("nesting-unresolved", (first,)))
            else:
                depth = containments.count(True)
                if not volume or (volume > 0) != (depth % 2 == 0):
                    issues.append(Issue("shell-orientation", (first,)))
        shells.append(
            Shell(first, len(group), vertex_count - edge_count + len(group), str(volume), depth)
        )
    return shells, issues


def audit(
    vertices: Sequence[Sequence[Coordinate]],
    faces: Sequence[Sequence[int]],
    *,
    expected_shells: int | None = None,
    chart_normals: Sequence[Sequence[Coordinate]] | None = None,
    face_ancestry: Sequence[str] | None = None,
    max_candidate_pairs: int | None = None,
    stage: str | None = None,
) -> Audit:
    """Verify a closed indexed skin in emitted coordinates.

    Chart normals and expected shell count require independent physical input.
    Without them, ACCEPT covers the mesh geometry only. A budgeted or ambiguous
    audit is PARTIAL unless an observed defect already makes it REJECT.
    """
    if expected_shells is not None and expected_shells < 0:
        raise ValueError("expected shell count must be nonnegative")
    if max_candidate_pairs is not None and max_candidate_pairs < 0:
        raise ValueError("pair budget must be nonnegative")
    if chart_normals is not None and len(chart_normals) != len(faces):
        raise ValueError("each face needs one chart normal")
    if face_ancestry is not None and len(face_ancestry) != len(faces):
        raise ValueError("each face needs one ancestry entry")
    points = Points(vertices)
    parsed = [as_face(f, len(vertices)) for f in faces]
    active: dict[int, Face] = {}
    seen: dict[tuple[int, ...], int] = {}
    issues: list[Issue] = []
    for i, face in enumerate(parsed):
        key = tuple(sorted(face))
        if key in seen:
            issues.append(Issue("duplicate-face", (seen[key], i)))
            continue
        seen[key] = i
        n = normal(points.triangle(face))
        if not any(n):
            issues.append(Issue("collapsed-face", (i,), face))
            continue
        active[i] = face
        if chart_normals is not None:
            side = dot(n, as_point(chart_normals[i]))
            if side <= 0:
                issues.append(Issue("inverted-chart" if side else "chart-undecided", (i,)))
    topology_issues, groups = _links(active)
    issues.extend(topology_issues)
    if expected_shells is None and len(faces) == 0:
        issues.append(Issue("missing-shell"))
    elif expected_shells is not None and len(groups) != expected_shells:
        issues.append(
            Issue("missing-shell" if len(groups) < expected_shells else "unexpected-shell")
        )

    checked = 0
    for a, b in candidates(points, active):
        if max_candidate_pairs is not None and checked >= max_candidate_pairs:
            issues.append(Issue("pair-budget", (a, b)))
            break
        checked += 1
        defect = _pair(points, active[a], active[b], a, b)
        if defect:
            issues.append(defect)

    # An ambiguous external chart normal does not impede exact shell nesting.
    # Keep intrinsic orientation failures visible even under that uncertainty.
    safe_to_nest = all(issue.kind == "chart-undecided" for issue in issues)
    shells, orientation_issues = _shells(points, active, groups, safe_to_nest)
    issues.extend(orientation_issues)
    uncertain = {"pair-budget", "nesting-unresolved", "chart-undecided"}
    verdict = "ACCEPT"
    if issues:
        verdict = "PARTIAL" if all(i.kind in uncertain for i in issues) else "REJECT"
    ancestry_digest = None
    if face_ancestry is not None:
        raw = json.dumps(list(face_ancestry), ensure_ascii=True, separators=(",", ":")).encode(
            "ascii"
        )
        ancestry_digest = hashlib.sha256(raw).hexdigest()
        issues = [replace(i, ancestry=tuple(face_ancestry[f] for f in i.faces)) for i in issues]
    return Audit(
        verdict,
        tuple(issues),
        tuple(shells),
        checked,
        len(parsed),
        _mesh_digest(points, parsed),
        ancestry_digest,
        stage,
    )


def first_invalid(
    stages: Iterable[tuple[str, Sequence[Sequence[Coordinate]], Sequence[Sequence[int]]]],
    *,
    ancestry: Callable[[str, int], str],
) -> tuple[Audit, ...]:
    """Open and bind each realization independently, in the given ancestry order."""
    return tuple(
        audit(
            vertices,
            faces,
            stage=stage,
            face_ancestry=[ancestry(stage, i) for i in range(len(faces))],
        )
        for stage, vertices, faces in stages
    )
