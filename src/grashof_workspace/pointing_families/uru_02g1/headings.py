"""Physical ray proposals for strict branch exclusion.

The negative-sheet rays use the same opposite-forearm construction as
scripts/uru_02g_near_turn.py. Only the candidate proposal uses floating point.
The directed reader checks every branch at the exact request afterward.
"""
from math import asin, atan2, cos, hypot, pi, sin, sqrt

from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5c.missing import GeneralGeometry, primitive
from ..uru_02f5g import points as old


def policy():
    return {"wrist_offsets": ["0", "-.95", ".95", "-.75", ".75", "-.40", ".40"],
            "radial_bisections": 48, "ranked_rays": 8, "include_general": True}


def search(model, tip):
    """Try generic and opposite-forearm headings using only geometry and stops."""
    direct = old.blocked(model, tip)
    if direct["grade"] == "NO":
        return direct
    a,b,c=map(float,model.lengths)
    x,y,z=map(float,tip)
    sign_z=-1 if z<0 else 1
    z=abs(z)
    r2=x*x+y*y+z*z
    q=model.query(tip)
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
                return {"grade": "NO", "method": "exact-directed", "ray": ray, "proof": packet}
    return {"grade": "OPEN", "method": "no-strict-directed-proof", "attempts": policy()}


def anchor_ray(model, tip, anchor, catalog):
    """Use a geometric anchor proposal, then recheck at the actual target stops."""
    from ..uru_02f5f1 import rays, scope

    q = scope.request(model.anchor(), tip, registry=catalog)
    for family in ("mixed", "double-shoulder"):
        candidate = rays.propose(q, family, partition=anchor["proof"]["edges"], max_attempts=96)
        if candidate is None:
            continue
        ray = candidate["ray"]
        actual = model.query(tip)
        proof = heading(actual, ray)
        if proof["strict_status"] == "NO" and verify_heading(actual, ray, proof):
            return {"grade": "NO", "method": "exact-directed", "ray": ray, "proof": proof}
    return None
