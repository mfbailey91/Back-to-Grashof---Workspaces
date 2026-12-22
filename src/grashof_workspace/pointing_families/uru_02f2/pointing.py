"""Verified requested directions and a scoped full-pointing certificate."""
from __future__ import annotations

import math
from fractions import Fraction as Q
from itertools import product
from typing import Any

from ..limits import LiftedIntervalSet, LockedAngle
from ..uru_02e.lifts import Branch, branch_lift
from ..uru_02f._predicate_math import PI_LO, component_list, projection, sqrt_bounds, trig
from ..uru_02f._predicate_math import Interval as I
from ..uru_02f.request import Request, encoded
from ..uru_02f.solver import witness_record
from ..uru_02f1.strict_math import ExactStops, direction_member
from ..uru_02f1.verify import rotation_product, verify_pose

Ray = tuple[I, I, I]
Direction = tuple[float, float, float]
TOLERANCE = 1e-10
LABELS = {
    "coverage-not-calculated": "OPEN · No full-pointing certificate",
    "direction-not-calculated": "OPEN · Select a requested heading",
    "heading-unresolved": "OPEN · No checked configuration for this heading",
    "same-configuration-numerical-heading": "YES · Verified pose and heading",
    "free-shoulder-and-wrist-construction": "YES · Wrist-center construction verified",
    "both-wrist-bearings-excluded": "NO · Both wrist-center bearings excluded",
    "wrist-radius-excluded": "NO · Wrist center outside the allowed elbow radii",
    "wrist-sphere-contained": "YES · Wrist sphere contained in the permitted yaw and elbow ranges",
    "certified-missing-requested-direction": "NO · Requested direction proved missing",
    "certified-missing-tangent-direction": "NO · A tangent heading is excluded",
    "position-exclusion": "NO · Excluded by position proof",
    "position-conflict": "Conflict · Position evidence disagrees",
    "pointing-evidence-conflict": "Conflict · Pointing evidence disagrees",
}


def _status(status="OPEN", strict="OPEN", method="coverage-not-calculated", **extra):
    return {"status": status, "strict_status": strict, "method": method, "reason": LABELS[method], **extra}


def _inverse_positive(interval: I) -> I:
    return I(1/interval.hi, 1/interval.lo)


def _normalized(requested: Any) -> tuple[Ray, Direction]:
    if (not isinstance(requested, (list, tuple)) or len(requested) != 3
            or any(type(x) not in (int, float, str) for x in requested)):
        raise ValueError("requested heading must have three finite components")
    src = tuple(Q(t) for t in requested)
    scale = max(map(abs, src))
    if not scale:
        raise ValueError("requested heading cannot be zero")
    raw = tuple(v/scale for v in src)
    norm2 = sum(v*v for v in raw)
    inverse = _inverse_positive(sqrt_bounds(norm2))
    unit = tuple(inverse.scale(v) for v in raw)
    length = math.sqrt(float(norm2))
    return unit, tuple(float(v)/length for v in raw)


def _wrist(q: Request, ray: Ray) -> Ray:
    c = q.query.exact_lengths[2]
    return tuple(I.point(x) - d.scale(c) for x, d in zip(q.query.exact_target, ray, strict=True))


def _norm2(vector: Ray) -> I:
    return sum((v.square() for v in vector), I.point(0))


def _elbow_radius_bounds(q: Request, domain, degrees: bool) -> tuple[I, ...]:
    a, b, _ = q.query.exact_lengths
    base = I.point(a*a+b*b)
    return tuple(base + projection(Q(1), Q(), comp, degrees).scale(2*a*b)
                 for comp in component_list(domain))


def _elbow_image_contains(q: Request, required: I, domain, degrees: bool):
    """A single connected elbow arc spans both bounds by continuity."""
    a, b, _ = q.query.exact_lengths
    if domain is None:
        if (a-b)**2 <= required.lo <= required.hi <= (a+b)**2:
            return {"free": True}
        return None
    base = I.point(a*a+b*b)
    for lower, upper in domain:
        ends = tuple(base + trig(endpoint, degrees)[0].scale(2*a*b) for endpoint in (lower, upper))
        if min(t.hi for t in ends) <= required.lo <= required.hi <= max(t.lo for t in ends):
            return {"component": [str(lower), str(upper)], "endpoint_radii_squared": [t.json() for t in ends]}
    return None


