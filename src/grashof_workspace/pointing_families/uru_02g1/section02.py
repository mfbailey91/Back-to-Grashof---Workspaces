"""02 Typical90 RL section around the missed narrow rear passage."""
from fractions import Fraction as Q

import numpy as np

from ..uru_02f._predicate_math import Interval,root,trig
from ..uru_02f5e.registry import CLASSES,make_profile,physical_id
from ..uru_02f5e.typical_verify import read_point
from ..uru_02f5e.sections import slice_mesh


ABC=(Q(8,5),Q(6,5),Q(1,5))
ID=physical_id(make_profile(ABC,CLASSES["typical90"]))
X=Q(-27,20)
Y0,Y1=Q(-1,25),Q(-13,500)
Z0,Z1=Q(-407,200),Q(-389,200)
A,B,C=ABC
P=Interval.point
COS,SIN=trig(Q(10),True)


def prove(profile):
    if physical_id(profile)!=ID:
        raise ValueError("fixed-X chart requires 02 Typical90 reach")
    y,z=Interval(Y0,Y1),Interval(Z0,Z1)
    excess=SIN.scale(-X)+COS*y
    base=P(X*X)+y.square()+z.square()
    radius2=base-excess.square()
    wrist_floor=P(A*A+B*B)-root(P(2)).scale(A*B)
    cap2=base+P(A*A)+z.scale(2*A)
    # The closest yaw-side wrist center is the orthogonal projection along
    # this side. Its radius remains strictly between the elbow shells.
    # The uncut polar cap minimizer is a radial projection onto its outer
    # circle. Its height exceeds a, hence it remains outside the inner shell.
    if min(excess.lo,radius2.lo-wrist_floor.hi,(A+B)**2-radius2.hi,
           -Z1-A,cap2.lo-B*B,A*A-wrist_floor.hi)<=0:
        raise ArithmeticError("local wrist feature guard not established")
    yaw_line=(P(C)-SIN.scale(-X))*Interval(1/COS.hi,1/COS.lo)
    arc_yaw=root(P((B+C)**2-X*X)-yaw_line.square())
    return {"x":str(X),"y":list(map(str,(Y0,Y1))),"z":list(map(str,(Z0,Z1))),
            "side_excess":excess.json(),"projected_wrist_radius_squared":radius2.json(),
            "cap_center_distance_squared":cap2.json(),"side_event_y":yaw_line.json(),
            "join_height":(-P(A)-arc_yaw).json(),
            "formula":"reach when side excess is at most c or distance to the cap center is at most b+c"}


def direct(profile,tip):
    x,y,z=tip
    if x!=X or not Y0<=y<=Y1 or not Z0<=z<=Z1:
        raise ValueError("tip outside the verified local section")
    if physical_id(profile)!=ID:
        raise ValueError("incompatible physical position request")
    clearance=P(C)-SIN.scale(-x)-COS.scale(y)
    cap=(B+C)**2-x*x-y*y-(z+A)**2
    return "YES" if clearance.lo>=0 or cap>=0 else "NO" if clearance.hi<0 else "OPEN"


def evaluate(profile):
    bound=prove(profile)
    checks=[]
    for i in range(21):
        for j in range(21):
            y=Y0+(Y1-Y0)*Q(i,20)
            z=Z0+(Z1-Z0)*Q(j,20)
            tip=X,y,z
            candidate=direct(profile,tip)
            independent=read_point(profile,tip)[0]
            if candidate!=independent:
                raise ValueError("local distance-to-wrist section differs from independent reach")
            checks.append([str(y),str(z),candidate])
    missing=(X,Q(-33,1000),Q(-159,80))
    if direct(profile,missing)!="NO" or read_point(profile,missing)[0]!="NO":
        raise ValueError("named reach exclusion did not reopen")
    return {**bound,"model":ID,"intended_task":"reach","reopened":len(checks),"grid":checks,
            "named_control":{"tip":list(map(str,missing)),"grade":"NO"}}


def figure(path,mesh,result):
    from matplotlib import use
    use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    slices=slice_mesh(mesh,0,float(X))
    segments=np.asarray(slices["segments"])[:,:,1:] if slices["segments"] else np.empty((0,2,2))
    join_y=float(sum(map(Q,result["side_event_y"]))/2)
    join_z=float(sum(map(Q,result["join_height"]))/2)
    ys=np.linspace(join_y,float(Y1),80)
    outer=-float(A)-np.sqrt(float((B+C)**2-X*X)-ys**2)
    fig,ax=plt.subplots(figsize=(6.6,4.8),layout="constrained")
    ax.add_collection(LineCollection(segments,colors="#b34e24",linewidths=1.3,label="Old exported reach section"))
    ax.plot([join_y,join_y],[float(Z0),join_z],color="#046d63",linewidth=2,label="Analytical yaw-side boundary")
    ax.plot(ys,outer,color="#2356a7",linewidth=2,label="Analytical polar-cap boundary")
    ax.scatter([-.033],[-1.9875],color="#282c35",zorder=5,label="Verified unreachable tip")
    ax.set(xlim=(float(Y0),float(Y1)),ylim=(float(Z0),float(Z1)),
           title="Arm 02 Typical90 reach at X = −1.35",xlabel="Y (model units)",ylabel="Z (model units)")
    ax.legend(loc="best",fontsize=8)
    fig.savefig(path,dpi=180)
    plt.close(fig)
