"""Closed analytical control solids and a separate geometric incidence reader."""

from fractions import Fraction as Q
from itertools import pairwise
from math import cos, sin, sqrt, tau

from ...uru_02g2 import records
from . import incidence

SCHEMA = "uru.02h2.primitive-brep.v1"
KINDS = ("sphere", "shell", "clipped-sphere", "ring-torus", "empty", "point-contact")
ORIGIN = ("0", "0", "0")


def _rational(value):
    if type(value) is bool:
        raise ValueError("physical lengths require rational values")
    return Q(str(value)) if isinstance(value, float) else Q(value)


def _model(kind, parameters):
    keys = {
        "sphere": {"radius"},
        "shell": {"inner_radius", "outer_radius"},
        "clipped-sphere": {"radius", "height"},
        "ring-torus": {"major_radius", "minor_radius"},
        "empty": set(),
        "point-contact": {"point"},
    }
    if kind not in keys:
        raise ValueError("unknown primitive kind")
    parameters = dict(parameters)
    try:
        ordered = None
        if kind == "ring-torus" and "ordered_lengths" in parameters:
            lengths = parameters.pop("ordered_lengths")
            if not isinstance(lengths, (tuple, list)):
                raise ValueError("ordered torus links require a, b and c")
            a, b, c = map(_rational, lengths)
            if not a > b > c > 0:
                raise ValueError("ordered torus links require a > b > c > 0")
            ordered = list(map(str, (a, b, c)))
            parameters.setdefault("major_radius", a)
            parameters.setdefault("minor_radius", b-c)
            if (_rational(parameters["major_radius"]), _rational(parameters["minor_radius"])) != (a, b-c):
                raise ValueError("torus radii disagree with the ordered links")
        if set(parameters) != keys[kind]:
            raise ValueError("wrong primitive parameter names")
        if kind == "point-contact":
            if not isinstance(parameters["point"], (tuple, list)):
                raise ValueError("contact point needs three coordinates")
            point = tuple(map(_rational, parameters["point"]))
            if len(point) != 3:
                raise ValueError("contact point needs three coordinates")
            normalized = {"point": list(map(str, point))}
        else:
            q = {key: _rational(value) for key, value in parameters.items()}
            if (("radius" in q and q["radius"] <= 0)
                or (kind == "shell" and not q["outer_radius"] > q["inner_radius"] > 0)
                or (kind == "clipped-sphere" and not abs(q["height"]) < q["radius"])
                or (kind == "ring-torus" and not q["major_radius"] > q["minor_radius"] > 0)):
                raise ValueError("primitive carrier or nondegenerate clip is outside its domain")
            normalized = {key: str(value) for key, value in q.items()}
            if ordered is not None:
                normalized["ordered_lengths"] = ordered
    except (TypeError, ZeroDivisionError) as exc:
        raise ValueError("primitive model requires finite rational parameters") from exc
    body = {"kind": kind, "units": "model", "frame": "xyz", "task": "closed-solid", "parameters": normalized}
    return {**body, "physical_id": records.digest(body)}


def _sphere(name, radius):
    return {"id": name, "kind": "sphere", "center": list(ORIGIN), "radius": radius}


def _face(name, support, orientation, chart, domain, loops=()):
    return {"id": name, "support": support, "orientation": orientation,
            "chart": chart, "domain": domain, "loops": list(loops), "genus": 0,
            "allowed_side": "against-oriented-normal"}


def _carrier_sphere(name, orientation=1):
    return _face(name, name, orientation, {"kind": "stereographic-atlas", "charts": ["north", "south"]},
                 {"kind": "complete-sphere"})


def _shell(name, face_ids, euler=2, depth=0):
    return {"id": name, "faces": list(face_ids), "euler": euler, "closure": "CLOSED", "depth": depth}


def _circle(kind, center, radius2):
    return {"kind": kind, "center": center, "radius_squared": str(radius2)}


def _edge(name, vertex, curve):
    return {"id": name, "vertices": [vertex, vertex], "parameter": ["0", "1"], "curve": curve,
            "parameter_units": "turn", "multiplicity": 1}


def _coedge(edge, direction, pcurve):
    return {"edge": edge, "direction": direction, "pcurve": pcurve}