def _position_for_direction(q: Request, stops: ExactStops, unit: Ray) -> dict[str, Any] | None:
    """Use only exact necessary conditions and closed, itemized sufficient conditions."""
    w = _wrist(q, unit)
    radius = _norm2(w)
    x, y, _ = w
    domains = stops.source
    degrees = stops.angle_degrees
    on_axis = x.lo == x.hi == y.lo == y.hi == 0
    bearing = [None, None] if on_axis else [direction_member((u, v), domains[0], degrees)
                                           for u, v in ((x, y), (-x, -y))]
    common = {"wrist_center": [value.json() for value in w], "radius_squared": radius.json(),
              "source_yaw_bearings": bearing, "wrist_on_yaw_axis": on_axis}
    if bearing == [False, False]:
        return _status("NO", "NO", "both-wrist-bearings-excluded", certificate=common)
    radial = _elbow_radius_bounds(q, domains[2], degrees)
    if all(radius.hi < band.lo or band.hi < radius.lo for band in radial):
        return _status("NO", "NO", "wrist-radius-excluded",
                       certificate={**common, "allowed_radius_squared": [r.json() for r in radial]})
    if all(domains[j] is None for j in (1, 3, 4)):
        radial = _elbow_image_contains(q, radius, domains[2], degrees)
        if radial is not None and (on_axis or True in bearing):
            return _status("YES", "YES", "free-shoulder-and-wrist-construction",
                           certificate={**common, "elbow_image": radial})
    return None


def _yaw_disk(q: Request, stops: ExactStops):
    x, y, _ = q.query.exact_target
    c = q.query.exact_lengths[2]
    yaw = stops.source[0]
    if yaw is None:
        return {"free": True}
    half = Q(180) if stops.angle_degrees else PI_LO
    for low, high in yaw:
        if stops.angle_degrees and high-low >= 360:
            return {"full_turn": [str(low), str(high)]}
        if high-low > half:
            continue
        for sign in (1, -1):
            cl, sl = trig(low, stops.angle_degrees)
            ch, sh = trig(high, stops.angle_degrees)
            left = cl.scale(sign*y) - sl.scale(sign*x)
            right = sh.scale(sign*x) - ch.scale(sign*y)
            if left.lo >= c and right.lo >= c:
                return {"direction_sign": sign, "component": [str(low), str(high)],
                        "left_support": left.json(), "right_support": right.json(), "disk_radius": str(c)}
    return None


def _tangent(q: Request) -> tuple[Ray, Direction] | None:
    """One exact missing-direction probe from a tangent to the projected disk."""
    x, y, _ = q.query.exact_target
    c = q.query.exact_lengths[2]
    rho2 = x*x+y*y
    if c <= 0 or rho2 <= c*c:
        return None
    # Heading is (c/rho)*radial - sqrt(1-(c/rho)^2)*azimuthal.
    # Keep the normalization algebraic. Use binary64 only for display.
    f = Q(c, rho2)
    g = sqrt_bounds(rho2-c*c).scale(1/rho2)
    dx, dy = I.point(f*x) + g.scale(y), I.point(f*y) - g.scale(x)
    denom = math.hypot(float(x), float(y))
    cx, cy, ratio = float(x)/denom, float(y)/denom, float(c)/denom
    root_part = math.sqrt(max(0., 1-ratio*ratio))
    return (dx, dy, I.point(0)), (ratio*cx+root_part*cy, ratio*cy-root_part*cx, 0.)


