#!/usr/bin/env python3
"""Propose P155 fixed-radius brackets, then verify the entire A interval."""
import argparse
from fractions import Fraction as Q
from math import cos, sin, sqrt, radians, floor
from pathlib import Path

from scipy.optimize import minimize_scalar

from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5b.fixed_tip import domain as p047_domain
from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify_domain as verify_p047
from grashof_workspace.pointing_families.uru_02f5c import boundary as b
from grashof_workspace.pointing_families.uru_02f5c import disk, verify_disk
from grashof_workspace.pointing_families.uru_02f5c.missing import primitive
from uru_02f5b_spatial import write, seal

RADII=tuple(map(Q,("0.89","0.90","0.91","0.93","0.95")))
TOLERANCE=Q(1,100000)
MAX_BOXES=40000


def numeric(r, a):
    c=0.2
    D=sqrt(r*r-c*c+(c*a)**2)
    s=D-c*a
    q=(4/3-s*s)/(4*s/3)
    t=sqrt(1-q*q)
    co=(s*s+4/3)/(8*s/3)
    si=sqrt(1-co*co)
    S,C=sin(radians(15)),cos(radians(15))
    k=(S/C)**2
    upper=min(sqrt(max(0,1-a*a)),(t*a+S)/q)
    lower=max(0.,(t*a-S)/q,(C*C-q*a)/t)
    coef, mid, const=1+k*t*t,k*q*a*t,k*(q*a)**2+a*a-1
    delta=mid*mid-coef*const
    if delta>=0:
        lower=max(lower,(sqrt(delta)-mid)/coef)
    if not lower+1e-10<upper:
        return None
    y=lower+min((upper-lower)/3,5e-8)
    sg=si*cos(radians(10))-co*sin(radians(10))
    cg=co*cos(radians(10))+si*sin(radians(10))
    return D*sg+c*y*cg, y


def upper_ray(r):
    def score(a):
        entry = numeric(float(r),a)
        return 10 if entry is None else entry[0]

    ranked = sorted((score(i/2000),i/2000) for i in range(-2000,2001))[:12]
    candidates=[]
    for _, seed in ranked:
        opt = minimize_scalar(score,bounds=(max(-1,seed-0.003),min(1,seed+0.003)),method="bounded",
                              options={"xatol":1e-13,"maxiter":70})
        for a in (seed,opt.x):
            selected=numeric(float(r),a)
            if selected is None:
                continue
            A,B=Q(str(a)),Q(str(selected[1]))
            try:
                value=b.check_strict_pair(r,A,B)
            except ValueError:
                continue
            candidates.append((value.hi,A,B))
    if not candidates:
        raise ValueError("no strict physical B above its proposed infimum")
    return min(candidates)


def build_partition(r, target):
    stack=[(b.I(Q(-1),Q(1)),0)]
    tree=[]
    while stack and len(tree)<MAX_BOXES:
        interval, depth=stack.pop()
        void, lower=b.lower_or_empty(r,interval)
        if void:
            tree.append("x")
        elif lower>=target:
            tree.append("p")
        elif depth<30:
            mid=(interval.lo+interval.hi)/2
            stack.extend(((b.I(mid,interval.hi),depth+1),(b.I(interval.lo,mid),depth+1)))
            tree.append("s")
        else:
            return None
    return None if stack else "".join(tree)


def tip(r, height):
    # Rational point on the exact fixed-radius circle at y=0.
    u=Q(str(float(height)/(float(r)+sqrt(float(r*r-height*height)))))
    return -r*(1-u*u)/(1+u*u), Q(0), 2*r*u/(1+u*u)


