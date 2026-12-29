"""Signed physical references from one KUKA elbow and one prescribed direction."""

from fractions import Fraction as Q
from math import atan2, ceil, copysign, degrees, floor, hypot, isfinite

import numpy as np

from . import mdh, screws
from .model import LENGTHS_MM, NOMINAL_TOOL_MM, STOPS_DEG

POSITION_GATE_MM = 1e-8
DIRECTION_GATE = 1e-10
ANGLE_ROUNDOFF_DEG = 2e-10
CONTACTS = {"elbow-zero", "wrist-zero", "shoulder-contact", "elbow-contact", "wrist-contact"}


def _travel(stops):
    closed = tuple(tuple(map(float, values)) for values in stops)
    if len(closed) != 7 or any(len(v) != 2 for v in closed):
        raise ValueError("seven ordered closed stop pairs are required")
    if any(not baseline[0] <= low <= high <= baseline[1]
           for (low, high), baseline in zip(closed, STOPS_DEG, strict=True)):
        raise ValueError("custom travel may restrict the admitted signed intervals")
    return closed


def _vector(values):
    data = np.asarray(values, dtype=float)
    if data.shape != (3,) or not np.isfinite(data).all():
        raise ValueError("elbow, wrist and heading must be finite three-vectors")
    return data


def _cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def _bend(axis, destination, exact_vectors, *, straight, contact):
    """Read small bend angles by a cross product and atan2, including exact zero."""
    cross = np.cross(axis, destination)
    sine = hypot(*cross)
    cosine = float(axis @ destination)
    exact_zero = False
    if sine < 1e-8:
        upstream, downstream = exact_vectors()
        literal_cross = _cross(upstream, downstream)
        divisor = hypot(*map(float, upstream))*hypot(*map(float, downstream))
        exact_zero = not any(literal_cross)
        cross = np.asarray(literal_cross, dtype=float)/divisor
        sine = hypot(*cross)
        if sine == 0 and not exact_zero and not straight:
            return None, None
    angle = degrees(atan2(sine, cosine))
    if straight:
        if angle > ANGLE_ROUNDOFF_DEG:
            raise ValueError("declared zero bend disagrees with the physical vectors")
        return 0., np.zeros(3)
    if angle == 0 and not exact_zero:
        return None, None
    if contact is not None:
        if abs(angle-contact) > ANGLE_ROUNDOFF_DEG:
            raise ValueError("declared cone contact disagrees with the physical vectors")
        angle = float(contact)
    return angle, np.cross(cross, axis)


def _wrapped(angle, interval, notes, joint):
    """Enumerate periodic lifts in closed travel, with no stop allowance."""
    angle = Q(float(angle))
    low, high = map(Q, interval)
    first = ceil((low-angle)/360)
    last = floor((high-angle)/360)
    inside = [angle + 360*k for k in range(first, last+1)]
    if not inside:
        for end in (low, high):
            nearest = angle + 360*round((end-angle)/360)
            if abs(nearest-end) <= ANGLE_ROUNDOFF_DEG:
                notes.add(f"{joint} rounded near a closed stop")
    return inside


def _bearing(frame, transverse):
    x, y, _ = frame.T @ transverse
    return degrees(atan2(y, x))


def _center(interval):
    low, high = interval
    return min(max(0, low), high)


def _proof(q, stops, elbow, wrist, direction, tool_mm):
    pose = [float(v) if v else 0. for v in q]
    if any(not lo <= angle <= hi for angle, (lo, hi) in zip(pose, stops, strict=True)):
        return None
    check = screws.forward(pose, tool_mm=tool_mm)
    measures = {
        "position_error_mm":hypot(*(check.tip - (wrist+tool_mm*direction))),
        "direction_error":hypot(*(check.direction-direction)),
        "elbow_error_mm":hypot(*(check.elbow-elbow)),
        "wrist_error_mm":hypot(*(check.wrist-wrist)),
    }
    if (measures["direction_error"] > DIRECTION_GATE or any(
            measures[field] > POSITION_GATE_MM for field in ("position_error_mm", "elbow_error_mm", "wrist_error_mm"))):
        return None
    return {"q_deg":pose, **measures}


