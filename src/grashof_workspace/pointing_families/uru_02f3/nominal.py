"""Exact failure of full pointing for narrow yaw, one elbow sign and blocked reversal."""

from __future__ import annotations

import math
from fractions import Fraction
from typing import Any

from ..uru_02f._predicate_math import PI_HI, PI_LO, Interval, trig
from ..uru_02f.request import Request, digest, encoded
from ..uru_02f1.strict_math import ExactStops, direction_member

PROFILE_SCHEMA = "uru.02f3.nominal-profile.v1"
POINT_SCHEMA = "uru.02f3.nominal-obstruction.v1"
RAY_SCHEMA = "uru.02f3.quadratic-ray.v1"
Q = Fraction
PARENT_LIMITS = ((-60, 60), (-135, 120), (15, 145), (-165, 165), (-165, 165))


def _pi_multiple(integer: int, degrees: bool) -> Interval:
    if degrees:
        return Interval.point(180 * integer)
    return Interval(PI_LO, PI_HI).scale(integer)


def _phase_width(degrees: bool) -> Q:
    return Q(180) if degrees else (PI_LO + PI_HI) / 2


def _mapped_yaw(component, turn: int, degrees: bool) -> Interval:
    lo, hi = component
    shift = _pi_multiple(2 * turn, degrees)
    return Interval(lo + shift.lo, hi + shift.hi)


def _yaw_sector(yaw, degrees: bool):
    if not yaw:
        return None
    width = _phase_width(degrees)
    half_turn = _pi_multiple(1, degrees).lo
    for anchor, _ in yaw:
        turns = []
        covered = []
        for component in yaw:
            first = math.ceil((anchor - component[0]) / (2 * width))
            choices = [
                (turn, _mapped_yaw(component, turn, degrees))
                for turn in (first, first - 1, first + 1)
            ]
            admitted = next(
                ((turn, row) for turn, row in choices if row.lo >= anchor and row.hi - anchor < half_turn),
                None,
            )
            if admitted is None:
                break
            turn, bounds = admitted
            turns.append(turn)
            covered.append(bounds.hi)
        if len(turns) == len(yaw):
            return {"low": str(anchor), "high": str(max(covered)), "turns": turns}
    return None


def _strict_gaps(domain, degrees: bool, *, elbow: bool):
    if not domain:
        return None
    half_turn = _phase_width(degrees)
    gaps = []
    for lo, hi in domain:
        gap = math.floor(lo / half_turn) if elbow else math.floor((lo + half_turn) / (2 * half_turn))
        lower, upper = (gap, gap + 1) if elbow else (2 * gap - 1, 2 * gap + 1)
        if not _pi_multiple(lower, degrees).hi < lo <= hi < _pi_multiple(upper, degrees).lo:
            return None
        gaps.append(gap)
    return gaps


def _parent_hypotheses(stops: ExactStops, q: Request) -> bool:
    """Exact named-degree audit of the previous shipped-subset conditions."""
    source = q.physical_profile.record
    if not stops.angle_degrees or source["signs"] != [1] * 5 or any(
        Q(x["value"]) != 0 for x in source["offsets"]
    ):
        return False
    return all(
        components and all(math.ceil((hi - upper) / 360) <= math.floor((lo - lower) / 360)
                           for lo, hi in components)
        for components, (lower, upper) in zip(stops.source, PARENT_LIMITS, strict=True)
    )