def section(r):
    max_height=b.check_radius(r)
    upper,A,B=upper_ray(r)
    lower=floor((upper-TOLERANCE*Q(9,10))*10**8)*Q(1,10**8)
    tree=build_partition(r,lower)
    if tree is None:
        lower=Q(1,50)
        tree=build_partition(r,lower)
    if tree is None:
        raise ValueError("section partition budget exhausted before proving a lower bound")
    b.verify_partition(r,lower,tree)
    inside=tip(r,min(lower-Q(1,100000),max_height.lo-Q(1,100000)))
    inside_q=b.profile(inside)
    inside_packet=disk.produce(inside_q)
    inside_ok=verify_disk.verify(inside_q,inside_packet)
    outside=None
    if upper+Q(1,50000)<max_height.lo:
        p=tip(r,upper+Q(1,50000))
        q=b.profile(p)
        for s in (-1,1):
            candidate=disk.disk_coordinates(q,float(A),float(B),s)
            if candidate is None:
                continue
            for precision in (1000000,1000000000):
                ray=list(primitive(candidate,precision))
                rec=heading(q,ray)
                if rec["strict_status"]=="NO" and verify_heading(q,ray,rec):
                    outside={"tip":list(map(str,p)),"ray":ray,"verification":rec}
                    break
            if outside:
                break
    from grashof_workspace.pointing_families.uru_02f5d.boundary_checks import certify_section

    proof = {"radius":str(r),"status":"VERIFIED","lower":str(lower),"upper":str(upper),
            "width":float(upper-lower),"yaw_maximum_height":max_height.json(),
            "strict_upper_witness":[str(A),str(B)],"partition":tree,
            "inside":{"tip":list(map(str,inside)),"disk":inside_packet,"readback":inside_ok},
            "outside":outside, "active":None}
    return certify_section(proof)


def controls():
    out=[]
    for h,inner,outer,az in ((89,2,4,144),(90,12,14,392),(91,22,24,717)):
        for sign in (-1,1):
            for side,height,outside in ((-1,inner,False),(1,outer,False),(-1,outer,True)):
                p=(Q(side*h,100),Q(0),Q(sign*height,100))
                q=b.profile(p)
                if not outside:
                    cover=disk.produce(q)
                    if cover["strict_status"]!="YES" or not verify_disk.verify(q,cover):
                        raise ValueError(f"independent replay did not classify {p}")
                    out.append({"p":list(map(str,p)),"grade":"YES","disk":cover})
                else:
                    rays=([-1000,0,sign*az],[1,0,0])
                    packets=[heading(q,ray) for ray in rays]
                    if [packet["strict_status"] for packet in packets]!=["NO","YES"] or not all(
                            verify_heading(q,r,p) for r,p in zip(rays,packets,strict=True)):
                        raise ValueError(f"blocked and legal direction pair did not reopen at {p}")
                    out.append({"p":list(map(str,p)),"grade":"NO","independent_control_rays":list(zip(rays,packets))})
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    args = cli.parse_args()
    args.out.mkdir()
    q = b.profile()
    from grashof_workspace.pointing_families.uru_02f.request import Request
    p047 = Request.create((Q(2,3),Q(4,3),Q(1,5)),(0,0,0),stops=b.STOPS,units="degrees")
    p047_record = p047_domain(p047)
    if not verify_p047(p047,p047_record):
        raise ValueError("P047 parent geometric control did not reopen")
    result = {"P047":{"status":"VERIFIED","proof":p047_record},
              "P155_positive":b.domain(q,"positive-X"),
              "P155_strip":b.domain(q,"negative-X-strip"),
              "P155_threshold":b.domain(q,"negative-X-infimum"),
              "radial_extension":{"status":"OPEN","scope":"uniform numerical brackets between certified radii"},
              "sections":[]}
    for name,scope in (("P155_positive","positive-X"),("P155_strip","negative-X-strip"),
                       ("P155_threshold","negative-X-infimum")):
        if not b.verify_domain(q,result[name],scope):
            raise ValueError(f"domain reconstruction failed: {scope}")
    for radius in RADII:
        try:
            report=section(radius)
        except ValueError as fail:
            report={"status":"OPEN","radius":str(radius),"reason":str(fail),"scope":"unresolved numeric bracket"}
        write(args.out/f"r-{float(radius):.2f}.json",seal(report))
        result["sections"].append({k:v for k,v in report.items() if k not in {"inside","outside","partition"}})
        print(radius,report["status"],report.get("width"),report.get("reason"),flush=True)
    write(args.out/"controls.json",seal({"controls":controls()}))
    write(args.out/"decisions.json",seal(result))


if __name__=="__main__":
    main()
