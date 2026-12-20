#!/usr/bin/env python3
"""Generate and independently reopen the long-elbow profile-existence experiment."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction as Q
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I, trig
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import sqrt_interval
from grashof_workspace.pointing_families.uru_02f5a import axial, boundary, independent
from grashof_workspace.pointing_families.uru_02f5a.geometry import seal
from grashof_workspace.pointing_families.uru_02f5b import long_band, long_band_verify
from uru_02f5a_theorems import readback as readback_parent


CONTROL_RAYS = ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1),(1,2,3))
SCHEMA = "uru.02f5b.long-band-experiment.v1"


def load(path):
    return json.loads(path.read_bytes())


def index(rows, key):
    parsed = {r[key]:r for r in rows}
    if len(parsed)!=len(rows):
        raise ValueError(f"duplicate physical {key}")
    return parsed


def inputs(root):
    cells = index(load(root/"inherited"/"cells.json"), "id")
    profiles = index(load(root/"long_band_profiles.json"), "id")
    cuts = index(load(root/"long_band_cuts.json"), "cell")
    history = index(load(root/"inherited"/"slices.json"), "id")
    for row in profiles.values():
        if row.keys() != {"id","abc","stops"}:
            raise ValueError("unauthorized profile field")
    for key, row in cuts.items():
        box = cells[key]
        low, high = map(Q, box["finger"])
        expected = [str(low+(high-low)*i/32) for i in range(33)]
        if row.keys()!={"cell","fingers"} or row["fingers"]!=expected:
            raise ValueError(f"wrong physical finger roster for {key}")
    return cells, profiles, cuts, history


def get_raw(row, point=(0,0,0)):
    return {"abc":row["abc"],"stops":row["stops"],"p":list(point)}


def _radii_175(a,b):
    M = sqrt_interval(I.point(a*a+b*b-a*b))
    m = sqrt_interval(I.point(a*a+b*b) + trig(Q(175),True)[0].scale(2*a*b))
    return M,m


def audit_outside(raw):
    a,b,c = map(Q,raw["abc"])
    outer,inner = _radii_175(a,b)
    z = trig(Q(raw["stops"][0][1]),True)[1]
    return {"yaw_unsquared":((outer-I.point(c))*z-I.point(c)).json(),
            "shell_unsquared":(outer-inner-I.point(2*c)).json()}


def near_symbolic_tip(raw):
    a,b,c = map(Q,raw["abc"])
    outer,_ = _radii_175(a,b)
    # An exact rational interior diagnostic, separate from the symbolic witness.
    return (str(outer.lo - c - (a+b)/2**22),"0","0")


def endpoint_checks(raw,target):
    a,b,c = map(Q,raw["abc"])
    s = Q(target[0])-c
    # The +X direction gives s=r-c. Keep the literal endpoint check separate
    # from the interval theorem and from the measured FK readbacks.
    lower = I.point(a*a+b*b) + trig(Q(171),True)[0].scale(2*a*b) - I.point(s*s)
    offset = (I.point(s*s+b*b-a*a)).scale(1/(2*b*s))
    cap = trig(Q(15),True)[0].square()
    gap = I.point(min(abs(offset.lo),abs(offset.hi))) - cap if 0 not in offset else -cap
    return {"elbow_beyond_171_degrees_squared_margin":lower.json(),
            "older_absolute_cosine_test_inconclusive":gap.lo>0}


def historical_boxes(cells, history):
    for label,row in history.items():
        c = Q(row["finger"])
        matches = [key for key,cell in cells.items() if (cell["total"]==row["total"]
                   and cell["share"]==row["share"] and cell["stops"]==row["stops"]
                   and Q(cell["finger"][0])<=c<=Q(cell["finger"][1]))]
        if len(matches)!=1:
            raise ValueError(f"historical fixed-finger control {label} does not bind a unique cell")
        yield label,matches[0],str(c)


def solve(root):
    cells,profiles,cuts,history = inputs(root)
    receipts = {}
    for key, row in profiles.items():
        raw = get_raw(row)
        q = physical_input(raw)
        proposed = long_band.profile(q)
        detail = None
        if proposed and proposed["status"]=="NONEMPTY":
            target = near_symbolic_tip(raw)
            point = physical_input(get_raw(row,target))
            detail = {"target":list(target),"endpoint":endpoint_checks(raw,target),
                      "signed_headings":[heading(point,ray) for ray in CONTROL_RAYS]}
        receipts[key] = {"profile":proposed,"scalar_tests":audit_outside(raw),"inspection":detail}
    computed = {key:[long_band.cut(cells[key], f) for f in row["fingers"]]
                for key,row in cuts.items()}
    benchmark = {label:boundary.cut(cells[key], finger)
                 for label,key,finger in historical_boxes(cells,history)}
    return seal({"schema":SCHEMA,"inputs":digest([cells,profiles,cuts,history]),
                 "profiles":receipts,"cuts":computed,"historical_benchmarks":benchmark})


def corner_raw(cell,t,c):
    total = Q(cell["total"])
    return {"abc":[str(t*total),str((1-t)*total),str(c)],"p":[0,0,0],"stops":cell["stops"]}


def independently_mixed_cells(cells):
    """Find the long-band central boxes with both independently proven corner grades."""
    result = set()
    for key, cell in cells.items():
        low,high = map(Q,cell["share"])
        if not Q(1,3)<=low<high<=Q(2,3) or cell["stops"][2]!=[[-175,-120],[120,175]]:
            continue
        tags = set()
        for t in (low,high):
            for c in map(Q,cell["finger"]):
                raw = corner_raw(cell,t,c)
                margins = audit_outside(raw)
                y0,y1 = map(Q,margins["yaw_unsquared"])
                r0,_ = map(Q,margins["shell_unsquared"])
                if y0>=0 and r0>=0:
                    tags.add("NONEMPTY")
                elif y1<0:
                    tags.add("EMPTY")
        if tags=={"NONEMPTY","EMPTY"}:
            result.add(key)
    return result


def verify(root, packet, parent_pack):
    cells,profiles,cuts,history = inputs(root)
    if (set(packet)!={"schema","inputs","profiles","cuts","historical_benchmarks","sha256"}
            or packet["schema"]!=SCHEMA or packet["inputs"]!=digest([cells,profiles,cuts,history])
            or packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})):
        raise ValueError("invalid experiment seal or physical inventory")
    if profiles.keys()!=packet["profiles"].keys() or cuts.keys()!=packet["cuts"].keys():
        raise ValueError("profile or cut evidence inventory changed")
    if independently_mixed_cells(cells)!=cuts.keys():
        raise ValueError("submitted cuts do not cover the exact structurally eligible MIXED roster")
    profile_grades, witnesses = {}, 0
    for key, row in profiles.items():
        raw = get_raw(row)
        q = physical_input(raw)
        result = packet["profiles"][key]
        if result["scalar_tests"]!=audit_outside(raw):
            raise ValueError(f"altered physical scalar tests for {key}")
        proof = result["profile"]
        if proof is None:
            # The excluded extension explicitly requires that the proposed yaw test
            # would pass, and that the actual necessary shell fails.
            yaw_lo = Q(result["scalar_tests"]["yaw_unsquared"][0])
            shell_hi = Q(result["scalar_tests"]["shell_unsquared"][1])
            if not (row["stops"][0]==[-16,16] and yaw_lo>0>shell_hi):
                raise ValueError(f"unsupported omitted classification for {key}")
            profile_grades[key] = {"rule":"ABSTAINS","independent_shell":"EMPTY"}
        else:
            if not long_band_verify.verify_profile(q,proof):
                raise ValueError(f"long-band profile proof fails for {key}")
            profile_grades[key] = {"rule":proof["status"],"proof":proof["sha256"]}
        if proof and proof["status"]=="NONEMPTY":
            detail = result["inspection"]
            target = near_symbolic_tip(raw)
            if detail["target"]!=list(target) or detail["endpoint"]!=endpoint_checks(raw,target):
                raise ValueError(f"changed diagnostic witness target for {key}")
            if Q(detail["endpoint"]["elbow_beyond_171_degrees_squared_margin"][0])<=0:
                raise ValueError(f"diagnostic +X does not test the high elbow for {key}")
            profile_grades[key]["endpoint"] = detail["endpoint"]
            inspected = physical_input(get_raw(row,target))
            for ray, receipt in zip(CONTROL_RAYS,detail["signed_headings"],strict=True):
                if receipt["strict_status"]!="YES" or not verify_heading(inspected,ray,receipt):
                    raise ValueError(f"diagnostic witness fails for {key}/{ray}")
                witnesses += 1
        elif result["inspection"] is not None:
            raise ValueError(f"an excluded or abstaining profile claims a witness for {key}")
    cases = {}
    compact = {}
    for key, row in cuts.items():
        cell = cells[key]
        proposed = packet["cuts"][key]
        if len(proposed)!=len(row["fingers"]) or [p["finger"] for p in proposed]!=row["fingers"]:
            raise ValueError(f"ordered cut inventory differs for {key}")
        if not all(long_band_verify.verify_cut(cell,p) for p in proposed):
            raise ValueError(f"a cut failed independent verification in {key}")
        group = "restricted" if 2*Q(cell["finger"][1])/Q(cell["total"])<=Q(1,5) else "extended"
        # The restricted positive construction also has a legacy profile proof
        # at an admitted corner; that proof is rechecked, never read from labels.
        if group=="restricted":
            endpoint = max(map(Q,cell["share"]),key=lambda t: abs(t-Q(1,2)))
            q = physical_input(corner_raw(cell,endpoint,Q(cell["finger"][0])))
            old = axial.profile(q)
            if old is None or not independent.verify_axial(q,old) or old["status"]!="NONEMPTY":
                raise ValueError(f"restricted inherited axial implication failed for {key}")
        cases[key] = {"group":group,"count":len(proposed),"grades":dict(Counter(p["status"] for p in proposed))}
        compact[key] = [{"finger":p["finger"],"included":p["included_closed_share"],
                         "possible":p["possible_closed_share"],"status":p["status"],
                         "proof":p["sha256"]} for p in proposed]
    historical = readback_parent(root/"inherited",parent_pack)
    if set(cuts)&historical["boundary_cuts"].keys():
        raise ValueError("new cut roster collides with preexisting cuts")
    if history.keys()!=packet["historical_benchmarks"].keys():
        raise ValueError("missing narrow or disappearing benchmark")
    benchmarks = {}
    for label,key,c in historical_boxes(cells,history):
        proof = packet["historical_benchmarks"][label]
        if proof["finger"]!=c or not independent.verify_cut(cells[key],proof):
            raise ValueError(f"historical fixed-finger benchmark failed for {label}")
        inside, possible = proof["included_closed_share"], proof["possible_closed_share"]
        strips = [max(Q(L)-Q(l),Q(r)-Q(R)) for (L,R),(l,r) in zip(inside,possible,strict=True)]
        if any(value>Q(1,10**6) for value in strips):
            raise ValueError("historical benchmark exceeds target bracket width")
        benchmarks[label] = {"cell":key,"finger":c,"grade":proof["status"],
                             "max_unresolved_strip":str(max(strips,default=0)),"proof":proof["sha256"]}
    previous = historical["boundary_cuts"]
    report = {"schema":"uru.02f5b.long-band-readback.v1","gate":"PASS","evidence":packet["sha256"],
              "historical_boxes":len(previous),"historical_cuts":sum(previous.values()),"new_boxes":len(cases),
              "new_cuts":sum(case["count"] for case in cases.values()),
              "groups":{group:{"boxes":sum(c["group"]==group for c in cases.values()),
                               "cuts":sum(c["count"] for c in cases.values() if c["group"]==group)}
                        for group in ("restricted","extended")},
              "final_boxes":len(previous)+len(cases),
              "final_cuts":sum(previous.values())+sum(case["count"] for case in cases.values()),
              "other_mixed_boxes":sorted(set(historical["untraced_mixed"])-cases.keys()),
              "cases":cases,"profiles":profile_grades,"diagnostic_heading_readbacks":witnesses,
              "fixed_finger_benchmarks":benchmarks}
    return seal(report),seal({"scope":"central-long-elbow-profile-existence","cells":compact,
                             "source":packet["sha256"]})


def emit(path, value):
    with path.open("xb") as out:
        out.write(encoded(value))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("solve","verify"))
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--evidence",type=Path)
    parser.add_argument("--parent-pack",type=Path)
    parser.add_argument("--atlas-out",type=Path)
    args = parser.parse_args()
    if args.mode=="solve":
        if args.evidence or args.parent_pack or args.atlas_out:
            parser.error("physical-only solve accepts no evidence, parent or atlas input")
        emit(args.out,solve(args.inputs))
    else:
        if not args.evidence or not args.parent_pack or not args.atlas_out:
            parser.error("verification requires candidate, frozen packed parent and new atlas output")
        report,atlas = verify(args.inputs,load(args.evidence),load(args.parent_pack))
        emit(args.out, report)
        emit(args.atlas_out,atlas)
        print(f"Verified {report['new_cuts']} new cuts, {report['final_cuts']} total")


if __name__=="__main__":
    main()
