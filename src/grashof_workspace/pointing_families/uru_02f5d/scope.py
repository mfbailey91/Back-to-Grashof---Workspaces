"""Exact registration scope. Signed X, order, calibration and wrist architecture are physical."""
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache

from ..uru_02f.request import FULL_POINTING, Request


RECEIPT_SCHEMA="uru.02f5e.dispatch.v1"


def receipt(q, body, task=FULL_POINTING):
    return {**body,"schema":RECEIPT_SCHEMA,"physical_id":q.identity,"task":task,"query_id":q.task_id(task)}


@dataclass(frozen=True)
class Centered:
    lengths: tuple
    components: tuple
    scale: Fraction
    normalized: tuple
    profile_id: str
    architecture: str = "ZYYZY"


@lru_cache(maxsize=128)
def _mechanism(profile_id, components, lengths):
    scale = lengths[0] + lengths[1]
    return Centered(lengths, components, scale,tuple(item/scale for item in lengths),profile_id)


def centered(q):
    profile = q.physical_profile
    record = profile.record
    if (q.requested_heading is not None or record["units"]!="degrees"
            or record["signs"]!=[1]*5 or any(Fraction(v["value"]) for v in record["offsets"])):
        return None
    components = profile.source_degrees
    if not all(group and tuple((-right,-left) for left,right in reversed(group))==group for group in components):
        return None
    a,b,c=q.query.exact_lengths
    if min(a,b,c)<=0:
        return None
    return _mechanism(profile.key,components,(a,b,c))


def with_tip(q, tip):
    return Request.from_profile(q.query.exact_lengths,tuple(tip),q.physical_profile)


def reflected_tip(q):
    x,y,z=q.query.exact_target
    return x,abs(y),abs(z)


def workspace_wire(q):
    return {"abc":list(map(str,q.query.exact_lengths)),"p":list(map(str,q.query.exact_target)),
            "profile":q.physical_profile.record,"architecture":"ZYYZY","question":"all-tool-directions"}
