#!/usr/bin/env python3
"""Try a separate post-freeze geometric search on exact attempted position residuals."""
from argparse import ArgumentParser
from fractions import Fraction
import gzip
import json
from math import acos, atan2, cos, degrees, hypot, radians, sin, sqrt
from pathlib import Path

from scipy.optimize import differential_evolution

from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5c.reach_geometry import profile_scope
from uru_02f5b_spatial import physical, seal, write


def experiment(raw):
    q=physical(raw)
    scope=profile_scope(q.physical_profile)
    if scope is None:
        return {"grade":"OPEN","reason":"unsupported centered base domain"}
    x,y,z=map(float,q.query.exact_target)
    a,b,c=map(float,q.query.exact_lengths)
    if min(a,b,c)<=0:
        return {"grade":"OPEN","reason":"nonregular positive link lengths"}
    yaw,low_elbow,high_elbow=(radians(float(u)) for u in scope)
    m=sqrt(a*a+b*b+2*a*b*cos(high_elbow))
    M=sqrt(a*a+b*b+2*a*b*cos(low_elbow))

    def geometry(candidate,bend,elbow):
        theta,blend=candidate
        cu,su=cos(theta),sin(theta)
        radial,lateral=cu*x+su*y,cu*y-su*x
        rho=hypot(radial,z)
        if abs(lateral)>=c or rho==0:
            return -100., None
        circle=sqrt(c*c-lateral*lateral)
        low,high=max(m,abs(rho-circle)),min(M,rho+circle)
        if high<low:
            return -100., None
        s=low+blend*(high-low)
        j=(rho*rho+s*s-circle*circle)/(2*rho)
        transverse=bend*sqrt(max(0,s*s-j*j))
        wx=(radial*j-z*transverse)/rho
        wz=(z*j+radial*transverse)/rho
        ce=max(-1.,min(1.,(s*s-a*a-b*b)/(2*a*b)))
        q3=elbow*acos(ce)
        q2=atan2(-wz,wx)-atan2(b*sin(q3),a+b*ce)
        shoulder=abs((degrees(q2)+180)%360-180)
        cf,sf=cos(q2+q3),sin(q2+q3)
        dx,dy,dz=(radial-wx)/c,lateral/c,(z-wz)/c
        local_x=cf*dx-sf*dz
        local_z=sf*dx+cf*dz
        principal=165-abs(degrees(atan2(dy,local_x)))
        flip_yaw=165-abs(degrees(atan2(-dy,-local_x)))
        flip_pitch=165-abs(degrees(atan2(-local_z,-hypot(local_x,dy))))
        clearance=min(170-shoulder,max(principal,min(flip_yaw,flip_pitch)))
        return clearance,(cu*dx-su*dy,su*dx+cu*dy,dz)

    options=[]
    for bend in (-1,1):
        for elbow in (-1,1):
            result=differential_evolution(lambda u:-geometry(u,bend,elbow)[0],[(-yaw,yaw),(0,1)],
                                          popsize=28,tol=1e-10,rng=502053,polish=True)
            clearance,direction=geometry(result.x,bend,elbow)
            options.append((clearance,direction,bend,elbow))
    for clearance,direction,bend,elbow in sorted(options,key=lambda row:-row[0]):
        if direction is None:
            continue
        for scale in (10**12,10**9):
            ray=[round(component*scale) for component in direction]
            rec=heading(q,ray)
            if rec["strict_status"]=="YES" and verify_heading(q,ray,rec):
                return {"grade":"YES","physical_id":q.identity,"ray":ray,"proof":rec,
                        "proposal_clearance_degrees":clearance,"bend":bend,"elbow":elbow}
    return {"grade":"OPEN","physical_id":q.identity,"reason":"all experimental directions abstained"}


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--residuals",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--reverse",action="store_true")
    a=cli.parse_args()
    with gzip.open(a.residuals,"rt") as stream:
        rows=[json.loads(r) for r in stream]
    if a.reverse:
        rows.reverse()
    outcomes=[]
    for row in rows:
        raw={k:row[k] for k in ("abc","p","stops")}
        decision=experiment(raw)
        if decision.get("physical_id") not in (None,row["physical_id"]):
            raise ValueError("post-freeze residual physical ID changed")
        outcomes.append({"request":raw,"original":"OPEN","destination":row["destinations"],**decision})
    write(a.out,seal({"scope":"separate post-freeze research, original automatic reach release preserved",
                      "seed":502053,"reverse":a.reverse,"outcomes":outcomes}))
    print("Experimental position proofs:",sum(r["grade"]=="YES" for r in outcomes),"/",len(rows))


if __name__=="__main__":
    main()