def _clip(graph, params):
    height = Q(params["height"])
    radius = Q(params["radius"])
    trim_radius2 = (radius-height)*(radius+height)
    edge = "trim-circle"
    vertex = "circle-anchor"
    cap_curve = {"kind": "uv-circle", "radius_squared": str((radius+height)/(radius-height)),
                 "signs": [1, -1]}
    disk_curve = {"kind": "uv-circle", "radius_squared": str(trim_radius2), "signs": [1, 1]}
    graph["supports"] = [_sphere("sphere", str(radius)),
                         {"id": "clip", "kind": "plane", "normal": ["0", "0", "1"], "offset": str(height)}]
    graph["vertices"] = [{"id": vertex, "point": [{"sqrt": str(trim_radius2)}, "0", str(height)],
                          "kind": "periodic-anchor"}]
    graph["edges"] = [_edge(edge, vertex, _circle("circle-xy", ["0", "0", str(height)], trim_radius2))]
    graph["faces"] = [
        _face("cap", "sphere", 1, {"kind": "south-stereographic", "y_sign": -1},
              {"kind": "disk", "uv_radius_squared": cap_curve["radius_squared"]},
              [[_coedge(edge, -1, cap_curve)]]),
        _face("disk", "clip", 1, {"kind": "xy-plane"}, {"kind": "disk", "uv_radius_squared": str(trim_radius2)},
              [[_coedge(edge, 1, disk_curve)]]),
    ]
    graph["shells"] = [_shell("clipped-solid", ("cap", "disk"))]


def _line_uv(start, end):
    return {"kind": "uv-affine", "start": list(start), "end": list(end)}


def _ring(graph, params):
    major, minor = Q(params["major_radius"]), Q(params["minor_radius"])
    graph["supports"] = [{"id": "torus", "kind": "ring-torus", "axis": ["0", "0", "1"], "center": list(ORIGIN),
                         "major_radius": str(major), "minor_radius": str(minor)}]
    graph["vertices"] = [{"id": "double-period-anchor", "point": [str(major+minor), "0", "0"],
                          "kind": "periodic-anchor"}]
    graph["edges"] = [
        _edge("major-seam", "double-period-anchor", _circle("circle-xy", list(ORIGIN), (major+minor)**2)),
        _edge("minor-seam", "double-period-anchor", _circle("circle-xz", [str(major), "0", "0"], minor**2)),
    ]
    square = [
        _coedge("major-seam", 1, _line_uv(("0", "0"), ("1", "0"))),
        _coedge("minor-seam", 1, _line_uv(("1", "0"), ("1", "1"))),
        _coedge("major-seam", -1, _line_uv(("0", "1"), ("1", "1"))),
        _coedge("minor-seam", -1, _line_uv(("0", "0"), ("0", "1"))),
    ]
    graph["faces"] = [_face("torus", "torus", 1, {"kind": "torus-turns", "periodic": [True, True]},
                            {"kind": "unit-square"}, [square])]
    graph["shells"] = [_shell("ring-solid", ("torus",), euler=0)]


def _contact(graph, point):
    x, y, z = point
    graph["strata"] = [{"id": "point", "dimension": 0, "point": point,
                        "proof": {"kind": "external-equal-unit-balls",
                                  "centers": [[str(Q(x)-1), y, z], [str(Q(x)+1), y, z]],
                                  "radius": "1"}}]


def build(kind, **parameters):
    """Construct an analytical control before any meshing."""
    model = _model(kind, parameters)
    params = model["parameters"]
    graph = {"schema": SCHEMA, "model": model,
             **{key: [] for key in ("supports", "vertices", "edges", "faces", "shells", "strata", "unresolved")}}
    if kind == "sphere":
        graph["supports"] = [_sphere("sphere", params["radius"])]
        graph["faces"] = [_carrier_sphere("sphere")]
        graph["shells"] = [_shell("sphere-solid", ("sphere",))]
    elif kind == "shell":
        graph["supports"] = [_sphere("outer", params["outer_radius"]), _sphere("inner", params["inner_radius"])]
        graph["faces"] = [_carrier_sphere("outer"), _carrier_sphere("inner", -1)]
        graph["shells"] = [_shell("exterior", ("outer",)), _shell("cavity", ("inner",), depth=1)]
    elif kind == "clipped-sphere":
        _clip(graph, params)
    elif kind == "ring-torus":
        _ring(graph, params)
    elif kind == "point-contact":
        _contact(graph, params["point"])
    return graph


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _read_schema(graph):
    fields = {
        "vertices": {"id", "point", "kind"},
        "edges": {"id", "vertices", "parameter", "curve", "parameter_units", "multiplicity"},
        "faces": {"id", "support", "orientation", "chart", "domain", "loops", "genus", "allowed_side"},
        "shells": {"id", "faces", "euler", "closure", "depth"},
        "strata": {"id", "dimension", "point", "proof"},
    }
    support_fields = {"sphere": {"center", "radius"}, "plane": {"normal", "offset"},
                      "ring-torus": {"axis", "center", "major_radius", "minor_radius"}}
    _require(graph.keys() == (fields.keys() | {"schema", "model", "supports", "unresolved"}),
             "unknown primitive scientific fields")
    for table, wanted in fields.items():
        _require(all(item.keys() == wanted for item in graph[table]), f"wrong {table} fields")
    for support in graph["supports"]:
        _require(support.keys() == (support_fields[support["kind"]] | {"kind", "id"}),
                 "unknown primitive support fields")
    for face in graph["faces"]:
        _require(face["allowed_side"] == "against-oriented-normal" and all(
            coedge.keys() == {"edge", "direction", "pcurve"} for loop in face["loops"] for coedge in loop
        ), "unknown coedge fields or changed legal side")
    for edge in graph["edges"]:
        _require(edge["parameter_units"] == "turn" and type(edge["multiplicity"]) is int
                 and edge["multiplicity"] == 1, "primitive curve units or multiplicity changed")
    for shell in graph["shells"]:
        _require(type(shell["depth"]) is int, "nesting depth must be a literal integer")


