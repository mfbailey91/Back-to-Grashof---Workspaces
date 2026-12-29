"""Independent stroke, facet and carrier-error readback for the Arm 02 B-rep."""

from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import pairwise
from math import factorial

import numpy as np

from ...uru_02g2 import records
from ...uru_02g5 import geometry, patches
from .section_arm import I, SectionModel

WEIGHTS = np.asarray(((1/3, 1/3, 1/3), (1/2, 1/2, 0), (0, 1/2, 1/2), (1/2, 0, 1/2)))


def _up(x):
    return np.nextafter(x, np.inf)


def _down(x):
    return np.nextafter(x, -np.inf)


@dataclass(frozen=True)
class Bounds:
    """Binary64 interval operations rounded out by one representable value."""

    lo: object
    hi: object

    @classmethod
    def point(cls, x):
        return cls(x, x)

    @classmethod
    def rational(cls, x):
        y = float(x)
        if Q(y) == x:
            return cls.point(y)
        return cls(_down(y), _up(y))

    def __add__(self, other):
        return Bounds(_down(self.lo+other.lo), _up(self.hi+other.hi))

    def __neg__(self):
        return Bounds(-self.hi, -self.lo)

    def __sub__(self, other):
        return self+-other

    def __mul__(self, other):
        a, b, c, d = self.lo*other.lo, self.lo*other.hi, self.hi*other.lo, self.hi*other.hi
        return Bounds(_down(np.minimum(np.minimum(a, b), np.minimum(c, d))),
                      _up(np.maximum(np.maximum(a, b), np.maximum(c, d))))

    def __truediv__(self, other):
        if np.any(other.lo <= 0):
            raise ValueError("the chart interval divisor must be strictly positive")
        return self*Bounds(_down(1/other.hi), _up(1/other.lo))

    def scale(self, x):
        return self*Bounds.point(x)

    def square(self):
        low, high = self.lo*self.lo, self.hi*self.hi
        inside = (self.lo <= 0) & (self.hi >= 0)
        return Bounds(np.where(inside, 0, np.maximum(0, _down(np.minimum(low, high)))),
                      _up(np.maximum(low, high)))

    def nonnegative(self):
        if np.any(self.hi < 0):
            raise ValueError("proven chart radicand is negative")
        return Bounds(np.maximum(0, self.lo), self.hi)

    def sqrt(self):
        value = self.nonnegative()
        return Bounds(np.maximum(0, _down(np.sqrt(value.lo))), _up(np.sqrt(value.hi)))

    def absolute_upper(self):
        return np.maximum(abs(self.lo), abs(self.hi))

    def midpoint(self):
        return self.lo+(self.hi-self.lo)/2


P = Bounds.point
PI = Bounds(_down(float("3.141592653589793238462643383279")), _up(float("3.141592653589793238462643383280")))
SINE = [Bounds.rational(Q((-1)**k, factorial(2*k+1))) for k in range(10)]


def _sin(angle):
    """Sine enclosure from degree 20 Taylor with its rational remainder."""
    if np.any(angle.absolute_upper() > 1.6):
        raise ValueError("sine argument outside the calibrated chart range")
    squared = angle.square()
    terms = SINE[-1]
    for coefficient in reversed(SINE[:-1]):
        terms = coefficient+squared*terms
    result = angle*terms
    # The degree 20 term is zero and |sin^(21)| <= 1.
    radius = P(angle.absolute_upper())
    error = P(1)
    for _ in range(21):
        error = error*radius
    remainder = (error*Bounds.rational(Q(1, factorial(21)))).hi
    return result+Bounds(-remainder, remainder)


def _norm_upper(components):
    total = P(0.)
    for value in components:
        total = total+value.square()
    return total.sqrt().hi


