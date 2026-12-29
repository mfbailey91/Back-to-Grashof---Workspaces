#!/usr/bin/env python3
"""Reopen free-prefix pointing by constrained Cartesian extrema and screw FK."""

import argparse
from collections import Counter
from fractions import Fraction as Q
from itertools import pairwise
from math import atan2, cos, degrees, isfinite, radians, remainder, sin, tau
from pathlib import Path

import numpy as np
from pointing_06k1_readback import (
    CEILING2,
    FLOOR2,
    STOPS,
    WRIST_COS,
    A,
    B,
    Field,
    divide_positive,
    field_enclosure,
    nested_sign,
    sum_field,
    tupleq,
)

from grashof_workspace.pointing_families.lwr06k import model, screws
from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, root
from grashof_workspace.pointing_families.uru_02g2 import records

SCHEMA = "pointing.06k2.independent-free-prefix.v1"
SHOULDER_Z = Q(-A, 2)
GRADES = {"YES", "NO", "OPEN"}


def operands(request):
    tip = tupleq(request["tip_mm"])
    raw_heading = tupleq(request["direction"])
    tool = Q(str(request["tool_mm"]))
    scale = next((abs(value) for value in raw_heading if value), None)
    if scale is None or tool < 0:
        raise ValueError("nonzero heading and nonnegative inline tool required")
    heading = tuple(value / scale for value in raw_heading)
    length2 = sum(v * v for v in heading)
    direction = tuple(Field(Q(0), x / length2, length2) for x in heading)
    one = Field(Q(1), Q(0), length2)
    wrist = tuple(one.scale(x).sub(y.scale(tool)) for x, y in zip(tip, direction, strict=True))
    return tip, direction, tool, wrist, one


def signed_radical_difference(v, dx, w, dy):
    """Exact sign of v sqrt(dx) minus w sqrt(dy) in the quadratic field."""
    left = v.sign() if dx.sign() else 0
    right = -w.sign() if dy.sign() else 0
    if not left or not right or left == right:
        return left or right
    return left * v.mul(v).mul(dx).sub(w.mul(w).mul(dy)).sign()


def exact_minimum(request, *, record=None):
    """Minimize E·d on the clipped circle without computing a circular arc."""
    _, d, _, w, one = operands(request)
    zero = one.scale(0)
    s2 = sum_field((x.mul(x) for x in w), zero)
    if record is not None:
        field_enclosure(s2, record["wrist_squared_mm2"])
    if s2.sub(one.scale(FLOOR2)).sign() < 0:
        return {"grade": "NO", "extremum": "elbow-floor"}
    if s2.sub(one.scale(CEILING2)).sign() > 0:
        return {"grade": "NO", "extremum": "outer-wrist-radius"}
    k = s2.add(one.scale(A * A - B * B)).scale(Q(1, 2))
    circle = s2.scale(A * A).sub(k.mul(k))
    if circle.sign() < 0:
        raise ValueError("circle disappeared inside the exact physical elbow radial interval")
    wx, wy, wz = w
    dx, dy, dz = d
    planar = wx.mul(wx).add(wy.mul(wy))
    center_z = k.mul(wz).sub(s2.scale(SHOULDER_Z))
    if nested_sign(center_z, one, circle.mul(planar)) < 0:
        return {"grade": "NO", "extremum": "shoulder-cap"}

    wd = sum_field((a.mul(b) for a, b in zip(w, d, strict=True)), zero)
    projection = s2.sub(wd.mul(wd))
    if projection.sign() < 0:
        raise ValueError("negative exact perpendicular heading norm")
    denom = s2
    if not circle.sign() or not projection.sign():
        base, radical = k.mul(wd), zero
        site = "outer-tangent" if not circle.sign() else "constant-heading"
    else:
        head_z = s2.mul(dz).sub(wd.mul(wz))
        if signed_radical_difference(center_z, projection, head_z, circle) >= 0:
            base, radical = k.mul(wd), circle.mul(projection)
            site = "unconstrained-minimum"
        else:
            # The minimum is on the rim of the shoulder cap, obtained by
            # intersecting two planes and the upper-link sphere in XY.
            height = wz.scale(SHOULDER_Z)
            line_k = k.sub(height)
            disc = planar.scale(A * A - SHOULDER_Z**2).sub(line_k.mul(line_k))
            if planar.sign() <= 0 or disc.sign() < 0:
                raise ValueError("a nonempty proper shoulder arc has no rim intersection")
            inner = wx.mul(dx).add(wy.mul(dy))
            transverse = wx.mul(dy).sub(wy.mul(dx))
            base = dz.mul(planar).scale(SHOULDER_Z).add(line_k.mul(inner))
            radical = transverse.mul(transverse).mul(disc)
            denom = planar
            site = "shoulder-rim"
    den = denom.interval()
    if den.lo <= 0:
        return {
            "grade": "OPEN",
            "extremum": site,
            "reason": "positive denominator needs finer isolation",
        }
    term = root(radical.interval()) if radical.sign() else Interval.point(0)
    minimum = divide_positive(base.interval() - term, den)
    margin = wd.interval() - WRIST_COS.scale(B) - minimum
    grade = "YES" if margin.lo >= 0 else "NO" if margin.hi < 0 else "OPEN"
    return {
        "grade": grade,
        "extremum": site,
        "minimum_elbow_dot_direction_mm": minimum.json(),
        "wrist_margin_mm": margin.json(),
        "circle_radius_squared_mm2": divide_positive(circle.interval(), s2.interval()).json(),
    }