def _verify_spheres(graph, params):
    is_shell = graph["model"]["kind"] == "shell"
    radii = ({Q(params["outer_radius"]): (1, 0), Q(params["inner_radius"]): (-1, 1)}
             if is_shell else {Q(params["radius"]): (1, 0)})
    depth_by_face = {name: shell["depth"] for shell in graph["shells"] for name in shell["faces"]}
    supports = {item["id"]: item for item in graph["supports"]}
    _require(len(graph["faces"]) == len(supports) == len(radii), "hidden or missing spherical boundary")
    for face in graph["faces"]:
        support = supports[face["support"]]
        radius = Q(support["radius"])
        expected = radii.pop(radius, None)
        _require(expected is not None and (face["orientation"], depth_by_face[face["id"]]) == expected,
                 "sphere nesting or legal-side orientation differs")
        _require(support == {"id": support["id"], "kind": "sphere", "center": list(ORIGIN), "radius": str(radius)}
                 and face["domain"] == {"kind": "complete-sphere"}
                 and face["chart"] == {"kind": "stereographic-atlas", "charts": ["north", "south"]}
                 and face["genus"] == 0 and not face["loops"], "spherical chart scope differs")
    _require(not graph["vertices"] and not graph["edges"] and not graph["strata"], "unexpected spherical trim")
    return {"side_arguments": ["positive radius implies nonvanishing radial gradient",
                               "depth-one cavity reverses the sphere normal"] if is_shell
            else ["positive radius implies nonvanishing radial gradient"]}


def _verify_clip(graph, params):
    a, z = Q(params["radius"]), Q(params["height"])
    r2 = a*a-z*z
    _require(len(graph["faces"]) == len(graph["supports"]) == 2 and len(graph["edges"]) == 1
             and len(graph["vertices"]) == len(graph["shells"]) == 1 and not graph["strata"],
             "missing or extraneous clipped face")
    supports = {s["kind"]: s for s in graph["supports"]}
    sphere, plane = supports["sphere"], supports["plane"]
    _require(sphere["center"] == list(ORIGIN) and sphere["radius"] == str(a)
             and plane["normal"] == ["0", "0", "1"] and plane["offset"] == str(z),
             "clipping support changed")
    edge, = graph["edges"]
    vertex, = graph["vertices"]
    _require(edge["curve"] == {"kind": "circle-xy", "center": ["0", "0", str(z)], "radius_squared": str(r2)}
             and edge["vertices"] == [vertex["id"]] * 2 and edge["parameter"] == ["0", "1"]
             and vertex["kind"] == "periodic-anchor" and vertex["point"] == [{"sqrt": str(r2)}, "0", str(z)],
             "clipped trim or anchor differs from the exact support intersection")
    by_support = {face["support"]: face for face in graph["faces"]}
    cap, disk = by_support[sphere["id"]], by_support[plane["id"]]
    for face, sign, local_r2, flips, chart in (
        (cap, -1, r2/(a-z)**2, [1, -1], {"kind": "south-stereographic", "y_sign": -1}),
        (disk, 1, r2, [1, 1], {"kind": "xy-plane"}),
    ):
        coedge, = face["loops"][0]
        _require(len(face["loops"]) == 1 and face["orientation"] == 1 and face["genus"] == 0
                 and coedge["edge"] == edge["id"] and coedge["direction"] == sign
                 and coedge["pcurve"] == {"kind": "uv-circle", "radius_squared": str(local_r2), "signs": flips}
                 and face["domain"] == {"kind": "disk", "uv_radius_squared": str(local_r2)}
                 and face["chart"] == chart, "clipped trim does not lift on both directed face charts")
    _require(graph["shells"][0]["depth"] == 0, "clipped sphere must bound an exterior shell")
    return {"side_arguments": ["z <= height and squared-radius <= radius squared",
                               "both active carriers have nonvanishing gradient on the regular faces"],
            "trim_argument": "x squared + y squared = (radius-height)(radius+height); cap UV divides by radius-height",
            "trim_radius_squared": str(r2), "cap_uv_radius_squared": str(r2/(a-z)**2)}


