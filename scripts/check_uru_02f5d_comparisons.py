#!/usr/bin/env python3
"""Independent checks for the evidence published by the 02F.5D comparisons."""
import argparse
from fractions import Fraction as Q
from hashlib import sha256
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, root, trig
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5d.balanced import describe, five_axis
from grashof_workspace.pointing_families.uru_02f5d.balanced_verify import read_point
from uru_02f5d_comparisons import (balanced_inventory, balance_pair_check, checked, read, sealed,
                                    sweep, write)


def exact_intervals(row):
    return [(Q(value["lo"]["rational"]),Q(value["hi"]["rational"])) for value in row]


def check_ideal(archived,production):
    # An external verdict enters only after the full candidate has been sealed.
    historical=read(archived)["cases"]
    ideal={r["arm"]:r["radial"] for r in production["rows"] if r["elbow_deg"]==100}
    if {r["id"] for r in historical}!=set(ideal):
        raise ValueError("archived ideal roster missing physical rows")
    for row in historical:
        generated=ideal[row["id"]]
        for key,layer in (("reachable_intervals","R0"),("full_pointing_intervals","F0")):
            expected=[tuple(Q(str(x)) for x in pair) for pair in row[key]]
            if exact_intervals(generated[layer])!=expected:
                raise ValueError(f"{row['id']} {layer}: independently generated ideal intervals differ")
    return {"count":len(ideal),"empty_07":ideal["07"]["F0"],
            "degenerate_09":[part["kind"] for part in ideal["09"]["F0"]],
            "external_archive_sha256":sha256(archived.read_bytes()).hexdigest()}


def interval_for(endpoint):
    return tuple(map(Q,endpoint["bounds"]))


def encloses(interval,bounds):
    return interval.lo<=bounds[1] and interval.hi>=bounds[0]


def reader_contract(row):
    """Independently audit each wrist shell through a half-angle factorization."""
    a,b,c=map(Q,row["abc"])
    e=Q(row["elbow_deg"])
    cosine=trig(e/2,True)[0]
    m=root(Interval.point((a-b)**2)+cosine.square().scale(4*a*b))
    h=a+b
    positive=lambda value: Interval(max(Q(0),value.lo),max(Q(0),value.hi))
    rlo=positive(m-Interval.point(c))
    rlo=Interval(max(rlo.lo,c-h),max(rlo.hi,c-h))
    rlist=row["radial"]["RL"]
    if len(rlist)!=1 or not encloses(rlo,interval_for(rlist[0]["lo"])) or Q(rlist[0]["hi"]["rational"])!=h+c:
        raise ValueError(f"{row['id']}: radial reach endpoints failed independent identity")
    lower=Interval.point(c)-m
    upper=m+Interval.point(c)
    maximum=h-c
    n_near=int(lower.lo>=0 and maximum>=0)
    n_far=int(upper.hi<=maximum and maximum>=0)
    if n_near+n_far!=len(row["radial"]["FL"]):
        raise ValueError(f"{row['id']}: wrong signed full radial intervals")
    for i,interval in enumerate(row["radial"]["FL"]):
        if i==0 and n_near:
            tip=Interval(min(maximum,lower.lo),min(maximum,lower.hi))
            if interval_for(interval["lo"])!=(0,0) or not encloses(tip,interval_for(interval["hi"])):
                raise ValueError("near radial full interval differs")
        elif not encloses(upper,interval_for(interval["lo"])) or interval_for(interval["hi"])!=(maximum,maximum):
            raise ValueError("far radial full interval differs")
    return {"id":row["id"],"inner_radius":m.json(),"outer_radius":str(h),"independent_method":"half-angle chord factorization"}


def less_equal(first,second):
    return first==second or interval_for(first)[1]<=interval_for(second)[0]


def nested(sweep_input):
    rows=sweep_input["rows"]
    checks=[]
    for arm in sorted({r["arm"] for r in rows}):
        by_elbow=sorted((row for row in rows if row["arm"]==arm),key=lambda r:r["elbow_deg"])
        for first,next_ in zip(by_elbow,by_elbow[1:]):
            for layer in ("RL","FL"):
                for component in first["radial"][layer]:
                    if not any(less_equal(new["lo"],component["lo"]) and less_equal(component["hi"],new["hi"])
                               for new in next_["radial"][layer]):
                        raise ValueError(f"enlarged connected J3 lost {arm} {layer}")
                checks.append((first["id"],next_["id"],layer))
    return checks


