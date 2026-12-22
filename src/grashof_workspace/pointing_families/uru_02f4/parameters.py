"""Analytical parameter cells for equal-proximal W5 mechanism revisions."""

from __future__ import annotations

from fractions import Fraction as Q
from math import ceil

from . import spatial
from ..uru_02f3.nominal import nominal_profile, verify_nominal_profile

from ..uru_02f._predicate_math import trig
from ..uru_02f.request import Request, digest, encoded, exact
from ..uru_02f1.request import physical_input

HISTORICAL_SCHEMA = "uru.02f4.w5-parameter-tile.v1"
SCHEMA = "uru.02f4.w5-parameter-tile.v2"


def _interval(value):
    if not isinstance(value, (tuple, list)) or len(value) != 2:
        raise ValueError("parameter intervals require two explicit endpoints")
    return tuple(map(exact, value))


def _domains():
    return {"shoulder": [-170, 170], "wrist": [-165, 165], "elbow_magnitude": [100, 140]}


def _limits(alpha):
    cos_min, cos_max = trig(Q(70), True)[0], trig(Q(50), True)[0]
    sine = trig(alpha, True)[1]
    radial = cos_max - cos_min
    # c <= 2 cos(50°) sin(alpha) / (1 + sin(alpha)). The ratio is
    # increasing in both positive factors, so each endpoint is directed.
    lower = 2 * cos_max.lo * sine.lo / (1 + sine.lo)
    upper = 2 * cos_max.hi * sine.hi / (1 + sine.hi)
    return min(radial.lo, lower), min(radial.hi, upper)


def _historical_tile(yaw, finger, second_elbow):
    """Prove existence or emptiness throughout a closed mechanism parameter tile."""
    a0, a1 = _interval(yaw)
    c0, c1 = _interval(finger)
    if not (0 < a0 <= a1 < 30 and 0 < c0 <= c1 < 1) or type(second_elbow) is not bool:
        raise ValueError("tile outside the W5 parameter proof domain")
    near, far = _limits(a0), _limits(a1)
    if not second_elbow:
        status, method = "EMPTY", "nominal-single-elbow-obstruction"
    elif c0 > far[1]:
        status, method = "EMPTY", "radial-yaw-incompatibility"
    elif c1 <= near[0]:
        status, method = "NONEMPTY", "axial-witness-family"
    else:
        status, method = "OPEN", "meets-directed-threshold-or-spans-both-sides"
    body = {
        "schema": HISTORICAL_SCHEMA,
        "yaw": [str(a0), str(a1)],
        "finger_ratio": [str(c0), str(c1)],
        "second_elbow": second_elbow,
        "status": status,
        "method": method,
        "edge_thresholds": [list(map(str, near)), list(map(str, far))],
        "source_domains": {
            "shoulder": [-170, 170],
            "wrist": [-165, 165],
            "elbow_magnitude": [100, 140],
        },
        "wrist_cap_check": str(trig(Q(15), True)[0].square().lo),
    }
    return {**body, "sha256": digest(body)}


def _verify_historical_tile(packet):
    """Rebind tile limits and check existence or impossibility without a lattice."""
    try:
        q = packet["second_elbow"]
        alpha_lo, alpha_hi = _interval(packet["yaw"])
        c_lo, c_hi = _interval(packet["finger_ratio"])
        if not (
            0 < alpha_lo <= alpha_hi < 30 and 0 < c_lo <= c_hi < 1 and type(q) is bool
        ):
            return False
        canonical = _historical_tile(packet["yaw"], packet["finger_ratio"], q)
        if encoded(canonical) != encoded(packet):
            return False
        if packet["method"] == "axial-witness-family":
            # On the axis an eligible wrist elevation is bounded by alpha.
            # 70° + alpha < 100° and 50° - alpha > 20° check both shoulder sheets.
            caps = trig(Q(15), True)[0].square().lo > trig(Q(50), True)[0].hi
            return (
                caps
                and 70 + alpha_hi < 170
                and 50 - alpha_hi > 10
                and c_hi <= _limits(alpha_lo)[0]
            )
        if packet["method"] == "radial-yaw-incompatibility":
            return c_lo > _limits(alpha_hi)[1]
        if packet["method"] == "nominal-single-elbow-obstruction":
            return not q
        return q and c_lo <= _limits(alpha_hi)[1] and c_hi > _limits(alpha_lo)[0]
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def _box(yaw, finger, both, scale):
    a, b = _interval(yaw)
    u, v = _interval(finger)
    scale = exact(scale)
    if not (0 < a <= b < 30 and 0 < u <= v < 1 and scale > 0 and type(both) is bool):
        raise ValueError("tile outside the W5 parameter proof domain")
    return a, b, u, v, scale


