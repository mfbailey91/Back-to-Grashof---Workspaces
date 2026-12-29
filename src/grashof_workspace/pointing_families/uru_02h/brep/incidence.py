"""Read oriented boundary incidence independently of carrier geometry.

A coedge direction is measured in the edge's canonical parameter. Its pcurve
is written in that direction before the coedge applies reversal. A face genus
describes its source chart domain before identifying incident edge uses.
"""

from collections import defaultdict
from fractions import Fraction
from itertools import pairwise


def _index(entries, label):
    if not isinstance(entries, list):
        raise TypeError(f"invalid {label} table")
    indexed = {}
    for item in entries:
        key = item.get("id") if isinstance(item, dict) else None
        if not isinstance(key, str) or not key or key in indexed:
            raise ValueError(f"missing or duplicate {label} ID")
        indexed[key] = item
    return indexed


def _direction(value):
    if type(value) is not int or value not in (-1, 1):
        raise ValueError("incidence directions must be literal -1 or 1")
    return value


def _edge_parameter(edge, vertices):
    endpoint = edge["vertices"]
    if not isinstance(endpoint, list) or len(endpoint) != 2 or any(v not in vertices for v in endpoint):
        raise ValueError("regular edge needs two existing endpoint IDs")
    bounds = edge["parameter"]
    if not isinstance(bounds, list) or len(bounds) != 2 or not all(isinstance(v, str) for v in bounds):
        raise ValueError("invalid edge parameter interval")
    low, high = map(Fraction, bounds)
    if bounds != [str(low), str(high)] or low >= high:
        raise ValueError("invalid or noncanonical edge parameter")
    if not isinstance(edge["curve"], dict) or not edge["curve"]:
        raise ValueError("regular edge needs an analytical curve")


def _face_boundary(face, supports, edges, uses, corners):
    _direction(face["orientation"])
    if face["support"] not in supports:
        raise ValueError("face has no support")
    loops = face["loops"]
    genus = face.get("genus", 0)
    if not isinstance(loops, list) or type(genus) is not int or genus < 0:
        raise ValueError("invalid face domain topology")
    for loop in loops:
        if not isinstance(loop, list) or not loop:
            raise ValueError("face loop is empty")
        oriented = []
        for coedge in loop:
            edge_name = coedge["edge"]
            direction = _direction(coedge["direction"])
            if edge_name not in edges or not isinstance(coedge["pcurve"], dict) or not coedge["pcurve"]:
                raise ValueError("detached coedge or missing parameter curve")
            uses[edge_name].append((face["id"], direction))
            start = int(direction < 0)
            oriented.append(((edge_name, start), (edge_name, 1-start)))
        for previous, current in pairwise([*oriented, oriented[0]]):
            left, right = previous[1], current[0]
            vertex = edges[left[0]]["vertices"][left[1]]
            if edges[right[0]]["vertices"][right[1]] != vertex:
                raise ValueError("coedges break the directed face loop")
            corners[vertex].append((face["id"], left, right))
    return 2 - 2*genus - len(loops)


def _component(start, neighbors):
    visited = {start}
    pending = [start]
    while pending:
        unseen = set(neighbors[pending.pop()]) - visited
        visited.update(unseen)
        pending.extend(unseen)
    return visited


def _vertex_link(vertex, corners, shell_faces, boundary):
    neighbors = defaultdict(list)
    for face, start, finish in corners[vertex]:
        if face in shell_faces:
            neighbors[start].append(finish)
            neighbors[finish].append(start)
    if not neighbors or _component(next(iter(neighbors)), neighbors) != neighbors.keys():
        raise ValueError(f"vertex {vertex} has a disconnected link")
    open_ends = {local for local, adjacent in neighbors.items() if len(adjacent) == 1}
    if any(len(adjacent) not in (1, 2) for adjacent in neighbors.values()):
        raise ValueError(f"vertex {vertex} has a branching link")
    if open_ends != {local for local in neighbors if local[0] in boundary} or len(open_ends) not in (0, 2):
        raise ValueError(f"vertex {vertex} has inconsistent boundary incidence")
    return {"vertex": vertex, "kind": "PATH" if open_ends else "CYCLE", "germs": len(neighbors)}


