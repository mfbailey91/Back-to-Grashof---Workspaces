#!/usr/bin/env python3
"""Independent fixed-prefix analytical and screw-FK readback for KUKA."""

import argparse
from dataclasses import dataclass
from fractions import Fraction as Q
from math import cos, isfinite, radians, sin
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families import b_atlas
from grashof_workspace.pointing_families.lwr06k import model, screws
from grashof_workspace.pointing_families.uru_02f._predicate_math import (
    Interval,
    root,
    sqrt_bounds,
    trig,
)
from grashof_workspace.pointing_families.uru_02g2 import records

SCHEMA = "pointing.06k1.independent-readback.v1"
A, B = 400, 390
FLOOR2, CEILING2 = A*A+B*B-A*B, (A+B)**2
STOPS = tuple((-q, q) for q in (170, 120, 170, 120, 170, 130, 170))
WRIST_COS = trig(Q(130), True)[0]


def sign(q):
    return (q > 0)-(q < 0)


@dataclass(frozen=True)
class Field:
    """A quadratic radical with exact signs across the requested heading norm."""

    constant: Q
    multiplier: Q
    radicand: Q

    def add(self, other):
        return Field(self.constant+other.constant, self.multiplier+other.multiplier, self.radicand)

    def sub(self, other):
        return self.add(other.scale(-1))

    def mul(self, other):
        a, b, r = self.constant, self.multiplier, self.radicand
        c, d = other.constant, other.multiplier
        return Field(a*c+b*d*r, a*d+b*c, r)

    def scale(self, k):
        return Field(self.constant*k, self.multiplier*k, self.radicand)

    def sign(self):
        x, y = sign(self.constant), sign(self.multiplier)
        if not self.radicand:
            return x
        if not x or not y or x == y:
            return x or y
        return x*sign(self.constant**2-self.multiplier**2*self.radicand)

    def interval(self):
        return Interval.point(self.constant)+sqrt_bounds(self.radicand).scale(self.multiplier)


def nested_sign(first, second, radicand):
    """Exact sign of first + second*sqrt(radicand) inside the common base field."""
    x, y = first.sign(), second.sign()
    if not y or not radicand.sign():
        return x
    if not x or x == y:
        return y
    order = first.mul(first).sub(second.mul(second).mul(radicand)).sign()
    return x*order


def tupleq(values):
    result = tuple(Q(str(value)) for value in values)
    if len(result) != 3:
        raise ValueError("request vectors must have three coordinates")
    return result


def divide_positive(x, y):
    if y.lo <= 0:
        raise ValueError("no positive division guard in independent bound")
    return x*Interval(1/y.hi, 1/y.lo)


def sum_field(values, zero):
    total = zero
    for value in values:
        total = total.add(value)
    return total


def field_enclosure(field, values):
    lo, hi = map(Q, values)
    if lo > hi or field.sub(Field(lo, Q(0), field.radicand)).sign() < 0 or (
        field.sub(Field(hi, Q(0), field.radicand)).sign() > 0
    ):
        raise ValueError("reported enclosure excludes an independent exact geometric value")


def nested_enclosure(first, second, radicand, denominator, values, subtraction=None):
    lo, hi = map(Q, values)
    if subtraction is not None:
        lo, hi = lo+subtraction.hi, hi+subtraction.lo
    if lo > hi or nested_sign(first.sub(denominator.scale(lo)), second, radicand) < 0 or (
        nested_sign(first.sub(denominator.scale(hi)), second, radicand) > 0
    ):
        raise ValueError("reported branch bounds exclude the independent exact residual")