@dataclass(frozen=True)
class Model:
    a: Bounds
    b: Bounds
    c: Bounds
    ri: Bounds
    ro: Bounds
    cosine: Bounds
    sine: Bounds

    @classmethod
    def arm(cls, physical):
        profile = patches.bind(physical)
        C, S = geometry.independent_angles()

        def enclosed(interval):
            return Bounds(_down(float(interval.lo)), _up(float(interval.hi)))

        return cls(*(Bounds.rational(q) for q in profile.lengths), enclosed(profile.inner),
                   Bounds.rational(profile.outer), enclosed(C), enclosed(S))

    def radius(self, support):
        return self.ri if support["radius"] == "inner" else self.ro

    def signed(self, h, d, z, sy, sz):
        return (-self.cosine*h+self.sine*d, (self.sine*h+self.cosine*d).scale(sy), z.scale(sz))

    def torus_minor(self, t):
        psi = PI.scale(0.5)*t
        loss = _sin(psi.scale(.5)).square().scale(2)
        return loss, self.c*_sin(psi)

    def lift(self, support, s, t):
        kind = support["kind"]
        if kind == "radial-sphere":
            inner = s.square()+t.square()
            factor = self.radius(support)/(P(1)+inner)
            return (factor*(P(1)-inner), (factor*s).scale(2), (factor*t).scale(2))
        a, b, c = self.a, self.b, self.c
        deficit = (P(1)-s)*(self.ro-self.ri)
        r = self.ro-deficit
        sz = support["z_sign"]
        gap = deficit*(r-(a-b+c))/(a.scale(2))
        pole_z = r-gap
        if kind == "rear-sphere":
            h = (gap*(r+pole_z)).sqrt()
            theta = (PI/P(9))*(t-P(.5))
            # angle = pi + theta, where |theta| <= pi/18
            quarter_turn = _sin(theta.scale(0.5)).square().scale(2)
            return ((-h)*(P(1)-quarter_turn), (-h)*_sin(theta), pole_z.scale(sz))
        sy = support["y_sign"]
        if kind == "middle-torus":
            k = b*c/a
            loss, d = self.torus_minor(t)
            z = pole_z-k*loss
            u = deficit*(self.ro+r)/(a.scale(2))+(c+k)*loss
            v = (b-c+c*loss)+(z-a)
            h = (u*v).sqrt()
            return self.signed(h, d, z, sy, sz)
        if kind == "low-plane":
            height = (r.square()+a.square()-b.square()-c.square())/(a.scale(2))
            z = height*t
            return self.signed((r.square()-z.square()-c.square()).sqrt(), c, z, sy, sz)
        raise ValueError("unknown analytical mesh carrier")


def _coords_mid(bounds):
    return np.stack([coordinate.midpoint() for coordinate in bounds], axis=-1)


def _stored_error(actual, ideal, literal):
    represented = (Bounds(_down(actual), _up(actual)) if literal else P(actual))
    return _norm_upper(tuple(Bounds(represented.lo[..., i], represented.hi[..., i])-bound
                             for i, bound in enumerate(ideal)))


def _diameter(points):
    distance = [
        _norm_upper(tuple(Bounds(value.lo[..., i], value.hi[..., i])
                         -Bounds(value.lo[..., j], value.hi[..., j]) for value in points))
        for i, j in ((0, 1), (1, 2), (2, 0))
    ]
    return P(np.maximum.reduce(distance))


def _circle_chord_error(radius, variance):
    # R²−||Σ w_i p_i||² = Σ_{i<j} w_i w_j ||p_i−p_j||².
    # The exact norm is nonnegative even if the variance estimate exceeds R².
    possible = radius.square()-variance
    minimum = Bounds(np.maximum(0, possible.lo), np.maximum(0, possible.hi)).sqrt()
    return variance/(radius+minimum)