def _request(alpha, c, both, scale, tip):
    elbows = [list(pair) for pair in spatial.ELBOW_W5] if both else [100, 140]
    return {
        "abc": [str(scale), str(scale), str(scale * c)],
        "p": list(map(str, tip)),
        "stops": [[str(-alpha), str(alpha)], [-170, 170], elbows, [-165, 165], [-165, 165]],
    }


def _physical(request):
    return Request.create(tuple(request["abc"]), tuple(request["p"]), stops=request["stops"])


def _corner(alpha, c, both, scale, outcome):
    if outcome == "nonempty":
        inner = 2 * trig(Q(70), True)[0].hi + c
        outside = 2 * trig(Q(50), True)[0].lo - c
        cutoff = max(inner, c / trig(alpha, True)[1].lo)
        # A short exact decimal is convenient for native inspection. An
        # interval narrower than this display scale keeps its exact midpoint.
        short = Q(ceil(cutoff * 10**9), 10**9)
        x = short if short <= outside else (cutoff + outside) / 2
        tip = (scale * x, 0, 0)
        read = spatial.evaluate
    else:
        tip = (0, 0, 0)
        read = spatial.profile_theorem if both else nominal_profile
    request = _request(alpha, c, both, scale, tip)
    proof = read(_physical(request))
    return {
        "yaw": str(alpha), "finger_ratio": str(c), "request": request,
        "proof": proof, "proof_id": digest(proof),
    }


def _grade(both, u, v, near, far):
    if not both:
        return "EMPTY", "nominal-single-elbow-obstruction"
    if u > far[1]:
        return "EMPTY", "radial-yaw-incompatibility"
    if v <= near[0]:
        return "NONEMPTY", "axial-witness-family"
    if v > near[1] and u <= far[0]:
        return "MIXED", "checked-opposite-corners"
    return "OPEN", "directed-threshold-overlap"


def _required_corners(status, a, b, u, v):
    if status == "EMPTY":
        return {"empty": (b, u)}
    if status == "NONEMPTY":
        return {"nonempty": (a, v)}
    if status == "MIXED":
        return {"empty": (a, v), "nonempty": (b, u)}
    return {}


def _unresolved(status, a, b, u, v, near, far):
    if status != "OPEN":
        return None
    return {
        "empty_requires": f"{u} > {far[1]} at yaw {b}",
        "nonempty_requires": f"{v} <= {near[0]} at yaw {a}",
        "mixed_requires": [f"{v} > {near[1]} at yaw {a}", f"{u} <= {far[0]} at yaw {b}"],
    }


def parameter_tile(yaw, finger, second_elbow, *, scale=1):
    """Certify a closed parameter box using the registered W5 stop family."""
    a, b, u, v, scale = _box(yaw, finger, second_elbow, scale)
    near, far = _limits(a), _limits(b)
    status, method = _grade(second_elbow, u, v, near, far)
    corners = {
        key: _corner(alpha, c, second_elbow, scale, key)
        for key, (alpha, c) in _required_corners(status, a, b, u, v).items()
    }
    body = {
        "schema": SCHEMA, "yaw": list(map(str, (a, b))), "finger_ratio": list(map(str, (u, v))),
        "scale": str(scale), "second_elbow": second_elbow, "status": status, "method": method,
        "edge_thresholds": [list(map(str, near)), list(map(str, far))], "source_domains": _domains(),
        "wrist_cap_check": str(trig(Q(15), True)[0].square().lo),
        "corners": corners, "unresolved": _unresolved(status, a, b, u, v, near, far),
    }
    return {**body, "sha256": digest(body)}