def exact_oracle(request, *, claimed=None):
    """Derive all geometric elbow branches independently in grounded XYZ."""
    p, raw = tupleq(request["tip_mm"]), tupleq(request["direction"])
    tool, prefix = Q(str(request["tool_mm"])), Q(str(request["q1_deg"]))
    norm2 = sum(v*v for v in raw)
    if norm2 == 0 or not STOPS[0][0] <= prefix <= STOPS[0][1] or tool < 0:
        raise ValueError("nonzero heading, exact admissible J1 and nonnegative inline tool required")
    zero = Field(Q(0), Q(0), norm2)
    one = Field(Q(1), Q(0), norm2)
    d = tuple(Field(Q(0), v/norm2, norm2) for v in raw)
    w = tuple(one.scale(x).sub(y.scale(tool)) for x, y in zip(p, d, strict=True))
    w2 = sum_field((x.mul(x) for x in w), zero)
    x, _, z = w
    r2 = x.mul(x).add(z.mul(z))
    k = w2.add(one.scale(A*A-B*B)).scale(Q(1,2))
    discr = r2.scale(A*A).sub(k.mul(k))
    recorded = {}
    if claimed is not None:
        for field, key in ((r2,"projection_squared_mm2"), (w2,"wrist_squared_mm2"),
                           (discr,"circle_discriminant_mm4")):
            field_enclosure(field, claimed["proof"][key])
        recorded = {branch["sign"]:branch for branch in claimed["branches"]}
        if len(recorded) != len(claimed["branches"]):
            raise ValueError("repeated signed elbow branch")
    if w2.sub(one.scale(FLOOR2)).sign() < 0:
        return {"grade": "NO", "reason": "elbow-floor", "branches": []}
    if not r2.sign():
        if k.sign() <= 0:
            raise ValueError("independent a>b axial emptiness proof violated")
        return {"grade": "NO", "reason": "axial-empty", "branches": []}
    if discr.sign() < 0:
        return {"grade": "NO", "reason": "elbow-circle-empty", "branches": []}
    root_disc = root(discr.interval()) if discr.sign() else Interval.point(0)
    r2_bound = r2.interval()
    if r2_bound.lo <= 0:
        return {"grade": "OPEN", "reason": "local plane projection denominator isolation", "branches": []}
    branches = []
    for side in ((0,) if discr.sign() == 0 else (-1, 1)):
        first = (k.mul(x), zero, k.mul(z))
        second = (z.scale(-side), zero, x.scale(side))
        elbow = tuple(divide_positive(v.interval()+u.interval()*root_disc, r2_bound)
                      for v,u in zip(first,second,strict=True))
        shoulder_numerator = first[2].add(r2.scale(Q(A,2)))
        shoulder_sign = nested_sign(shoulder_numerator, second[2], discr)
        primal = r2.mul(sum_field((v.mul(u) for v,u in zip(w,d,strict=True)), zero))
        primary = primal.sub(sum_field((v.mul(u) for v,u in zip(first,d,strict=True)), zero))
        secondary = sum_field((v.mul(u) for v,u in zip(second,d,strict=True)), zero).scale(-1)
        wrist = divide_positive(primary.interval()+secondary.interval()*root_disc, r2_bound.scale(B))-WRIST_COS
        wrist_grade = "YES" if wrist.lo >= 0 else "NO" if wrist.hi < 0 else "OPEN"
        grade = "NO" if shoulder_sign < 0 else wrist_grade
        if side in recorded:
            submitted = recorded[side]["proof"]
            nested_enclosure(shoulder_numerator, second[2], discr, r2, submitted["shoulder_mm"])
            nested_enclosure(primary, secondary, discr, r2.scale(B), submitted["wrist_cosine"], WRIST_COS)
        branches.append({
            "sign": side, "grade": grade, "elbow_mm": [band.json() for band in elbow],
            "shoulder_sign": shoulder_sign, "wrist_cone_residual": wrist.json(),
            "zero_elbow_bend": not w2.sub(one.scale(CEILING2)).sign(),
            "elbow_stop_contact": not w2.sub(one.scale(FLOOR2)).sign(),
            "zero_wrist_bend": not nested_sign(primary.sub(r2.scale(B)), secondary, discr),
        })
    grades = {row["grade"] for row in branches}
    grade = next(status for status in ("YES","OPEN","NO") if status in grades)
    return {"grade": grade, "reason": "regular-or-tangent", "branches": branches}


