#!/usr/bin/env python3
"""Independent test generator. Write physical requests and withhold the answer ledger."""
from __future__ import annotations

import argparse
import math
import random
from fractions import Fraction
from pathlib import Path
from typing import Any

from run_uru_02f import write

GEOMETRIES=(("7/6","13/9","4/7"),("9/7","8/9","1/4"),("5/3","7/5","1/50"),("6/5","6/5","1/7"),
            ("4/3","4001/3000","1/8"),("11/9","17/12","0"),("5/4","13/8","9/11"),("13/7","5/9","3/10"))
PROFILE=((-60,60),(-135,120),(15,145),(-165,165),(-165,165))
Matrix=tuple[tuple[Fraction,...],...]


def rotations(a: Fraction,axis: int) -> Matrix:
    c,s=(1-a*a)/(1+a*a),2*a/(1+a*a)
    z,o=Fraction(0),Fraction(1)
    if axis==2:
        return ((c,-s,z),(s,c,z),(z,z,o))
    return ((c,z,s),(z,o,z),(-s,z,c))


def exact_tip(abc: tuple[Fraction,...],q: tuple[Fraction,...]) -> tuple[Fraction,...]:
    basis: Matrix=tuple(tuple(Fraction(i==j) for j in range(3)) for i in range(3))
    tip=[Fraction(0)]*3
    for i,(t,axis) in enumerate(zip(q,(2,1,1,2,1),strict=True)):
        rotation=rotations(t,axis)
        basis=tuple(tuple(sum(basis[u][k]*rotation[k][v] for k in range(3))
                          for v in range(3)) for u in range(3))
        if i in (1,2,4):
            for u in range(3):
                tip[u]+=abc[{1:0,2:1,4:2}[i]]*basis[u][0]
    return tuple(tip)


def bank(seed: int) -> tuple[list[dict[str,Any]],list[dict[str,Any]]]:
    rng=random.Random(seed)
    inputs=[]
    expected=[]
    def add(id_: str,abc: tuple[Any,...],p: tuple[Any,...],stops: Any,kind: str,block: int,*,
            answer: str | None=None,proof: Any=None,angles: Any=None) -> None:
        row={"id":id_,"abc":abc,"p":p,"stops":stops}
        if angles:
            row["angles"]=angles
        inputs.append(row)
        expected.append({"id":id_,"bank":kind,"block":block,"known":answer,"generator_check":proof})
    for block in range(4):
        for i in range(256):
            a=Fraction(rng.randrange(25,105),49)
            b=Fraction(rng.randrange(33,125),61)
            c=Fraction(rng.randrange(11,59),73) if block!=3 or i%2 else Fraction(0)
            t=(Fraction(rng.randrange(-60,61),101),Fraction(rng.randrange(-90,91),83),
               Fraction(rng.randrange(17,142),89),Fraction(rng.randrange(-120,121),83),
               Fraction(rng.randrange(120,165),81) if block==1 else Fraction(rng.randrange(-105,106),87))
            p=exact_tip((a,b,c),t)
            q=[math.degrees(2*math.atan(float(u))) for u in t]
            signs=[-1 if block==2 and j%2 else 1 for j in range(5)]
            offsets=[360 if block==2 else 0]*5
            radius=(32.,16.,8.,.018)[block]
            stops=[]
            for angle,sign,offset in zip(q,signs,offsets,strict=True):
                center=sign*angle+offset
                allowed=[center-radius,center+radius]
                stops.append([allowed,[center+62,center+67]] if block==2 else allowed)
            add(f"Y{block}-{i:03}",tuple(map(str,(a,b,c))),tuple(map(str,p)),stops,"known_yes",block,answer="YES",
                proof={"tan_half_angles":list(map(str,t)),"physical_stop_clearance_deg":radius},
                angles={"signs":signs,"offsets":offsets} if block==2 else None)
    for block in range(4):
        for i in range(256):
            a=Fraction(rng.randrange(80,220),97)
            drift=Fraction(i+1,30000)
            if block==0:
                abc=(a,a,a/10)
                p=(0,a/3+drift,0)
                stops=[0,None,None,None,None]
                proof="fixed yaw transverse distance exceeds c"
            elif block==1:
                abc=(a,a,a/5)
                p=(a+a/5+drift,0,0)
                stops=[None,None,[170,190],None,None]
                proof="near-fold elbow forces wrist radius strictly below a"
            elif block==2:
                abc=(a,2*a,a)
                p=(a/3+drift,0,0)
                stops=[None,None,None,0,0]
                proof="locked aligned terminal creates effective length 3a and inner radius 2a"
            else:
                abc=(a,a,a/10)
                p=(a+drift,0,0)
                stops=[None,None,[[0,30],[150,180]],None,None]
                proof="distance band belongs to neither disjoint component"
            add(f"N{block}-{i:03}",tuple(map(str,abc)),tuple(map(str,p)),stops,"known_no",block,answer="NO",proof=proof)
    for block,abc in enumerate(GEOMETRIES):
        L=float(sum(map(Fraction,abc)))
        for i in range(512):
            rho=L*(.12+.93*(i+rng.random())/512)
            u=rng.uniform(-math.pi,math.pi)
            z=rng.uniform(-1,1)
            r=rho*math.sqrt(1-z*z)
            p=(r*math.cos(u),r*math.sin(u),rho*z)
            stops=[None]*5 if i%4==0 else (PROFILE if i%4 in (1,2) else
                (*PROFILE[:3],(-166,166),PROFILE[4]))
            add(f"U{block}-{i:03}",abc,p,stops,"unlabelled",block)
    delta=Fraction(1,10**8)
    for i in range(128):
        a=Fraction(i+239,193)
        block=i%6
        abc=(a,a,a) if block!=5 else (a,a,Fraction(0))
        if block==0:
            center=(3*a,Fraction(0),Fraction(0));axis=0;stops=[None]*5
            kind="outer-shell tangency"
        elif block==1:
            center=(Fraction(0),Fraction(0),a);axis=2;stops=[None,None,None,None,90]
            kind="exact wrist pole and base axis"
        elif block==2:
            center=(-a,Fraction(0),Fraction(0));axis=0;stops=[0,0,180,0,0]
            kind="simultaneous folded elbow and actuator locks"
        elif block==3:
            center=(-3*a,Fraction(0),Fraction(0));axis=1;stops=[[179,181],0,0,0,0]
            kind="periodic seam at outer shell"
        elif block==4:
            center=(Fraction(0),a,Fraction(0));axis=1;stops=[0,None,None,90,0]
            kind="signed lateral contact"
        else:
            center=(a,Fraction(0),-a);axis=2;stops=[0,0,90,None,None]
            kind="zero terminal with free wrists"
        for side in (-1,0,1):
            target=tuple(x+side*delta if j==axis else x for j,x in enumerate(center))
            add(f"C{i:03}/{side}",tuple(map(str,abc)),tuple(map(str,target)),stops,"contact",block,
                proof={"stratum":kind,"offset":str(side*delta),"axis":axis})
    return inputs,expected


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    x,y=bank(int(a.seed,16))
    write(a.output/"requests.json",x)
    write(a.output/"withheld.json",y)
    write(a.output/"composition.json",{"seed":a.seed,"geometries":GEOMETRIES,"rows":len(x),
        "reserve":"distinct request keys verified independently before scoring"})


if __name__=="__main__":
    main()
