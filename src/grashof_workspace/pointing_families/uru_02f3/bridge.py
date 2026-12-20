"""Versioned pointwise service adapter for the original Lab."""
from __future__ import annotations

from collections import OrderedDict
from copy import deepcopy
from threading import Lock

from ..uru_02f.request import digest, encoded
from ..uru_02f1.request import physical_input
from ..uru_02f2.engine import position_input
from .inner_alignment import BoundaryEngine as Engine, reopen_position
from .evidence import HISTORICAL, merge, verify_effective, verify_map
from .cover import CoverPolicy, cover, verify_cover
from .directions import heading, verify_heading
from .full import VERSION, FullPolicy, full_pointing, verify_full
from .rays import parse_ray


class Pointwise:
    """Keep position and independently checked full-sphere receipts apart."""
    def __init__(self, policy=None):
        self.position = Engine()
        self.policy = policy or FullPolicy()
        self.full = OrderedDict()
        self.claims = OrderedDict()
        self.lock = Lock()

    @staticmethod
    def problem(row, binary64):
        authored = position_input(row,binary64=binary64)
        return authored, physical_input(authored)

    def full_record(self, q, position=None):
        key=(q.identity,self.policy)
        with self.lock:
            if key in self.full:
                self.full.move_to_end(key)
                return deepcopy(self.full[key])
        # A clean full query consumes no prior selected ray or cached position verdict.
        verified = self.calculate_full(q)
        if not verify_full(q,verified):
            raise ValueError("full-pointing proof did not reopen")
        with self.lock:
            self.full[key] = deepcopy(verified)
            if len(self.full)>48:
                self.full.popitem(last=False)
        return verified

    def calculate_full(self,q):
        return full_pointing(q,self.policy)

    @staticmethod
    def _decorate(base, full, checked, requested, supplemental=None):
        ids = {**base["identities"],"schema":"uru.02f3a.identities.v1",
               "direction_solver":VERSION,"full_pointing_id":full["base_calculation_id"],
               "selected_heading_id":None,"selected_ray":None}
        if checked is not None:
            ray = checked["requested"]
            selected = {**checked,"requested":requested,"exact_ray":ray,"checked_heading":checked}
            ids.update(selected_heading_id=digest(("heading",VERSION,base["request_id"],ray)),selected_ray=ray)
            if checked["strict_status"]=="OPEN" and full["strict_status"]=="YES":
                selected.update(status="YES",strict_status="YES",method="full-cover-implies-heading",
                                reason="The verified full-sphere construction entails this heading.",
                                implied_by=full["calculation_id"],
                                realization="checked" if selected.get("witness") else "unrealized")
            if base["strict_status"]=="NO" and selected["status"]=="OPEN":
                selected.update(status="NO",strict_status="NO",method="position-exclusion-implies-heading",
                                reason="The verified position exclusion rules out this heading.",
                                implied_by=base["calculation_id"])
            if (selected["status"]=="YES" and base["strict_status"]=="NO"
                    or full["strict_status"]=="YES" and selected["strict_status"]=="NO"
                    or selected["status"]=="CONFLICT"):
                selected={**selected,"status":"CONFLICT","strict_status":"CONFLICT",
                          "reason":"Verified physical or directional evidence disagrees.",
                          "witness":None,"alternatives":[],"quarantined_heading":checked}
        else:
            selected=None
        incompatible = full["strict_status"]=="YES" and (base["strict_status"]=="NO" or
                                                           checked is not None and checked["strict_status"]=="NO")
        displayed_full = ({**full,"status":"CONFLICT","strict_status":"CONFLICT",
                           "reason":"This full-pointing proof disagrees with checked evidence.",
                           "quarantined_full":full} if incompatible else full)
        position = {key:base[key] for key in ("status","strict_status","method")}
        selected_support=full["schema"]!=HISTORICAL and any(
            (claim["kind"]=="selected" and claim["proof"]["strict_status"]=="YES")
            or (claim["kind"]=="position" and claim["proof"]["record"]["strict_status"]=="YES")
            for claim in full["claims"])
        if base["strict_status"]=="OPEN":
            if full["strict_status"]=="YES":
                position = {"status":"YES","strict_status":"YES","method":"implied-by-full-construction"}
            elif selected_support and full["strict_status"]!="CONFLICT":
                position={"status":"YES","strict_status":"YES","method":"implied-by-same-configuration-heading"}
            elif selected and selected["status"]=="YES" and (base["status"]=="OPEN" or selected["strict_status"]=="YES"):
                position = {"status":"YES","strict_status":selected["strict_status"],
                            "method":"implied-by-same-configuration-heading"}
        if incompatible or selected and selected["status"]=="CONFLICT" and base["strict_status"]=="NO":
            position = {"status":"CONFLICT","strict_status":"CONFLICT","method":"checked-evidence-conflict"}
        body = {**base,"full_pointing":displayed_full,"base_full":full["base"],
                "effective_full":full,"heading":selected,"identities":ids,
                "position_evidence":position,"checked_position":base,"supplemental_obstruction":supplemental}
        return {**body,"direction_evidence_hash":digest((base["evidence_hash"],displayed_full,selected,supplemental))}

    def position_packet(self, authored):
        return {"authored":authored,"record":deepcopy(self.position.point(authored))}

    def derived_claims(self,q):
        return []

    def effective(self,q,packet,incoming=()):
        """Validate, reopen and publish one atomic update for the physical identity."""
        full=self.full_record(q)
        derived=self.derived_claims(q)
        with self.lock:
            prior=self.claims.get(q.identity,())
            result=merge(q,full,packet,[*prior,*incoming,*derived],internal=True)
            if incoming:
                if not verify_effective(q,result):
                    raise ValueError("reconciled evidence did not reopen")
                self.claims[q.identity]=deepcopy(tuple(result["claims"]))
                self.claims.move_to_end(q.identity)
                if len(self.claims)>48:
                    self.claims.popitem(last=False)
            return deepcopy(result)

    def import_evidence(self,row,binary64,packet):
        authored,q=self.problem(row,binary64)
        packet=deepcopy(packet)
        if not verify_effective(q,packet):
            raise ValueError("imported physical query or evidence did not reopen")
        position=self.position_packet(authored)
        claims=list(packet["claims"])
        fresh=self.full_record(q)
        saved=packet["base"]
        if saved["calculation_id"]!=fresh["calculation_id"] and saved["strict_status"] in {"YES","NO"}:
            claims.append({"kind":"full","proof":saved})
        original=packet["position"]
        if original is not None and original["record"]["strict_status"] in {"YES","NO"} and (
                original["record"]["evidence_hash"]!=position["record"]["evidence_hash"]):
            claims.append({"kind":"position","proof":original})
        return self.effective(q,position,claims)

    def point(self, row, binary64):
        authored,q = self.problem(row,binary64)
        packet = self.position_packet(authored)
        requested = row.get("heading")
        checked = heading(q,requested) if requested is not None else None
        if checked is not None and not verify_heading(q,requested,checked):
            raise ValueError("selected heading proof did not reopen")
        position=packet["record"]["strict_status"]
        retain_selected=checked is not None and (
            checked["strict_status"] in {"NO","CONFLICT"}
            or checked["status"]=="YES" and position=="NO"
            or checked["strict_status"]=="YES" and position=="OPEN"
               and self.full_record(q)["strict_status"]!="YES"
               and not any(item["proof"]["status"]=="YES" for item in self.derived_claims(q)))
        incoming=[{"kind":"selected","proof":checked}] if retain_selected else []
        effective=self.effective(q,packet,incoming)
        current=packet["record"]
        bare = self._decorate(current,effective,None,None)
        return (self._decorate(current,effective,checked,requested),bare) if checked is not None else (bare,None)

    def map(self, row, binary64, branch, policy, *, interrupted=lambda: False):
        authored,q = self.problem(row,binary64)
        if branch not in {"union","positive","negative"}:
            raise ValueError("unknown elbow view")
        from .signed_view import project_elbow, verify_projection

        declared=CoverPolicy(**policy,mode="map")
        projection=None
        if branch!="union":
            from dataclasses import asdict
            spec=asdict(declared)
            projection=project_elbow(q,branch,spec)
            if not verify_projection(q,projection,branch,spec):
                raise ValueError("signed elbow transformation did not reopen")
            if projection["status"]!="READY":
                return {"status":"UNCOMPUTED","parent_id":q.identity,"branch":branch,
                        "reason":projection["reason"],"projection":projection}
        proof = cover(q,declared,interrupted=interrupted,projection=projection)
        if not verify_cover(q,proof,projection=projection):
            raise ValueError("direction map did not reopen")
        result={"status":proof["status"],"parent_id":q.identity,"branch":branch,
                "profile":authored,"certificate":proof,"projection":projection}
        if not verify_map(q,result):
            raise ValueError("map evidence scope did not reopen")
        if branch=="union" and proof["status"] in {"YES","NO"}:
            self.effective(q,self.position_packet(authored),[{"kind":"union-map","proof":result}])
        return result