def _verify_corner(record, scope, both, scale, outcome):
    if set(record) != {"yaw", "finger_ratio", "request", "proof", "proof_id"}:
        return False
    alpha, c = scope
    if [record["yaw"], record["finger_ratio"]] != [str(alpha), str(c)]:
        return False
    request, proof = record["request"], record["proof"]
    if record["proof_id"] != digest(proof) or not isinstance(proof, dict):
        return False
    if encoded(request) != encoded(_request(alpha, c, both, scale, map(exact, request["p"]))):
        return False
    problem = _physical(request)
    if outcome == "nonempty":
        return both and proof["status"] == "YES" and spatial.verify(problem, proof)
    if both:
        return proof["empty"] is True and spatial.verify_profile_theorem(problem, proof)
    return verify_nominal_profile(problem, proof)


def verify_parameter_tile(packet):
    """Check submitted inequalities and physical proofs independently of generation."""
    try:
        if packet["schema"] == HISTORICAL_SCHEMA:
            return _verify_historical_tile(packet)
        body = {key: value for key, value in packet.items() if key != "sha256"}
        if set(body) != {"schema", "yaw", "finger_ratio", "scale", "second_elbow", "status",
                         "method", "edge_thresholds", "source_domains", "wrist_cap_check",
                         "corners", "unresolved"} or packet["sha256"] != digest(body):
            return False
        both = body["second_elbow"]
        a, b, u, v, scale = _box(body["yaw"], body["finger_ratio"], both, body["scale"])
        near, far = _limits(a), _limits(b)
        if (body["schema"] != SCHEMA or body["yaw"] != list(map(str, (a, b)))
                or body["finger_ratio"] != list(map(str, (u, v))) or body["scale"] != str(scale)
                or body["source_domains"] != _domains()
                or body["edge_thresholds"] != [list(map(str, near)), list(map(str, far))]):
            return False
        cap = trig(Q(15), True)[0].square().lo
        if body["wrist_cap_check"] != str(cap) or not (cap > trig(Q(50), True)[0].hi):
            return False
        status, method = _grade(both, u, v, near, far)
        if (body["status"], body["method"]) != (status, method):
            return False
        if body["unresolved"] != _unresolved(status, a, b, u, v, near, far):
            return False
        required = _required_corners(status, a, b, u, v)
        corners = body["corners"]
        return isinstance(corners, dict) and set(corners) == set(required) and all(
            _verify_corner(corners[key], scope, both, scale, key)
            for key, scope in required.items()
        )
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def axial_endpoint_bounds(problem, proof):
    """Read directed bounds on the positive interval from a complete profile proof."""
    if not spatial.verify_profile_theorem(problem, proof) or proof["empty"] is not False:
        raise ValueError("the axial interval requires a checked nonempty profile theorem")
    domain = spatial.prepare(problem)
    scale = problem.query.exact_lengths[0]
    if domain.sine.lo <= 0:
        raise ValueError("the directed yaw denominator is not positive")
    left = max(domain.lower.lo, domain.c / domain.sine.hi), max(
        domain.lower.hi, domain.c / domain.sine.lo
    )
    right = domain.upper.lo, domain.upper.hi
    if left[1] > right[0]:
        raise ValueError("directed axial endpoints overlap")
    return {"positive_left": [str(scale * v) for v in left],
            "positive_right": [str(scale * v) for v in right]}


def verify_region_annotation(annotation):
    """Verify a displayed cube and its separate analytical interval annotation."""
    try:
        if set(annotation) != {"request", "cube", "profile", "axial"}:
            return False
        problem = physical_input(annotation["request"])
        return (spatial.verify_cube(problem, annotation["cube"])
                and annotation["axial"] == axial_endpoint_bounds(problem, annotation["profile"]))
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def tiles():
    axes = [(13, 14), (14, 15)]
    finger_ranges = [
        ("1/5", "6/25"),
        ("6/25", "1/4"),
        ("1/4", "13/50"),
        ("13/50", "27/100"),
        ("27/100", "3/10"),
    ]
    return [
        parameter_tile(alpha, c, both)
        for both in (False, True)
        for alpha in axes
        for c in finger_ranges
    ]
