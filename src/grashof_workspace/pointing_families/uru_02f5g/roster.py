"""Rebuild stage inputs using the reviewed physical roster and a fixed tip draw."""
import csv
from fractions import Fraction as Q
from itertools import product
from math import cos, radians, sin, sqrt
from random import Random

from ..uru_02f.request import digest
from .scope import ARMS,admits,profile


def seal(body):
    return {**body,"sha256":digest(body)}


def rows(path, *, events=False):
    with path.open(newline="") as file:
        source=list(csv.DictReader(file))
    named=[]
    for row in source:
        lengths=ARMS[row["arm"]] if events else tuple(Q(row[k]) for k in ("a","b","c"))
        if lengths!=ARMS[row["arm"]]:
            raise ValueError("reviewed ordered geometry mismatch")
        S,W4,W5=tuple(Q(row[name]) for name in ("S_deg","W4_deg","W5_deg"))
        model=admits(profile(lengths,(S,W4,W5)))
        if model.identity!=row["physical_id"]:
            raise ValueError("changed exact physical profile in roster")
        named.append({**row,"physical":model.physical})
    if len({row["physical_id"] for row in named})!=len(named):
        raise ValueError("duplicate registered calibration")
    return named


def _quantized(values):
    return [str(Q(round(value*10**9),10**9)) for value in values]


def for_arm(lengths,seed):
    a,b,c=map(float,lengths)
    M=sqrt((a-b)**2+a*b)
    m=sqrt(a*a+b*b+2*a*b*cos(radians(175)))
    h0=c/sin(radians(13))
    floor=max(h0,m+c)
    R=M-c
    random=Random(seed)
    samples=[]
    for sx,sy,sz in product((-1,1),repeat=3):
        # Positive and negative offsets are both registered in every octant.
        for side in (-1,1):
            yaw=sin(radians(13))
            d=cos(radians(13))
            margin=random.uniform(.0004,.002)
            y=.012*(R-floor)+.004
            x=(c+d*y)/yaw+side*margin
            z=.46*sqrt(max(.001,R*R-x*x-y*y))+.02
            samples.append(["yaw",side,_quantized((sx*x,sy*y,sz*z))])
            x=floor+.6*(R-floor)
            r=R+side*margin
            z=sqrt(max(.0001,r*r-x*x-y*y))
            samples.append(["radial",side,_quantized((sx*x,sy*y,sz*z))])
            x=floor+(.42+side*.16)*(R-floor)
            samples.append(["interior",side,_quantized((sx*x,sy*y,sz*.16*sqrt(R*R-x*x)))])
            # Opposite-forearm graph provides a physical starting bearing for
            # mixed challenges. This is a coordinate draw, never a grade.
            r=floor+.82*(R-floor)
            K=a*a-b*b
            s2=(b*(r*r-c*c)-c*K)/(b-c)
            signed_area=sqrt(max(0,((a+b)**2-s2)*(s2-(a-b)**2)))
            hstar=(b*s2+c*K)*signed_area/(2*a*b*s2)
            z=min(hstar,.88*sqrt(r*r-h0*h0))+side*margin
            x=sqrt(max(.001,r*r-z*z-y*y))
            samples.append(["mixed",side,_quantized((sx*x,sy*y,sz*z))])
    if len(samples)!=64 or len({tuple(row[2]) for row in samples})!=len(samples):
        raise ValueError("duplicated physical draw")
    return samples


def freeze(kit):
    sweep=rows(kit/"contracts/stop_sweep.csv")
    events=rows(kit/"contracts/event_brackets.csv",events=True)
    if len(sweep)!=90 or len(events)!=18:
        raise ValueError("roster denominator changed")
    by_arm={name:for_arm(lengths,202612210+i) for i,(name,lengths) in enumerate(ARMS.items())}
    return seal({"schema":"uru.02f5g.physical-roster.v1","seed_base":202612210,
                 "sweep":sweep,"events":events,"tips":by_arm,"requests":64*len(sweep)})
