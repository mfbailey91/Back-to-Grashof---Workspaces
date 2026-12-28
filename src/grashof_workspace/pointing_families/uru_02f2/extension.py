"""Independently checked joint admission on the exact outer shell."""
from __future__ import annotations

import math
from fractions import Fraction
from itertools import product
from typing import Any

from ..limits import LiftedIntervalSet, LockedAngle
from ..uru_02e.lifts import Branch, branch_lift
from ..uru_02f._predicate_math import PI_HI, PI_LO, Interval, sqrt_bounds
from ..uru_02f.request import Request, encoded
from ..uru_02f.solver import witness_record
from ..uru_02f1.request import calibrated_components
from ..uru_02f1.strict_math import cardinal_direction, direction_member
from ..uru_02f1.verify import rotation_product, verify_pose

SCHEMA = "uru.02f2.full-extension-elbow.v1"


def _period(units: str) -> tuple[Fraction, Fraction]:
    if units == "degrees":
        degrees = Fraction(360)
        return degrees, degrees
    return 2*PI_LO, 2*PI_HI


def _turn_bounds(index: int, period: tuple[Fraction, Fraction]) -> tuple[Fraction, Fraction]:
    a, b = index*period[0], index*period[1]
    return (a, b) if a <= b else (b, a)


def extension_exclusion(q: Request) -> dict[str, Any] | None:
    """Prove all authored elbow components miss every straight configuration.

    Equality in the triangle inequality for the positive first and second links
    forces their vectors to have the same direction. Their relative Y rotation
    is the source elbow. A calibrated elbow component in the strict gap between
    consecutive full turns cannot satisfy that necessary condition.
    """
    a, b, _ = q.query.exact_lengths
    length = sum(q.query.exact_lengths)
    norm2 = sum(x*x for x in q.query.exact_target)
    if min(a, b) <= 0 or norm2 != length*length:
        return None

    units = q.physical_profile.record["units"]
    period = _period(units)
    components = tuple(calibrated_components(q))[2]
    if components is None:
        return None

    intervals = []
    for lower, upper, joint, component, lower_side, upper_side in components:
        # Use a nearby integer for the numerical search only. The selected
        # pair must satisfy both directed strict gap inequalities.
        near_turn = lower // ((period[0]+period[1])/2)
        previous = next((k for k in (near_turn, near_turn - 1, near_turn + 1)
                         if _turn_bounds(k, period)[1] < lower
                         and upper < _turn_bounds(k+1, period)[0]), None)
        if previous is None:
            return None
        intervals.append({"joint": joint, "component": component,
                          "source_interval": [str(lower), str(upper)],
                          "authored_sides": [lower_side, upper_side],
                          "previous_turn": previous})
    return {"schema": SCHEMA, "request_id": q.identity, "units": units,
            "outer_radius_squared": str(norm2), "period_enclosure": list(map(str, period)),
            "elbow_components": intervals}


def verify_extension(q: Request, proof: dict[str, Any]) -> bool:
    """Check the original request and the supplied component coverage without solving."""
    try:
        if proof.keys() != {"schema", "request_id", "units", "outer_radius_squared",
                            "period_enclosure", "elbow_components"}:
            return False
        if proof["schema"] != SCHEMA or proof["request_id"] != q.identity:
            return False
        lengths = q.query.exact_lengths
        distance = sum(v*v for v in q.query.exact_target)
        if min(lengths[:2]) <= 0 or distance != sum(lengths)**2:
            return False
        units = q.physical_profile.record["units"]
        period = _period(units)
        if proof["outer_radius_squared"] != str(distance) or proof["units"] != units:
            return False
        if encoded(proof["period_enclosure"]) != encoded(list(map(str, period))):
            return False
        domains = tuple(calibrated_components(q))[2]
        submitted = proof["elbow_components"]
        if domains is None or not isinstance(submitted, list) or len(domains) != len(submitted):
            return False
        for (a, b, joint, component, lower_side, upper_side), row in zip(domains, submitted, strict=True):
            if row.keys() != {"joint", "component", "source_interval", "authored_sides", "previous_turn"}:
                return False
            if (type(row["joint"]) is not int or row["joint"] != joint
                    or type(row["component"]) is not int or row["component"] != component
                    or encoded(row["source_interval"]) != encoded([str(a), str(b)])
                    or encoded(row["authored_sides"]) != encoded([lower_side, upper_side])):
                return False
            k = row["previous_turn"]
            if type(k) is not int:
                return False
            # The largest possible value for the preceding turn and the
            # smallest possible value for its successor leave the entire
            # closed elbow component strictly inside one proven gap.
            left = max(k*period[0], k*period[1])
            right = min((k+1)*period[0], (k+1)*period[1])
            if not left < a <= b < right:
                return False
        return bool(domains)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