def _mid(value):
    bounds = value.interval()
    return float((bounds.lo + bounds.hi) / 2)


def numeric_geometry(request):
    tip, d, tool, w, _ = operands(request)
    return (
        np.asarray(tip, dtype=float),
        np.asarray([_mid(v) for v in d]),
        float(tool),
        np.asarray([_mid(v) for v in w]),
    )


def regular_signed_lifts(prefix, elbow, wrist, heading):
    """Check regular signed-mode enumeration away from the angular stop filter.

    Only the two transverse cosines enter the spin-interval tests. Numerical
    roundoff near an exact stop or zero bend withholds the count comparison.
    Every published lift is checked separately against the literal stops.
    """
    angle = radians(prefix)
    n = np.array((-sin(angle), cos(angle), 0.0))
    e, f = elbow / A, (wrist - elbow) / B
    e_to_f = float(e @ f)
    front = f - e_to_f * e
    sine = np.linalg.norm(front)
    direction = heading - (f @ heading) * f
    wrist_norm = np.linalg.norm(direction)
    if sine < 1e-10 or wrist_norm < 1e-10:
        return None
    front /= sine
    direction /= wrist_norm
    shoulder_x = np.cross(n, e)
    stop_cos = cos(radians(STOPS[2][1]))
    allowed = set()
    for es in (-1, 1):
        c3 = es * float(front @ shoulder_x)
        joint5_x = es * (e_to_f * front - sine * e)
        if abs(c3 - stop_cos) <= 1e-10:
            return None
        if c3 < stop_cos:
            continue
        for ws in (-1, 1):
            c5 = -ws * float(joint5_x @ direction)
            if abs(c5 - stop_cos) <= 1e-10:
                return None
            if c5 >= stop_cos:
                allowed.add((es, ws))
    return allowed


def expected_prefix_pair(point):
    """The two physical J1 bearings for one nonaxial elbow."""
    x, y, _ = point
    if np.hypot(x, y) < 1e-8:
        return None
    azimuth = degrees(atan2(y, x))
    candidates = (azimuth, remainder(azimuth + 180, 360))
    bound = STOPS[0][1]
    if any(abs(abs(q) - bound) < 1e-9 for q in candidates):
        return None
    return [q for q in candidates if -bound <= q <= bound]


