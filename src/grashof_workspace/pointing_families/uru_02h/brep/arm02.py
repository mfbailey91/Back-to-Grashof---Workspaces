"""Exact-support and trim incidence model for the calibrated Typical90 full-pointing regions."""

from collections import defaultdict
from fractions import Fraction as Q
from math import dist

from ...uru_02g2 import records
from . import arm_support as geometry
from . import coverage, incidence
from .arm_support import physical_card

SCHEMA = "uru.02h2.arm02-brep.v1"
TRANSFER_SCHEMA = "uru.02h4.typical90-brep.v1"
SIGNS = ("n", "p")
RADII = ("inner", "outer")
DOMAIN = ["0", "1"]


def _endpoint(radius, name, z=None, y=None):
    if name == "rear" and radius == "outer":
        return f"pole-{z}"
    if name == "equator":
        return f"{radius}-equator-{y}"
    return f"{radius}-{name}-{z}-{y}"


def _vertices(profile):
    result = []
    for radius in RADII:
        for z in SIGNS:
            sz = geometry.signs(z)
            if radius == "outer":
                result.append({
                    "id": _endpoint(radius, "rear", z), "event": {"kind": "pole", "z_sign": sz},
                    "coordinate_box": geometry.event_box(profile, radius, "pole", None, sz),
                    "link": "one radial-circle link; collapsed rear radial rim",
                })
            for y in SIGNS:
                sy = geometry.signs(y)
                for name in (("rear", "low") if radius == "inner" else ("low",)):
                    kind = name + "-joint"
                    result.append({
                        "id": _endpoint(radius, name, z, y),
                        "event": {"kind": kind, "radius": radius, "y_sign": sy, "z_sign": sz},
                        "coordinate_box": geometry.event_box(profile, radius, kind, sy, sz),
                        "link": "one oriented cycle",
                    })
        for y in SIGNS:
            sy = geometry.signs(y)
            result.append({
                "id": _endpoint(radius, "equator", y=y),
                "event": {"kind": "equator", "radius": radius, "y_sign": sy},
                "coordinate_box": geometry.event_box(profile, radius, "equator", sy, None),
                "link": "one oriented cycle",
            })
    return result


def _edge(key, endpoints, curve):
    return {"id": key, "vertices": list(endpoints), "curve": curve,
            "parameter": list(DOMAIN), "parameter_units": "normalized",
            "multiplicity": 1, "subdivision": list(DOMAIN)}


def _edges():
    edges = []
    for z in SIGNS:
        sz = geometry.signs(z)
        for y in SIGNS:
            sy = geometry.signs(y)
            for name in ("rear", "low"):
                kind = f"{name}-join"
                edges.append(_edge(f"{kind}-{z}-{y}",
                                   (_endpoint(r, name, z, y) for r in RADII),
                                   {"kind": kind, "z_sign": sz, "y_sign": sy}))
    for y in SIGNS:
        edges.append(_edge(f"low-equator-{y}", (_endpoint(r, "equator", y=y) for r in RADII),
                           {"kind": "low-equator", "y_sign": geometry.signs(y)}))
    for radius in RADII:
        for z in SIGNS:
            if radius == "inner":
                side = f"rear-{z}"
                edges.append(_edge(f"{radius}-{side}", (_endpoint(radius, "rear", z, y) for y in ("p", "n")),
                                   {"kind": "radial-trim", "radius": radius, "side": side}))
            for y in SIGNS:
                for name, endpoints in (
                    ("middle", (_endpoint(radius, "rear", z, y), _endpoint(radius, "low", z, y))),
                    ("low", (_endpoint(radius, "equator", y=y), _endpoint(radius, "low", z, y))),
                ):
                    side = f"{name}-{z}-{y}"
                    edges.append(_edge(f"{radius}-{side}", endpoints,
                                       {"kind": "radial-trim", "radius": radius, "side": side}))
    return edges


