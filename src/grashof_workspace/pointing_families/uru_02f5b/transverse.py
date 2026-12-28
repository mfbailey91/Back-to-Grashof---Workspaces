"""Propose exact horizontal tangent rays and certify exclusions over all branches."""
from __future__ import annotations

from ..uru_02f.request import digest, encoded
from ..uru_02f3.directions import heading, patch_conditions, verify_heading
from ..uru_02f3.rays import parse_ray

SCHEMA="uru.02f5b.transverse-exclusion.v1"
POLICY="oriented-horizontal-tangent-both-signs-v1"


def proposals(q):
    x,y,_=q.query.exact_target
    if not x and not y:
        return ()
    return tuple(parse_ray([str(-side*y),str(side*x),"0"])[0] for side in (1,-1))


def _packet(q,rays,index,checked,shown):
    body={"schema":SCHEMA,"policy":POLICY,"physical_id":q.identity,
          "status":"NO","strict_status":"NO","proposals":list(rays),"checked_in_order":list(range(index+1)),
          "untested":list(range(index+1,len(rays))),"chosen":index,"heading":checked,
          "missing_ray":rays[index],"missing_direction":list(shown)}
    return {**body,"sha256":digest(body)}


def find(q):
    rays=proposals(q)
    for index,ray in enumerate(rays):
        _,bounds,shown=parse_ray(ray)
        if patch_conditions(q,bounds)["kind"]!="EXCLUDED":
            continue
        checked=heading(q,ray)
        if checked["strict_status"]!="NO" or not verify_heading(q,ray,checked):
            raise ValueError("transverse exclusion did not independently reopen")
        return _packet(q,rays,index,checked,shown)
    return None


def verify(q,packet):
    """Reconstruct the proportional ray from the physical tip, independently."""
    try:
        x,y,_=q.query.exact_target
        horizontal=x*x+y*y
        if not horizontal:
            return False
        sides=(-1,1)
        signed_y=-y*abs(y)/horizontal
        signed_x=x*abs(x)/horizontal
        schema="uru.02f3.oriented-ray.v1"
        # Use the canonical parser for exact signed squared components.
        from ..uru_02f3.rays import SCHEMA as schema

        rays=tuple(parse_ray({"schema":schema,
                             "squares":[str(-s*signed_y),str(-s*signed_x),"0"]})[0] for s in sides)
        chosen=packet["chosen"]
        if type(chosen) is not int or chosen not in (0,1):
            return False
        ray,bounds,shown=parse_ray(rays[chosen])
        checked=packet["heading"]
        if checked["strict_status"]!="NO" or not verify_heading(q,ray,checked):
            return False
        if chosen and patch_conditions(q,parse_ray(rays[0])[1])["kind"]=="EXCLUDED":
            return False
        return encoded(_packet(q,rays,chosen,checked,shown))==encoded(packet)
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