def _carrier_bound(model, support, points, t, stored_error):
    kind = support["kind"]
    if kind == "low-plane":
        bound = P(0.)
    elif kind == "radial-sphere":
        bound = _circle_chord_error(model.radius(support), _diameter(points).square()/P(3))
    elif kind == "rear-sphere":
        bound = _circle_chord_error(model.b-model.c, _diameter(points).square()/P(3))
    else:
        # In the torus chart (h,d,v), U=(h,v), rho=||U|| and the
        # minor circle coordinates are (rho-b,d). Convex combinations
        # reduce rho by a difference of squares analogous to the circle:
        # (Σ w rho)²-||Σ w U||² <= Σ_{i<j} w_i*w_j ||U_i-U_j||².
        x, y, z = points
        h = -model.cosine*x+model.sine*y.scale(support["y_sign"])
        v = z.scale(support["z_sign"])-model.a
        loss, d = model.torus_minor(P(t))
        minor_radial = model.c*(loss-P(1))
        rho_lower = np.maximum((model.b-model.c).lo,
                              (model.b+minor_radial).lo.min(axis=1))
        rho_error = _circle_chord_error(P(rho_lower), _diameter((h, v)).square()/P(3))
        minor_error = _circle_chord_error(model.c, _diameter((minor_radial, d)).square()/P(3))
        bound = rho_error+minor_error
    return (bound+P(stored_error)).hi


def _lift_bound(model, support, uv, stored_error):
    if support["kind"] == "radial-sphere":
        # The inverse stereographic map r has metric factor 2r/(1+||q||²).
        # In any unit straight direction the ambient acceleration has norm
        # 4r/(1+||q||²)^(3/2), obtained from normal curvature 1/r and the
        # tangential acceleration of that conformal metric.
        d = _diameter(tuple(P(v) for v in np.moveaxis(uv, -1, 0)))
        s, t = np.moveaxis(uv, -1, 0)
        squared = Bounds(s.min(axis=1), s.max(axis=1)).square()+Bounds(t.min(axis=1), t.max(axis=1)).square()
        factor_base = P(1)+squared
        factor = factor_base*factor_base.sqrt()
        return (model.radius(support).scale(4)*d.square()/(factor.scale(6))+P(stored_error)).hi
    s, t = np.moveaxis(uv, -1, 0)
    box = model.lift(support, Bounds(s.min(axis=1), s.max(axis=1)),
                     Bounds(t.min(axis=1), t.max(axis=1)))
    diagonal = _norm_upper(tuple(P(v.hi)-P(v.lo) for v in box))
    return (P(diagonal)+P(stored_error)).hi


def _normal_residual(model, support, values):
    x, y, z = np.moveaxis(values, -1, 0)
    C, S = model.cosine.midpoint(), model.sine.midpoint()
    a, b, c = (d.midpoint() for d in (model.a, model.b, model.c))
    kind = support["kind"]
    if kind in ("radial-sphere", "rear-sphere"):
        if kind == "radial-sphere":
            center, r = 0, model.radius(support).midpoint()
            orientation = -1 if support["radius"] == "inner" else 1
        else:
            center, r = np.asarray((0, 0, support["z_sign"]*a)), b-c
            orientation = 1
        delta = values-center
        length = np.linalg.norm(delta, axis=-1)
        return np.divide(delta*orientation, length[..., None]), orientation*(length-r)
    sy, sz = support["y_sign"], support["z_sign"]
    d = S*x+sy*C*y
    gd = np.asarray((S, sy*C, 0))
    if kind == "low-plane":
        return np.broadcast_to(-gd, values.shape), c-d
    h, v = -C*x+sy*S*y, sz*z-a
    rho = np.hypot(h, v)
    gr = np.stack((-C*h, sy*S*h, sz*v), axis=-1)/rho[..., None]
    length = np.hypot(rho-b, d)
    normal = ((b-rho)[..., None]*gr-d[..., None]*gd)/length[..., None]
    return normal, c-length


