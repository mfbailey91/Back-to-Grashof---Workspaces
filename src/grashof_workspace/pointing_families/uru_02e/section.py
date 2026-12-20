"""Build a conservative two-dimensional URU section from certified tiles."""
from __future__ import annotations

import hashlib
import heapq
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Any

import numpy as np

from .bounds import Frame, Inner, Interval, exclusion, inside, rational_interval

STOP_DEGREES = ((-60.,60.),(-135.,120.),(15.,145.),(-165.,165.),(-165.,165.))
_REVISION = "bounded-v1"


@dataclass(frozen=True, slots=True)
class SectionSpec:
    name: str
    lengths: tuple[float,float,float]
    bearing_xy: tuple[float,float]
    n: int
    shift: int
    seam: float
    depth: int = 8
    angular: int = 48
    max_nodes: int = 70000

    def __post_init__(self) -> None:
        if self.n<1 or self.shift not in (0,1) or not 0<=self.depth<=12:
            raise ValueError("invalid section grid or offset")
        if self.angular<8 or self.max_nodes<1:
            raise ValueError("invalid frozen budgets")
        if (len(self.lengths)!=3 or min(self.lengths)<=0 or not all(map(math.isfinite,self.lengths))
                or len(self.bearing_xy)!=2 or not all(map(math.isfinite,self.bearing_xy))
                or not any(self.bearing_xy) or not math.isfinite(self.seam)):
            raise ValueError("invalid section geometry")

    @property
    def unit(self) -> int:
        return self.n*(1<<(self.depth+1))

    @property
    def length(self) -> Fraction:
        return sum(map(Fraction,self.lengths),Fraction())

    def point(self,r: float,z: float) -> tuple[float,float,float]:
        denominator=math.hypot(*self.bearing_xy)
        return r*(self.bearing_xy[0]/denominator),r*(self.bearing_xy[1]/denominator),z


Rect = tuple[int,int,int,int]


