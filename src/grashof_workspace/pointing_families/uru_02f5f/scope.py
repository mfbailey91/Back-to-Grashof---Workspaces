"""Bind the fixed Narrow geometry before any five-axis analytical decision."""
from copy import deepcopy
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
from json import loads

from ..uru_02f.request import DIRECTED_HEADING, FULL_POINTING, REACH, Request, digest, encoded
from ..uru_02f3.rays import parse_ray
from ..uru_02f5d.balanced import five_axis
from ..uru_02f5e.registry import CLASSES, make_profile, physical_id, read_registry


LENGTHS=(
    (Q(8,5),Q(6,5),Q(1,5)),
    (Q(19,10),Q(9,10),Q(1,5)),
    (Q(31,20),Q(7,5),Q(1,20)),
)
CORRECTED=LENGTHS[1]
FIELDS={"family","abc","axes","slots","flange","task","stops_deg"}
CALIBRATION={"axis_sign","zero_deg","offsets","signs","calibration","frame","angle_units","length_units"}
RAY="uru.02f3.signed-squares.v1"


def rational(value):
    if type(value) not in (int,str,Q):
        raise ValueError("physical inputs require exact finite rationals")
    return Q(value)


def vector(values):
    if not isinstance(values,(list,tuple)) or len(values)!=3:
        raise ValueError("expected exactly three coordinates")
    return tuple(map(rational,values))


def canonical(physical):
    if not isinstance(physical,dict) or not FIELDS<=physical.keys()<=FIELDS|CALIBRATION:
        raise ValueError("incomplete or unrecognized six-axis physical input")
    arm=deepcopy(physical)
    lengths=vector(physical["abc"])
    if min(lengths)<=0:
        raise ValueError("link lengths must be strictly positive")
    arm["abc"]=list(map(str,lengths))
    if (not isinstance(arm["axes"],(list,tuple)) or len(arm["axes"])!=6
            or any(not isinstance(axis,str) for axis in arm["axes"])
            or not isinstance(arm["slots"],(list,tuple)) or len(arm["slots"])!=6
            or any(type(slot) is not int or slot<0 for slot in arm["slots"])
            or any(not isinstance(arm[k],str) or not arm[k] for k in ("task","family","flange"))):
        raise ValueError("invalid six-axis physical architecture")
    arm["axes"],arm["slots"]=list(arm["axes"]),list(arm["slots"])
    raw=arm["stops_deg"]
    if not isinstance(raw,(list,tuple)) or len(raw)!=6:
        raise ValueError("expected all six authored joint stops")
    stops=[]
    for region in raw:
        if not isinstance(region,(list,tuple)) or not region:
            raise ValueError("each joint needs at least one closed stop component")
        bands=region if isinstance(region[0],(list,tuple)) else [region]
        ends=[]
        for band in bands:
            if not isinstance(band,(list,tuple)) or len(band)!=2:
                raise ValueError("each stop component needs two endpoints")
            lo,hi=map(rational,band)
            if lo>hi:
                raise ValueError("joint stop endpoints are reversed")
            ends.append([str(lo),str(hi)])
        stops.append(ends[0] if len(ends)==1 else ends)
    arm["stops_deg"]=stops
    return arm


LOCKED_IDS=frozenset(physical_id(canonical(make_profile(abc,CLASSES["narrow"]))) for abc in LENGTHS)


@dataclass(frozen=True,slots=True)
class Catalog:
    physical_ids: frozenset[str]
    source: str


def load_registry(path):
    registry=read_registry(path)
    identities=[record["physical_id"] for record in registry["members"]]
    if len(identities)!=len(set(identities)) or not LOCKED_IDS<=set(identities):
        raise ValueError("verified 5E registry must contain each locked physical profile exactly once")
    return Catalog(LOCKED_IDS,registry["sha256"])