def ideal_grounded_point(p, tool_mm):
    """Exact all-heading ideal torus grade for the calibrated a>b chain."""
    x, y, z = tupleq(p)
    tool = Q(str(tool_mm))
    if tool < 0:
        raise ValueError("an inline positive-axis offset has nonnegative length")
    if tool > B:
        return "NO"
    radial2 = x*x+z*z
    limit = (B-tool)**2
    return "YES" if Field(radial2+A*A+y*y-limit, Q(-2*A), radial2).sign() <= 0 else "NO"


def ideal_wrist(w):
    """Exact general RUU meridional circle-distance test for this orientation."""
    x, y, z = tupleq(w)
    radial2 = x*x + z*z
    common = radial2+A*A+y*y-B*B
    return "YES" if Field(common, Q(-2*A), radial2).sign() <= 0 <= Field(common, Q(2*A), radial2).sign() else "NO"


def compare_ideal_ruu():
    """Check the existing RUU atlas after a proper coordinate rotation."""
    controls = []
    for c in (0,40,60,61,118,390,391):
        radius = max(0,B-c)
        points = ((A,0,0),(A,0,radius),(A,1,radius),(A+radius,0,0),
                  (A+Q(radius,2),Q(radius,2),0),(0,0,0),(c,0,0),(0,c,0),(A,Q("1/4"),0))
        for p in points:
            x,y,z=p
            local = (float(x),float(z),float(-y))
            control = b_atlas.classify((A,B,c),local)
            ours = ideal_grounded_point(p,c)
            if (ours=="YES") != (control.kind=="FULL"):
                raise ValueError("grounded ideal torus disagrees with rotated RUU control")
            controls.append({"tool_mm":c,"tip_mm":list(map(str,p)),
                             "rotated_ruu_tip_mm":list(map(str,(x,z,-y))),
                             "independent_grade":ours,"ruu_atlas_grade":control.kind,
                             "ruu_stratum":control.branch,"contacts":list(control.generators)})
    return {"cases":controls,
            "invariant_meridional_coordinates":"(sqrt(x²+z²), y) maps to (sqrt(X²+Y²), -Z) in the Family B chart.",
            "torus_coefficients":[{
                "tool_mm":c,"tube_radius_mm":B-c,"surface_area_over_pi_squared_mm2":4*A*(B-c),
                "volume_over_pi_squared_mm3":2*A*(B-c)**2,
                "dimension":1 if c==B else 3,
            } for c in (0,40,60,61,118,390)]}


def _stopped_lift(q_deg, request, branch):
    q = tuple(Q(value) for value in q_deg)
    q1 = Q(str(request["q1_deg"]))
    if (len(q) != 7 or not STOPS[0][0] <= q1 <= STOPS[0][1] or q[0] != Q(float(q1))
            or any(not lo <= v <= hi for v,(lo,hi) in zip(q,STOPS,strict=True))):
        raise ValueError("readback pose changes fixed J1 or violates a literal closed stop")
    raw = tupleq(request["direction"])
    norm2 = sum(v*v for v in raw)
    unit = [Field(Q(0), v/norm2, norm2).interval() for v in raw]
    q1_rad = radians(float(q1))
    c, s = cos(q1_rad), sin(q1_rad)
    ground_to_shoulder = np.array(((c,-s,0),(s,c,0),(0,0,1)))
    target = ground_to_shoulder@np.asarray(tupleq(request["tip_mm"]), dtype=float)
    heading = ground_to_shoulder@np.array([float((v.lo+v.hi)/2) for v in unit])
    expected_elbow = np.array([float((Q(lo)+Q(hi))/2) for lo, hi in branch["elbow_mm"]])
    model = screws.forward(tuple(map(float,q)), tool_mm=float(Q(str(request["tool_mm"]))))
    residuals = {"tip_mm":float(np.linalg.norm(model.tip-target)),
                 "heading_chord":float(np.linalg.norm(model.direction-heading)),
                 "elbow_mm":float(np.linalg.norm(model.elbow-ground_to_shoulder@expected_elbow))}
    if (not all(map(isfinite,residuals.values())) or max(residuals["tip_mm"],residuals["elbow_mm"])>1e-8
            or residuals["heading_chord"]>1e-10):
        raise ValueError("independent signed screw FK rejects the advertised branch lift")
    if branch["zero_elbow_bend"] and q[3] != 0:
        raise ValueError("exact zero elbow bend was replaced by adjustable angular slack")
    if branch["zero_wrist_bend"] and q[5] != 0:
        raise ValueError("exact zero wrist bend was replaced by adjustable angular slack")
    if branch["shoulder_sign"] == 0 and abs(q[1]) != 120:
        raise ValueError("the exact shoulder stop contact changed")
    if branch["elbow_stop_contact"] and abs(q[3]) != 120:
        raise ValueError("the exact elbow stop contact changed")
    return residuals