def nominal_profile(q: Request) -> dict[str, Any] | None:
    """Return a target-independent certificate of the exact angular hypotheses."""
    if min(q.query.exact_lengths) <= 0:
        return None
    stops = ExactStops.read(q)
    yaw, _, elbow, yaw_wrist, pitch_wrist = stops.source
    degrees = stops.angle_degrees
    sector = _yaw_sector(yaw, degrees)
    elbows = _strict_gaps(elbow, degrees, elbow=True)
    wrists = [_strict_gaps(domain, degrees, elbow=False) for domain in (yaw_wrist, pitch_wrist)]
    if sector is None or not elbows or None in wrists or len({gap % 2 for gap in elbows}) != 1:
        return None
    return {
        "schema": PROFILE_SCHEMA,
        "profile_id": q.physical_profile.key,
        "angle_units": "degrees" if degrees else "radians",
        "yaw_sector": sector,
        "elbow_half_turns": elbows,
        "elbow_sign": -1 if elbows[0] % 2 else 1,
        "wrist_periods": wrists,
        "inherited_shipped_subset": _parent_hypotheses(stops, q),
    }


def verify_nominal_profile(q: Request, proof: dict[str, Any]) -> bool:
    """Check submitted lifts and strip containment without the hypothesis producer."""
    try:
        if (
            min(q.query.exact_lengths) <= 0
            or proof.keys() != {"schema", "profile_id", "angle_units", "yaw_sector", "elbow_half_turns",
                                "elbow_sign", "wrist_periods", "inherited_shipped_subset"}
            or proof["schema"] != PROFILE_SCHEMA
            or proof["profile_id"] != q.physical_profile.key
        ):
            return False
        stops = ExactStops.read(q)
        degrees = stops.angle_degrees
        yaw, _, elbow, wrist_yaw, wrist_pitch = stops.source
        if (
            proof["angle_units"] != ("degrees" if degrees else "radians")
            or proof["inherited_shipped_subset"] is not _parent_hypotheses(stops, q)
            or not (yaw and elbow and wrist_yaw and wrist_pitch)
        ):
            return False
        sector = proof["yaw_sector"]
        if sector.keys() != {"turns", "low", "high"}:
            return False
        lo, hi = Q(sector["low"]), Q(sector["high"])
        if not 0 <= hi - lo < _pi_multiple(1, degrees).lo:
            return False
        for component, turn in zip(yaw, sector["turns"], strict=True):
            if type(turn) is not int:
                return False
            bounds = _mapped_yaw(component, turn, degrees)
            if not lo <= bounds.lo <= bounds.hi <= hi:
                return False

        wanted = proof["elbow_sign"]
        if type(wanted) is not int or wanted not in (-1, 1):
            return False
        for (lower, upper), half in zip(elbow, proof["elbow_half_turns"], strict=True):
            if type(half) is not int or (1 if half % 2 == 0 else -1) != wanted:
                return False
            if not _pi_multiple(half, degrees).hi < lower <= upper < _pi_multiple(half + 1, degrees).lo:
                return False

        for domain, periods in zip((wrist_yaw, wrist_pitch), proof["wrist_periods"], strict=True):
            for (lower, upper), cycle in zip(domain, periods, strict=True):
                if type(cycle) is not int:
                    return False
                left = _pi_multiple(2 * cycle - 1, degrees)
                right = _pi_multiple(2 * cycle + 1, degrees)
                if not left.hi < lower <= upper < right.lo:
                    return False
        return True
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False


def _ray(rational, radical, radicand: Q) -> dict[str, Any]:
    return {
        "schema": RAY_SCHEMA,
        "rational": [str(v) for v in rational],
        "radical": [str(v) for v in radical],
        "radicand": str(radicand),
    }


def _read_ray(ray: dict[str, Any]):
    if ray.keys() != {"schema", "rational", "radical", "radicand"} or ray["schema"] != RAY_SCHEMA:
        raise ValueError("invalid quadratic ray")
    first, second = [tuple(Q(v) for v in ray[key]) for key in ("rational", "radical")]
    radicand = Q(ray["radicand"])
    if len(first) != 3 or len(second) != 3 or radicand < 0:
        raise ValueError("invalid quadratic ray dimensions")
    norm = sum(x*x + radicand*y*y for x, y in zip(first, second, strict=True))
    cross = sum(x*y for x, y in zip(first, second, strict=True))
    if norm != 1 or cross:
        raise ValueError("quadratic ray is not proved unit length")
    return first, second, radicand


