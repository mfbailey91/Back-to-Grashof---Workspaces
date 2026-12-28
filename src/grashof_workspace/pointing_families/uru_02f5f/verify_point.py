"""Reopen full-pointing receipts without importing any analytical producer."""
from fractions import Fraction as Q
from functools import lru_cache
from json import loads

from ..uru_02f.request import encoded

from .receipts import verify_binding
from .verify_shoulders import shoulder_bound


METHOD="uru.02f5f.fixed-tip.v1"
POLICY={"edge_budget":96,"bound":"signed closed shell and open failure bands"}
PROOF_FIELDS={"domain","shoulders","edges","topology","failure_bands"}


def open_interval(value, lower, upper):
    lo,hi=map(Q,lower)
    end_lo,end_hi=map(Q,upper)
    if lo>hi or end_lo>end_hi:
        raise ValueError("malformed open band enclosure")
    if value<=lo or value>=end_hi:
        return "OUTSIDE"
    if hi<value<end_lo:
        return "INSIDE"
    return "OPEN"


def relations(z,mixed,shoulder):
    bands={}
    if shoulder is not None:
        bands["double-shoulder"]=open_interval(z,(-shoulder.hi,-shoulder.lo),
                                               (shoulder.lo,shoulder.hi))
    if mixed is not None:
        bands["mixed"]=open_interval(z,mixed["L"],mixed["U"])
        bands["reflected-mixed"]=open_interval(-z,mixed["L"],mixed["U"])
    return bands


def read_domain(query,domain):
    from .verify_domain import verify
    if not verify(query,domain):
        raise ValueError("bad domain receipt")
    return domain["grade"],domain["reason"]


def reopened_union(z,edges,shoulder):
    results=relations(z,edges,shoulder)
    for key in ("double-shoulder","mixed","reflected-mixed"):
        if results.get(key)=="INSIDE":
            return "NO",key,results
    if len(results)==3 and all(value=="OUTSIDE" for value in results.values()):
        return "YES","all-three-open-failure-bands-avoided",results
    reason=next((key for key in ("double-shoulder","mixed","reflected-mixed")
                 if results.get(key)!="OUTSIDE"),"finite-band-coverage")
    return "OPEN","unresolved-"+reason,results


@lru_cache(maxsize=12)
def _read_topology(physical_wire,proof_wire):
    from .verify_topology import reopen
    return reopen(loads(physical_wire),loads(proof_wire))


def admitted_whole_sheet(query,proof_id,topology):
    if topology is None or topology.get("sha256")!=proof_id:
        return False
    verdict=_read_topology(query.physical_wire,encoded(topology))
    return (verdict["physical_id"]==query.physical_id and verdict["proof"]==proof_id
            and verdict["negative_sheet"]=="whole-shell-and-wedge")


@lru_cache(maxsize=512)
def read_edge(lengths,wire):
    from .verify_edges import check
    packet=loads(wire)
    interval=tuple(map(Q,packet["radius_squared"]))
    return check(lengths,interval,packet)


def verify(query,packet, *, topology=None, policy=POLICY):
    try:
        if not verify_binding(query,packet,method=METHOD,policy=policy):
            return False
        proof=packet["proof"]
        if set(proof)!=PROOF_FIELDS:
            return False
        initial,reason=read_domain(query,proof["domain"])
        if initial!="OPEN" or query.reason or not proof["domain"]["proof"].get("inside",False):
            fields=("shoulders","edges","topology","failure_bands")
            return (packet["grade"]==initial and packet["reason"]==reason
                    and all(proof[key] is None for key in fields))
        if query.sector!=-1:
            return False
        if proof["topology"] is not None:
            return (admitted_whole_sheet(query,proof["topology"],topology)
                    and packet["grade"]=="YES" and packet["reason"]=="whole-negative-sheet-guard"
                    and all(proof[k] is None for k in ("shoulders","edges","failure_bands")))
        r2=sum(t*t for t in query.tip)
        case,shoulder=shoulder_bound(query.lengths,r2)
        expected={"case":case,"height":None if shoulder is None else shoulder.json()}
        if proof["shoulders"]!=expected:
            return False
        envelope=None
        if proof["edges"] is not None:
            edges=proof["edges"]
            lo,hi=map(Q,edges["radius_squared"])
            if (not lo<=r2<=hi or edges["leaf_budget"]>policy["edge_budget"]
                    or edges["height_priority"] not in (None,str(abs(query.tip[2])))):
                return False
            envelope=read_edge(query.lengths,encoded(edges))
            if envelope is None:
                return False
        grade,reason,values=reopened_union(query.tip[2],envelope,shoulder)
        return packet["grade"]==grade and packet["reason"]==reason and proof["failure_bands"]==values
    except (ArithmeticError,KeyError,ValueError,TypeError):
        return False