def check_families(lift, request, branch):
    expected = ("both-straight" if branch["zero_elbow_bend"] and branch["zero_wrist_bend"] else
                "elbow-straight" if branch["zero_elbow_bend"] else "wrist-straight" if branch["zero_wrist_bend"] else None)
    table = {tuple(entry["q_deg"]) for entry in lift["lifts"]}
    if (expected is not None and not lift["families"]) or (expected is None and lift["families"]):
        raise ValueError("zero-bend free family is missing or claimed on a regular branch")
    checked = 0
    for family in lift["families"]:
        q = tuple(family["representative_q_deg"])
        if (q not in table or family["kind"] != expected
                or any(not STOPS[int(joint[1:])-1][0] <= lo <= hi <= STOPS[int(joint[1:])-1][1]
                       for joint, (lo,hi) in family["free_deg"].items())):
            raise ValueError("a free family is detached from its checked physical representative")
        if expected == "both-straight":
            if family["free_deg"] != {"J3":[-170,170], "J5":[-170,170]}:
                raise ValueError("straight elbow and wrist lose their independent spins")
            for j3,j5 in ((-170,-170),(-170,170),(170,-170),(170,170)):
                _stopped_lift((q[0],q[1],j3,0,j5,0,q[6]), request, branch)
                checked += 1
        elif expected == "wrist-straight":
            if family["free_deg"] != {"J5":[-170,170]}:
                raise ValueError("straight wrist loses its independent spin")
            for j5 in (-170,170):
                _stopped_lift((*q[:4],j5,0,q[6]), request, branch)
                checked += 1
        else:
            lo,hi = family["free_deg"]["J3"]
            coupled = family["coupled_deg"]["J5"]
            total = coupled["constant_deg"]
            if (set(family["free_deg"]) != {"J3"} or coupled["minus_joint"] != "J3"
                    or abs(lo-max(-170,total-170))>1e-12 or abs(hi-min(170,total+170))>1e-12
                    or abs(q[2]+q[4]-total)>1e-12):
                raise ValueError("straight elbow loses the coupled closed J3/J5 interval")
            for j3 in ((lo+3*hi)/4, (3*lo+hi)/4):
                _stopped_lift((q[0],q[1],j3,0,total-j3,q[5],q[6]), request, branch)
                checked += 1
    return checked


