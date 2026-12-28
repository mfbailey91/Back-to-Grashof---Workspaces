"""Canonical input, physical stop and family cache contracts for Work 02F."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise
from typing import Any

from ..limits import (
    AngleDomain,
    LiftedInterval,
    LiftedIntervalSet,
    LimitProfile,
    LockedAngle,
    PhysicalJointLimit,
    Unrestricted,
)
from ..uru_02e.chart import ChartQuery

Scalar = float | int | str | Fraction
FIVE_STOP_DEGREES = ((-60,60),(-135,120),(15,145),(-165,165),(-165,165))
SCHEMA = "uru.02f.request.v1"
TASK_SCHEMA = "uru.02f.task.v1"
FULL_POINTING = "full-pointing"
DIRECTED_HEADING = "directed-heading"
REACH = "reach"


def encoded(value: Any) -> bytes:
    return (json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()


def digest(value: Any) -> str:
    return hashlib.sha256(encoded(value)).hexdigest()


def exact(value: Scalar, *, symbolic: bool=False) -> Fraction:
    if isinstance(value,bool):
        raise TypeError("booleans are not physical scalars")
    if isinstance(value,float) and not math.isfinite(value):
        raise ValueError("require finite scalars")
    return Fraction(str(value) if symbolic and isinstance(value,float) else value)


def scalar(value: Scalar, *, symbolic: bool=False) -> dict[str,str]:
    return {"arithmetic":"binary64" if isinstance(value,float) and not symbolic else "exact",
            "value":str(exact(value,symbolic=symbolic))}


def decode_scalar(record: dict[str,str]) -> Fraction | float:
    f=Fraction(record["value"])
    if record["arithmetic"]=="exact":
        return f
    if record["arithmetic"]=="binary64":
        x=float(f)
        if Fraction(x)==f:
            return x
    raise ValueError("serialized scalar is not representable under its declared arithmetic")


def domains(raw: Any, *, symbolic: bool) -> tuple[tuple[Scalar,Scalar],...] | None:
    if raw is None:
        return None
    if not isinstance(raw,(tuple,list)):
        pairs=[(raw,raw)]
    elif len(raw)==2 and not isinstance(raw[0],(list,tuple)):
        pairs=[tuple(raw)]
    else:
        pairs=[tuple(p) for p in raw]
    if not pairs or any(len(p)!=2 for p in pairs):
        raise ValueError("use a closed interval, lock, set of intervals or free joint")
    ordered=sorted(pairs,key=lambda p:tuple(exact(x,symbolic=symbolic) for x in p))
    result=[]
    for a,b in ordered:
        av,bv=exact(a,symbolic=symbolic),exact(b,symbolic=symbolic)
        if av>bv:
            raise ValueError("lifted endpoints must be ordered")
        if result and av<=exact(result[-1][1],symbolic=symbolic):
            lo,hi=result.pop()
            result.append((lo,b if bv>exact(hi,symbolic=symbolic) else hi))
        else:
            result.append((a,b))
    if len(result)>1 and any(exact(a,symbolic=symbolic)==exact(b,symbolic=symbolic) for a,b in result):
        raise ValueError("the inherited profile cannot mix isolated locks with other components")
    return tuple(result)


@dataclass(frozen=True)
class Profile:
    compiled: LimitProfile
    record: dict[str,Any]
    source_degrees: tuple[tuple[tuple[Fraction,Fraction],...] | None,...] | None
    key: str

    @classmethod
    def create(cls, stops: Any=FIVE_STOP_DEGREES, *, units: str="degrees",
               signs: tuple[int,...]=(1,1,1,1,1), offsets: tuple[Scalar,...]=(0,0,0,0,0)) -> Profile:
        if units not in {"degrees","radians"} or not len(stops)==len(signs)==len(offsets)==5:
            raise ValueError("require five physical axes and authored degrees or literal radians")
        symbolic=units=="degrees"
        convert=math.radians if symbolic else float
        joints=[]
        records=[]
        source=[]
        for i,(entry,sign,offset) in enumerate(zip(stops,signs,offsets,strict=True),1):
            selected=domains(entry,symbolic=symbolic)
            zero=exact(offset,symbolic=symbolic)
            records.append(None if selected is None else [[scalar(v,symbolic=symbolic) for v in p] for p in selected])
            domain: AngleDomain
            if selected is None:
                domain=Unrestricted()
                source.append(None)
            else:
                ends=[tuple(exact(v,symbolic=symbolic) for v in pair) for pair in selected]
                mapped=[(convert(float(a)),convert(float(b))) for a,b in ends]
                if len(mapped)==1 and ends[0][0]==ends[0][1]:
                    domain=LockedAngle(mapped[0][0])
                else:
                    domain=LiftedIntervalSet(tuple(LiftedInterval(a,b) for a,b in mapped))
                source.append(tuple(sorted(tuple(sorted((sign*(a-zero),sign*(b-zero)))) for a,b in ends)))
            joints.append(PhysicalJointLimit(f"q{i}",i,domain,sign,convert(float(zero))))
        payload={"family":"A","units":units,"domains":records,"signs":list(signs),
                 "offsets":[scalar(x,symbolic=symbolic) for x in offsets]}
        key=digest(payload)
        return cls(LimitProfile(f"02f:{key}","A",tuple(joints)),payload,
                   tuple(source) if symbolic else None,key)

    @classmethod
    def reopen(cls, record: dict[str,Any]) -> Profile:
        stops=[None if d is None else [[decode_scalar(x) for x in p] for p in d] for d in record["domains"]]
        profile=cls.create(stops,units=record["units"],signs=tuple(record["signs"]),
                           offsets=tuple(decode_scalar(x) for x in record["offsets"]))
        if profile.record!=record:
            raise ValueError("profile identity changed during readback")
        return profile


@dataclass(frozen=True)
class Request:
    query: ChartQuery
    physical_profile: Profile
    coordinates: dict[str,Any]
    requested_heading: tuple[Scalar,Scalar,Scalar] | None

    @classmethod
    def from_profile(cls, lengths: tuple[Scalar,Scalar,Scalar], target: tuple[Scalar,Scalar,Scalar],
                     profile: Profile, *, heading: tuple[Scalar,Scalar,Scalar] | None=None) -> Request:
        q=ChartQuery(lengths,target)
        if heading is not None:
            direction=tuple(exact(x) for x in heading)
            if len(direction)!=3 or not any(direction):
                raise ValueError("requested heading must be a finite nonzero three-component ray")
        return cls(q,profile,{"lengths":[scalar(a) for a in lengths],"target":[scalar(a) for a in target]},heading)

    @classmethod
    def create(cls,lengths: tuple[Scalar,Scalar,Scalar],target: tuple[Scalar,Scalar,Scalar],*,
               stops: Any=FIVE_STOP_DEGREES,units: str="degrees",signs: tuple[int,...]=(1,1,1,1,1),
               offsets: tuple[Scalar,...]=(0,0,0,0,0),heading: tuple[Scalar,Scalar,Scalar] | None=None) -> Request:
        return cls.from_profile(lengths,target,Profile.create(stops,units=units,signs=signs,offsets=offsets),heading=heading)

    @property
    def profile(self) -> LimitProfile:
        return self.physical_profile.compiled

    def payload(self) -> dict[str,Any]:
        return {"schema":SCHEMA,"geometry":self.coordinates,"frame":"base-XYZ","length_unit":"model_length",
                "axes":"ZYYZY","tool":"+X","question":"static_position","profile":self.physical_profile.record}

    @property
    def identity(self) -> str:
        return digest(self.payload())

    def directed_ray(self) -> dict[str,Any]:
        """Normalize positive scale while preserving every component sign."""
        if self.requested_heading is None:
            raise ValueError("the directed-heading task needs an explicit ray")
        components=tuple(exact(v) for v in self.requested_heading)
        norm2=sum(v*v for v in components)
        return {"schema":"uru.02f3.signed-squares.v1",
                "squares":[str(v*abs(v)/norm2) for v in components]}

    def task_id(self, task: str) -> str:
        """Bind a requested computation to the archived static physical key."""
        if task==DIRECTED_HEADING:
            direction=self.directed_ray()
        elif task in (REACH,FULL_POINTING):
            if task==FULL_POINTING and self.requested_heading is not None:
                raise ValueError("the full-pointing task cannot contain a requested ray")
            direction=None
        else:
            raise ValueError("unknown calibrated task")
        return digest({"schema":TASK_SCHEMA,"physical_id":self.identity,"task":task,"ray":direction})

    def as_dict(self) -> dict[str,Any]:
        return {**self.payload(),"id":self.identity,
                "authored":{"lengths":self.query.authored_lengths,"target":self.query.authored_target},
                "requested_heading":None if self.requested_heading is None else [scalar(x) for x in self.requested_heading]}

    @classmethod
    def reopen(cls,record: dict[str,Any]) -> Request:
        x,y=(tuple(decode_scalar(a) for a in record["geometry"][k]) for k in ("lengths","target"))
        heading=record["requested_heading"]
        p=cls.from_profile(x,y,Profile.reopen(record["profile"]),
            heading=None if heading is None else tuple(decode_scalar(a) for a in heading))
        payload={k:record[k] for k in p.payload()}
        if p.payload()!=payload or p.identity!=record["id"]:
            raise ValueError("serialized request identity changed")
        return p


@dataclass(frozen=True)
class FamilyCache:
    """Geometry and profile keys with endpoint templates. X order is computed per pin."""

    geometry: list[dict[str,str]]
    profile: dict[str,Any]
    profile_id: str
    key: str

    @classmethod
    def from_request(cls,request: Request) -> FamilyCache:
        geom=request.coordinates["lengths"]
        profile=request.physical_profile
        return cls(geom,profile.record,profile.key,digest((geom,profile.key)))

    def matches(self,request: Request) -> bool:
        return self==self.from_request(request)

    def as_dict(self) -> dict[str,Any]:
        return {"schema":"uru.02f.family-cache.v1","key":self.key,"geometry":self.geometry,
                "profile":self.profile,"profile_id":self.profile_id,
                "endpoint_templates":["yaw:J","shoulder:P+z*sin(s)","elbow:P-a-(b+X)*cos(e)",
                                      "wrist_yaw:S*cos(h)^2","wrist_pitch:X^2+S"],
                "root_order":"per pin","physical_chart":"ZYYZY/+X"}

    @classmethod
    def reopen(cls,record: dict[str,Any]) -> FamilyCache:
        profile=Profile.reopen(record["profile"])
        if profile.key!=record["profile_id"]:
            raise ValueError("cache profile hash differs")
        result=cls.from_request(Request.from_profile(
            tuple(decode_scalar(x) for x in record["geometry"]),(0,0,0),profile))
        if result.as_dict()!=record:
            raise ValueError("cache payload differs")
        return result


def explicit_yaw_fibers(intervals: tuple[tuple[float,float],...],count: int
                        ) -> tuple[tuple[float,...],tuple[tuple[float,float],...]]:
    if count<2:
        raise ValueError("use at least two values per nonlocked source component")
    fibers=set()
    slabs=[]
    for lo,hi in intervals:
        if not math.isfinite(lo+hi) or lo>hi:
            raise ValueError("invalid yaw component")
        values=sorted({lo,hi,*(lo+(hi-lo)*i/(count-1) for i in range(1,count-1))})
        fibers.update(values)
        slabs.extend(pairwise(values))
    return tuple(sorted(fibers)),tuple(slabs)