def _shell(shell, faces, edges, ownership, uses, corners, face_euler):
    listed = shell["faces"]
    if not isinstance(listed, list) or not listed or len(set(listed)) != len(listed):
        raise ValueError("shell needs a unique, nonempty face inventory")
    ids = set(listed)
    if not ids <= faces.keys() or ids & ownership["faces"]:
        raise ValueError("face declared by multiple shells or unknown shell face")
    ownership["faces"].update(ids)
    neighbors = defaultdict(list, {key: [] for key in ids})
    included = set()
    boundary = set()
    for edge, edge_uses in uses.items():
        chosen = [(face, orientation) for face, orientation in edge_uses if face in ids]
        if not chosen:
            continue
        if len(chosen) != len(edge_uses) or len(chosen) > 2:
            raise ValueError("regular edge crosses shells or has more than two uses")
        included.add(edge)
        if len(chosen) == 1:
            boundary.add(edge)
            continue
        (first, a), (second, b) = chosen
        if a == b:
            raise ValueError("regular edge needs opposing coedges")
        neighbors[first].append(second)
        neighbors[second].append(first)
    if _component(listed[0], neighbors) != ids:
        raise ValueError("shell has disconnected face incidence")
    expected = shell.get("open_edges", [])
    if not isinstance(expected, list) or len(set(expected)) != len(expected) or set(expected) != boundary:
        raise ValueError("unpaired edge must be declared in the open boundary")
    closure = shell["closure"]
    if closure not in ("OPEN", "CLOSED") or (closure == "OPEN") != bool(boundary):
        raise ValueError("shell closure differs from coedge incidence")
    shell_vertices = {vertex for edge in included for vertex in edges[edge]["vertices"]}
    if shell_vertices & ownership["vertices"]:
        raise ValueError("incident shells share a vertex; use a separate contact stratum")
    ownership["vertices"].update(shell_vertices)
    links = [_vertex_link(v, corners, ids, boundary) for v in sorted(shell_vertices)]
    euler = len(shell_vertices) - len(included) + sum(face_euler[face] for face in listed)
    if type(shell["euler"]) is not int or shell["euler"] != euler:
        raise ValueError("shell Euler characteristic differs from incidence")
    if closure == "CLOSED" and (euler > 2 or euler % 2):
        raise ValueError("closed oriented shell has impossible Euler characteristic")
    return {"id": shell["id"], "euler": euler, "closure": closure, "links": links,
            "faces": len(ids), "edges": len(included), "vertices": len(shell_vertices)}


def verify(graph):
    """Check graph incidence and topology, leaving geometric claims to the reader."""
    try:
        if not isinstance(graph["model"], dict):
            raise TypeError("missing physical model")
        supports = _index(graph["supports"], "support")
        faces = _index(graph["faces"], "face")
        edges = _index(graph["edges"], "edge")
        vertices = _index(graph["vertices"], "vertex")
        shells = _index(graph["shells"], "shell")
        strata = _index(graph["strata"], "stratum")
        if not isinstance(graph["unresolved"], list):
            raise TypeError("invalid unresolved stratum table")
        for stratum in strata.values():
            if type(stratum["dimension"]) is not int or stratum["dimension"] not in (0, 1, 2):
                raise ValueError("contact strata require a dimension from 0 through 2")
        for edge in edges.values():
            _edge_parameter(edge, vertices)
        uses = defaultdict(list)
        corners = defaultdict(list)
        face_euler = {name: _face_boundary(face, supports, edges, uses, corners)
                      for name, face in faces.items()}
        owned = {"faces": set(), "vertices": set()}
        summaries = [_shell(s, faces, edges, owned, uses, corners, face_euler) for s in shells.values()]
        if owned["faces"] != faces.keys() or owned["vertices"] != vertices.keys() or uses.keys() != edges.keys():
            raise ValueError("detached regular face, edge or vertex")
        partial = bool(graph["unresolved"]) or any(s["closure"] == "OPEN" for s in summaries)
        return {"status": "PARTIAL" if partial else "ACCEPT", "shells": summaries,
                "counts": {"supports": len(supports), "faces": len(faces), "edges": len(edges),
                           "vertices": len(vertices), "strata": len(strata)}}
    except (KeyError, TypeError, ZeroDivisionError) as exc:
        raise ValueError("malformed boundary incidence") from exc
