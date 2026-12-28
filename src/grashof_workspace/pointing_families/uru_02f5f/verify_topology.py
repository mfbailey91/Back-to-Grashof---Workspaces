"""Read a full radial topology cover without importing its producer."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f.request import FULL_POINTING, digest
from ..uru_02f1.request import physical_input
from ..uru_02f5c.verify_disk import verify as verify_disk
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5e.registry import physical_id


ARMS={(Q(8,5),Q(6,5),Q(1,5)):"02",
      (Q(19,10),Q(9,10),Q(1,5)):"06",
      (Q(31,20),Q(7,5),Q(1,20)):"10"}
RECEIPT="uru.02f5f.topology-cover.v1"


def n(x):
    return I.point(Q(x))


def ratio(A,B):
    if B.lo<=0:
        raise ValueError("uncertain denominator in closed box")
    return A*I(1/B.hi,1/B.lo)


def strictroot(value):
    if value.lo<=0:
        raise ValueError("uncertain radical in closed box")
    return root(value)


def contains(outer,inner):
    return outer.lo<=inner.lo<=inner.hi<=outer.hi


def scope(physical):
    row=five_axis(physical)
    lengths=tuple(map(Q,row["abc"]))
    j1,j2,j3,j4,j5=(tuple(map(Q,raw)) if not isinstance(raw[0],(tuple,list))
                        else tuple(tuple(map(Q,v)) for v in raw) for raw in row["stops"])
    if (lengths not in ARMS or (j1,j2,j3,j4,j5)!=
            ((-13,13),(-170,170),((-175,-120),(120,175)),(-165,165),(-165,165))
            or tuple(map(Q,physical["stops_deg"][5]))!=(-360,360)):
        raise ValueError("foreign calibrated topology or task")
    return ARMS[lengths],lengths


def data(physical):
    name,(a,b,c)=scope(physical)
    A,D=trig(Q(10),True)
    C,T=trig(Q(15),True)
    Y=ratio(n(c),trig(Q(13),True)[1])
    M=strictroot(n((a-b)**2+a*b))
    m=strictroot(n((a-b)**2)+trig(Q(175,2),True)[0].square().scale(4*a*b))
    fold=strictroot(n(a*a-b*b)+C.square().scale(b*b))-C.scale(b)
    radial=n(c)+(fold if name=="06" else m)
    R0=I(max(radial.lo,Y.lo),max(radial.hi,Y.hi))
    R1=M-n(c)
    if R0.hi>=R1.lo or (trig(Q(66),True)[1]-n(b/a)).lo<=0:
        raise ValueError("missing strict radial width or acute upper-arm guard")
    return name,(a,b,c),A,D,C,T,Y,R0,R1,M


def strict_constants(d):
    name,(a,b,c),C,S,_,_,_,r0,r1,M=d
    checks={"positive_shell_width":r1-r0}
    if name=="06":
        K=n(a*a-b*b)
        s10=C.scale(a)-strictroot(n(b*b)-S.square().scale(a*a))
        begin=n(r0.lo-c)
        checks.update({
            "upper_arm_opening":K-M.square(),
            "shoulder_domain_width":s10-begin,
            "central_join_within_shell":r1-s10-n(c),
            "shoulder_supremum_under_three_tenths":n(".3")-n(c)-(s10+n(c))*trig(Q(4),True)[1],
            "lower_upper_arm_angle":trig(Q(6),True)[0]-ratio(begin.square()+K,begin.scale(2*a)),
            "derivative_of_double_shoulder_in_radius":r0.square()-n(c*c)-s10.square()-s10.scale(2*c)*S,
        })
    return checks


def examine(d, box):
    arm,(a,b,c),C,S,_,T,yaw,r0,r1,_=d
    s,t,P=box
    s2=s.square()
    K=n(a*a-b*b)
    height=strictroot((n((a+b)**2)-s2)*(s2-n((a-b)**2)))
    hbeta=ratio(height,s.scale(2*b))
    hgamma=ratio(height,s.scale(2*a))
    cbeta=ratio(s2-K,s.scale(2*b))
    cgamma=ratio(s2+K,s.scale(2*a))
    radial=s2+n(c*c)+(t*height-P*(s2-K)).scale(c/b)
    derivative=n(1)-P.scale(c/b)+ratio(t*(n(a*a+b*b)-s2),height).scale(c/b)
    check={"strict_wrist_radius_derivative":derivative}
    if arm!="06":
        check["separated_shoulders"]=hgamma-S
    if radial.hi<r0.lo**2 or radial.lo>r1.hi**2:
        return check
    sb_div=ratio(n(1)+ratio(K,s2),hbeta).scale(-1/(2*b))
    sg_div=ratio(ratio(K,s2)-n(1),hgamma).scale(1/(2*a))

    def endpoint(sign):
        co=cgamma*C-hgamma*S.scale(sign)
        si=hgamma*C+cgamma*S.scale(sign)
        vcos=cbeta*co+hbeta*si
        vsin=hbeta*co-cbeta*si
        x=s*co+(-P*vcos+t*vsin).scale(c)
        z=s*si+(P*vsin+t*vcos).scale(c)
        dx=co-s*si*sg_div+(P*vsin+t*vcos)*(sb_div-sg_div).scale(c)
        dz=si+s*co*sg_div+(P*vcos-t*vsin)*(sb_div-sg_div).scale(c)
        return x,z,dx,dz

    xm,zm,_,dzm=endpoint(-1)
    xp,zp,dxp,_=endpoint(1)
    check.update(forward_lower=xm,forward_upper=xp)
    if arm=="02":
        check.update(strictly_above_equator=zm,mixed_miss_yaw_envelope=yaw.square()-xm.square()-T.square().scale(c*c))
    elif arm=="06":
        check.update(above_reflected_band=zm+n(".3"),polar_yaw_margin=xp-yaw,
                     above_shoulder_band=zp-n(".3"),opening_central_band=dzm)
    else:
        check["strictly_above_equator"]=zm
        if s.lo<=Q("0.65"):
            check["no_polar_below_threshold"]=yaw.square()-xp.square()-T.square().scale(c*c)
        if s.hi>=Q("0.65"):
            check["monotonic_polar_margin"]=dxp
    return check


def admit_box(d, cell, margins):
    # Independent arithmetic can leave a wide producer box ambiguous. A
    # separate bounded subdivision rechecks that *entire* box.
    todo=[(cell,0)]
    visited=0
    while todo:
        part,depth=todo.pop()
        visited+=1
        try:
            values=examine(d,part)
        except ValueError:
            values={}
        if values and all(v.lo>0 for v in values.values()):
            for key,interval in values.items():
                margins[key]=min(interval.lo,margins.get(key,interval.lo))
            continue
        if visited>2_048 or depth>24:
            raise ValueError(f"unproved topology leaf near {part[0].json()}")
        weights=(8,1,2)
        axis=max(range(3),key=lambda j:(part[j].hi-part[j].lo)*weights[j])
        side=part[axis]
        mid=(side.lo+side.hi)/2
        for half in (I(side.lo,mid),I(mid,side.hi)):
            todo.append((part[:axis]+(half,)+part[axis+1:],depth+1))
    return visited


def reopen(physical, packet):
    """Validate every leaf and the full closure of the wrist-failure parameter box."""
    expected={"schema","cover","physical_id","box","predicate","sha256"}
    if (set(packet)!=expected or packet["schema"]!=RECEIPT or packet["physical_id"]!=physical_id(physical)
            or packet["predicate"]!="complete signed failure bands"
            or packet["sha256"]!=digest({key:v for key,v in packet.items() if key!="sha256"})):
        raise ValueError("foreign or changed topology cover")
    d=data(physical)
    arm,(_,_,c),_,_,C,T,_,r0,r1,M=d
    box=tuple(I(*map(Q,values)) for values in packet["box"])
    true_box=(I(r0.lo-c,M.hi),I(-T.hi,T.hi),I(C.square().lo,Q(1)))
    if len(box)!=3 or not all(contains(outer,inner) for outer,inner in zip(box,true_box,strict=True)):
        raise ValueError("topology cover omitted part of the closed physical parameter domain")
    tokens=packet["cover"]
    if not isinstance(tokens,str) or not 1<=len(tokens)<=100_000:
        raise ValueError("invalid topology partition")
    margins={}
    pending=[(box,0)]
    leaves=0
    read_boxes=0
    for token in tokens:
        if not pending:
            raise ValueError("orphan topology partition leaf")
        cell,depth=pending.pop()
        if token==".":
            read_boxes+=admit_box(d,cell,margins)
            if read_boxes>100_000:
                raise ValueError("independent topology cover exhausted its global check budget")
            leaves+=1
            continue
        if token not in "012" or depth>=64:
            raise ValueError("invalid topology subdivision")
        axis=int(token)
        edge=cell[axis]
        midpoint=(edge.lo+edge.hi)/2
        for half in (I(midpoint,edge.hi),I(edge.lo,midpoint)):
            pending.append((cell[:axis]+(half,)+cell[axis+1:],depth+1))
    if pending:
        raise ValueError("topology partition has a gap")
    additional=strict_constants(d)
    if not all(v.lo>0 for v in additional.values()):
        raise ValueError("independent global topology constant failed")
    margins.update({k:v.lo for k,v in additional.items()})
    expected_topology = {"02":"whole-shell-and-wedge","06":"one-central-two-polar","10":"one-central-two-polar"}
    return {"physical_id":packet["physical_id"],"proof":packet["sha256"],"arm":arm,
            "negative_sheet":expected_topology[arm],"leaf_count":leaves,"read_boxes":read_boxes,
            "strict_lower_bounds":{k:str(v) for k,v in margins.items()},
            "radius":[r0.json(),r1.json()],
            "scope":"conditional on the common radial, yaw and simultaneous-wrist vetoes"}


def barrier(d, radius_squared):
    """Independent interval height of the interior blocking graph, when in the domain."""
    _,(a,b,c),_,_,_,_,_,_,_,_=d
    K=a*a-b*b
    # Solve for s² at the exact opposite-forearm ray.
    s2=n((b*(radius_squared-c*c)-c*K)/(b-c))
    length=strictroot(s2)
    signed_area=strictroot((n((a+b)**2)-s2)*(s2-n((a-b)**2)))
    return ratio((s2.scale(b)+n(c*K))*signed_area,s2.scale(2*a*b)),length


def verify_witness(physical,row):
    arm,(a,b,c),_,_,_,_,Y,r0,r1,_=data(physical)
    tip=tuple(map(Q,row["tip"]))
    x,y,z=tip
    if y!=0 or x==0 or abs(x)<Y.hi:
        raise ValueError("component witness outside the certified azimuth path")
    r2=x*x+z*z
    if not r0.hi**2<=r2<=r1.lo**2:
        raise ValueError("component witness outside its radial interval")
    if row["band"]=="positive":
        accept=x>0 and z==0
    elif row["band"]=="negative-central":
        accept=x<0 and z==0
        if arm=="06":
            C,S=trig(Q(10),True)
            reach=C.scale(a)-strictroot(n(b*b)-S.square().scale(a*a))+n(c)
            accept=accept and r2>=reach.hi**2
    elif arm in ("06","10") and row["band"] in ("negative-upper","negative-lower"):
        height,_=barrier(data(physical),r2)
        accept=x<0 and ((z>height.hi) if row["band"]=="negative-upper" else (-z>height.hi))
    else:
        accept=False
    q=physical_input({**five_axis(physical),"p":list(map(str,tip))})
    if (not accept or row["request"]!=q.identity or row["task_id"]!=q.task_id(FULL_POINTING)
            or row["disk"]["strict_status"]!="YES"
            or not verify_disk(q,row["disk"])):
        raise ValueError("component witness failed its independent topology and disk proof")
    return True
