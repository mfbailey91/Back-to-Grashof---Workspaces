"""Arm 02 structured tessellation with canonical graph edge schedules."""

from collections import Counter, defaultdict
from fractions import Fraction as Q
from functools import partial
from itertools import pairwise
from math import atan, ceil, cos, dist, hypot, isfinite, pi, sin, sqrt, tan

from ...uru_02g2 import records
from . import arm02
from . import arm_support as support

SCHEMA = "uru.02h3.brep-mesh.v1"
DENOMINATORS = {1: 1000, 2: 4000, 3: 16000}
ROUNDS = 16
TRIANGLE_LIMIT = 2_000_000


def _difference(a, b):
    return tuple(x-y for x, y in zip(a, b, strict=True))


def _chord(p, q, t):
    return tuple((1-t)*x+t*y for x, y in zip(p, q, strict=True))


def _sagitta(sample, p, q):
    delta, run = _difference(sample, p), _difference(q, p)
    square = sum(x*x for x in run)
    if square == 0:
        return dist(sample, p)
    t = min(1.0, max(0.0, sum(x*y for x, y in zip(delta, run, strict=True))/square))
    return dist(sample, _chord(p, q, t))


def _turning_cosine(p, m, q):
    a, b = _difference(m, p), _difference(q, m)
    length = hypot(*a)*hypot(*b)
    return sum(x*y for x, y in zip(a, b, strict=True))/length if length else 1.0


def _selector(curve, seeds, target, angle):
    """Select chords using geometric lift probes. The proof bound is separate."""
    points = {}

    def sample(t):
        if t not in points:
            points[t] = curve(float(t))
        return points[t]

    def partition(left, right, depth):
        mid = (left+right)/2
        p, m, q = map(sample, (left, mid, right))
        error = max(_sagitta(sample(left+alpha*(right-left)), p, q)
                    for alpha in (Q(1, 4), Q(1, 2), Q(3, 4)))
        if error <= target and _turning_cosine(p, m, q) >= cos(angle):
            return [left]
        if depth == ROUNDS:
            raise ValueError(f"unresolved trim subdivision on {left} to {right}")
        return partition(left, mid, depth+1)+partition(mid, right, depth+1)

    result = []
    for left, right in pairwise(seeds):
        result.extend(partition(left, right, 0))
    return (*result, Q(1))


def _dyadic_root(f):
    """Isolate a bracketed change for a display seed on a 2^-36 grid."""
    lo, hi = Q(0), Q(1)
    sign = f(0) > 0
    for _ in range(36):
        mid = (lo+hi)/2
        if (f(float(mid)) > 0) == sign:
            lo = mid
        else:
            hi = mid
    return (lo+hi)/2


def _extrema(profile, edge):
    curve = edge["curve"]
    a, b, c = map(float, profile.lengths)
    ri = float((profile.inner.lo+profile.inner.hi)/2)
    ro = float(profile.outer)
    kind = curve["kind"]
    if kind in {"rear-join", "low-join"}:
        r2 = a*a + ((b-c)**2 if kind == "rear-join" else b*b+c*c)
        s = (sqrt(r2)-ri)/(ro-ri)
        return (Q(round(s*2**36), 2**36),) if 0 < s < 1 else ()
    if kind != "radial-trim" or not curve["side"].startswith("middle-"):
        return ()
    r = ri if curve["radius"] == "inner" else ro
    k = b*c/a
    t0 = (r*r+a*a-b*b-c*c)/(2*a)
    beta = c*c-k*k
    alpha = k*t0-beta
    t1 = t0+k
    if 3*alpha <= beta:
        raise ValueError("middle trim derivative guard failed")

    def slope(t):
        psi = pi*t/2
        w = cos(psi)
        loss = 2*sin(psi/2)**2
        d_base = (r+t1)*(ro-r)*(r-(a-b+c))/(2*a)
        h = sqrt(d_base+loss*(2*alpha+beta*loss))
        h_slope = sin(psi)*(alpha+beta*loss)/h if h else sqrt(alpha)
        return -support.C*h_slope+support.S*c*w

    # The squared ratio of the h term to cos(psi) increases on this chart.
    # In loss coordinates its log derivative is positive by 3*alpha > beta.
    return (_dyadic_root(slope),) if slope(0) > 0 else ()


