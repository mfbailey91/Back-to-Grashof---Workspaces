"""Shared 02F.5B physical dispatcher, used by the Lab and exact window queues."""
from __future__ import annotations

from ..uru_02f3.bridge import Pointwise as BasePointwise
from ..uru_02f3.full import _pack, full_pointing
from ..uru_02f4.spatial import evaluate as evaluate_local, verify as verify_local
from ..uru_02f5.spatial import evaluate as previous
from ..uru_02f5.verify import verify as verify_previous
from ..uru_02f5a import contact, reversal
from ..uru_02f5a.independent import verify_reversal
from . import transverse


class Pointwise(BasePointwise):
    def __init__(self, policy=None, *, coupled=True):
        super().__init__(policy)
        self.coupled=coupled

    def derived_claims(self,q):
        local=evaluate_local(q)
        if local["status"] not in {"YES","NO"}:
            return []
        if not verify_local(q,local):
            raise ValueError("local spatial proof did not reopen")
        return [{"kind":"spatial","proof":local}]

    def calculate_full(self,q):
        policy=self.policy
        if policy.use_family and policy.use_obstructions:
            old=previous(q)
            if not verify_previous(q,old):
                raise ValueError("ordered proof did not reopen")
            exclusion=reversal.point(q)
            if exclusion is not None:
                if old["status"]=="YES" or not verify_reversal(q,exclusion):
                    raise ValueError("short-first-link proof contradicts ordered evidence")
                return _pack(q,policy,"NO","reversal-obstruction",exclusion,
                             exclusion["missing_ray"],exclusion["missing_direction"])
            if old["status"] in {"YES","NO"}:
                return _pack(q,policy,old["status"],"ordered-link-geometry",old,
                             old["missing_ray"],old["missing_direction"])
            if self.coupled:
                from .fixed_tip import evaluate
                from .verify_fixed_tip import verify

                construction=evaluate(q)
                if construction is not None:
                    if not verify(q,construction):
                        raise ValueError("coupled positive proof did not reopen")
                    return _pack(q,policy,"YES","coupled-shoulder-wrist",construction)
            if policy.use_probes:
                for search,check,method in (
                        (transverse.find,transverse.verify,"transverse-ray-exclusion"),
                        (contact.find,contact.verify,"contact-ray-exclusion")):
                    exclusion=search(q)
                    if exclusion is not None:
                        if not check(q,exclusion):
                            raise ValueError(f"{method} proof did not reopen")
                        return _pack(q,policy,"NO",method,exclusion,
                                     exclusion["missing_ray"],exclusion["missing_direction"])
        return full_pointing(q,policy)