ALIGNMENT_SCHEMA = "uru.02f2a.outer-alignment.v1"
SourceRay = tuple[Interval, Interval] | None
Component = tuple[Fraction, Fraction, int, int, int, int]
SourceDomain = tuple[Component, ...] | None
FORWARD = Interval.point(1), Interval.point(0)
REVERSED = Interval.point(-1), Interval.point(0)


def exact_outer(q: Request) -> bool:
    """The three positive link vectors must all equal positive multiples of the tip."""
    lengths = q.query.exact_lengths
    return min(lengths) > 0 and sum(v * v for v in q.query.exact_target) == sum(lengths) ** 2


def _rays(q: Request, backwards: bool, wrist_reversed: bool) -> tuple[SourceRay, ...]:
    radius = sum(q.query.exact_lengths)
    x, y, z = (v / radius for v in q.query.exact_target)
    radial = sqrt_bounds(x*x + y*y)
    sign = -1 if backwards else 1
    yaw = None if x == y == 0 else (Interval.point(sign*x), Interval.point(sign*y))
    shoulder = radial.scale(sign), Interval.point(-z)
    wrist = REVERSED if wrist_reversed else FORWARD
    # Rz(Q4) Ry(Q5) must send +X to +X. This permits two coupled parities.
    return yaw, shoulder, FORWARD, wrist, wrist


def _branches(q: Request):
    options = (False,) if q.query.exact_target[:2] == (0, 0) else (False, True)
    for backwards, wrist_reversed in product(options, (False, True)):
        yield backwards, wrist_reversed, _rays(q, backwards, wrist_reversed)


def _axis_rows(ray: SourceRay, domains: SourceDomain, degrees: bool) -> dict[str, Any]:
    label = "free-yaw" if ray is None else [v.json() for v in ray]
    components = None if domains is None else [
        {"component": index, "source_interval": [str(lo), str(hi)], "authored_sides": [a, b],
         "admitted": True if ray is None else direction_member(ray, ((lo, hi),), degrees)}
        for lo, hi, _, index, a, b in domains
    ]
    tests = [] if components is None else [item["admitted"] for item in components]
    allowed = True if components is None or True in tests else None if None in tests else False
    return {"ray": label, "components": components, "admitted": allowed}


def _disposition(branches: list[dict[str, Any]]) -> str:
    if any(all(axis["admitted"] is True for axis in row["axes"]) for row in branches):
        return "YES"
    if all(any(axis["admitted"] is False for axis in row["axes"]) for row in branches):
        return "NO"
    return "OPEN"


def alignment_proof(q: Request) -> dict[str, Any] | None:
    """Enumerate all correlated shoulder/yaw and wrist representations at exact reach."""
    if not exact_outer(q):
        return None
    degrees = q.physical_profile.record["units"] == "degrees"
    domains = tuple(calibrated_components(q))
    rows = [{"backwards": backwards, "wrist_reversed": reversed_wrist,
             "axes": [_axis_rows(ray, domain, degrees) for ray, domain in zip(rays, domains, strict=True)]}
            for backwards, reversed_wrist, rays in _branches(q)]
    return {"schema": ALIGNMENT_SCHEMA, "request_id": q.identity,
            "outer_radius_squared": str(sum(v*v for v in q.query.exact_target)),
            "status": _disposition(rows), "branches": rows}