class Builder:
    def __init__(self, graph, level, grade_poles):
        arm02.reopen(graph, graph["model"]["physical"])
        self.graph = graph
        self.profile, self.supports = arm02._geometry(graph)
        self.level = level
        self.target = sum(self.profile.lengths)/DENOMINATORS[level]
        self.angle = sqrt(8/DENOMINATORS[level])
        self.grade_poles = grade_poles
        self.vertices = []
        self.lineage = []
        self.triangles = []
        self.owners = []
        self.uv = []
        self.boundary = {}
        self.vertex_ids = {}

    def vertex(self, xyz, lineage):
        index = len(self.vertices)
        self.vertices.append(xyz)
        self.lineage.append(lineage)
        return index

    def triangle(self, owner, rows, positive=True):
        if not positive:
            rows = (rows[0], rows[2], rows[1])
        ids, uv = zip(*rows, strict=True)
        if len(set(ids)) != 3:
            raise ValueError(f"collapsed triangle on {owner}")
        if len(self.triangles) >= TRIANGLE_LIMIT:
            raise ValueError("two-million-triangle construction ceiling")
        self.triangles.append(ids)
        self.owners.append(owner)
        self.uv.append(uv)

    def edge_point(self, edge, t):
        return support.global_point(self.profile, edge["curve"], t, self.supports)

    def lift(self, owner, uv):
        return arm02._on_face(self.profile, self.supports[owner], uv)

    def sample_edges(self):
        schedules = {}
        radial = []
        counterpart = {}
        for edge in self.graph["edges"]:
            key, curve = edge["id"], edge["curve"]
            seeds = {Q(0), Q(1, 2), Q(1), *_extrema(self.profile, edge)}
            if curve["kind"] != "radial-trim":
                # Cluster in physical radius deficit at the common pole.
                seeds.update(1-(1-Q(i, 8))**2 for i in range(9))
                radial.append(key)
            else:
                counterpart.setdefault(curve["side"], []).append(key)
            evaluator = partial(self.edge_point, edge)
            base = _selector(evaluator, sorted(seeds), float(self.target), 2*self.angle)
            if self.grade_poles and key in radial:
                graded = set(base)
                # Fixed dyadic grading in polar radius, independent of all test planes.
                for k in range(4, 9):
                    depth = Q(1, 4**k)
                    graded.add(1-depth)
                    if depth <= Q(1, 64*DENOMINATORS[self.level]):
                        break
                base = _selector(evaluator, sorted(graded), float(self.target), 2*self.angle)
            schedules[key] = base
        groups = [radial, *counterpart.values()]
        for group in groups:
            common = tuple(sorted({t for key in group for t in schedules[key]}))
            for key in group:
                schedules[key] = common

        for edge in self.graph["edges"]:
            key = edge["id"]
            ids = []
            for t in schedules[key]:
                xyz = self.edge_point(edge, t)
                if t in (0, 1):
                    name = edge["vertices"][int(t)]
                    if name not in self.vertex_ids:
                        self.vertex_ids[name] = self.vertex(xyz, {"kind": "graph-vertex", "id": name})
                    index = self.vertex_ids[name]
                    if dist(self.vertices[index], xyz) > 2e-12:
                        raise ValueError(f"split physical graph vertex {name}")
                else:
                    index = self.vertex(xyz, {"kind": "trim", "edge": key, "parameter": str(t)})
                ids.append(index)
            self.boundary[key] = {"parameters": [str(t) for t in schedules[key]], "vertices": ids}
        return schedules

    def rim(self, face):
        for use in face["loops"][0]:
            edge = self.boundary[use["edge"]]
            values = list(zip(edge["vertices"], edge["parameters"], strict=True))
            if use["direction"] < 0:
                values.reverse()
            for index, t in values[:-1]:
                yield index, arm02._pcurve(self.profile, self.supports, use["pcurve"], float(Q(t)))

    def radial_face(self, face):
        owner = face["id"]
        rim = list(self.rim(face))
        poloidal = []
        for _, (u, v) in rim:
            rho = hypot(u, v)
            if rho <= 0:
                raise ValueError("radial trim reached the interior stereographic origin")
            poloidal.append((u/rho, v/rho, 2*atan(rho)))
        radius = dist(self.vertices[rim[0][0]], (0.,0.,0.))
        steps = ceil(max(theta for _, _, theta in poloidal)/sqrt(8*float(self.target)/radius))
        center = (self.vertex(self.lift(owner, (0., 0.)), {"kind": "face", "face": owner, "uv": [0., 0.]}), (0., 0.))
        prior = None
        fractions = {Q(j, steps) for j in range(1, steps+1)}
        if self.grade_poles:
            fractions.update(1-Q(1, steps*2**k) for k in range(1,4))
        for fraction in sorted(fractions):
            current = rim
            if fraction < 1:
                current = []
                for u, v, theta in poloidal:
                    rho = tan(float(fraction)*theta/2)
                    uv = (rho*u, rho*v)
                    index = self.vertex(self.lift(owner, uv), {"kind": "face", "face": owner, "uv": uv})
                    current.append((index, uv))
            for i in range(len(current)):
                k = (i+1) % len(current)
                if prior is None:
                    self.triangle(owner, (center, current[i], current[k]))
                else:
                    self.triangle(owner, (prior[i], current[i], current[k]))
                    self.triangle(owner, (prior[i], current[k], prior[k]))
            prior = current

    def side_face(self, face, schedules):
        name = face["id"]
        by_uv = {}
        longitudinal = None
        for use in face["loops"][0]:
            key, mapping = use["edge"], use["pcurve"]
            a, b = (tuple(map(Q, mapping[k])) for k in ("u_ends", "v_ends"))
            if a[0] != a[1]:
                longitudinal = schedules[key]
            for index, t in zip(self.boundary[key]["vertices"], schedules[key], strict=True):
                uv = (a[0]+(a[1]-a[0])*t, b[0]+(b[1]-b[0])*t)
                if uv in by_uv and by_uv[uv] != index:
                    raise ValueError(f"shared trim UV lost incidence on {name}")
                by_uv[uv] = index
        transverse = schedules[f"inner-{name}"]
        collapsed = self.supports[name]["kind"] == "rear-sphere"
        outward = face["orientation"] > 0
        if longitudinal is None:
            raise ValueError(f"no common radial schedule on {name}")
        chart = []
        for s in longitudinal:
            ring = []
            for t in transverse:
                uv = (float(s), float(t))
                key = (s, Q(0) if collapsed and s == 1 else t)
                index = by_uv.get(key)
                if index is None:
                    index = self.vertex(self.lift(name, uv), {"kind": "face", "face": name, "uv": uv})
                ring.append((index, uv))
            chart.append(ring)
        for u in range(len(chart)-1):
            for v in range(len(transverse)-1):
                p, q = chart[u][v:v+2]
                r, s = chart[u+1][v:v+2]
                if r[0] == s[0]:
                    self.triangle(name, (p, r, q), outward)
                else:
                    self.triangle(name, (p, r, s), outward)
                    self.triangle(name, (p, s, q), outward)

    def body(self):
        schedules = self.sample_edges()
        for face in self.graph["faces"]:
            if self.supports[face["id"]]["kind"] == "radial-sphere":
                self.radial_face(face)
            else:
                self.side_face(face, schedules)
        return {"schema": SCHEMA, "boundary_sha256": records.digest(self.graph), "physical_id": self.profile.identity,
                "level": self.level, "target_model_unit": str(self.target), "vertices": self.vertices,
                "triangles": self.triangles, "triangle_faces": self.owners, "triangle_uv": self.uv,
                "vertex_ancestry": self.lineage, "edges": self.boundary}


