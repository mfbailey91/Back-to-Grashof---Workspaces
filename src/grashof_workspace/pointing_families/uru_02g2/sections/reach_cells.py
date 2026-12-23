"""Partial reach enclosures with continuous cell certificates."""
from fractions import Fraction as Q
from itertools import product

from ...uru_02f._predicate_math import trig
from ...uru_02f5e import narrow, typical_verify
from ...uru_02f5e.registry import physical_id
from .events import P,clipped_root
from .reach_distance import admit,distance


def children(box):
    spans=[((a,(a+b)/2),((a+b)/2,b)) for a,b in box]
    return product(*spans)


def measure(box):
    return (box[0][1]-box[0][0])*(box[1][1]-box[1][0])*(box[2][1]-box[2][0])


def _radial(box):
    lower=sum(min(a*a,b*b) if (a>0 or b<0) else 0 for a,b in box)
    upper=sum(max(a*a,b*b) for a,b in box)
    return lower,upper


def _typical(chart,box):
    center=tuple((a+b)/2 for a,b in box)
    radius=clipped_root(P(sum(((b-a)/2)**2 for a,b in box)))
    bounds,_=distance(chart,center)
    r=clipped_root(bounds)
    lo,hi=max(0,r.lo-radius.hi),r.hi+radius.hi
    c=chart.lengths[-1]
    if hi<=c:
        return "YES","entire-cell-in-tool-ball-offset",lo,hi,center
    if lo>c:
        return "NO","entire-cell-outside-tool-ball-offset",lo,hi,center
    return "OPEN","distance-enclosure-meets-limit",lo,hi,center


def _narrow(data,box):
    c,m,M,cosine,sine=data
    lo2,hi2=_radial(box)
    radial_lo=max(0,m.lo-c,c-M.hi)
    radial_hi=M.hi+c
    if hi2<radial_lo**2:
        return "NO","strict-inner-radius",lo2,hi2,None
    if lo2>radial_hi**2:
        return "NO","strict-outer-radius",lo2,hi2,None
    x0,x1=box[0]
    y0,_=box[1]
    gap=cosine.scale(y0)-sine.scale(max(abs(x0),abs(x1)))
    if gap.lo>c:
        return "NO","strict-signed-yaw-distance",gap.lo,gap.hi,None
    return "OPEN","necessary-stop-bounds-only",lo2,hi2,None


def enclosure(physical, variant, *, depth):
    lengths=tuple(map(Q,physical["abc"]))
    total=sum(lengths)
    if variant=="typical90":
        chart=admit(physical)
        classify=lambda box:_typical(chart,box)
        base=((-total,total),(Q(0),total),(Q(0),total))
        multiplier=4
    elif variant=="narrow":
        if narrow.describe(physical) is None:
            raise ValueError("adaptive reach enclosure requires registered Narrow")
        a,b,c=lengths
        cosine,sine=trig(Q(13),True)
        m=clipped_root(P(a*a+b*b)+trig(Q(175),True)[0].scale(2*a*b))
        M=clipped_root(P(a*a+b*b-a*b))
        data=(c,m,M,cosine,sine)
        classify=lambda box:_narrow(data,box)
        base=((Q(0),total),)*3
        multiplier=8
    else:
        raise ValueError("unsupported reach enclosure variant")
    stack=[("",base)]
    leaves=[]
    totals={key:{"cells":0,"volume_model3":Q(0)} for key in ("YES","NO","OPEN")}
    independently_checked=0
    while stack:
        address,box=stack.pop()
        state,condition,lo,hi,center=classify(box)
        if state=="OPEN" and len(address)<depth:
            stack.extend((address+str(i),parts) for i,parts in
                         reversed(list(enumerate(children(box)))))
            continue
        if variant=="typical90" and state!="OPEN":
            independent=typical_verify.read_point(physical,center)[0]
            if independent!=state:
                raise ValueError("exact reach cell excludes its independently checked center")
            independently_checked+=1
        totals[state]["cells"]+=1
        totals[state]["volume_model3"]+=measure(box)*multiplier
        leaves.append({"path":address,"grade":state,"guard":condition,
                       "bound":[str(lo),str(hi)],"box":[list(map(str,pair)) for pair in box]})
    if sum(row["volume_model3"] for row in totals.values())!=measure(base)*multiplier:
        raise ValueError("reach cells do not partition their admitted frame")
    lower=totals["YES"]["volume_model3"]
    upper=lower+totals["OPEN"]["volume_model3"]
    return {"physical_id":physical_id(physical),"task":"reach","variant":variant,
            "leaf_depth":depth,"reflective_copies":multiplier,"independent_center_reads":independently_checked,
            "root":[list(map(str,pair)) for pair in base],"leaf_partition":leaves,
            "counts":{key:{"cells":row["cells"],"volume_model3":str(row["volume_model3"])}
                      for key,row in totals.items()},
            "material_volume_enclosure_model3":[str(lower),str(upper)],
            "outside_box":"strict geometric upper reach radius or boundary face",
            "interpretation":"Directed distance enclosure or strict necessary exclusion; unresolved cells remain visible."}