def lifts(q1_deg, elbow, wrist, direction, *, tool_mm=NOMINAL_TOOL_MM, stops_deg=STOPS_DEG, certified=()):
    """Find all signed angle branches and parametrize the zero-bend spin families.

    The three vectors use world shoulder XYZ. A numerical witness must have
    exact legal ordered joints and pass the independent space-screw FK.
    Certified contact names come from independently established equalities, not
    an angular tolerance. The remaining representation noise stays visible.
    """
    stops = _travel(stops_deg)
    marks = frozenset(certified)
    if not marks <= CONTACTS:
        raise ValueError("unrecognized certified physical equality")
    if not isfinite(q1_deg) or not isfinite(tool_mm) or tool_mm < 0:
        raise ValueError("grounded angle and coaxial tool must be finite")
    result = {"status":"NO", "lifts":[], "families":[],"J7_free_deg":list(stops[-1]),"unresolved":[]}
    if not stops[0][0] <= q1_deg <= stops[0][1]:
        return result

    E, W, d = map(_vector, (elbow, wrist, direction))
    local = mdh.rotation_z(q1_deg)
    a, b = LENGTHS_MM
    e, f = E/a, (W-E)/b
    if (abs(hypot(*E)-a) > POSITION_GATE_MM or abs(hypot(*(W-E))-b) > POSITION_GATE_MM
            or abs(E @ local[:,1]) > POSITION_GATE_MM or abs(hypot(*d)-1) > DIRECTION_GATE):
        return {**result, "status":"OPEN", "unresolved":["wrist/elbow data failed the rigid chart readback"]}

    def raw_forearm():
        return tuple(Q(w)-Q(x) for w, x in zip(wrist, elbow, strict=True))

    beta, f_side = _bend(e, f, lambda: (tuple(map(Q, elbow)), raw_forearm()),
                         straight="elbow-zero" in marks, contact=120 if "elbow-contact" in marks else None)
    gamma, d_side = _bend(f, d, lambda: (raw_forearm(), tuple(map(Q, direction))),
                          straight="wrist-zero" in marks, contact=130 if "wrist-contact" in marks else None)
    if beta is None or gamma is None:
        return {**result, "status":"OPEN", "unresolved":["nonzero bend below numerical resolution"]}

    shoulder = degrees(atan2(float(-E @ local[:,0]), float(E[2])))
    if "shoulder-contact" in marks:
        if abs(abs(shoulder)-120) > ANGLE_ROUNDOFF_DEG:
            raise ValueError("declared shoulder contact disagrees with the physical elbow")
        shoulder = copysign(120, shoulder)

    notes = set()
    roll = _center(stops[6])
    lifts_out, family_out = result["lifts"], result["families"]

    def emit(q2, q3, q4, q5, q6, elbow_sign, wrist_sign, family=None):
        pose = _proof((q1_deg,q2,q3,q4,q5,q6,roll), stops,E,W,d,tool_mm)
        if pose is None:
            notes.add("an enumerated signed lift failed independent FK or stop readback")
            return
        lifts_out.append({**pose, "signed_elbow":elbow_sign, "signed_wrist":wrist_sign})
        if family:
            family_out.append({**family,"representative_q_deg":pose["q_deg"]})

    for q2 in _wrapped(shoulder, stops[1], notes, "J2"):
        b3 = local @ mdh.rotation_y(-float(q2))
        if beta == 0:
            if not stops[3][0] <= 0 <= stops[3][1]:
                continue
            if gamma == 0:
                if stops[5][0] <= 0 <= stops[5][1]:
                    emit(q2, _center(stops[2]), 0, _center(stops[4]), 0, 0, 0,
                         {"kind":"both-straight","free_deg":{"J3":list(stops[2]),"J5":list(stops[4])}})
                continue
            # B5 = B3 Rz(q3) in the straight elbow family. For each signed
            # wrist bend, q3+q5 has one wrapped value. Keep its full interval.
            phi = _bearing(b3, d_side)
            low3, high3 = map(Q, stops[2])
            low5, high5 = map(Q, stops[4])
            for ws in (-1,1):
                for q6 in _wrapped(ws*gamma, stops[5], notes, "J6"):
                    for total in _wrapped(phi+(180 if ws > 0 else 0),
                                          (low3+low5, high3+high5), notes, "J3+J5"):
                        q3_bounds = (max(low3,total-high5), min(high3,total-low5))
                        q3 = sum(q3_bounds)/2
                        emit(q2,q3,0,total-q3,q6,0,ws,
                             {"kind":"elbow-straight","free_deg":{"J3":list(map(float,q3_bounds))},
                              "coupled_deg":{"J5":{"minus_joint":"J3","constant_deg":float(total)}}})
            continue

        phi = _bearing(b3, f_side)
        for es in (-1,1):
            for q4 in _wrapped(es*beta, stops[3], notes, "J4"):
                for q3 in _wrapped(phi+(180 if es < 0 else 0), stops[2], notes, "J3"):
                    b5 = b3 @ mdh.rotation_z(float(q3)) @ mdh.rotation_y(float(q4))
                    if gamma == 0:
                        if stops[5][0] <= 0 <= stops[5][1]:
                            emit(q2,q3,q4,_center(stops[4]),0,es,0,
                                 {"kind":"wrist-straight","free_deg":{"J5":list(stops[4])}})
                        continue
                    psi = _bearing(b5, d_side)
                    for ws in (-1,1):
                        for q6 in _wrapped(ws*gamma, stops[5], notes, "J6"):
                            for q5 in _wrapped(psi+(180 if ws > 0 else 0), stops[4], notes, "J5"):
                                emit(q2,q3,q4,q5,q6,es,ws)

    result["unresolved"] = sorted(notes)
    result["status"] = "YES" if lifts_out else "OPEN" if notes else "NO"
    return result
