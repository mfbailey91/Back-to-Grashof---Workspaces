"""Classify ordered-link URU tips and profiles only inside proved scopes."""
from __future__ import annotations

from .bounds import find_axial_witness,profile_bounds,tip_bounds
from .certificates import SCHEMA, PROFILE_SCHEMA, missing, point_packet, profile_packet
from .domain import prepare


def evaluate(q):
    domain,scale=prepare(q)
    if domain is None:
        return point_packet(q,"unsupported-profile",None,None,None)
    target=tuple(v/scale for v in q.query.exact_target)
    proof,excluded,included,finite=tip_bounds(domain,target)
    reason=next((m for m in ("yaw-wedge-excluded","inner-shell-excluded","outer-shell-excluded",
                             "profile-shell-empty","profile-yaw-empty") if excluded[m]),None)
    if reason is None:
        if not included:
            reason="directed-bound-open"
        elif domain.free_axes:
            reason="free-axes-containment"
        elif finite:
            reason="finite-two-elbow-containment"
        else:
            reason="finite-guard-open"
    ray,visible=missing(domain,target,reason)
    return point_packet(q,reason,proof,ray,visible)


def profile_theorem(q):
    """Prove global impossibility or a symbolic axial witness where justified."""
    domain,_=prepare(q)
    if domain is None:
        return profile_packet(q,"OPEN",False,None)
    proof,empty,eligible,complete=profile_bounds(domain)
    witness=find_axial_witness(domain) if eligible and not complete else None
    status="EMPTY" if empty else "NONEMPTY" if eligible and (complete or witness) else "OPEN"
    return profile_packet(q,status,empty or complete,proof,witness)