def build(graph, level, *, grade_poles=False):
    if type(level) is not int or level not in DENOMINATORS:
        raise ValueError("choose one of the three mesh selector levels")
    body = Builder(graph, level, grade_poles).body()
    body["metrics"] = inspect(graph, body)
    return records.sealed(body)


def inspect(graph, body):
    """Independently read chart winding, graph seams and materialized incidence."""
    xyz, ancestry = body["vertices"], body["vertex_ancestry"]
    triangles, owners, corners = (body[k] for k in ("triangles", "triangle_faces", "triangle_uv"))
    if (body["physical_id"] != graph["model"]["physical_id"] or body["boundary_sha256"] != records.digest(graph)
            or not 0 < len(triangles) <= TRIANGLE_LIMIT or len(xyz) != len(ancestry)):
        raise ValueError("invalid physical mesh binding or count")
    if any(len(p) != 3 or not all(map(isfinite, p)) for p in xyz):
        raise ValueError("nonfinite or unshaped mesh coordinate")
    face_counts = Counter(owners)
    profile, supports = arm02._geometry(graph)
    if face_counts.keys() != supports.keys():
        raise ValueError("source mesh omitted an admitted chart")
    uses = defaultdict(list)
    uv_lift, used = {}, set()
    max_gap = 0.
    for indices, owner, uv in zip(triangles, owners, corners, strict=True):
        if len(set(indices)) != 3 or any(type(i) is not int or i < 0 or i >= len(xyz) for i in indices):
            raise ValueError("invalid mesh indices")
        used.update(indices)
        pu, pv = _difference(uv[1], uv[0])
        qu, qv = _difference(uv[2], uv[0])
        if not (pu*qv-pv*qu)*supports[owner]["orientation"] > 0:
            raise ValueError(f"mesh reverses or collapses the certified chart on {owner}")
        for i, t in zip(indices, uv, strict=True):
            key = (owner, i)
            # The rear chart's collapsed row has many valid UV coordinates at one pole.
            if key not in uv_lift or (supports[owner]["kind"] == "rear-sphere" and t[0] == 1):
                lift = arm02._on_face(profile, supports[owner], t)
                uv_lift[key] = t
                max_gap = max(max_gap, dist(xyz[i], lift))
            elif tuple(uv_lift[key]) != tuple(t):
                raise ValueError(f"one source vertex has two regular chart parameters on {owner}")
        for a, b in pairwise((*indices, indices[0])):
            uses[min(a,b), max(a,b)].append((a, b, owner))
    if max_gap > 2e-12 or len(used) != len(xyz):
        raise ValueError("unbound source vertex or trim lift gap")

    graph_edges = {edge["id"]: edge for edge in graph["edges"]}
    if body["edges"].keys() != graph_edges.keys():
        raise ValueError("missing canonical trim schedule")
    seam_uses = {}
    for face in graph["faces"]:
        for coedge in face["loops"][0]:
            key = coedge["edge"]
            ids = body["edges"][key]["vertices"]
            parameters = tuple(map(Q, body["edges"][key]["parameters"]))
            if (len(ids) != len(parameters) or len(ids) < 2 or parameters[0] != 0 or parameters[-1] != 1
                    or any(a >= b for a, b in pairwise(parameters))):
                raise ValueError(f"invalid canonical trim schedule {key}")
            if coedge["direction"] < 0:
                ids = ids[::-1]
            for a, b in pairwise(ids):
                seam_uses.setdefault((min(a,b), max(a,b)), set()).add((a,b,face["id"]))
    for key, rows in uses.items():
        if len(rows) != 2 or rows[0][:2] != rows[1][1::-1]:
            raise ValueError(f"source mesh edge does not have two opposite uses {key}")
        if rows[0][2] != rows[1][2] and set(rows) != seam_uses.pop(key, None):
            raise ValueError(f"detached physical face seam {key}")
    if seam_uses:
        raise ValueError("unmaterialized trim segments")
    euler = len(xyz)-len(uses)+len(triangles)
    if euler != graph["shells"][0]["euler"]:
        raise ValueError("source topology differs from the closed graph")

    shared_segments = sum(len(edge["vertices"])-1 for edge in body["edges"].values())
    return {"triangles":len(triangles),"vertices":len(xyz),"mesh_edges":len(uses),"euler":euler,
            "triangles_by_face":dict(face_counts),"shared_trim_segments":shared_segments,
            "maximum_sampled_three_dimensional_lift_gap":max_gap,
            "selector_authority":"chord sagitta and turning probes; materialized geometry audited separately"}


def reopen(graph, packet):
    body = records.unseal(packet)
    if (body["schema"] != SCHEMA or type(body["level"]) is not int or body["level"] not in DENOMINATORS
            or Q(body["target_model_unit"]) != sum(arm_support_lengths(graph))/DENOMINATORS[body["level"]]):
        raise ValueError("unexpected source mesh scope or selector")
    if records.encoded(body["metrics"]) != records.encoded(inspect(graph, body)):
        raise ValueError("serialized source mesh disagrees with its independent incidence readback")
    return body


def arm_support_lengths(graph):
    return tuple(map(Q, graph["model"]["physical"]["abc"]))