def inspect_candidates(request, candidates):
    _, d, _, w = numeric_geometry(request)
    k = (float(w @ w) + A * A - B * B) / 2
    geometry = 0
    for row in candidates:
        if row["grade"] not in GRADES:
            raise ValueError("invalid advisory elbow candidate grade")
        if "point_mm" not in row:
            if row["grade"] != "OPEN":
                raise ValueError("a decisive elbow candidate lacks numerical coordinates")
            continue
        e = np.array(row["point_mm"], dtype=float)
        if (
            e.shape != (3,)
            or not np.isfinite(e).all()
            or abs(np.linalg.norm(e) - A) > 1e-7
            or abs(float(e @ w) - k) > 1e-5
        ):
            raise ValueError("advisory elbow is off its physical circle")
        values = (
            ("shoulder_mm", float(e[2]) - float(SHOULDER_Z)),
            ("wrist_mm", float((w - e) @ d) - B * float((WRIST_COS.lo + WRIST_COS.hi) / 2)),
        )
        observed = []
        for key, value in values:
            lo, hi = map(Q, row[key])
            if lo > hi or not float(lo) - 1e-7 <= value <= float(hi) + 1e-7:
                raise ValueError("advisory branch bound contradicts the observed circle geometry")
            observed.append((lo, hi))
        if (row["grade"] == "YES" and any(lo < 0 for lo, _ in observed)) or (
            row["grade"] == "NO" and all(hi >= 0 for _, hi in observed)
        ):
            raise ValueError("advisory elbow grade disagrees with its certified bounds")
        geometry += 1
    return geometry


def arc_advisory(request, arcs):
    """Check displayed seam coordinates without using them for the physical grade."""
    if any(
        len(pair) != 2 or not all(map(isfinite, pair)) or not 0 <= pair[0] <= pair[1] <= tau
        for pair in arcs
    ):
        raise ValueError("invalid numerical elbow-circle arc coordinates")
    if sorted(arcs) != arcs or any(left[1] > right[0] for left, right in pairwise(arcs)):
        raise ValueError("arc list has overlapping interior intervals or changed order")
    if not arcs:
        return {
            "locations": 0,
            "maximum_shoulder_deficit_mm": None,
            "maximum_wrist_deficit_mm": None,
        }
    _, direction, _, wrist = numeric_geometry(request)
    norm = np.linalg.norm(wrist)
    if not norm:
        raise ValueError("a zero wrist position has no numerical elbow circle chart")
    n = wrist / norm
    # Recover the documented display chart only. The decision route above
    # computes a Cartesian support value with exact algebra instead.
    axis = np.eye(3)[int(np.argmin(np.abs(n)))]
    u = np.cross(n, axis)
    u /= np.linalg.norm(u)
    v = np.cross(n, u)
    length2 = float(wrist @ wrist)
    center = wrist * ((length2 + A * A - B * B) / (2 * length2))
    r = np.sqrt(max(0.0, A * A - float(center @ center)))
    shoulder, wrist_gate = [], []
    for lo, hi in arcs:
        for t in (lo, (lo + hi) / 2, hi):
            elbow = center + r * (cos(t) * u + sin(t) * v)
            shoulder.append(float(max(0.0, float(SHOULDER_Z) - elbow[2])))
            wrist_gate.append(
                float(
                    max(
                        0.0,
                        B * float((WRIST_COS.lo + WRIST_COS.hi) / 2) - (wrist - elbow) @ direction,
                    )
                )
            )
    return {
        "locations": len(shoulder),
        "maximum_shoulder_deficit_mm": max(shoulder),
        "maximum_wrist_deficit_mm": max(wrist_gate),
        "seam_at_zero": any(pair[0] == 0 for pair in arcs),
        "seam_at_two_pi": any(pair[1] == tau for pair in arcs),
        "scope": "Numerical display witness locations only.",
    }


