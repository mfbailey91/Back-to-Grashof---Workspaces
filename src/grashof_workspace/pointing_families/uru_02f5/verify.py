"""Reopen ordered-link certificates without invoking either classifier."""
from __future__ import annotations

from fractions import Fraction as Q

from .bounds import find_axial_witness,profile_bounds,tip_bounds
from .certificates import LABELS,PROFILE_SCHEMA,SCHEMA,body_of,missing
from .domain import prepare
from ..uru_02f.request import encoded

_POINT={"schema","physical_id","profile_id","length_scale","status","strict_status","method",
        "reason","missing_ray","missing_direction","proof"}
_PROFILE={"schema","profile_id","lengths","length_scale","status","complete_domain",
          "proof","contact","axial_witness","symbolic_axial_witness"}


def verify(q,packet):
    try:
        body=body_of(packet,_POINT,SCHEMA)
        if body["physical_id"]!=q.identity or body["profile_id"]!=q.physical_profile.key:
            return False
        if body["length_scale"]!=str(sum(q.query.exact_lengths[:2])):
            return False
        method=body["method"]
        if (body["status"],body["reason"])!=LABELS[method] or body["strict_status"]!=body["status"]:
            return False
        domain,scale=prepare(q)
        if domain is None:
            return (method=="unsupported-profile" and body["proof"] is None
                    and body["missing_ray"] is None and body["missing_direction"] is None)
        target=tuple(v/scale for v in q.query.exact_target)
        proof,excluded,included,finite=tip_bounds(domain,target)
        if encoded(body["proof"])!=encoded(proof):
            return False
        if method in excluded:
            if not excluded[method]:
                return False
        elif any(excluded.values()):
            return False
        elif method=="free-axes-containment":
            if not (included and domain.free_axes):
                return False
        elif method=="finite-two-elbow-containment":
            if not (included and not domain.free_axes and finite):
                return False
        elif method=="directed-bound-open":
            if included:
                return False
        elif method=="finite-guard-open":
            if not (included and not domain.free_axes and finite is False):
                return False
        else:
            return False
        ray,visible=missing(domain,target,method)
        return encoded(body["missing_ray"])==encoded(ray) and encoded(body["missing_direction"])==encoded(visible)
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False


def verify_profile(q,packet):
    try:
        body=body_of(packet,_PROFILE,PROFILE_SCHEMA)
        if body["profile_id"]!=q.physical_profile.key or encoded(body["lengths"])!=encoded(q.coordinates["lengths"]):
            return False
        if body["length_scale"]!=str(sum(q.query.exact_lengths[:2])):
            return False
        domain,_=prepare(q)
        if domain is None:
            return (body["status"]=="OPEN" and body["complete_domain"] is False and body["proof"] is None
                    and body["contact"]==[] and body["symbolic_axial_witness"] is None
                    and body["axial_witness"] is None)
        proof,empty,eligible,complete=profile_bounds(domain)
        if encoded(body["proof"])!=encoded(proof) or body["complete_domain"] is not (empty or complete):
            return False
        status=body["status"]
        if status=="NONEMPTY":
            contacts=[name for name in ("radial_gap","profile_yaw_margin") if proof[name]==["0","0"]]
            if empty or not eligible or body["contact"]!=contacts:
                return False
            witness=body["axial_witness"]
            if complete:
                return witness is None and encoded(body["symbolic_axial_witness"])==encoded(["H",0,0])
            if body["symbolic_axial_witness"] is not None or set(witness)!={"normalized_target","proof"}:
                return False
            coords=witness["normalized_target"]
            target=tuple(map(Q,coords))
            if len(target)!=3 or target[1:]!=(0,0) or coords!=[str(x) for x in target]:
                return False
            point,_,_,finite=tip_bounds(domain,target)
            return finite and encoded(witness["proof"])==encoded(point)
        if body["contact"]!=[] or body["symbolic_axial_witness"] is not None or body["axial_witness"] is not None:
            return False
        if status=="EMPTY":
            return empty
        return status=="OPEN" and not empty and (
            not eligible or not complete and find_axial_witness(domain) is None
        )
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