def _use(edge, sign, mapping):
    return {"edge": edge, "direction": sign, "pcurve": mapping}


def _affine(s, t):
    return {"kind": "affine-normalized", "u_ends": s, "v_ends": t}


def _boundary(side, bottom, top, orientation, collapse=False):
    visits = [
        _use(bottom, 1, _affine(["0", "1"], ["0", "0"])),
        _use(f"outer-{side}", 1, _affine(["1", "1"], ["0", "1"])),
        _use(top, -1, _affine(["0", "1"], ["1", "1"])),
        _use(f"inner-{side}", -1, _affine(["0", "0"], ["0", "1"])),
    ]
    if collapse:
        visits.pop(1)
    if orientation == -1:
        return [{**visit, "direction": -visit["direction"]} for visit in reversed(visits)]
    return visits


def _stitch(uses, edges):
    """Order the radial coedges by oriented vertex identity, including the poles."""
    by_start = {}
    for use in uses:
        a, b = edges[use["edge"]]["vertices"]
        if use["direction"] < 0:
            a, b = b, a
        if a in by_start:
            raise ValueError("radial rim junction branches")
        by_start[a] = b, use
    start = min(by_start)
    order = []
    current = start
    while by_start:
        try:
            current, use = by_start.pop(current)
        except KeyError as exc:
            raise ValueError("radial coedges leave a trim gap") from exc
        order.append(use)
    if current != start:
        raise ValueError("unclosed radial rim")
    return order


def _faces(supports, edges):
    side_loops = {}
    for z in SIGNS:
        rear = f"rear-{z}"
        side_loops[rear] = _boundary(rear, f"rear-join-{z}-p", f"rear-join-{z}-n",
                                     supports[rear]["orientation"], collapse=True)
        for y in SIGNS:
            middle, low = f"middle-{z}-{y}", f"low-{z}-{y}"
            side_loops[middle] = _boundary(middle, f"rear-join-{z}-{y}", f"low-join-{z}-{y}",
                                           supports[middle]["orientation"])
            side_loops[low] = _boundary(low, f"low-equator-{y}", f"low-join-{z}-{y}",
                                        supports[low]["orientation"])
    radial = defaultdict(list)
    for visits in side_loops.values():
        for visit in visits:
            name = visit["edge"]
            curve = edges[name]["curve"]
            if curve["kind"] == "radial-trim":
                radial[curve["radius"]].append(
                    _use(name, -visit["direction"], {"kind": "radial-stereographic", "side": curve["side"],
                                                     "radius": curve["radius"]})
                )
    loops = {**{radius: _stitch(radial[radius], edges) for radius in RADII}, **side_loops}
    return [
        {"id": name, "support": name, "genus": 0, "orientation": support["orientation"],
         "loops": [loops[name]], "loop_roles": ["outer"],
         "witness_uv": ["0", "0"] if name in RADII else ["1/2", "1/2"],
         "active_side": "legal residual nonnegative",
         "coverage": "closed trimmed chart including its incident seams"}
        for name, support in supports.items()
    ]