def family_endpoints(families, representatives):
    """Recover the exact stopped spin intervals from each physical family kind."""
    unmatched = {q for q in representatives if not q[3] or not q[5]}
    j3_range, j5_range = STOPS[2], STOPS[4]
    for family in families:
        q = tuple(map(Q, family["representative_q_deg"]))
        if q not in unmatched:
            raise ValueError(
                "a free spin family duplicates or abandons its physical representative"
            )
        unmatched.remove(q)
        kind, degrees = family["kind"], family["free_deg"]
        if not q[3] and not q[5]:
            if kind != "both-straight" or degrees != {"J3": list(j3_range), "J5": list(j5_range)}:
                raise ValueError("both straight axes must preserve the two independent spins")
            for j3 in j3_range:
                for j5 in j5_range:
                    yield (*q[:2], j3, 0, j5, 0, q[6])
        elif not q[5]:
            if kind != "wrist-straight" or degrees != {"J5": list(j5_range)}:
                raise ValueError("a straight wrist must preserve its complete spin")
            for j5 in j5_range:
                yield (*q[:4], j5, 0, q[6])
        else:
            spin = family["coupled_deg"]["J5"]
            total = Q(spin["constant_deg"])
            lower = max(j3_range[0], total - j5_range[1])
            upper = min(j3_range[1], total - j5_range[0])
            if (
                kind != "elbow-straight"
                or set(degrees) != {"J3"}
                or spin["minus_joint"] != "J3"
                or max(
                    abs(lo - hi)
                    for lo, hi in zip(map(Q, degrees["J3"]), (lower, upper), strict=True)
                )
                > Q(1, 10**12)
                or abs(q[2] + q[4] - total) > Q(1, 10**12)
            ):
                raise ValueError(
                    "a straight elbow must preserve the complete coupled spin interval"
                )
            for j3 in (lower, upper):
                yield (*q[:2], j3, 0, total - j3, *q[5:])
    if unmatched:
        raise ValueError("a straight physical lift discards its free spin family")


def replay_pose(q, geometry):
    tip, d, tool, wrist, elbow = geometry
    if any(not lo <= x <= hi for x, (lo, hi) in zip(q, STOPS, strict=True)):
        raise ValueError("free-prefix pose is outside its closed travel")
    actual = screws.forward(tuple(map(float, q)), tool_mm=tool)
    errors = {
        "tip_mm": float(np.linalg.norm(actual.tip - tip)),
        "wrist_mm": float(np.linalg.norm(actual.wrist - wrist)),
        "heading_chord": float(np.linalg.norm(actual.direction - d)),
        "elbow_mm": float(np.linalg.norm(actual.elbow - elbow)),
    }
    if (
        not all(map(isfinite, errors.values()))
        or errors["heading_chord"] > 1e-10
        or max(errors[key] for key in ("tip_mm", "elbow_mm", "wrist_mm")) > 1e-8
    ):
        raise ValueError("independent screw FK rejects a free-prefix pose")
    return errors


