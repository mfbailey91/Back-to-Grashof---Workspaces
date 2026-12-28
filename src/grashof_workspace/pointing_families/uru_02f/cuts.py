"""Endpoint and singularity polynomials for every source actuator."""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import TypeAlias

from ..limits import LiftedIntervalSet, LimitProfile, LockedAngle
from .coordinates import Geometry, Q, Quad, Scalar

Unit: TypeAlias = tuple[Fraction,Fraction]
Endpoints: TypeAlias = Mapping[tuple[int,float],Unit]


@dataclass(frozen=True, slots=True,init=False)
class Cut:
    id: str
    alpha: Fraction
    beta: Fraction
    gamma: Fraction
    delta: Fraction

    def __init__(self,id_: str,alpha: Scalar,beta: Scalar,gamma: Scalar,delta: Scalar) -> None:
        object.__setattr__(self,"id",id_)
        for name,value in zip(("alpha","beta","gamma","delta"),(alpha,beta,gamma,delta),strict=True):
            object.__setattr__(self,name,Q(value))

    def graph(self) -> tuple[Fraction,Fraction,Fraction]:
        if not self.alpha:
            raise ValueError("vertical cut has no graph over X")
        return -self.beta/self.alpha,-self.gamma/self.alpha,-self.delta/self.alpha

    def as_dict(self) -> dict[str,object]:
        return {"id":self.id,"coefficients":list(map(str,(self.alpha,self.beta,self.gamma,self.delta)))}


def coefficients(a: Fraction,b: Fraction,c: Fraction,x: Quad) -> Quad:
    return (a*x+b)*x+c


def endpoints(profile: LimitProfile) -> tuple[tuple[int,float],...]:
    r=[]
    for joint,d in enumerate(profile.joints,1):
        domain=d.source_domain()
        if isinstance(domain,LockedAngle):
            r.append((joint,domain.value))
        if isinstance(domain,LiftedIntervalSet):
            r.extend((joint,value) for p in domain.components for value in (p.lower,p.upper))
    return tuple(dict.fromkeys(r))


def directions(profile: LimitProfile, supplied: Endpoints | None) -> tuple[dict[tuple[int,float],Unit],bool]:
    if supplied is not None and set(supplied)-set(endpoints(profile)):
        raise ValueError("exact direction does not name a mapped source endpoint")
    exact=True
    values={}
    for key in endpoints(profile):
        angle=key[1]
        pair=(supplied or {}).get(key)
        if pair is None:
            pair=Q(math.cos(angle)),Q(math.sin(angle))
            exact=False
        else:
            c,s=pair
            if c*c+s*s != 1 or abs(angle)>1e5:
                raise ValueError("unsupported exact source direction")
            if abs(math.remainder(angle-math.atan2(float(s),float(c)),math.tau))>8*max(
                math.ulp(angle),math.ulp(math.tau)
            ):
                raise ValueError("exact direction and source endpoint disagree")
        values[key]=pair
    return values,exact


def build_cuts(g: Geometry, values: Mapping[tuple[int,float],Unit], *, include_seams: bool=True) -> tuple[Cut,...]:
    """Project original endpoint identities and cut their possible sign changes."""
    c,r2,rho=g.c,g.r2,g.rho2
    gain,offset=g.projected
    cuts=[
        Cut("J=0",1,0,0,0),Cut("H=0",1,0,0,-r2),
        Cut("T=0",1,gain*gain,2*gain*offset,offset*offset-rho),
        Cut("V=0",1,1,0,-c*c),Cut("w=0",1,1,0,0),
        Cut("X=0",0,0,1,0),Cut("A=0",0,0,1,g.b),
        Cut("X=-c",0,0,1,c),Cut("X=+c",0,0,1,-c),
        Cut("P=0",0,0,gain,offset),Cut("B=0",0,0,gain,offset-g.a),
    ]
    for (joint,t),(co,si) in values.items():
        label=f"q{joint}@{t.hex()}"
        if joint==1:
            cuts.append(Cut(label,1,0,0,-(g.y*co-g.x*si)**2))
        elif joint==2:
            shift=offset+g.z*si
            cuts.extend((Cut(label,co*co,gain*gain,2*gain*shift,shift*shift-r2*co*co),
                         Cut(label+"/real",0,0,gain,shift)))
        elif joint==3:
            slope=gain-co
            shift=offset-g.a-g.b*co
            cuts.extend((Cut(label,si*si,slope*slope+si*si,2*slope*shift,shift*shift-c*c*si*si),
                         Cut(label+"/real",0,0,slope,shift)))
        elif joint==4:
            cuts.append(Cut(label,co*co,-si*si,0,0))
        elif joint==5:
            cuts.append(Cut(label,1,1,0,-c*c*co*co))
        else:
            raise ValueError("unsupported actuator")
    # The membership proof works directly on oriented vectors, so a display
    # angle seam is unnecessary for constancy. Include its angle cuts anyway,
    # as the full physical turn inventory uses a principal atan2 representative.
    if values and include_seams:
        for seam in build_cuts(g,{(i,0.):(Q(1),Q(0)) for i in range(1,6)},include_seams=False):
            if seam.id.startswith("q"):
                cuts.append(Cut("seam/"+seam.id,seam.alpha,seam.beta,seam.gamma,seam.delta))
    return tuple(cuts)
