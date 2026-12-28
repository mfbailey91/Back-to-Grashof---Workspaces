#!/usr/bin/env python3
"""An algebraic W5 oracle outside candidate code, plus checked FK comparisons."""
from __future__ import annotations

import argparse
import json
import math
from fractions import Fraction as Q
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, sqrt_bounds, trig
from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f1.strict_math import (
    ExactStops,
    direction_member,
    named_member,
)
from grashof_workspace.pointing_families.uru_02f1.verify import rotation_product, verify_pose

EXPECTED = {
    "W5-positive-15": ["YES", "NO", "YES", "YES"],
    "W5-negative-15": ["YES", "YES", "NO", "YES"],
    "W5-union-15": ["YES", "YES", "YES", "YES"],
    "W5-union-14": ["YES", "YES", "YES", "NO"],
}

RAYS = ("positive-x", "d-plus", "d-minus", "near-tangent")


def compare(q, domain, ray):
    return direction_member(ray, domain, ExactStops.read(q).angle_degrees)


def square_dot(u, v):
    # Coordinates are (u_x, coefficient of sqrt(55) in u_z).
    return u[0]*v[0]+55*u[1]*v[1]


def cross_y(u, v):
    return u[1]*v[0]-u[0]*v[1]


def wrapped(q, radical_sign, exact_ray):
    """Enumerate the two planar geometries explicitly, in Q(sqrt(55))."""
    assert q.query.exact_lengths == (1, 1, Q(1,4)) and q.query.exact_target == (1,0,0)
    assert exact_ray["squares"] == ["-9/64","0",str(radical_sign*Q(55,64))]
    stops = ExactStops.read(q)
    assert stops.angle_degrees
    yi, si, ei, wi, pi = stops.source
    assert named_member(0, yi, True) is True and named_member(180, yi, True) is False
    root = sqrt_bounds(Q(55))
    d = (Q(-3,8), Q(radical_sign,8))
    assert square_dot(d,d) == 1
    u, v = (Q(23,32),Q(3*radical_sign,32)), (Q(3,8),Q(-radical_sign,8))
    w = tuple(a+b for a,b in zip(u,v,strict=True))
    assert w == tuple(p-Q(1,4)*dn for p,dn in zip((1,0),d,strict=True))
    assert square_dot(u,u) == square_dot(v,v) == 1
    assert w[0] > 0 and square_dot(u,v) == Q(-3,8)

    reports = []
    for a,b in ((u,v), (v,u)):
        shoulder = compare(q,si,(Interval.point(a[0]),root.scale(-a[1])))
        signed = cross_y(a,b)
        elbow = compare(q,ei,(Interval.point(square_dot(a,b)),root.scale(signed)))
        assert shoulder is True and elbow in (True,False)
        local_x, local_z = square_dot(b,d), -cross_y(b,d)
        if local_x < 0:
            assert (local_x,local_z) == (-1,0)
            assert named_member(180, wi, True) is False and named_member(180, pi, True) is False
            principal = {"failed_joint":"q4","angle_degrees":180}
            reversed_wrist = {"failed_joint":"q5","angle_degrees":180}
            wrist = False
        else:
            assert (local_x,local_z) == (Q(3,8), Q(radical_sign,8))
            assert named_member(0,wi,True) is True
            assert compare(q,pi,(Interval.point(local_x),root.scale(-local_z))) is True
            principal = {"passes":True}
            reversed_wrist = {"failed_joint":"q4","angle_degrees":180}
            assert named_member(180,wi,True) is False
            wrist = True
        reports.append({"elbow_sign":1 if signed > 0 else -1,"admitted_elbow":elbow,
                        "upper":list(map(str,a)),"forearm":list(map(str,b)),
                        "local_direction":list(map(str,(local_x,local_z))),
                        "principal_wrist":principal,"reversed_wrist":reversed_wrist,
                        "admitted":wrist and elbow})
    return {"radicand":55,"target":list(q.query.target),"wrist_center":list(map(str,w)),
            "arithmetic_model":"rational x and rational coefficient times sqrt(55) on z",
            "opposing_bearing_admitted":False,"branches":reports,
            "status":"YES" if any(r["admitted"] for r in reports) else "NO"}


