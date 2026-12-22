"""Opt-in production path for the three signed-workspace profiles."""
from functools import lru_cache

from fractions import Fraction as Q

from ..uru_02f.request import encoded
from . import domain, receipts, verify_point as reader
from .verify_shoulders import shoulder_bound


@lru_cache(maxsize=256)
def checked_edges(physical_id,lengths,r2,height,budget):
    from .edges import produce
    from .verify_edges import check
    try:
        proposal=produce(lengths,r2,height=height,budget=budget)
    except ValueError as error:
        if str(error)!="the original physical elbow bracket is not entirely certified":
            raise
        return None,None
    if proposal is None:
        return None,None
    envelope=check(lengths,r2,proposal)
    if envelope is None:
        return None,None
    return proposal,envelope


def select_slab(query,r2,shoulder,slabs,policy):
    for row in slabs or ():
        lo,hi=map(Q,row["radius_squared"])
        if not lo<=r2<=hi:
            continue
        packet=row["edge_cover"]
        if packet["radius_squared"]!=[str(lo),str(hi)]:
            raise ValueError("supplied radial slab is detached from its range")
        if packet["leaf_budget"]>policy["edge_budget"]:
            continue
        checked=reader.read_edge(query.lengths,encoded(packet))
        if checked is None:
            raise ValueError("supplied radial slab failed independent verification")
        if reader.reopened_union(query.tip[2],checked,shoulder)[0]!="OPEN":
            return packet,checked
    return None,None


def classify(query, *, topology=None, policy=reader.POLICY, slabs=None):
    initial=domain.produce(query)
    grade,reason=reader.read_domain(query,initial)
    detail={key:None for key in reader.PROOF_FIELDS}
    detail["domain"]=initial
    if grade=="OPEN" and not query.reason and initial["proof"].get("inside",False):
        if topology is not None and reader.admitted_whole_sheet(query,topology.get("sha256"),topology):
            grade,reason="YES","whole-negative-sheet-guard"
            detail["topology"]=topology["sha256"]
        else:
            r2=sum(t*t for t in query.tip)
            case,bounds=shoulder_bound(query.lengths,r2)
            detail["shoulders"]={"case":case,"height":None if bounds is None else bounds.json()}
            grade,reason,_=reader.reopened_union(query.tip[2],None,bounds)
            envelope=None
            if grade!="NO":
                detail["edges"],envelope=select_slab(query,r2,bounds,slabs,policy)
                if detail["edges"] is None:
                    detail["edges"],envelope=checked_edges(
                        query.physical_id,query.lengths,r2,abs(query.tip[2]),policy["edge_budget"])
            grade,reason,detail["failure_bands"]=reader.reopened_union(query.tip[2],envelope,bounds)
    return receipts.seal(query,reader.METHOD,policy,grade,reason,detail)