def exact_display(ray):
    return parse_ray(ray)[2]


def reopen_point(row, answer, *, binary64=False):
    """Reopen position, whole-sphere and selected evidence separately."""
    authored,q = Pointwise.problem(row,binary64)
    requested = row.get("heading")
    base = reopen_position(authored,answer["checked_position"])
    full = answer["effective_full"]
    if not verify_effective(q,full) or encoded(full["position"]["record"])!=encoded(base):
        raise ValueError("full receipt or physical identity changed")
    displayed = answer["heading"]
    checked = displayed["checked_heading"] if displayed is not None else None
    if not ((requested is None and checked is None) or
            (requested is not None and checked is not None and verify_heading(q,requested,checked))):
        raise ValueError("direction receipt or exact ray changed")
    if checked is not None and checked["strict_status"]=="NO" and full["strict_status"] not in {"NO","CONFLICT"}:
        raise ValueError("selected admitted-union exclusion disagrees with the effective sphere")
    expected = Pointwise._decorate(base,full,checked,requested)
    if (full["schema"]!=HISTORICAL and checked is not None and checked["strict_status"]=="YES"
            and expected["position_evidence"]["strict_status"]=="YES"
            and Pointwise._decorate(base,full,None,None)["position_evidence"]["strict_status"]!="YES"):
        raise ValueError("selected position support is missing from the effective evidence")
    if encoded(answer)!=encoded(expected):
        raise ValueError("displayed pointwise evidence changed")
    return expected