def _verify_torus(graph, params):
    a, r = Q(params["major_radius"]), Q(params["minor_radius"])
    support, = graph["supports"]
    face, = graph["faces"]
    shell, = graph["shells"]
    anchor, = graph["vertices"]
    _require(not graph["strata"] and len(graph["edges"]) == 2 and support["kind"] == "ring-torus"
             and support["center"] == list(ORIGIN) and support["axis"] == ["0", "0", "1"]
             and support["major_radius"] == str(a) and support["minor_radius"] == str(r),
             "ring-torus support differs from its physical record")
    _require(shell["depth"] == 0 and anchor["kind"] == "periodic-anchor"
             and anchor["point"] == [str(a+r), "0", "0"]
             and face["chart"] == {"kind": "torus-turns", "periodic": [True, True]}
             and face["domain"] == {"kind": "unit-square"} and face["genus"] == 0 and face["orientation"] == 1,
             "ring-torus anchor, period or legal side changed")
    carrier_kinds = {}
    for edge in graph["edges"]:
        circle = edge["curve"]
        k = circle["kind"]
        geometry = {"circle-xy": (list(ORIGIN), (a+r)**2), "circle-xz": ([str(a), "0", "0"], r*r)}
        center, radius2 = geometry[k]
        _require(edge["vertices"] == [anchor["id"]] * 2 and edge["parameter"] == ["0", "1"]
                 and circle == {"kind": k, "center": center, "radius_squared": str(radius2)},
                 "ring-torus seam misses its analytical carrier")
        carrier_kinds[edge["id"]] = 0 if k == "circle-xy" else 1
    _require(set(carrier_kinds.values()) == {0, 1}, "ring-torus must identify both periodic directions")
    loop, = face["loops"]
    path = []
    for coedge in loop:
        uv = coedge["pcurve"]
        axis = carrier_kinds[coedge["edge"]]
        p, q = tuple(map(Q, uv["start"])), tuple(map(Q, uv["end"]))
        _require(uv.keys() == {"kind", "start", "end"} and uv["kind"] == "uv-affine"
                 and len(p) == len(q) == 2 and uv["start"] == list(map(str, p)) and uv["end"] == list(map(str, q))
                 and p[axis] == 0 and q[axis] == 1
                 and p[1-axis] == q[1-axis] and p[1-axis] in (0, 1),
                 "periodic pcurve is detached from its global circle")
        path.append((p, q) if coedge["direction"] == 1 else (q, p))
    _require(len(path) == 4 and all(before[1] == after[0] for before, after in pairwise([*path, path[0]]))
             and {p for p, _ in path} == {(0, 0), (1, 0), (1, 1), (0, 1)}
             and sum(p[0]*q[1]-p[1]*q[0] for p, q in path) == 2,
             "periodic square loop is disconnected or misoriented")
    return {"side_arguments": ["tube gradient gives outward normal",
                               "major radius minus minor radius is positive, so the full chart is regular"],
            "trim_argument": "integer u or v shifts leave sine and cosine invariant",
            "periodic_shift_turns": ["1", "1"], "minimum_ring_radius": str(a-r)}


def _verify_degenerate(graph, params):
    _require(not any(graph[key] for key in ("supports", "vertices", "edges", "faces", "shells")),
             "lower-dimensional control cannot have hidden regular faces")
    if graph["model"]["kind"] == "empty":
        _require(not graph["strata"], "empty control cannot own contacts")
        return {"dimension": -1}
    contact, = graph["strata"]
    witness = contact["proof"]
    point = tuple(map(Q, params["point"]))
    left, right = [tuple(map(Q, center)) for center in witness["centers"]]
    _require(contact["dimension"] == 0 and contact["point"] == params["point"]
             and witness.keys() == {"kind", "radius", "centers"}
             and witness["kind"] == "external-equal-unit-balls" and witness["radius"] == "1"
             and len(left) == len(right) == 3 and left != right
             and tuple((p+q)/2 for p, q in zip(left, right, strict=True)) == point
             and sum((p-q)**2 for p, q in zip(left, right, strict=True)) == 4,
             "singleton contact lacks exact equal-radius external tangency")
    return {"dimension": 0, "contact_identity": contact["id"],
            "proof": "unit-ball equality in the triangle inequality gives their unique common midpoint"}