def _radial_domain(model, support, lifted):
    a, b, c = (d.midpoint() for d in (model.a, model.b, model.c))
    r = model.radius(support).midpoint()
    C, S = model.cosine.midpoint(), model.sine.midpoint()
    x, y, z = np.moveaxis(lifted, -1, 0)
    Y, Z = abs(y), abs(z)
    t0 = (r*r+a*a-b*b-c*c)/(2*a)
    u = a*(Z-t0)/b
    h, d = -C*x+S*Y, S*x+C*Y
    tolerance = 256*np.finfo(float).eps*(a+b+c)
    return ((h <= tolerance) | (u >= c-tolerance)
            | ((d >= -tolerance) & (np.hypot(np.maximum(u, 0), d) >= c-tolerance)))


def _degrees(cosine):
    return np.degrees(np.arccos(np.clip(cosine, -1., 1.)))


def _maximum(values, indices):
    pos = int(np.argmax(values))
    return {"value": float(values[pos]), "triangle": int(indices[pos])}


def _radial_witness(exact_model, model, support, s, t, lifted, outside, indices):
    if not np.any(outside):
        return None
    row, sample = np.argwhere(outside)[0]
    u, v = float(s[row, sample]), float(t[row, sample])
    bounds = model.lift(support, P(u), P(v))
    cartesian = tuple(I(Q(float(coordinate.lo)), Q(float(coordinate.hi))) for coordinate in bounds)
    _, h, d, offset_z, bend = exact_model.signed(cartesian)
    return {"triangle": int(indices[row]), "sample_index": int(sample),
            "uv_exact_binary64": [str(Q(u)), str(Q(v))],
            "lifted_point_model_units_estimate": lifted[row, sample].tolist(),
            "exact_xyz_enclosures": [coordinate.json() for coordinate in cartesian],
            "independent_angular_grade": exact_model.angular(h, d, offset_z, bend)}


def face_checks(model, support, triangles, uv, indices, *, exact_model=None, literal=False):
    a, b = np.moveaxis(uv, -1, 0)
    if support["kind"] != "radial-sphere" and (np.any(uv < 0) or np.any(uv > 1)):
        raise ValueError("triangle parameter outside the normalized side domain")
    exact = model.lift(support, P(a), P(b))
    corner_error = _stored_error(triangles, exact, literal).max(axis=1)
    lifted_bounds = _lift_bound(model, support, uv, corner_error)
    closed_carrier_bounds = _carrier_bound(model, support, exact, b, corner_error)

    s, t = np.moveaxis(np.einsum("ij,kjl->kil", WEIGHTS, uv), -1, 0)
    lifted = _coords_mid(model.lift(support, P(s), P(t)))
    planar = np.einsum("ij,kjl->kil", WEIGHTS, triangles)
    lift_distances = np.linalg.norm(lifted-planar, axis=-1)
    _, surface_residual = _normal_residual(model, support, planar)
    normals, _ = _normal_residual(model, support, lifted)
    corner_normals, _ = _normal_residual(model, support, _coords_mid(exact))
    sampled_variation = _degrees(np.einsum("kia,kja->kij", corner_normals, normals))
    crosses = np.cross(triangles[:, 1]-triangles[:, 0], triangles[:, 2]-triangles[:, 0])
    lengths = np.linalg.norm(crosses, axis=-1)
    geometric_normal = np.divide(crosses, lengths[:, None], out=np.zeros_like(crosses), where=lengths[:, None] > 0)
    cosine = np.einsum("ki,kji->kj", geometric_normal, normals)
    angular_deviation = _degrees(cosine)
    # Radial UV chords need not trace a curved physical trim exactly.
    radial = support["kind"] == "radial-sphere"
    outside = ~_radial_domain(model, support, lifted) if radial else np.zeros_like(lift_distances, dtype=bool)
    if (not all(np.isfinite(value).all() for value in (lifted_bounds, closed_carrier_bounds, surface_residual,
                                                       sampled_variation, angular_deviation))
            or np.any(lift_distances > lifted_bounds[:, None])
            or np.any(abs(surface_residual) > closed_carrier_bounds[:, None]+
                      64*np.finfo(float).eps*model.ro.hi)):
        raise ValueError("physical readback produced a nonfinite value or violated its conservative lift bound")
    failed_orientation = (lengths == 0) | (cosine.min(axis=1) <= 0)
    return {"triangles": len(triangles), "sample_points": int(lift_distances.size),
            "bounds_model_units": {
                "vertex_to_exact_chart_corner": _maximum(corner_error, indices),
                "parameter_lift_to_corresponding_flat_simplex": _maximum(lifted_bounds, indices),
                "flat_simplex_to_untrimmed_carrier": _maximum(closed_carrier_bounds, indices),
            }, "measurements": {
                "centroid_lift_error": _maximum(lift_distances[:, 0], indices),
                "midpoint_lift_error": _maximum(lift_distances[:, 1:].max(axis=1), indices),
                "absolute_implicit_residual": _maximum(abs(surface_residual).max(axis=1), indices),
                "normal_change_degrees": _maximum(sampled_variation.max(axis=(1, 2)), indices),
                "facet_angle_to_outward_carrier_degrees": _maximum(angular_deviation.max(axis=1), indices),
                "sampled_nonoutward_or_degenerate_facets": int(failed_orientation.sum()),
                "first_nonoutward_or_degenerate_facet": None if not np.any(failed_orientation)
                else int(indices[np.flatnonzero(failed_orientation)[0]]),
                "lifted_points_outside_radial_trim": int(outside.sum()),
                "first_outside_radial_trim_facet": None if not np.any(outside)
                else int(indices[np.flatnonzero(np.any(outside, axis=1))[0]]),
                "outside_radial_trim_witness": (None if exact_model is None else
                                               _radial_witness(exact_model, model, support, s, t,
                                                               lifted, outside, indices)),
            }}