def display_ray(ray: dict[str, Any] | None) -> list[float] | None:
    """Produce an approximate display direction from the independently normalized ray."""
    if ray is None:
        return None
    try:
        first, second, radicand = _read_ray(ray)
        root = math.sqrt(float(radicand))
        values = [float(a) + float(b) * root for a, b in zip(first, second, strict=True)]
        norm = math.hypot(*values)
        if not math.isfinite(norm) or abs(norm - 1.0) > 1e-9:
            return None
        return values
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return None


def _yaw_matches(q: Request, x: Q, y: Q) -> list[bool | None]:
    stops = ExactStops.read(q)
    return [direction_member((Interval.point(sign*x), Interval.point(sign*y)), stops.source[0],
                             stops.angle_degrees) for sign in (1, -1)]


def _radial_ray(p, radius_squared: Q, sign: int) -> dict[str, Any]:
    return _ray((0, 0, 0), (sign*v/radius_squared for v in p), radius_squared)


def _reverse_ray(p, r2: Q, h2: Q, a: Q, reduced: Q, parity: int) -> dict[str, Any]:
    x, y, z = p
    k = (r2 + reduced*reduced - a*a) / (2 * reduced)
    return _ray((-k*v/r2 for v in p), (-parity*v/r2 for v in (z*x, z*y, -h2)), (r2-k*k)/h2)


def _disk_ray(p, c: Q, w: tuple[Q, Q]) -> dict[str, Any]:
    ux, uy = ((v - t) / c for v, t in zip(p[:2], w, strict=True))
    return _ray((ux, uy, 0), (0, 0, 1), 1 - ux*ux - uy*uy)


def _disk_point(q: Request, profile: dict[str, Any], p, c: Q):
    x, y, _ = p
    sector = profile["yaw_sector"]
    center = (Q(sector["low"]) + Q(sector["high"])) / 2
    degrees = profile["angle_units"] == "degrees"
    # Approximate trig only proposes a rational bearing in the gap. Both
    # orientations and the subsequent disk intersection are checked exactly.
    quarter = _phase_width(degrees) / 2
    slack = (_phase_width(degrees) - Q(sector["high"]) + Q(sector["low"])) / 2
    for delta in (Q(0), slack/4, -slack/4, slack/8, -slack/8):
        cos, sin = trig(center + quarter + delta, degrees)
        vx, vy = (d.lo + d.hi for d in (cos, sin))
        if not (vx or vy) or _yaw_matches(q, vx, vy) != [False, False]:
            continue
        norm2 = vx*vx + vy*vy
        dot = x*vx + y*vy
        foot = dot / norm2
        if not foot:
            # The origin is not an eligible missing bearing, including at a
            # free-yaw wrist center. Choose a nonzero interior point instead.
            spare = c*c - x*x - y*y
            if spare <= 0:
                continue
            foot = min(Q(1), spare/norm2)/2
        w = foot*vx, foot*vy
        if (w[0]-x)**2 + (w[1]-y)**2 < c*c:
            return w
    return None


