"""Task-separated pointing routes. Scientific admission is independent of measurements."""
from collections import Counter
from dataclasses import dataclass

from ..uru_02f.request import DIRECTED_HEADING, FULL_POINTING
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f3.rays import SCHEMA as SQUARED_RAY
from ..uru_02f5c import disk, missing, verify_disk
from . import axial,contact,families,scope,symmetry,verify_contact,verify_transport
from .verify_discovery import verify_discovery

ROUTES=("direct","axial","symmetry","combined","analytical")
SYMMETRIC={"symmetry","combined","analytical"}
AXIAL={"axial","combined","analytical"}
GRADES={"YES","NO","OPEN"}
FIELDS={"schema","task","query_id","physical_id","kind","method","grade","proof"}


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
        self.sources=verify_transport.SourceAdmission()
        self.work=Counter()
        self.transport_status="not-considered"

    def analytical(self,q):
        for method,kernel in (("family",families.classify),("contact",contact.classify)):
            proof=kernel(q)
            if proof is not None:
                self.work["analytical_hits"]+=1
                return scope.receipt(q,{"kind":method,"method":proof.get("family",proof.get("rule")),
                                        "grade":proof["grade"],"proof":proof})
        return None

    def derive(self,q):
        q.task_id(FULL_POINTING)
        formula=self.analytical(q) if self.route=="analytical" else None
        return formula if formula is not None else self.pointwise(q)

    def pointwise(self,q):
        if self.route in AXIAL:
            result=axial.exclude(q)
            self.work["axial_proposals"]+=result["proposals"] if result is not None else len(axial.proposed(q))
            if result is not None:
                self.work["axial_hits"]+=1
                return scope.receipt(q,result)
        self.work["disk"]+=1
        proof=disk.produce(q)
        self.work["boxes"]+=proof["visited"]
        if proof["strict_status"]=="YES":
            return scope.receipt(q,{"kind":"disk","method":"simultaneous-disk","grade":"YES","proof":proof})
        self.work["search"]+=1
        residual=missing.search(q,proof)
        result={"kind":"fallback","method":residual["source"] or "incomplete-reference",
                "grade":residual["strict_status"],"disk":proof,"proof":residual}
        if residual["ray"] is not None:
            result["ray"]=residual["ray"]
        return scope.receipt(q,result)

    def run(self,q,*,task=None):
        selected=DIRECTED_HEADING if q.requested_heading is not None else FULL_POINTING
        if task is None:
            task=selected
        if task not in (FULL_POINTING,DIRECTED_HEADING):
            raise ValueError("unknown calibrated task for the pointing dispatcher")
        q.task_id(task)
        self.transport_status="not-considered"
        if task==DIRECTED_HEADING:
            self.work["directed"]+=1
            ray=q.directed_ray()
            proof=heading(q,ray)
            return Answer(scope.receipt(q,{"kind":"heading","method":"directed-inverse",
                                           "grade":proof["strict_status"],"proof":proof,"ray":ray},task))
        model=scope.centered(q) if self.route in SYMMETRIC else None
        center=scope.reflected_tip(q) if model is not None else None
        if self.route=="analytical":
            formula=self.analytical(q)
            if formula is not None:
                if center is not None and center!=q.query.exact_target:
                    self.transport_status="analytical-ineligible"
                    self.work["transport_not_applicable_formula"]+=1
                return Answer(formula)
        if center is None:
            return Answer(self.pointwise(q))
        representative=scope.with_tip(q,center)
        key=representative.task_id(FULL_POINTING)
        candidate=self.cache.get(key)
        if candidate is None:
            candidate=self.pointwise(representative)
            if not self.sources.verify(representative,candidate):
                raise ValueError(f"canonical proof did not reopen at {representative.identity}")
            self.cache[key]=candidate
        if representative.identity==q.identity:
            return Answer(candidate)
        self.transport_status=transport_eligibility(candidate)
        if self.transport_status!="eligible":
            self.work["transport_"+self.transport_status.replace("-","_")]+=1
            return Answer(self.pointwise(q),representative,candidate)
        result=symmetry.transport(representative,q,candidate)
        if result is not None:
            self.transport_status="transported"
            self.work["transported"]+=1
            return Answer(result,representative,candidate)
        self.transport_status="producer-failed"
        self.work["failed_transport"]+=1
        return Answer(self.pointwise(q),representative,candidate)