def canonical(value: Any) -> bytes:
    return (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def root_cells(spec: SectionSpec) -> list[tuple[str,Rect]]:
    unit=spec.unit
    step=1<<(spec.depth+1)
    offset=spec.shift*(step//2)
    r=sorted({0,unit,*(x for x in range(offset,unit,step))})
    z=sorted({-unit,unit,*(x for x in range(-unit+offset,unit,step))})
    return [(f"{i}:{j}",(x,y,v,w)) for i,(x,v) in enumerate(pairwise(r))
            for j,(y,w) in enumerate(pairwise(z))]


def children(bounds: Rect) -> tuple[Rect,Rect,Rect,Rect]:
    x,y,v,w=bounds
    u,z=(x+v)//2,(y+w)//2
    return (x,y,u,z),(u,y,v,z),(x,z,u,w),(u,z,v,w)


def physical_rect(spec: SectionSpec, rect: Rect) -> tuple[Fraction,Fraction,Fraction,Fraction]:
    x,y,v,w=rect
    scale=spec.length/spec.unit
    return x*scale,y*scale,v*scale,w*scale


def spatial_intervals(rect: tuple[Fraction,Fraction,Fraction,Fraction]) -> tuple[Interval,Interval]:
    r0,z0,r1,z1=map(rational_interval,rect)
    return Interval(r0.lo,r1.hi),Interval(z0.lo,z1.hi)


@dataclass(slots=True)
class CandidatePool:
    frame: Frame
    angles: np.ndarray
    rapid_yaw: np.ndarray
    trig: tuple[np.ndarray,...]

    @classmethod
    def make(cls,spec: SectionSpec,frame: Frame) -> CandidatePool:
        angles=np.radians(STOP_DEGREES[:2])
        lo,hi=angles.T
        pad=2e-8
        u=np.linspace(lo[0]+pad,hi[0]-pad,5 if spec.angular<96 else 9)
        s=np.linspace(lo[1]+pad,hi[1]-pad,10 if spec.angular<96 else 22)
        x,y=spec.bearing_xy
        front=math.atan2(y,x)
        back=math.remainder(front+math.pi,math.tau)
        rapid=np.unique([lo[0]+pad,hi[0]-pad,0.,
                        float(np.clip(front,lo[0]+pad,hi[0]-pad)),
                        float(np.clip(back,lo[0]+pad,hi[0]-pad))])
        u=np.unique(np.r_[u,rapid])
        u,s=np.meshgrid(u,s,indexing="ij")
        pairs=np.column_stack((u.ravel(),s.ravel()))
        return cls(frame,pairs,rapid,cls.geometry(frame,pairs))

    @staticmethod
    def geometry(frame: Frame,pairs: np.ndarray) -> tuple[np.ndarray,...]:
        dx,dy=(math.fsum((xy.lo,xy.hi))/2 for xy in frame.direction)
        u,s=pairs.T
        return dx*np.cos(u)+dy*np.sin(u), -dx*np.sin(u)+dy*np.cos(u),np.cos(s),np.sin(s)

    def events(self,r: float,z: float) -> np.ndarray:
        """Candidate sample points between the fixed-yaw line events."""
        a,b,c=self.frame.lengths
        dx,dy=(math.fsum((xy.lo,xy.hi))/2 for xy in self.frame.direction)
        lo,hi=map(math.radians,STOP_DEGREES[1])
        k=(r*r+z*z+a*a-b*b-c*c)/2
        rows: list[tuple[float,float]]=[]
        for u in self.rapid_yaw:
            h=r*(dx*math.cos(u)+dy*math.sin(u))
            j=r*(-dx*math.sin(u)+dy*math.cos(u))
            length=math.hypot(h,z)
            if length==0. or abs(j)>c:
                continue
            ellipse=math.sqrt(max(0.,c*c-j*j))
            lines=[(1.,0.,(k+b*sign*ellipse)/a) for sign in (-1,1)]
            for endpoint in STOP_DEGREES[2]:
                angle=math.radians(endpoint)
                co,si=math.cos(angle),math.sin(angle)
                lines.append((co+a/b,si,a*co+b+k/b))
            y_factor=math.tan(math.pi/12)
            lines += [(1.,0.,(k+sign*b*j/y_factor)/a) for sign in (-1,1)]
            f_threshold=max(0.,(c*math.cos(math.pi/12))**2-j*j)
            lines += [(1.,0.,(k+sign*b*math.sqrt(f_threshold))/a) for sign in (-1,1)]
            cuts=[lo,hi]
            for alpha,beta,value in lines:
                x=alpha*h-beta*z
                y=-alpha*z-beta*h
                radius=math.hypot(x,y)
                if abs(value)>radius or radius==0.:
                    continue
                phase=math.atan2(y,x)
                angle=math.acos(np.clip(value/radius,-1.,1.))
                for joint in (phase-angle,phase+angle):
                    joint=lo+(joint-lo)%math.tau
                    if lo<joint<hi:
                        cuts.append(joint)
            cuts=sorted(set(cuts))
            pitches=[.5*(a0+b0) for a0,b0 in pairwise(cuts)]
            rows.extend((float(u),s) for s in pitches)
        return np.asarray(rows,dtype=np.float64).reshape((-1,2))

    def candidates(self,r: float,z: float,pairs: np.ndarray,geom: tuple[np.ndarray,...]) -> list[Inner]:
        if not len(pairs):
            return []
        a,b,c=self.frame.lengths
        h,j,cs,ss=geom
        h,j=r*h,r*j
        p,t=h*cs-z*ss,-h*ss-z*cs
        k=(r*r+z*z+a*a-b*b-c*c)/2.
        x=(k-a*p)/b
        f=c*c-j*j-x*x
        aa,bb=b+x,p-a
        rows: list[tuple[float,Inner]]=[]
        for sigma in (-1,1):
            v=sigma*np.sqrt(np.maximum(0.,f))
            e=np.arctan2(t*aa-bb*v,bb*aa+t*v)
            for epsilon in (1,-1):
                yaw=np.arctan2(epsilon*j,epsilon*x)
                pitch=np.arctan2(v,epsilon*np.hypot(x,j))
                minimum=np.minimum.reduce([np.arcsin(np.sqrt(np.clip(f/(c*c),0.,1.))),
                                           e-math.radians(15.),math.radians(145.)-e,
                                           math.radians(165.)-np.abs(yaw),
                                           math.radians(165.)-np.abs(pitch)])
                valid=np.flatnonzero(minimum>0.)
                if len(valid):
                    ordered=valid[np.argsort(-minimum[valid],kind="stable")[:8]]
                    rows.extend((float(minimum[i]),Inner(math.tan(pairs[i,0]/2),
                                math.tan(pairs[i,1]/2),sigma,epsilon)) for i in ordered)
        return [record for _,record in sorted(rows,key=lambda pair:-pair[0])]


def build_section(spec: SectionSpec) -> dict[str,Any]:
    """A deterministic branch-and-bound spatial partition with no probe input."""
    f=Frame.make(spec.lengths,spec.bearing_xy)
    pool=CandidatePool.make(spec,f)
    leaves: dict[str,dict[str,Any]]={}
    queue: list[tuple[float,str,Rect,int,Inner|None]]=[]
    metrics: Counter[str]=Counter()

    def evaluate(key: str,rect: Rect,level: int,parent: Inner|None) -> None:
        metrics["visits"]+=1
        physical=physical_rect(spec,rect)
        enclosure=spatial_intervals(physical)
        r,z=((enclosure[0].lo+enclosure[0].hi)/2,(enclosure[1].lo+enclosure[1].hi)/2)
        candidate=None
        found=False
        if parent is not None and inside(f,enclosure,parent):
            candidate=parent
        if candidate is None:
            for offer in pool.candidates(r,z,pool.angles,pool.trig):
                if not found:
                    parent=offer
                found=True
                if inside(f,enclosure,offer):
                    candidate=offer
                    break
        proof=None
        if candidate is None:
            metrics["exclusion_calls"]+=1
            proof=exclusion(f,physical,spec.angular)
        if candidate is None and proof is None:
            pairs=pool.events(r,z)
            metrics["event_slices"]+=len(pool.rapid_yaw)
            for offer in pool.candidates(r,z,pairs,pool.geometry(f,pairs)):
                if not found:
                    parent=offer
                found=True
                if inside(f,enclosure,offer):
                    candidate=offer
                    break
        if candidate is not None:
            leaves[key]={"id":key,"rect":rect,"state":"IN","proof":asdict(candidate)}
        elif proof is not None:
            leaves[key]={"id":key,"rect":rect,"state":"OUT","proof":asdict(proof)}
            metrics["excluded_angular_visits"]+=proof.visits
        else:
            leaves[key]={"id":key,"rect":rect,"state":"OPEN","reason":"unexcluded spatial and angular remainder"}
            if level<spec.depth:
                # Fast positive slices move forward in the queue. Spatial
                # level dominates, so unresolved all-out borders are visited too.
                priority=level+(0 if found else .5)
                heapq.heappush(queue,(priority,key,rect,level,parent))

    for key,rect in root_cells(spec):
        evaluate(key,rect,0,None)
    checkpoint=dict(Counter(c["state"] for c in leaves.values()))
    while queue and metrics["visits"]+4<=spec.max_nodes:
        _,key,rect,level,parent=heapq.heappop(queue)
        del leaves[key]
        for i,sub in enumerate(children(rect)):
            evaluate(f"{key}/{i}",sub,level+1,parent)
    metrics["open_frontier"]=len(queue)
    ordered=[leaves[key] for key in sorted(leaves)]
    areas: Counter[str]=Counter()
    for leaf in ordered:
        x,y,v,w=leaf["rect"]
        areas[leaf["state"]]+=(v-x)*(w-y)
    return {
        "schema":"uru.02e.section.v1","algorithm":_REVISION,"spec":asdict(spec),
        "units":"model_length","frame":"Family A base XYZ","stops_deg":STOP_DEGREES,
        "grid":{"unit":spec.unit,"step_physical":str(spec.length/spec.unit),"domain":[0,-spec.unit,spec.unit,spec.unit]},
        "ideal_shell":{"inner":max(0.,2*max(spec.lengths)-float(spec.length)),"outer":float(spec.length)},
        "cells":ordered,
        "geometry":{"encoding":"axis-aligned filled rectangles on integer grid; both overlay and inner share plane",
                    "inner":[cell["id"] for cell in ordered if cell["state"]=="IN"],
                    "outer":[cell["id"] for cell in ordered if cell["state"]!="OUT"]},
        "area_units_squared":dict(areas),"checkpoint_counts":checkpoint,"metrics":dict(metrics),
        "boundaries":"Closed tile certificates. A boundary belongs to every listed incident tile.",
    }


def seal(data: dict[str,Any]) -> dict[str,Any]:
    return {**data,"sha256":hashlib.sha256(canonical(data)).hexdigest()}