def _full(q: Request, stops: ExactStops, heading: dict[str, Any]) -> dict[str, Any]:
    domains = stops.source
    degrees = stops.angle_degrees
    c = q.query.exact_lengths[2]
    blocked = heading["status"] == "NO" and heading.get("strict_status") == "NO"
    no = _status("NO", "NO", "certified-missing-requested-direction",
                 missing_direction=heading.get("normalized"), certificate=heading.get("certificate"))
    if not all(domains[j] is None for j in (1, 3, 4)):
        return no if blocked else _status()
    center_radius = sqrt_bounds(sum(v*v for v in q.query.exact_target))
    first = (center_radius - I.point(c)).square()
    last = (center_radius + I.point(c)).square()
    span = I(first.lo, last.hi)
    radial = _elbow_image_contains(q, span, domains[2], degrees)
    yaw = _yaw_disk(q, stops)
    if radial is not None and yaw is not None:
        return _status("YES", "YES", "wrist-sphere-contained",
                       certificate={"required_radius_squared": span.json(), "elbow_image": radial,
                                    "yaw_disk_containment": yaw, "unrestricted_axes": [2, 4, 5]})
    if blocked:
        return no
    try:
        tangent = _tangent(q)
    except (ArithmeticError, ValueError):
        tangent = None
    if tangent is not None:
        ray, display = tangent
        missing = _position_for_direction(q, stops, ray)
        if missing is not None and missing["status"] == "NO":
            return _status("NO", "NO", "certified-missing-tangent-direction", missing_direction=display,
                           certificate={"exact_kind": "projected-wrist-disk-tangent",
                                        "unit_direction": [v.json() for v in ray],
                                        "obstruction": missing["method"], "proof": missing["certificate"]})
    return _status()


def _axis_examples(joint) -> tuple[float, ...]:
    source = joint.source_domain()
    if isinstance(source, LockedAngle):
        return (source.value,)
    if isinstance(source, LiftedIntervalSet):
        return tuple(value for d in source.components for value in (d.lower, (d.lower+d.upper)/2, d.upper))
    return (0.,)


def _sign(value: float) -> int:
    return (value > 0) - (value < 0)


def _examples(q: Request, direction: Direction) -> list[dict[str, Any]]:
    """Use two-link wrist-center IK, both bearings, both elbows and both wrist forms."""
    a, b, c = q.query.lengths
    dx, dy, dz = direction
    wx, wy, wz = (p-c*d for p, d in zip(q.query.target, direction, strict=True))
    horizontal = math.hypot(wx, wy)
    elbow_cos = (horizontal*horizontal+wz*wz-a*a-b*b)/(2*a*b)
    if not -1.-1e-14 <= elbow_cos <= 1.+1e-14:
        return []
    e = math.acos(min(1., max(-1., elbow_cos)))
    bearing = math.atan2(wy, wx)
    bearings = ((bearing, horizontal), (bearing+math.pi, -horizontal)) if horizontal else tuple(
        (v, 0.) for v in _axis_examples(q.profile.joints[0]))
    accepted = {}
    for (u, h), elbow in product(bearings, (e, -e)):
        if horizontal == wz == 0.:
            shoulders = _axis_examples(q.profile.joints[1])
        else:
            shoulders = (math.atan2(-wz, h)-math.atan2(b*math.sin(elbow), a+b*math.cos(elbow)),)
        for shoulder in shoulders:
            cu, su = math.cos(u), math.sin(u)
            total = shoulder+elbow
            ct, st = math.cos(total), math.sin(total)
            planar = cu*dx+su*dy
            lx, ly, lz = ct*planar-st*dz, -su*dx+cu*dy, st*planar+ct*dz
            radius = math.hypot(lx, ly)
            wrist_yaw, wrist_pitch = math.atan2(ly, lx), math.atan2(-lz, radius)
            for yaw, pitch in ((wrist_yaw, wrist_pitch), (wrist_yaw+math.pi, math.pi-wrist_pitch)):
                phase = math.remainder(pitch, math.tau)
                assembly = 0 if not c or phase in (0., math.pi, -math.pi) else _sign(phase)
                wrist = 0 if not c or abs(phase) == math.pi/2 else (1 if abs(phase) < math.pi/2 else -1)
                free = (4,) if radius == 0. else ()
                branch = Branch((u, shoulder, elbow, yaw, pitch), assembly, wrist, free, None)
                for raw in branch_lift(q.query, q.profile, branch):
                    witness = witness_record(q, raw.source, free=raw.free, incident=raw.incident_assemblies)
                    if witness is None:
                        continue
                    try:
                        verify_pose(q, witness)
                    except ValueError:
                        continue
                    _, alternate_direction = rotation_product(q.query.lengths, tuple(witness["source"]))
                    residuals = (math.dist(witness["heading"], direction), math.dist(alternate_direction, direction))
                    if max(residuals) <= TOLERANCE:
                        accepted[witness["witness_id"]] = {**witness, "direction_residuals": residuals}
    return list(accepted.values())