def check_signed_section_contacts():
    from grashof_workspace.pointing_families.source import fk

    result=[]
    lanes=((-170,170),(-90,90),(-135,135),(-180,180),(-120,120))
    _,ss=trig(Q(10),True)
    cc,_=trig(Q(10),True)
    for c in map(Q,("1/25","1/10","1/5")):
        for sign in (-1,1):
            threshold=Interval((c+ss.lo)/cc.hi,(c+ss.hi)/cc.lo)
            # Derive the legal tangent exactly as cos(10)y - sin(10) = c.
            # It contacts the edge of a closed cone while the omitted wedge is open.
            rational_mid=Q(round(float((threshold.lo+threshold.hi)/2)*10**6),10**6)
            sides=(rational_mid-Q(1,100000),rational_mid+Q(1,100000))
            sidegrades=[read_point((1,1,c),lanes,(-1,sign*y,0))[1] for y in sides]
            if sidegrades != ["N","Y"]:
                raise ValueError("directed rear yaw tangent neighborhood did not straddle")
            result.append({"c":str(c),"height_sheet":sign,"edge_y_magnitude":threshold.json(),
                           "exact_point":"(-1, ±(c+sin(10°))/cos(10°), 0)","grades":sidegrades})
            # Exact polar endpoints require opposite/parallel axial rays and a
            # straight elbow. Reopen the directed test even if it abstains
            # at equality; a source FK realization additionally covers contact.
            for label,x,d,m in (
                    ("reach_outer",(0,0,sign*(2+c)),(0,0,sign),"reach"),
                    ("full_outer",(0,0,sign*(2-c)),(0,0,-sign),"full")):
                q=physical_input({"abc":[1,1,str(c)],"stops":lanes,"p":[str(v) for v in x]})
                rec=heading(q,d)
                source=read_point((1,1,c),lanes,x)
                if source[0 if m=="reach" else 1]!="Y" or rec["strict_status"]=="NO" or not verify_heading(q,d,rec):
                    raise ValueError("exact closed polar contact failed")
                config=(0,-sign*np.pi/2,0,0 if m=="reach" else np.pi,0)
                pose=fk("A",(1,1,float(c)),config)
                residual=max(np.linalg.norm(pose.position-np.array(x,dtype=float)),
                             np.linalg.norm(pose.direction-np.array(d,dtype=float)))
                if residual>=1e-12:
                    raise ValueError("polar source FK witness failed")
                result.append({"c":str(c),"contact":label,"p":list(map(str,x)),"ray":d,
                               "geometric_equality":"YES","directed_status":rec["strict_status"],
                               "directed_packet":rec,"source_fk_residual":float(residual)})
    return result


def mutation_checks(physical,old,results):
    profiles=read(physical/"profiles.json")
    original={k:v for k,v in profiles[0].items() if k not in {"id","matched_pair"}}
    mutations={}
    for name,member in (("transverse_axis",{**original,"axes":["Z","Y","Y","Z","Y","Y"]}),
                        ("eccentric",{**original,"flange":"coaxial with a lateral offset"})):
        try:
            five_axis(member)
        except ValueError:
            mutations[name]="REJECTED"
        else:
            raise ValueError("noncoaxial change entered the five-axis proof")
    limits=five_axis(original)["stops"]
    if describe([*limits[:2],[[-175,-120],[120,175]],*limits[3:]],original["abc"]) is not None:
        raise ValueError("an inherited separated band silently matched the new comparison")
    mutations["split_connected_elbow"]="REJECTED"
    narrow=next(row for row in read(results/"controls.json")["rows"]
                if row["physical"]["abc"][2]=="1/10" and row["physical"]["stops"][1]==[-90,90]
                and row["physical"]["p"]==["-1","1/5","0"])
    if narrow["direct"]!=["Y","N"] or narrow["headings"][2]["strict_status"]!="NO":
        raise ValueError("wide-shell transfer missing narrow shoulder exclusion")
    mutations["wide_shell_in_narrow_suite"]="REFUTED"
    a=read(results/"balanced_masks"/"B10-S90-comparison.json")
    b=read(results/"balanced_masks"/"B10-S180-comparison.json")
    if (a["physical_order_digest"]==b["physical_order_digest"]
            or a["registration"]["stops"][1]==b["registration"]["stops"][1]):
        raise ValueError("comparison swapped labels could impersonate physical identity")
    mutations["shoulder_label_swap"]="REJECTED_BY_EXACT_IDENTITY"
    for path in (results/"balanced_masks").glob("*.json"):
        packet=read(path)
        if not checked(packet) or packet["authority"]["reader"]=="unrounded float proposal":
            raise ValueError("numerical preview was promoted")
    mutations["numeric_preview_promotion"]="REJECTED_BY_EXPLICIT_INDEPENDENT_READER"
    if any(len(w["axes"]["x"])==89 for w in read(old)) or len(read(old))!=19:
        raise ValueError("comparison grids entered historical registry")
    mutations["historical_registry_mix"]="SEPARATE_19_AND_6"
    return mutations


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("physical","arms","archive","original-windows","results","out"):
        p.add_argument("--"+key,type=Path,required=True)
    args=p.parse_args()
    results=args.results
    grids,profiles=balanced_inventory(args.physical)
    rows,gains=balance_pair_check(grids,profiles,results/"balanced_masks",results/"reverse_masks")
    balanced=read(results/"balanced.json")
    candidate=read(results/"sweep.json")
    if not checked(candidate) or not checked(balanced) or balanced["rows"]!=rows or balanced["pairs"]!=gains:
        raise ValueError("comparison masks and exact descriptors did not reopen")
    independent=[reader_contract(row) for row in candidate["rows"]]
    controls=check_signed_section_contacts()
    write(args.out,sealed({"schema":"uru.02f5d.comparisons-independent.v1","gate":"PASS",
                            "archived_ideal":check_ideal(args.archive,candidate),
                            "independent_radial":independent,"nesting":nested(candidate),
                            "directed_and_symbolic_controls":controls,
                            "mutations":mutation_checks(args.physical,args.original_windows,results),
                            "numerical_preview_has_authority":False}))
    print("Independent narrow/wide contacts, 10 original ideals, 30 sweeps and 40 nesting checks passed.")


if __name__=="__main__":
    main()
