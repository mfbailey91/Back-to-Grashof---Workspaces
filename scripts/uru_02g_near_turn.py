"""Test physically generated opposite-forearm directions on the original G1 OPENs."""
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import asin,atan2,cos,hypot,pi,sin,sqrt
from pathlib import Path
from sys import argv

from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f5c.missing import GeneralGeometry,primitive
from grashof_workspace.pointing_families.uru_02f5f import baseline as io
from grashof_workspace.pointing_families.uru_02f5g import disk_cover
from grashof_workspace.pointing_families.uru_02f5g.scope import admits


def trial(inputs):
    row,physical=inputs
    model=admits(physical)
    tip=tuple(map(Q,row["tip"]))
    a,b,c=map(float,model.lengths)
    x,y,z=map(float,tip)
    sign_z=-1 if z<0 else 1
    z=abs(z)
    r2=x*x+y*y+z*z
    q=model.query(tip)
    result=None
    if x<0:
        S,U,V=map(float,model.half_ranges)
        arm2=a*a+b*b
        K=a*a-b*b
        m2=(a-b)**2+4*a*b*cos(175*pi/360)**2
        M2=arm2-a*b
        h=hypot(x,y)
        signed=atan2(y,x)
        directions=[]
        for offset1 in (0,-.95,.95,-.75,.75,-.40,.40):
            for offset2 in (0,-.95,.95,-.75,.75,-.40,.40):
                xi,psi=offset1*(180-V)*pi/180,offset2*(180-U)*pi/180
                t,P,ell=sin(xi),cos(xi)*cos(psi),cos(xi)*sin(psi)
                lo,hi=m2,M2
                for _ in range(48):
                    ss=(lo+hi)/2
                    hbeta=sqrt(max(0, (2*a*b)**2-(ss-arm2)**2))
                    radial=ss+c*c+c/b*(-P*(ss-K)+t*hbeta)
                    if radial<r2:
                        lo=ss
                    else:
                        hi=ss
                s=sqrt((lo+hi)/2)
                cb=(s*s-K)/(2*b*s)
                if abs(cb)>=1:
                    continue
                sb=sqrt(1-cb*cb)
                u,v=-P*cb+t*sb,P*sb+t*cb
                X,Vt=s+c*u,c*v
                projected=hypot(X,Vt)
                if abs(z)>=projected:
                    continue
                theta=asin(z/projected)-atan2(Vt,X)
                phi=signed-atan2(c*ell,X*cos(theta)-Vt*sin(theta))
                axial=u*cos(theta)-v*sin(theta)
                dz=u*sin(theta)+v*cos(theta)
                directions.append((axial*cos(phi)-ell*sin(phi),axial*sin(phi)+ell*cos(phi),sign_z*dz))
        approximate=GeneralGeometry(q)
        for vector in sorted(directions,key=approximate.margin)[:8]:
            ray=list(primitive(vector,10**11))
            packet=heading(q,ray)
            if packet["strict_status"]=="NO":
                if not verify_heading(q,ray,packet):
                    raise ValueError("proposed strict all-assembly heading did not reopen")
                result={"ray":ray,"proof":packet}
                break
    if result is None:
        retry=disk_cover.propose(model,tip,budget=12000,max_depth=24)
        if not disk_cover.verify(model,tip,retry):
            raise ValueError("supplemental disk did not reopen")
    else:
        retry=None
    grade="NO" if result else retry["grade"]
    return io.seal({"origin":row["sha256"],"physical_id":model.identity,"request":row["request"],
                 "tip":row["tip"],"grade":grade,"attempt":result,"disk_retry":retry})


def run():
    g1,out=map(Path,argv[1:])
    roster=io.read(g1/"physical-roster.json")
    models={r["physical_id"]:r["physical"] for r in roster["sweep"]}
    pending=[r for r in io.read_stream(g1/"points.jsonl.gz") if r["combined"]=="OPEN"]
    with ProcessPoolExecutor(max_workers=4) as pool:
        rows=list(pool.map(trial,[(r,models[r["physical_id"]]) for r in pending]))
    io.write(out,io.seal({"reason":"recovery of earlier bounded-disk OPENs by exact opposing-forearm directions on both height signs",
             "count":len(rows),"strict_no":sum(r["grade"]=="NO" for r in rows),"disk_yes":sum(r["grade"]=="YES" for r in rows),"rows":rows}))
    print("strict NO",sum(r["grade"]=="NO" for r in rows),"disk YES",sum(r["grade"]=="YES" for r in rows),"of",len(rows))


if __name__=="__main__":
    run()