def verify_alignment(q: Request, proof: dict[str, Any]) -> bool:
    """Check every branch and its calibrated closed domains with directed signs."""
    try:
        if (not exact_outer(q) or proof.keys() != {"schema", "request_id", "outer_radius_squared",
                                                  "status", "branches"}
                or proof["schema"] != ALIGNMENT_SCHEMA or proof["request_id"] != q.identity
                or proof["outer_radius_squared"] != str(sum(q.query.exact_lengths) ** 2)):
            return False
        # Rebind every submitted branch and individual component to the original
        # request, including yaw freedom at an axial target and coupled wrist parity.
        domains = tuple(calibrated_components(q))
        degrees = q.physical_profile.record["units"] == "degrees"
        branches = proof["branches"]
        for (backwards, wrist_reversed, rays), row in zip(_branches(q), branches, strict=True):
            if (row.keys() != {"backwards", "wrist_reversed", "axes"}
                    or row["backwards"] is not backwards or row["wrist_reversed"] is not wrist_reversed):
                return False
            for ray, domain, claimed in zip(rays, domains, row["axes"], strict=True):
                if encoded(claimed) != encoded(_axis_rows(ray, domain, degrees)):
                    return False
        return bool(branches) and proof["status"] == _disposition(branches)
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def _display_angles(q: Request, backwards: bool, wrist_reversed: bool):
    x, y, z = q.query.normalized_target
    s = -1 if backwards else 1
    yaw = math.atan2(s*y, s*x)
    shoulder = math.atan2(-z, s*math.hypot(x, y))
    wrist = math.pi if wrist_reversed else 0.
    return yaw, shoulder, 0., wrist, wrist


def _named_display_lift(joint, named: int | None, components, axis) -> float | None:
    if components is None:
        return math.radians(named or 0)
    for lo, hi, _, index, lower_side, upper_side in components:
        if not any(row["component"] == index and row["admitted"] is True for row in axis["components"]):
            continue
        if isinstance(joint.domain, LockedAngle):
            endpoint = (joint.domain.value,) * 2
        elif isinstance(joint.domain, LiftedIntervalSet):
            component = joint.domain.components[index]
            endpoint = component.lower, component.upper
        else:
            return None
        if named is None:
            angles = [(lo + hi) / 2]
        else:
            first, last = math.ceil((lo - named) / 360), math.floor((hi - named) / 360)
            nearest = min(max(0, first), last)
            angles = [named + 360 * k for k in (nearest, nearest - 1, nearest + 1) if first <= k <= last]
        for value in angles:
            start = [math.radians(float(value))]
            if value == lo:
                start.append(joint.source_value(endpoint[lower_side]))
            if value == hi:
                start.append(joint.source_value(endpoint[upper_side]))
            # These are display roundings of an already admitted exact lift.
            # Literal calibration membership still uses zero slack.
            for candidate in start:
                for shown in (candidate, math.nextafter(candidate, math.inf),
                              math.nextafter(candidate, -math.inf)):
                    if joint.admits_literal(shown):
                        return shown
    return None


def _closed_degree_display(q: Request, branch: Branch, row: dict[str, Any]):
    if q.physical_profile.record["units"] != "degrees":
        return None
    result = []
    rays = _rays(q, row["backwards"], row["wrist_reversed"])
    domains = tuple(calibrated_components(q))
    for joint, angle, ray, domain, axis in zip(q.profile.joints, branch.angles, rays, domains,
                                               row["axes"], strict=True):
        named = cardinal_direction(ray) if ray is not None else None
        if ray is not None and named is None:
            lift = joint.select_lift(angle)
            shown = lift.source_angle if lift else None
        else:
            shown = _named_display_lift(joint, named, domain, axis)
        if shown is None:
            return None
        result.append(shown)
    return tuple(result)