def nominal_exclusion(q: Request) -> dict[str, Any] | None:
    """Prove full NO independently of any positional or selected-ray solver."""
    profile = nominal_profile(q)
    if profile is None:
        return None
    p = q.query.exact_target
    a, b, c = q.query.exact_lengths
    h2 = sum(v*v for v in p[:2])
    r2 = sum(v*v for v in p)
    ray = detail = None
    if h2 <= c*c:
        case = "yaw-disk-tangent" if h2 == c*c else "yaw-disk-interior"
        w = _disk_point(q, profile, p, c)
        if w is not None:
            detail = [str(v) for v in w]
            ray = _disk_ray(p, c, w)
    elif r2 <= (c + abs(a-b))**2:
        case, ray = "near-collinearity-or-gap", _radial_ray(p, r2, 1)
    elif a + b <= c or r2 >= (a + b - c)**2:
        case, ray = "far-collinearity-or-gap", _radial_ray(p, r2, -1)
    else:
        matches = _yaw_matches(q, *p[:2])
        possible = [i for i, allowed in zip((1, -1), matches, strict=True) if allowed is not False]
        detail = matches
        if not possible:
            case, ray = "radial-yaw-exclusion", _radial_ray(p, r2, 1)
        elif len(possible) == 1:
            case = "unique-signed-wrist-reversal"
            ray = _reverse_ray(p, r2, h2, a, b - c, profile["elbow_sign"] * possible[0])
        else:
            # The strict common sector still proves the branch dichotomy when a
            # directed bearing test cannot extract its unique representative.
            case = "wrist-reversal-by-bearing-cases"
    body = {"schema": POINT_SCHEMA, "request_id": q.identity, "full_status": "NO",
            "profile": profile, "case": case, "detail": detail, "missing_ray": ray}
    return {**body, "sha256": digest(body)}


def verify_nominal(q: Request, proof: dict[str, Any]) -> bool:
    """Independently check the theorem hypotheses and the selected obstruction."""
    try:
        body = {k: v for k, v in proof.items() if k != "sha256"}
        if (body.keys() != {"schema", "request_id", "profile", "full_status", "case", "detail", "missing_ray"}
                or proof["sha256"] != digest(body) or body["schema"] != POINT_SCHEMA
                or body["request_id"] != q.identity or body["full_status"] != "NO"
                or not verify_nominal_profile(q, body["profile"])):
            return False
        p = q.query.exact_target
        a, b, c = q.query.exact_lengths
        h2 = p[0]**2 + p[1]**2
        r2 = h2 + p[2]**2
        case, detail, ray = (body[k] for k in ("case", "detail", "missing_ray"))
        if ray is not None:
            _read_ray(ray)
        expected_ray = None
        if case in ("yaw-disk-tangent", "yaw-disk-interior"):
            if not (h2 == c*c if case == "yaw-disk-tangent" else h2 < c*c):
                return False
            if detail is not None:
                wx, wy = (Q(v) for v in detail)
                if ((wx == wy == 0) or (wx-p[0])**2 + (wy-p[1])**2 > c*c
                        or _yaw_matches(q, wx, wy) != [False, False]):
                    return False
                expected_ray = _disk_ray(p, c, (wx, wy))
        elif h2 <= c*c:
            return False
        elif case == "near-collinearity-or-gap":
            if detail is not None or r2 > (abs(a-b) + c)**2:
                return False
            expected_ray = _radial_ray(p, r2, 1)
        elif case == "far-collinearity-or-gap":
            if detail is not None or (a+b > c and r2 < (a+b-c)**2):
                return False
            expected_ray = _radial_ray(p, r2, -1)
        else:
            # Validate the derived strict triangle independently of the
            # producer's radial pruning. It has positive opposite height.
            reduced = b-c
            if not (r2 > (abs(a-b)+c)**2 and a+b > c and r2 < (a+b-c)**2
                    and reduced > 0 and abs(a-reduced)**2 < r2 < (a+reduced)**2):
                return False
            matches = _yaw_matches(q, *p[:2])
            if encoded(detail) != encoded(matches):
                return False
            possible = [sign for sign, state in zip((1, -1), matches, strict=True) if state is not False]
            if case == "radial-yaw-exclusion" and not possible:
                expected_ray = _radial_ray(p, r2, 1)
            elif case == "unique-signed-wrist-reversal" and len(possible) == 1:
                expected_ray = _reverse_ray(p, r2, h2, a, reduced, body["profile"]["elbow_sign"] * possible[0])
            elif case != "wrist-reversal-by-bearing-cases" or len(possible) != 2 or matches == [True, True]:
                return False
        return encoded(ray) == encoded(expected_ray)
    except (ArithmeticError, AttributeError, KeyError, TypeError, ValueError):
        return False