def _member(kind, params, xyz):
    x, y, z = xyz
    squared = x*x+y*y+z*z
    if kind == "ring-torus":
        radius, tube = Q(params["major_radius"]), Q(params["minor_radius"])
        # radius > tube makes the isolated radical's other side positive.
        return (squared+radius**2-tube**2)**2 <= 4*radius**2*(x*x+y*y)
    if kind == "shell":
        return Q(params["inner_radius"])**2 <= squared <= Q(params["outer_radius"])**2
    return squared <= Q(params["radius"])**2 and (kind != "clipped-sphere" or z <= Q(params["height"]))


def _side_probes(graph, params):
    kind = graph["model"]["kind"]
    probes = []
    for face in graph["faces"]:
        support = next(s for s in graph["supports"] if s["id"] == face["support"])
        if support["kind"] == "ring-torus":
            tube = Q(params["minor_radius"])
            anchor, step = (Q(params["major_radius"])+tube, 0, 0), (tube/2, 0, 0)
        elif support["kind"] == "plane":
            z, radius = Q(params["height"]), Q(params["radius"])
            anchor, step = (0, 0, z), (0, 0, (radius-abs(z))/2)
        elif kind == "clipped-sphere":
            radius, z = Q(params["radius"]), Q(params["height"])
            anchor, step = (0, 0, -radius), (0, 0, -min(radius, radius+z)/2)
        else:
            radius = Q(support["radius"])
            if kind == "shell":
                thickness = Q(params["outer_radius"])-Q(params["inner_radius"])
                delta = min(radius, thickness)/3
            else:
                delta = radius/2
            anchor, step = (radius, 0, 0), (face["orientation"]*delta, 0, 0)
        inside = tuple(p-d for p, d in zip(anchor, step, strict=True))
        outside = tuple(p+d for p, d in zip(anchor, step, strict=True))
        _require(_member(kind, params, anchor) and _member(kind, params, inside)
                 and not _member(kind, params, outside), "regular-face side probe contradicted the physical model")
        probes.append({"face": face["id"], "boundary": list(map(str, anchor)),
                       "inside": list(map(str, inside)), "outside": list(map(str, outside))})
    return probes


def reopen(graph):
    """Independently verify an already decoded primitive packet."""
    try:
        _require(graph["schema"] == SCHEMA and not graph["unresolved"], "wrong primitive schema or unresolved geometry")
        model = graph["model"]
        kind, params = model["kind"], model["parameters"]
        _require(records.encoded(model) == records.encoded(_model(kind, params)), "primitive physical identity changed")
        checked = incidence.verify(graph)
        _require(checked["status"] == "ACCEPT", "primitive must have complete incidence")
        _read_schema(graph)
        if kind in ("sphere", "shell"):
            geometry = _verify_spheres(graph, params)
        elif kind == "clipped-sphere":
            geometry = _verify_clip(graph, params)
        elif kind == "ring-torus":
            geometry = _verify_torus(graph, params)
        else:
            geometry = _verify_degenerate(graph, params)
        geometry["side_probes"] = _side_probes(graph, params)
        return {"schema": "uru.02h2.primitive-readback.v1", "physical_id": model["physical_id"],
                "status": "ACCEPT", "kind": kind, "incidence": checked, "geometry": geometry}
    except (KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
        raise ValueError("malformed primitive geometry") from exc


def edge_point(graph, edge, parameter):
    """Evaluate a circular trim for inspection in model units."""
    value = Q(parameter)
    if not 0 <= value <= 1:
        raise ValueError("trim parameter outside one closed turn")
    curve = next(row["curve"] for row in graph["edges"] if row["id"] == edge)
    quad = value*4
    if quad.denominator == 1:
        dx, dy = ((1., 0.), (0., 1.), (-1., 0.), (0., -1.))[int(quad) % 4]
    else:
        theta = tau*float(value)
        dx, dy = cos(theta), sin(theta)
    radius = sqrt(float(Q(curve["radius_squared"])))
    center = tuple(float(Q(v)) for v in curve["center"])
    span = (dx, dy, 0.) if curve["kind"] == "circle-xy" else (dx, 0., dy)
    return tuple(u+radius*d for u, d in zip(center, span, strict=True))