def _side_mapping(graph, carriers, edge_id):
    for face in graph["faces"]:
        support = carriers[face["id"]]
        if support["kind"] == "radial-sphere":
            continue
        for loop in face["loops"]:
            for use in loop:
                if use["edge"] == edge_id:
                    return support, use["pcurve"]
    raise ValueError("shared edge lacks a side chart for independent trim sampling")


def _affine_uv(mapping, t):
    if mapping["kind"] != "affine-normalized":
        raise ValueError("expected the affine side curve of a trim")
    result = []
    for key in ("u_ends", "v_ends"):
        p, q = map(Q, mapping[key])
        result.append(Bounds.rational(p)+Bounds.rational(q-p)*t)
    return result


def trim_checks(graph, model, support, vertices, packet, *, literal):
    result = {}
    if packet.keys() != {item["id"] for item in graph["edges"]}:
        raise ValueError("tessellation trim inventory differs from the analytical boundary")
    for edge_id, row in packet.items():
        parameters = tuple(map(Q, row["parameters"]))
        xyz = vertices[np.asarray(row["vertices"], dtype=np.intp)]
        if (len(parameters) != len(xyz) or len(xyz) < 2 or parameters[0] != 0
                or parameters[-1] != 1 or any(p >= q for p, q in pairwise(parameters))):
            raise ValueError("noncanonical shared trim parameter ordering")
        owner, mapping = _side_mapping(graph, support, edge_id)
        enclosures = tuple(map(Bounds.rational, parameters))
        t = Bounds(np.asarray([v.lo for v in enclosures]), np.asarray([v.hi for v in enclosures]))
        bound = model.lift(owner, *_affine_uv(mapping, t))
        vertex_error = _stored_error(xyz, bound, literal)
        box = model.lift(owner, *_affine_uv(mapping, Bounds(t.lo[:-1], t.hi[1:])))
        errors = _norm_upper(tuple(P(v.hi)-P(v.lo) for v in box))
        displacement = (P(errors)+P(np.maximum(vertex_error[:-1], vertex_error[1:]))).hi
        mid = (Bounds(t.lo[:-1], t.hi[:-1])+Bounds(t.lo[1:], t.hi[1:])).scale(.5)
        lifted = _coords_mid(model.lift(owner, *_affine_uv(mapping, mid)))
        measured = np.linalg.norm(lifted-(xyz[:-1]+xyz[1:])/2, axis=1)
        normals, _ = _normal_residual(model, owner, _coords_mid(bound))
        angles = _degrees(np.einsum("ki,ki->k", normals[:-1], normals[1:]))
        result[edge_id] = {"segments": int(len(xyz)-1),
                           "chart_endpoint_enclosure_gap_model_units": float(vertex_error.max()),
                           "parameter_correspondence_upper_bound_model_units": float(displacement.max()),
                           "measured_midpoint_gap_model_units": float(measured.max()),
                           "measured_side_normal_change_degrees": float(angles.max())}
    return result