def build(physical):
    profile = geometry.bind(physical)
    case = geometry.physical_case(physical)
    original = case == "02-typical90"
    if not original:
        coverage.certify_transfer(physical)
    proof = geometry.domain_proof(profile)
    supports = geometry.support_records(profile)
    edges = _edges()
    faces = _faces({r["id"]: r for r in supports}, {r["id"]: r for r in edges})
    sine2 = profile.a*profile.c/(profile.b*profile.outer)
    return {
        "schema": SCHEMA if original else TRANSFER_SCHEMA,
        "model": {
            "kind": "arm02-typical90" if original else "typical90", "physical_id": profile.identity,
            "physical": physical_card(case), "frame": "shoulder-xyz", "units": "model",
            "task": "full-pointing", "closed": True, "chart_guards": proof,
            "inner_radius": {"exact": "sqrt(a²+b²-sqrt(2) a b)+c", "enclosure": profile.inner.json()},
            "outer_radius": str(profile.outer),
            "angular_constant": {"angle_degrees": "10", "squared_norm": "1",
                                 "isolation": "cos(30deg)=4cos³(10deg)-3cos(10deg)"},
            "predecessor": ("02H.1 analytical scope at 08eb3944d528e82f03cd5b872cca7b05fcec2282" if original
                            else "02H.3 verified B-rep at 1da9b82"),
        },
        "supports": supports, "vertices": _vertices(profile), "edges": edges, "faces": faces,
        "shells": [{"id": f"arm{case[:2]}-full-pointing", "faces": [face["id"] for face in faces], "depth": 0,
                    "closure": "CLOSED", "euler": 2, "orientation": "outward",
                    "topology": "two radial disks joined by the trimmed lateral annulus"}],
        "strata": [
            {"id": f"collapsed-outer-rear-{z}", "dimension": 0, "vertex": f"pole-{z}",
             "kind": "outer-rear-tangency", "incident_faces": ["outer", f"rear-{z}", f"middle-{z}-n", f"middle-{z}-p"],
             "contact_owner": "outer sphere and spherical rear cap both attain the axial point",
             "middle_limit": {"angle": "170deg−asin(sqrt(a c/(b r_outer)))",
                              "squared_sine_of_angle_deficit": str(sine2)}}
            for z in SIGNS
        ],
        "unresolved": [],
    }


def _geometry(graph):
    profile = geometry.bind(graph["model"]["physical"])
    return profile, {row["id"]: row for row in graph["supports"]}


def edge_point(graph, edge_id, t):
    """Evaluate a global trim in canonical edge orientation for display."""
    profile, supports = _geometry(graph)
    edge = next(item for item in graph["edges"] if item["id"] == edge_id)
    return geometry.global_point(profile, edge["curve"], t, supports)


def _pcurve(profile, supports, mapping, t):
    t = geometry.unit_parameter(t)
    if mapping["kind"] == "affine-normalized":
        uv = []
        for field in ("u_ends", "v_ends"):
            p, q = map(Q, mapping[field])
            uv.append(float(p)+float(q-p)*t)
        return tuple(uv)
    if mapping["kind"] == "radial-stereographic":
        s = 0 if mapping["radius"] == "inner" else 1
        p = geometry.side_point(profile, supports[mapping["side"]], (s, t))
        return geometry.radial_projection(profile, mapping["radius"], p)
    raise ValueError("unknown incident parameter curve")


def pcurve_point(graph, face_id, edge_id, t):
    """Evaluate the requested face UV at canonical parameter t.

    The coedge traversal is from t=0 to t=1 for direction +1 and reversed
    for direction −1. UV at a given physical t is unchanged by traversal.
    """
    profile, supports = _geometry(graph)
    face = next(item for item in graph["faces"] if item["id"] == face_id)
    use = next(item for loop in face["loops"] for item in loop if item["edge"] == edge_id)
    return _pcurve(profile, supports, use["pcurve"], t)


def _on_face(profile, support, uv):
    if support["kind"] == "radial-sphere":
        return geometry.radial_point(profile, support, uv)
    return geometry.side_point(profile, support, uv)


def face_point(graph, face_id, uv):
    """Lift local chart coordinates for a numerical diagnostic."""
    profile, supports = _geometry(graph)
    return _on_face(profile, supports[face_id], uv)


def _shared_owners(curve):
    """Re-derive both physical owners from the seam support equations."""
    kind = curve["kind"]
    if kind == "radial-trim":
        return {curve["radius"], curve["side"]}
    y = "p" if curve["y_sign"] == 1 else "n"
    if kind == "low-equator":
        return {f"low-{z}-{y}" for z in SIGNS}
    z = "p" if curve["z_sign"] == 1 else "n"
    return {f"middle-{z}-{y}", f"rear-{z}" if kind == "rear-join" else f"low-{z}-{y}"}