def unequal_counterexample(q):
    # At w=(101/100,0,0) no other yaw lift is available. The same -X ray
    # points near the reverse forearm direction on both signed branches.
    a,b,c=q.query.exact_lengths
    assert (a,b,c)==(Q(1,10),Q(1),Q(1,100))
    assert q.query.exact_target==(1,0,0)
    source = ExactStops.read(q).source
    assert named_member(0,source[0],True) is True and named_member(180,source[0],True) is False
    assert source[4] == ((Q(-165),Q(165)),)
    assert named_member(180,source[3],True) is False
    r=1+c
    dot=(r*r+b*b-a*a)/(2*b*r)
    assert dot>0 and 1-dot*dot < trig(Q(15),True)[1].lo**2
    return {"incoming_direction":[-1,0,0],"forearm_axis_cosine":str(dot),
            "forearm_sine_squared":str(1-dot*dot),"both_wrist_forms_excluded":True}


def vector(ray):
    if type(ray) is list:
        pieces = [float(Q(v)) for v in ray]
        magnitude = math.hypot(*pieces)
        return tuple(t/magnitude for t in pieces)
    return tuple(math.copysign(math.sqrt(abs(float(Q(part)))),float(Q(part))) for part in ray["squares"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
    from grashof_workspace.pointing_families.uru_02f3.families import (
        cache_counts,
        family_certificate,
        verify_family,
    )

    bank=json.loads(args.inputs.read_bytes())
    output = {}
    for name, grades in EXPECTED.items():
        q=physical_input(bank["requests"][name])
        results={}
        for label, grade in zip(RAYS,grades,strict=True):
            ray=bank["rays"][label]
            record=heading(q,ray)
            assert record["status"] == record["strict_status"] == grade, (name,label,record["status"])
            assert verify_heading(q,ray,record)
            independently_checked_poses = 0
            rows = ([record["witness"]] if record.get("witness") else []) + list(record.get("alternatives", ()))
            if grade=="YES":
                assert rows, (name,label,"missing display pose")
            else:
                assert not rows, (name,label,"unchecked pose accompanies exclusion")
            for row in rows:
                verify_pose(q,row)
                p,d = rotation_product(q.query.lengths,tuple(row["source"]))
                assert math.dist(p,q.query.target)/max(q.query.lengths)<=1e-10
                assert math.dist(d,vector(ray))<=1e-10
                independently_checked_poses += 1
            explicit=wrapped(q,1 if label=="d-plus" else -1,ray) if label in ("d-plus","d-minus") else None
            if explicit:
                assert explicit["status"] == grade
            results[label]={"candidate":record,"explicit_quadratic_field":explicit,
                            "independently_checked_pose_count":independently_checked_poses}
        proof=family_certificate(q)
        assert bool(proof)==(name=="W5-union-15")
        if proof:
            assert verify_family(q,proof)
        output[name] = {"directions":results,"family_proof":proof}
    unequal=physical_input(bank["requests"]["unequal-overlapping-caps"])
    record=heading(unequal,bank["rays"]["negative-x"])
    assert record["strict_status"] == "NO" and verify_heading(unequal,bank["rays"]["negative-x"],record)
    positive=physical_input(bank["requests"]["unequal-family"])
    family=family_certificate(positive)
    assert family and verify_family(positive,family)
    with args.output.open("xb") as stream:
        stream.write(encoded({"status":"PASS","directions":output,"unequal":{"candidate":record,
            "separate_exclusion":unequal_counterexample(unequal),"positive_family_proof":family},
            "cache_counts":cache_counts()}))
    print("PASS: 16 W5 ray decisions, two independent reflected reversal oracles, and two unequal-link family checks")


if __name__ == "__main__":
    main()
