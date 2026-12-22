#!/usr/bin/env python3
"""Seal the Typical and Narrow scientific ledgers using only physical registry inputs."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import cos, hypot, radians, sin, sqrt
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I, root, trig
from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5c.verify_disk import verify as reopen_disk
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02f5e import narrow,typical_verify as typical
from uru_02f5c_disk import file_hash,read,sealed,store_json


P=I.point
SIGNS=((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))
BOUND_POLICY=FullPolicy(cells=1536,depth=7,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)


def request(profile,tip):
    return physical_input({**five_axis(profile),"p":list(map(str,tip))})


def directed(q,ray):
    certificate=heading(q,ray)
    if not verify_heading(q,ray,certificate):
        raise ValueError(f"independent directed proof failed for {q.identity}: {ray}")
    return {"ray":list(ray),"proof":certificate}


def radial_contact(profile,tip,heading_ray):
    q=request(profile,tip)
    cone=directed(q,heading_ray)
    p=typical.receipt(profile,tip)
    if (cone["proof"]["strict_status"]=="NO" and p["reach"]=="YES"
            and p["full"]=="YES"):
        raise ValueError("a physical heading contradicts Typical universal proof")
    return {"analytic":p,"directed":cone,"physical_id":q.identity}


def rear_rays(h,c,theta):
    s,C=sin(radians(theta)),cos(radians(theta))
    t2=c*c-(h*s)**2
    if t2>0:
        for radius in (h*C+sqrt(t2),h*C-sqrt(t2)):
            dx,dy=-h+radius*C,-radius*s
            gain=10**13/hypot(dx,dy)
            yield tuple(round(v*gain) for v in (dx,dy,0))


def rear_contact(profile):
    (a,b,c),_=typical.good_scope(profile)
    edge_cos,edge_sin=trig(Q(10),True)
    m,_,_,v0,*_=typical.constants(a,b,c)
    rear_threshold=m*edge_sin
    c_gap=P(c)-rear_threshold
    cap_excluded=(v0-P(c)).lo>0
    body={"threshold":rear_threshold.json(),"clearance":c_gap.json(),
          "polar_height_vs_tool":(v0-P(c)).json(),"rear_equatorial_cap_excluded":cap_excluded}
    if not cap_excluded:
        return {**body,"status":"NO_SECTOR_CLAIM"}
    if c_gap.hi<0:
        tip=(-Q(round(float((m*edge_cos).lo)*10**6),10**6),0,0)
        proof=typical.receipt(profile,tip)
        if proof["reach"]!="NO":
            raise ValueError("strict rear threshold contradicted at its minimizer")
        return {**body,"status":"NO_REAR_REACH","closest_representable_probe":proof,
                "blocked_heading":directed(request(profile,tip),(1,0,0))}
    if c_gap.lo<=0:
        return {**body,"status":"OPEN_THRESHOLD"}
    # Below the active-side switch the closest meridian wrist uses the
    # inner elbow radius. Above it one can project onto the yaw plane.
    radicand=P(c*c)-rear_threshold.square()
    inner=m*edge_cos-root(radicand)
    inv_cos=I(1/edge_cos.hi,1/edge_cos.lo)
    e_switch=m*inv_cos
    H=P(a+b)
    outer_switch=H*inv_cos
    upper_projection=P(c)*I(1/edge_sin.hi,1/edge_sin.lo)
    if upper_projection.hi<e_switch.lo:
        outer=m*edge_cos+root(radicand)
        upper_formula="m cos(10°) + sqrt(c²-m² sin²(10°))"
        upper_wrist="m at yaw +170°, z=0"
        upper_stops=["elbow 135°","yaw 170°"]
    elif upper_projection.lo>outer_switch.hi:
        outer=H*edge_cos+root(P(c*c)-(H*edge_sin).square())
        upper_formula="H cos(10°) + sqrt(c²-H² sin²(10°))"
        upper_wrist="H at yaw +170°, z=0"
        upper_stops=["straight elbow 0°","yaw 170°"]
    elif e_switch.hi<=upper_projection.lo and upper_projection.hi<=outer_switch.lo:
        outer=upper_projection
        upper_formula="c / sin(10°)"
        upper_wrist="projection onto yaw +170°, z=0"
        upper_stops=["yaw 170°"]
    else:
        return {**body,"status":"OPEN_ACTIVATION_SWITCH"}
    if inner.hi>=outer.lo:
        return {**body,"status":"OPEN_ENDPOINT_ORDER"}
    probes=[]
    for endpoint,band in (("inner",inner),("outer",outer)):
        # Quantized just above/below the enclosed symbolic contact. The
        # classification never uses these rounded values as a contact.
        for sign in (-1,1):
            radius=Q(round(float((band.lo+band.hi)/2)*10**7)+2*sign,10**7)
            p=(-radius,0,0)
            analytic=typical.receipt(profile,p)
            q=request(profile,p)
            expected="YES" if (endpoint,sign) in (("inner",1),("outer",-1)) else "NO"
            if analytic["reach"]!=expected:
                raise ValueError("Typical rear branch does not change at the derived contact")
            dv=None
            if expected=="YES":
                proposals=(ray for angle in (10.000001,10.00001,10.0001,10.001,10.01)
                           for ray in rear_rays(float(radius),float(c),angle))
                dv=next((proof for ray in proposals if (proof:=directed(q,ray))["proof"]["strict_status"]=="YES"),None)
                if dv is None:
                    raise ValueError("no directed pose reproduced the interior rear probe")
            probes.append({"endpoint":endpoint,"side":sign,"exact_tip":list(map(str,p)),
                           "analytic":analytic,"directed_reach":dv,
                           "blocked_heading":directed(q,(1,0,0))})
    return {**body,"status":"CLOSED_REAR_REACH_INTERVAL",
            "contacts":{
                "lower":{"formula":"m cos(10°) - sqrt(c²-m² sin²(10°))","bracket":inner.json(),
                         "wrist":"m at yaw +170°, z=0","active":["elbow 135°","yaw 170°"]},
                "upper":{"formula":upper_formula,"bracket":outer.json(),"wrist":upper_wrist,"active":upper_stops}},
            "projection_switches":[e_switch.json(),outer_switch.json()],"adjacent_pose_checks":probes}



def typical_case(profile):
    exact=typical.classification(profile)
    (a,b,c),_=typical.good_scope(profile)
    H=a+b
    controls={
        "reach_contact_signed_yaw_front":radial_contact(profile,(H+c,0,0),(1,0,0)),
        "polar_outer_reach_positive":radial_contact(profile,(0,0,H+c),(0,0,1)),
        "polar_outer_reach_negative":radial_contact(profile,(0,0,-H-c),(0,0,-1)),
        "rear_equator":rear_contact(profile),
    }
    witness=exact["witness"]
    if witness:
        q=request(profile,witness["exact_tip"])
        bounded=full_pointing(q,BOUND_POLICY)
        if not verify_full(q,bounded) or bounded["strict_status"]=="NO":
            raise ValueError("independent whole-sphere fallback contradicted Typical")
        headings=[directed(q,ray) for ray in SIGNS]
        if any(r["proof"]["strict_status"]=="NO" for r in headings):
            raise ValueError("independent heading contradicted Typical existence")
        controls.update(
            fallback_coverage=bounded,signed_headings=headings,
            front_full_contact=radial_contact(profile,(H-c,0,0),(-1,0,0)),
            positive_polar_full_contact=radial_contact(profile,(0,0,H-c),(0,0,-1)),
            negative_polar_full_contact=radial_contact(profile,(0,0,-H+c),(0,0,1)),
        )
    return {"authority":exact,"controls":controls}


def narrow_case(profile):
    exact=narrow.search_axis(profile)
    for row in exact["sheets"]:
        witness=row["witness"]
        if witness is None:
            continue
        q=physical_input(witness["physical"])
        packet=witness["full"]["proof"]
        if not reopen_disk(q,packet) or packet["strict_status"]!="YES":
            raise ValueError("Narrow signed physical witness did not reopen")
        row["signed_headings"]=[directed(q,ray) for ray in SIGNS]
        if any(r["proof"]["strict_status"]=="NO" for r in row["signed_headings"]):
            raise ValueError("signed Narrow heading contradicted a proved full witness")
        _,_,c=q.query.exact_lengths
        x,_,z=q.query.exact_target
        side=-row["sector"]
        ca,sa=cos(radians(13)),sin(radians(13))
        lateral_bound=(abs(float(x))*sa-float(c))/ca
        offset=Q(round((lateral_bound+float(c)/32)*10**7),10**7)
        excluded_tip=(x,side*offset,z)
        exclusion=narrow.point(profile,excluded_tip,reach_fallback=True)
        eq=request(profile,excluded_tip)
        outward_ray=(round(row["sector"]*sa*10**10),round(-side*ca*10**10),0)
        missing_heading=directed(eq,outward_ray)
        if (exclusion["reach"]["grade"]!="YES" or exclusion["full"]["grade"]!="NO"
                or missing_heading["proof"]["strict_status"]!="NO"):
            raise ValueError("Narrow same-sector control did not distinguish reach and full")
        row["same_sector_off_axis"]={"point":exclusion,"detected_blocked_heading":missing_heading}
    return exact


def solve(job):
    key,profile,method=job
    proof=typical_case(profile) if method=="Typical-90" else narrow_case(profile)
    return {"case":key,"physical":profile,"method":method,"proof":proof}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--registry",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    args.out.mkdir()
    jobs=[]
    for row in read(args.registry)["members"]:
        if row["cohort"]!="primary":
            continue
        physical=row["physical"]
        if typical.good_scope(physical):
            jobs.append((row["case"],physical,"Typical-90"))
        elif narrow.describe(physical):
            jobs.append((row["case"],physical,"Narrow"))
    if Counter(job[2] for job in jobs)!={"Typical-90":10,"Narrow":10}:
        raise ValueError("registry does not match the two independent science cohorts")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows=list(pool.map(solve,jobs))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        reverse=list(pool.map(solve,reversed(jobs)))
    if encoded(rows)!=encoded(reverse[::-1]):
        raise ValueError("opposite cold science traversals disagree")
    for label,data in (("forward",rows),("reverse",reverse)):
        store_json(args.out/f"{label}.json",sealed({"order":label,"input_registry":file_hash(args.registry),"rows":data}))
    summary={"registry_sha256":file_hash(args.registry),"rows":[],
             "direction_controls_are_separate":True,"definition":"existence of a fixed tip for all directions"}
    for row in rows:
        proof=row["proof"]
        if row["method"]=="Typical-90":
            disposition=proof["authority"]["existence"]
            got=[proof["authority"]["witness"]["exact_tip"]] if proof["authority"]["witness"] else []
        else:
            got=[p["witness"]["physical"]["p"] for p in proof["sheets"] if p["witness"]]
            disposition="NONEMPTY" if got else proof["necessary"]["existence"]
        summary["rows"].append({"case":row["case"],"status":disposition,"physical_witness_tips":got,
                                "proof_id":digest(row)})
    store_json(args.out/"summary.json",sealed(summary))
    print(Counter((row["case"].split("-")[1],row["status"]) for row in summary["rows"]),flush=True)


if __name__=="__main__":
    main()