def check_result(request, result):
    grades = {"YES","NO","OPEN"}
    if result["grade"] not in grades or any(
        row["grade"] not in grades or type(row["sign"]) is not int or row["sign"] not in (-1,0,1)
        for row in result["branches"]
    ):
        raise ValueError("unexpected elbow grade or sign in physical readback packet")
    oracle = exact_oracle(request, claimed=result)
    if {oracle["grade"], result["grade"]} == {"YES","NO"}:
        raise ValueError("published heading grade contradicts independent analytical readback")
    actual = {branch["sign"]:branch for branch in result["branches"]}
    expected = {branch["sign"]:branch for branch in oracle["branches"]}
    if (actual.keys() - expected.keys() or (result["grade"] != "OPEN" and actual.keys() != expected.keys())):
        raise ValueError("published elbow alternative cardinality differs from its exact physical intersection")
    if result["grade"] == "YES" and not any(row["grade"] == "YES" for row in actual.values()):
        raise ValueError("decisive heading lacks a verified approved elbow")
    if result["grade"] == "NO" and any(row["grade"] != "NO" for row in actual.values()):
        raise ValueError("exclusion discarded an undecided elbow")
    numerical = []
    free_budget = 0
    for side, observed in actual.items():
        true = expected[side]
        elbow = [float((Q(lo)+Q(hi))/2) for lo,hi in true["elbow_mm"]]
        approximate = observed["elbow_local_mm"]
        if len(approximate) != 3 or not all(map(isfinite,approximate)) or np.linalg.norm(
            np.asarray(approximate)-elbow
        ) > 1e-8:
            raise ValueError("published elbow does not match the signed Cartesian candidate")
        if {true["grade"], observed["grade"]} == {"YES","NO"}:
            raise ValueError("published signed elbow contradicts independent branch inequalities")
        lift = observed["lift"]
        if observed["grade"] == "YES":
            if (not lift or lift["status"] != "YES" or not lift["lifts"]
                    or tuple(lift["J7_free_deg"]) != STOPS[6]):
                raise ValueError("decisive elbow lacks a source lift or full invisible J7 interval")
            if any(Q(observed["proof"][key][0]) < 0 for key in ("shoulder_mm","wrist_cosine")):
                raise ValueError("decisive elbow overstates its bound on a closed physical stop")
            poses = set()
            for item in lift["lifts"]:
                q = tuple(item["q_deg"])
                if q in poses or item["signed_elbow"] != sign(q[3]) or item["signed_wrist"] != sign(q[5]):
                    raise ValueError("repeated lift or incorrect physical motor sign")
                poses.add(q)
                numerical.append(_stopped_lift(q, request, true))
                for roll in STOPS[6]:
                    numerical.append(_stopped_lift((*q[:6],roll), request, true))
            free_budget += check_families(lift,request,true)
        elif observed["grade"] == "NO":
            if all(Q(observed["proof"][key][1]) >= 0 for key in ("shoulder_mm","wrist_cosine")):
                raise ValueError("reported elbow exclusion has no strict stop obstruction")
        elif lift is not None and lift["lifts"]:
            raise ValueError("claimed unresolved branch has hidden accepted witnesses")
    return {"source_grade":result["grade"],"independent":oracle,"fk_probes":len(numerical),
            "free_family_probes":free_budget,
            "maximum_fk_residuals":{key:max((r[key] for r in numerical),default=None)
                                    for key in ("tip_mm","heading_chord","elbow_mm")}}


def check_rows(rows):
    reports = {}
    counts = {}
    improved = []
    for row in rows:
        key = row["request_id"]
        if key in reports:
            raise ValueError("the directional roster repeats a request identity")
        checked = check_result(row["request"],row["result"])
        reports[key] = checked
        level = (checked["source_grade"],checked["independent"]["grade"])
        counts["/".join(level)] = counts.get("/".join(level),0)+1
        if level[0] == "OPEN" and level[1] != "OPEN":
            improved.append(key)
    return {"schema":SCHEMA,"rows_checked":len(reports),"source_to_independent":counts,
            "independently_improved_grade":improved,"rows":reports}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("action",choices=("build","verify"))
    args = parser.parse_args()
    packet = records.unseal(records.read(args.source))
    if (packet["schema"] != "pointing.06k1.grounded.v1" or packet["stage"] != "06K.1"
            or packet["physical_id"] != model.physical_id()):
        raise ValueError("readback requires the sealed grounded stage roster")
    encoded = records.encoded(records.sealed({**check_rows(packet["rows"]), "ideal_ruu_controls":compare_ideal_ruu(),
                                               "grounded_source_file_sha256":records.sha(args.source)}))
    if args.action == "build":
        with args.output.open("xb") as stream:
            stream.write(encoded)
    elif args.output.read_bytes() != encoded:
        raise ValueError("independent grounded readback has changed")
    print(f"{args.action} checked {len(packet['rows'])} signed grounded requests.", flush=True)


if __name__ == "__main__":
    main()