def _read_incident_map(curve, support):
    """Derive incident restrictions by substituting the common support equations."""
    trim = curve["kind"]
    kind = support["kind"]
    if trim == "radial-trim":
        if kind == "radial-sphere":
            # The side curve is evaluated at its fixed radius, then transformed
            # by (y,z)/(r+x). The inverse gives the same point for every t.
            return {"kind": "radial-stereographic", "side": curve["side"],
                    "radius": support["radius"]}
        s = "0" if curve["radius"] == "inner" else "1"
        return {"kind": "affine-normalized", "u_ends": [s, s], "v_ends": ["0", "1"]}
    if kind == "rear-sphere" and trim == "rear-join":
        # theta=170 or 190 degrees, according to the signed y branch.
        t = "0" if curve["y_sign"] == 1 else "1"
    elif kind == "middle-torus" and trim in ("rear-join", "low-join"):
        # d=0,u=c gives psi=0; d=c,u=0 gives psi=pi/2.
        t = "0" if trim == "rear-join" else "1"
    elif kind == "low-plane" and trim in ("low-equator", "low-join"):
        # On the plane d=c the same signed support meets at Z=0, or at Z=t0.
        t = "0" if trim == "low-equator" else "1"
    else:
        raise ValueError("trim cannot occur on the named analytical support")
    return {"kind": "affine-normalized", "u_ends": ["0", "1"], "v_ends": [t, t]}


def reopen(graph, physical):
    """Read incidence, source ownership and canonical physical/evaluator bindings.

    The numerical trim agreement is a falsification control. Domain and pole
    guards are validated separately by exact interval and rational algebra.
    """
    profile = geometry.bind(physical)
    audit = incidence.verify(graph)
    if records.encoded(graph) != records.encoded(build(physical)):
        raise ValueError("changed physical B-rep support, trim, or incidence descriptor")
    supports = {row["id"]: row for row in graph["supports"]}
    vertices = {row["id"]: row for row in graph["vertices"]}
    owned = defaultdict(list)
    for face in graph["faces"]:
        for loop in face["loops"]:
            for visit in loop:
                owned[visit["edge"]].append((face["id"], visit))
    worst = 0.
    for edge in graph["edges"]:
        curve = edge["curve"]
        uses = owned[edge["id"]]
        if {name for name, _ in uses} != _shared_owners(curve) or len(uses) != 2:
            raise ValueError("detached physical trim owners")
        for name, visit in uses:
            if visit["pcurve"] != _read_incident_map(curve, supports[name]):
                raise ValueError("invalid incident restriction of the canonical edge")
        for t, vertex_id in zip((0, 1), edge["vertices"], strict=True):
            v = vertices[vertex_id]
            point = geometry.global_point(profile, curve, t, supports)
            for coord, box in zip(point, v["coordinate_box"], strict=True):
                lo, hi = map(float, map(Q, box))
                if not lo-5e-13 <= coord <= hi+5e-13:
                    raise ValueError("numeric trim endpoint disagrees with its physical event")
        for t in (0, .125, .25, .5, .75, .875, 1):
            point = geometry.global_point(profile, curve, t, supports)
            for name, visit in uses:
                local = _pcurve(profile, supports, visit["pcurve"], t)
                measured = dist(point, _on_face(profile, supports[name], local))
                worst = max(worst, measured)
    if worst > 5e-13:
        raise ValueError("incident trim evaluators disagree")
    guards = geometry.domain_proof(profile)
    return {"status": "ACCEPT", "incidence": audit, "trim_identities": len(graph["edges"]),
            "directed_uses": sum(map(len, owned.values())), "maximum_numeric_trim_gap": worst,
            "endpoint_checks": 2*len(graph["edges"]),
            "pole_links": {"status": "ACCEPT", "epsilon_limit": "1/100",
                           "squared_radius_monotonic_margin": guards["pole_link_squared_radius_monotonic_margin"]}}