def transport_eligibility(base):
    if base["kind"]=="disk" and base["grade"]=="YES":
        return "eligible"
    ray=base.get("ray")
    if base["grade"]!="NO" or ray is None:
        return "no-transferable-proof"
    if isinstance(ray,dict) and ray.get("schema")!=SQUARED_RAY:
        return "unsupported-ray-type"
    return "eligible"


def verified_identity(q,row):
    return (isinstance(row,dict) and row["schema"]==scope.RECEIPT_SCHEMA and row["grade"] in GRADES
            and row["physical_id"]==q.identity and row["query_id"]==q.task_id(row["task"]))


def verify_direct(q,row):
    try:
        if not verified_identity(q,row):
            return False
        kind,method,proof,grade=(row[k] for k in ("kind","method","proof","grade"))
        if row["task"]==DIRECTED_HEADING:
            return (row.keys()==FIELDS|{"ray"} and kind=="heading" and method=="directed-inverse"
                    and row["ray"]==q.directed_ray() and grade==proof["strict_status"]
                    and verify_heading(q,row["ray"],proof))
        if row["task"]!=FULL_POINTING:
            return False
        if kind=="ray":
            return (row.keys()==FIELDS|{"ray","proposals"} and method=="axial" and axial.verify(q,row)
                    and all(heading(q,ray)["strict_status"]!="NO" for ray in axial.proposed(q)[:row["proposals"]-1]))
        if kind=="fallback":
            ray=proof["ray"]
            keys=FIELDS|{"disk"}|({"ray"} if ray is not None else set())
            return (row.keys()==keys and row.get("ray")==ray and grade==proof["strict_status"]
                    and method==(proof["source"] or "incomplete-reference")
                    and verify_discovery(q,row["disk"],proof))
        if row.keys()!=FIELDS:
            return False
        if kind=="disk":
            return method=="simultaneous-disk" and grade==proof["strict_status"]=="YES" and verify_disk.verify(q,proof)
        if kind=="family":
            return method==proof["family"] and grade==proof["grade"] and families.verify(q,proof)
        if kind=="contact":
            return method==proof["rule"] and grade==proof["grade"] and verify_contact.verify(q,proof)
        return False
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False


def verify(q,answer,source_cache=None):
    row=answer.receipt
    if isinstance(row,dict) and row.get("method")=="signed-reflection":
        if answer.source is None or answer.original is None:
            return False
        return verify_transport.verify(answer.source,q,row,answer.original,source_cache=source_cache)
    if (answer.source is None)!=(answer.original is None):
        return False
    if answer.source is not None:
        cache=verify_transport.SourceAdmission() if source_cache is None else source_cache
        if (verify_transport.symmetry_axes(answer.source,q) is None
                or not cache.verify(answer.source,answer.original)):
            return False
    return verify_direct(q,row)


def admitted(q, solver, candidate):
    """Reopen the target proof or fall through to independent direct work."""
    if verify(q,candidate,solver.sources):
        return candidate
    if candidate.receipt.get("method")!="signed-reflection":
        raise ValueError(f"uncertified proof at {q.identity}")
    solver.transport_status="reader-failed"
    solver.work["failed_transport_readback"]+=1
    direct=Dispatcher("direct")
    replacement=direct.run(q)
    solver.work.update(direct.work)
    if not verify(q,replacement):
        raise ValueError(f"uncertified direct fallback at {q.identity}")
    return Answer(replacement.receipt,candidate.source,candidate.original)