@dataclass(frozen=True,slots=True)
class Query:
    physical_wire: bytes
    physical_id: str
    query_id: str
    lengths: tuple[Q,Q,Q]
    tip: tuple[Q,Q,Q]
    task: str
    ray_wire: bytes|None
    q: Request|None
    reason: str|None

    @property
    def physical(self):
        return loads(self.physical_wire)

    @property
    def ray(self):
        return None if self.ray_wire is None else loads(self.ray_wire)

    @property
    def sector(self):
        x=self.tip[0]
        return (x>0)-(x<0)


@lru_cache(maxsize=128)
def profile_from(physical_wire):
    body=loads(physical_wire)
    identity=physical_id(body)
    lengths=vector(body["abc"])
    if body.keys()!=FIELDS:
        return identity,lengths,None,"foreign-calibration"
    try:
        reduce=five_axis(body)
    except (TypeError,ValueError):
        return identity,lengths,None,"foreign-architecture-or-flange"
    profile=Request.create(lengths,(0,0,0),stops=reduce["stops"]).physical_profile
    if lengths not in LENGTHS:
        return identity,lengths,profile,"foreign-ordered-lengths"
    if identity not in LOCKED_IDS:
        return identity,lengths,profile,"foreign-joint-stops"
    return identity,lengths,profile,None


def request(physical,tip,*,registry,task=FULL_POINTING,ray=None):
    """Form a scoped query from geometry. Registry presentation labels are absent."""
    if not isinstance(registry,Catalog) or registry.physical_ids!=LOCKED_IDS:
        raise ValueError("an explicitly reopened 5E physical registry is required")
    if task not in (FULL_POINTING,DIRECTED_HEADING,REACH):
        raise ValueError("unknown calibrated task")
    if (task==DIRECTED_HEADING)!=(ray is not None):
        raise ValueError("only the directed-heading task requires a signed ray")
    signed=None if ray is None else vector(ray)
    if signed is not None and not any(signed):
        raise ValueError("a directed ray must be nonzero")
    tip=vector(tip)
    wire=encoded(canonical(physical))
    identity,lengths,profile,reason=profile_from(wire)
    q=None if profile is None else Request.from_profile(lengths,tip,profile,heading=signed)
    ray_wire=None
    if signed is not None:
        s2=sum(value*value for value in signed)
        ray_wire=encoded({"schema":RAY,"squares":[str(value*abs(value)/s2) for value in signed]})
    query_id=None if q is None else q.task_id(task)
    if query_id is None:
        query_id=digest({"schema":"uru.02f5f.out-of-scope-query.v1","physical_id":identity,
                         "tip":list(map(str,tip)),"task":task,"ray":None if ray_wire is None else loads(ray_wire)})
    if reason is None and task!=FULL_POINTING:
        reason="task-outside-full-pointing"
    return Query(wire,identity,query_id,lengths,tip,task,ray_wire,q,reason)


def check(query):
    """Reopen the attached calibration and task without trusting stored applicability."""
    try:
        if not isinstance(query,Query) or query.task not in (FULL_POINTING,DIRECTED_HEADING,REACH):
            return False
        identity,lengths,profile,reason=profile_from(query.physical_wire)
        if (identity!=query.physical_id or lengths!=query.lengths or
                (query.task==DIRECTED_HEADING)!=(query.ray is not None) or
                (profile is None)!=(query.q is None)):
            return False
        if query.ray is not None and parse_ray(query.ray)[0]!=query.ray:
            return False
        if query.q is None:
            query_id=digest({"schema":"uru.02f5f.out-of-scope-query.v1","physical_id":identity,
                             "tip":list(map(str,query.tip)),"task":query.task,"ray":query.ray})
        else:
            q=query.q
            if (q.physical_profile.key!=profile.key or encoded(q.physical_profile.record)!=encoded(profile.record)
                    or q.query.exact_target!=query.tip or q.query.exact_lengths!=query.lengths
                    or (q.requested_heading is None)!=(query.ray is None)
                    or (query.ray is not None and q.directed_ray()!=query.ray)):
                return False
            query_id=q.task_id(query.task)
        if reason is None and query.task!=FULL_POINTING:
            reason="task-outside-full-pointing"
        return query_id==query.query_id and reason==query.reason
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
