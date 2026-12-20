"""Scoped full-pointing routes. Measurements and prior decision labels are external."""
from collections import Counter
from dataclasses import dataclass

from ..uru_02f5c import disk, missing, verify_disk
from . import axial,contact,families,scope,symmetry,verify_contact,verify_transport

ROUTES=("direct","axial","symmetry","combined","analytical")


@dataclass
class Answer:
    receipt:dict
    source: object = None
    original:dict|None = None


class Dispatcher:
    def __init__(self,route):
        if route not in ROUTES:
            raise ValueError("unknown independently measured route")
        self.route=route
        self.cache={}
        self.work=Counter()

    def derive(self,q):
        if self.route=="analytical":
            for method,kernel in (("family",families.classify),("contact",contact.classify)):
                proof=kernel(q)
                if proof is not None:
                    self.work["analytical_hits"]+=1
                    return {"kind":method,"method":proof.get("family",proof.get("rule")),
                            "grade":proof["grade"],"physical_id":q.identity,"proof":proof}
        if self.route in ("axial","combined","analytical"):
            result=axial.exclude(q)
            self.work["axial_proposals"]+=result["proposals"] if result is not None else len(axial.proposed(q))
            if result is not None:
                self.work["axial_hits"]+=1
                return result
        self.work["disk"]+=1
        proof=disk.produce(q)
        self.work["boxes"]+=proof["visited"]
        if proof["strict_status"]=="YES":
            return {"kind":"disk","method":"simultaneous-disk","grade":"YES","physical_id":q.identity,"proof":proof}
        self.work["search"]+=1
        residual=missing.search(q,proof)
        result={"kind":"fallback","method":residual["source"] or "incomplete-reference",
                "grade":residual["strict_status"],"physical_id":q.identity,"disk":proof,"proof":residual}
        if residual.get("ray") is not None:
            # Keep the standalone directed packet for independent transport.
            result["ray"]=residual["ray"]
        return result

    def run(self,q):
        if self.route not in ("symmetry","combined","analytical") or scope.centered(q) is None:
            return Answer(self.derive(q))
        center=scope.reflected_tip(q)
        key=(q.physical_profile.key,q.query.exact_lengths,center)
        representative,candidate=self.cache.get(key,(None,None))
        if candidate is None:
            representative=scope.with_tip(q,center)
            candidate=self.derive(representative)
            if not verify(representative,Answer(candidate)):
                raise ValueError(f"canonical proof did not reopen at {representative.identity}")
            self.cache[key]=(representative,candidate)
        if representative.identity==q.identity:
            return Answer(candidate)
        base=candidate
        if candidate["kind"]=="fallback" and candidate.get("ray"):
            base={**candidate,"proof":candidate["proof"]["proof"],"kind":"ray"}
        result=symmetry.transport(representative,q,base)
        if result is not None:
            self.work["transported"]+=1
            return Answer(result,representative,base)
        self.work["failed_transport"]+=1
        return Answer(self.derive(q))


def verify(q,answer):
    row=answer.receipt
    kind=row["kind"]
    if row["physical_id"]!=q.identity:
        return False
    if answer.source is not None:
        return verify_transport.verify(answer.source,q,row,answer.original)
    if kind=="disk":
        return row["grade"]==row["proof"]["strict_status"]=="YES" and verify_disk.verify(q,row["proof"])
    if kind=="ray":
        return axial.verify(q,row)
    if kind=="family":
        return row["grade"]==row["proof"]["grade"] and families.verify(q,row["proof"])
    if kind=="contact":
        return row["grade"]==row["proof"]["grade"] and verify_contact.verify(q,row["proof"])
    if kind=="fallback":
        return (row["grade"]==row["proof"]["strict_status"] and verify_disk.verify(q,row["disk"])
                and missing.verify(q,row["disk"],row["proof"]))
    return False


def admitted(q, solver, candidate):
    """Reopen the target proof or fall through to independent direct work."""
    if verify(q,candidate):
        return candidate
    if candidate.source is None:
        raise ValueError(f"uncertified proof at {q.identity}")
    solver.work["failed_transport_readback"]+=1
    direct=Dispatcher("direct")
    replacement=direct.run(q)
    solver.work.update(direct.work)
    if not verify(q,replacement):
        raise ValueError(f"uncertified direct fallback at {q.identity}")
    return replacement