def check_lifts(request, witness):
    tip, d, tool, wrist = numeric_geometry(request)
    advertised = np.asarray(witness["elbow_mm"], dtype=float)
    record = witness["lift"]
    if (
        advertised.shape != (3,)
        or not np.isfinite(advertised).all()
        or record["status"] != "YES"
        or not record["lifts"]
        or tuple(record["J7_free_deg"]) != STOPS[6]
    ):
        raise ValueError("free-prefix candidate lacks a complete checked lift")
    geometry = (tip, d, tool, wrist, advertised)
    rows = []
    groups = set()
    signed = set()
    for item in record["lifts"]:
        q = tuple(Q(v) for v in item["q_deg"])
        if len(q) != 7 or q in groups or q[0] != Q(witness["q1_deg"]):
            raise ValueError("free-prefix pose duplicate or changed prefix")
        groups.add(q)
        elbow_sign, wrist_sign = ((value > 0) - (value < 0) for value in (q[3], q[5]))
        if (item["signed_elbow"], item["signed_wrist"]) != (elbow_sign, wrist_sign):
            raise ValueError("free-prefix pose changes a signed bend index")
        signed.add((elbow_sign, wrist_sign))
        for roll in (q[6], *STOPS[6]):
            rows.append(replay_pose((*q[:6], roll), geometry))
    expected = regular_signed_lifts(float(witness["q1_deg"]), advertised, wrist, d)
    if expected is not None and signed != expected:
        raise ValueError(
            "free-prefix regular witness omits an admissible signed bend or adds a lift"
        )
    endpoints = [replay_pose(q, geometry) for q in family_endpoints(record["families"], groups)]
    rows.extend(endpoints)
    return {
        "probes": len(rows),
        "maximum_residuals": {key: max(row[key] for row in rows) for key in rows[0]},
        "signed_bend_modes": sorted([list(mode) for mode in signed]),
        "regular_signed_mode_count_checked": expected is not None,
        "family_endpoint_probes": len(endpoints),
    }


def check_result(request, result):
    if result["grade"] not in GRADES:
        raise ValueError("unrecognized free-prefix grade")
    proof = exact_minimum(request, record=result)
    if {proof["grade"], result["grade"]} == {"YES", "NO"}:
        raise ValueError(
            "declared heading grade contradicts the independent Cartesian extrema proof"
        )
    if bool(result["witnesses"]) != (result["grade"] == "YES"):
        raise ValueError("the decisive positive grade and the preserved lift ledger must agree")
    witnesses = [check_lifts(request, item) for item in result["witnesses"]]
    by_elbow = {}
    for item in result["witnesses"]:
        key = tuple(item["elbow_mm"])
        by_elbow.setdefault(key, []).append(item["q1_deg"])
    proximal = 0
    for elbow, found in by_elbow.items():
        possible = expected_prefix_pair(elbow)
        if possible is not None:
            if len(possible) != len(found) or any(
                abs(a - b) > 1e-9 for a, b in zip(sorted(possible), sorted(found), strict=True)
            ):
                raise ValueError("one elbow omits a legal proximal bearing or adds a false one")
            proximal += len(possible)
    advisory = arc_advisory(request, result["arcs_rad"])
    return {
        "independent": proof,
        "source_grade": result["grade"],
        "signed_witness_replay": witnesses,
        "proximal_bearings_checked": proximal,
        "arc_display_inspection": advisory,
        "advisory_circle_candidates_checked": inspect_candidates(request, result["candidates"]),
    }


def check_rows(rows):
    records = {}
    for row in rows:
        name = row["request_id"]
        if name in records:
            raise ValueError("duplicate free-prefix physical request in readback")
        records[name] = check_result(row["request"], row["result"])
    transitions = Counter(
        f"{row['source_grade']}/{row['independent']['grade']}" for row in records.values()
    )
    extrema = Counter(row["independent"]["extremum"] for row in records.values())
    return {
        "schema": SCHEMA,
        "requests": len(records),
        "source_to_independent": dict(transitions),
        "independent_extrema_used": dict(extrema),
        "rows": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    packet = records.unseal(records.read(args.source))
    if packet["stage"] != "06K.2" or packet["physical_id"] != model.physical_id():
        raise ValueError("independent checking requires the admitted free-prefix roster")
    shown = records.encoded(
        records.sealed(
            {**check_rows(packet["rows"]), "source_file_sha256": records.sha(args.source)}
        )
    )
    if args.action == "build":
        with args.output.open("xb") as stream:
            stream.write(shown)
    elif args.output.read_bytes() != shown:
        raise ValueError("independent free-prefix packet differs from its replay")
    print(
        f"{args.action}: {len(packet['rows'])} independently read direction requests.", flush=True
    )


if __name__ == "__main__":
    main()