def _check_literal_coordinates(tokens, approximate):
    tokens = np.asarray(tokens, dtype=str)
    if not np.array_equal(tokens.astype(float), approximate):
        raise ValueError("OBJ literal tokens and the given numeric representation differ")
    lower, upper = _down(approximate).ravel(), _up(approximate).ravel()
    for raw, lo, hi in zip(tokens.ravel(), lower, upper, strict=True):
        if not Q(float(lo)) <= Q(raw) <= Q(float(hi)):
            raise ValueError("literal decimal lies outside its outward binary64 enclosure")


def evaluate(graph, packet_body, *, literal_vertices=None):
    """Read a tessellation by physical chart, separating finite observations from bounds."""
    vertices = np.asarray(packet_body["vertices"], dtype=float)
    faces = np.asarray(packet_body["triangles"], dtype=np.intp)
    uv = np.asarray(packet_body["triangle_uv"], dtype=float)
    ids = np.asarray(packet_body["triangle_faces"], dtype=str)
    carriers = {row["id"]: row for row in graph["supports"]}
    if (packet_body["boundary_sha256"] != records.digest(graph)
            or packet_body["physical_id"] != graph["model"]["physical_id"]
            or vertices.ndim != 2 or vertices.shape[-1] != 3 or faces.shape != (len(ids), 3)
            or uv.shape != (len(ids), 3, 2) or not len(ids) or faces.min() < 0 or faces.max() >= len(vertices)
            or not np.isfinite(vertices).all() or not np.isfinite(uv).all()
            or set(ids) != set(carriers)):
        raise ValueError("tessellation does not contain a complete finite Arm 02 face map")
    literal = literal_vertices is not None
    if literal:
        _check_literal_coordinates(literal_vertices, vertices)
    physical = graph["model"]["physical"]
    model = Model.arm(physical)
    exact_model = SectionModel.arm(physical)
    result = {}
    for name, support in carriers.items():
        indices = np.flatnonzero(ids == name)
        result[name] = face_checks(model, support, vertices[faces[indices]], uv[indices], indices,
                                   exact_model=exact_model, literal=literal)
    return {"schema": "uru.02h3.physical-error.v1", "faces": result,
            "trims": trim_checks(graph, model, carriers, vertices, packet_body["edges"], literal=literal),
            "coordinate_authority": ("Literal OBJ coordinates enclosed by adjacent binary64 values for bounds"
                                     if literal else "Exact stored binary coordinates for bounds"),
            "bounds": "Outward binary64 interval lift. Bounds apply over every stored chart simplex and trim parameter interval. Carrier bounds cover the untrimmed implicit surface only.",
            "observations": "Centroids, three edge midpoints and corner normals per facet. Finite orientation and trim probes do not certify topology, global trimmed-surface distance or workspace membership.",
            "max_flat_simplex_to_untrimmed_carrier_model_units": max(
                face["bounds_model_units"]["flat_simplex_to_untrimmed_carrier"]["value"] for face in result.values()
            )}