def alignment_witnesses(q: Request, proof: dict[str, Any]) -> tuple[dict[str, Any], ...]:
    """Return display assemblies only from exact-admitted branches, after two FK checks."""
    if not verify_alignment(q, proof) or proof["status"] != "YES":
        return ()
    answers = {}
    free = (1,) if q.query.exact_target[:2] == (0, 0) else ()
    for row in proof["branches"]:
        if any(axis["admitted"] is not True for axis in row["axes"]):
            continue
        wrist_reversed = row["wrist_reversed"]
        branch = Branch(_display_angles(q, row["backwards"], wrist_reversed),
                        0, -1 if wrist_reversed else 1, free, "exact-full-extension")
        sources = [raw.source for raw in branch_lift(q.query, q.profile, branch)]
        closed = _closed_degree_display(q, branch, row)
        if not sources and closed is not None:
            sources.append(closed)
        for source in sources:
            witness = witness_record(q, source, contact=branch.contact, free=free)
            if witness is None:
                continue
            if any(axis["components"] is not None and not any(
                    item["component"] == selected and item["admitted"] is True
                    for item in axis["components"])
                    for selected, axis in zip(witness["components"], row["axes"], strict=True)):
                continue
            try:
                verify_pose(q, witness)
            except ValueError:
                continue
            answers[witness["witness_id"]] = witness
    return tuple(answers.values())


def alignment_direction(q: Request, requested: Any) -> bool | None:
    """At positive-length outer equality the only possible heading is the target ray."""
    if requested is None or not exact_outer(q):
        return None
    p = q.query.exact_target
    d = tuple(Fraction(v) for v in requested)
    if len(d) != 3 or not any(d):
        raise ValueError("requested heading must be a nonzero three-vector")
    dot = sum(a * b for a, b in zip(p, d, strict=True))
    return dot > 0 and dot * dot == sum(v*v for v in p) * sum(v*v for v in d)


def alignment_pointing(q: Request, requested: Any, proof: dict[str, Any],
                       witnesses: tuple[dict[str, Any], ...]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Bind directional verdicts to the exact outer tip without a second IK pass."""
    if not verify_alignment(q, proof) or proof["status"] == "NO":
        raise ValueError("expected a non-excluded, independently checked outer alignment")
    p = q.query.exact_target
    neg = tuple(-v for v in p)
    full = {"status": "NO", "strict_status": "NO", "method": "full-extension-single-outward-ray",
            "reason": "NO · At exact outer reach, all links and the tool must point outwards",
            "missing_direction": [-v for v in q.query.normalized_target],
            "certificate": {"exact_kind": "exact-outer-alignment",
                            "outward_ray": list(map(str, p)), "excluded_ray": list(map(str, neg)),
                            "outer_radius_squared": proof["outer_radius_squared"]}}
    heading = {"status": "OPEN", "strict_status": "OPEN", "method": "direction-not-calculated",
               "reason": "OPEN · Select a requested heading", "requested": requested}
    if requested is None:
        return heading, full
    same_ray = alignment_direction(q, requested)
    d = tuple(Fraction(v) for v in requested)
    scale = max(map(abs, d))
    vector = tuple(float(v / scale) for v in d)
    length = math.hypot(*vector)
    normalize = tuple(v / length for v in vector)
    heading.update(normalized=normalize)
    if not same_ray:
        heading.update(status="NO", strict_status="NO", method="full-extension-heading-excluded",
                       reason="NO · The requested ray differs from the required outward direction",
                       certificate={"outward_ray": list(map(str, p)), "requested_ray": list(map(str, d))})
    elif witnesses and proof["status"] == "YES":
        candidates = []
        for witness in witnesses:
            _, alternate = rotation_product(q.query.lengths, tuple(witness["source"]))
            pair = math.dist(normalize, witness["heading"]), math.dist(normalize, alternate)
            if max(pair) <= 1e-10:
                candidates.append({**witness, "direction_residuals": pair})
        if candidates:
            heading.update(status="YES", strict_status="YES", method="full-extension-outward-heading",
                           reason="YES · The outward direction uses a checked aligned pose",
                           witness=candidates[0], alternatives=candidates[1:],
                           certificate={"outward_ray": list(map(str, p))})
        else:
            heading.update(method="heading-unresolved", reason="OPEN · No checked aligned pose")
    else:
        heading.update(method="heading-unresolved", reason="OPEN · No checked aligned pose")
    return heading, full