def evaluate_pointing(q: Request, requested) -> tuple[dict, dict]:
    if requested is None and any(q.physical_profile.record["domains"][j] is not None for j in (1, 3, 4)):
        return _status(method="direction-not-calculated", requested=None), _status()
    stops = ExactStops.read(q)
    heading = _status(method="direction-not-calculated", requested=requested)
    if requested is not None:
        ray, display = _normalized(requested)
        heading = _position_for_direction(q, stops, ray) or _status(method="heading-unresolved")
        heading = {**heading, "requested": requested, "normalized": display}
        if heading["status"] != "NO":
            examples = _examples(q, display)
            if examples:
                if heading["status"] == "OPEN":
                    heading.update(_status("YES", "OPEN", "same-configuration-numerical-heading"))
                heading.update(witness=examples[0], alternatives=examples[1:])
    full = _full(q, stops, heading)
    if heading["status"] == "NO" and full["status"] == "YES":
        return _status("CONFLICT", "CONFLICT", "pointing-evidence-conflict", requested=requested), _status(
            "CONFLICT", "CONFLICT", "pointing-evidence-conflict")
    return heading, full


def pointing_summary(q: Request, row, outcome: dict) -> tuple[dict, dict]:
    requested = row.get("heading")
    if outcome["strict_status"] in {"NO", "CONFLICT"}:
        if requested is not None:
            _normalized(requested)
        grade = outcome["strict_status"]
        method = "position-exclusion" if grade == "NO" else "position-conflict"
        return _status(grade, grade, method, requested=requested), _status(grade, grade, method)
    return evaluate_pointing(q, requested)


def verify_pointing(q: Request, requested, heading: dict, full: dict) -> bool:
    """Reopen pointing evidence without re-running the numerical IK search."""
    try:
        if encoded(heading.get("requested")) != encoded(requested):
            return False
        stops = ExactStops.read(q)
        if requested is None:
            return (encoded(heading) == encoded(_status(method="direction-not-calculated", requested=None))
                    and encoded(full) == encoded(_full(q, stops, heading)))
        ray, display = _normalized(requested)
        expected = _position_for_direction(q, stops, ray)
        if encoded(display) != encoded(heading["normalized"]):
            return False
        if expected is None:
            wanted = ("YES", "OPEN", "same-configuration-numerical-heading") if heading.get("witness") else (
                "OPEN", "OPEN", "heading-unresolved")
            if heading.get("certificate") is not None:
                return False
        else:
            wanted = tuple(expected[k] for k in ("status", "strict_status", "method"))
            if encoded(heading.get("certificate")) != encoded(expected["certificate"]):
                return False
        if wanted != tuple(heading[k] for k in ("status", "strict_status", "method")):
            return False
        if heading["reason"] != LABELS[heading["method"]]:
            return False
        witness = heading.get("witness")
        examples = [witness, *heading.get("alternatives", [])] if witness else []
        if not witness and heading.get("alternatives") or examples and heading["status"] != "YES":
            return False
        if len({p["witness_id"] for p in examples}) != len(examples):
            return False
        for example in examples:
            verify_pose(q, example)
            _, independent_direction = rotation_product(q.query.lengths, tuple(example["source"]))
            residuals = (math.dist(example["heading"], display), math.dist(independent_direction, display))
            if max(residuals) > TOLERANCE or encoded(residuals) != encoded(example["direction_residuals"]):
                return False
        return encoded(full) == encoded(_full(q, stops, heading))
    except (ArithmeticError, KeyError, TypeError, ValueError):
        return False

