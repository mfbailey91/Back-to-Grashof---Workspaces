"""Reader-only line controls, independent physical comparisons and scoring."""
from csv import DictReader
from dataclasses import dataclass
from fractions import Fraction as Q
from itertools import pairwise, product
from math import sqrt

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f5e.typical_verify import read_point
from ..uru_02g2 import records, triangles as V
from ..uru_02g2.sections import typical
from ..uru_02g3 import endpoints
from ..uru_02g4 import fidelity, fresh, study
from . import boundary, boundary_reader


@dataclass(frozen=True)
class Cut:
    group: str
    id: str
    p: tuple
    q: tuple
    probes: dict
    brackets: tuple
    disposition: str = "ACCEPT"
    note: object = None

    def wire(self):
        return {"group": self.group, "id": self.id, "p": list(map(str,self.p)), "q": list(map(str,self.q)),
                "probes": [[str(t),g] for t,g in self.probes.items()],
                "brackets": [list(map(str,b)) for b in self.brackets], "reference": self.disposition,
                "detail": self.note}


def typed(physical, name, p, q, checks=None, note=None):
    if checks is None:
        checks = tuple(map(Q,(0,"1/8","1/4","1/2","3/4","7/8",1)))
    probes = {t: read_point(physical,V.segment_point(p,q,t))[1] for t in checks}
    packet = boundary_reader.reopen(physical, boundary.cut(physical,p,q))
    brackets = tuple(study.root_intersections(packet))
    disposition = packet["status"]
    if packet["contacts"]:
        disposition = "CONTACT" if disposition == "ACCEPT" else disposition
    if "OPEN" in probes.values():
        disposition = "PARTIAL"
    return Cut(name,fresh.segment_id(physical,p,q),p,q,probes,brackets,disposition,
               {"type":note,"proof_sha256":packet["sha256"],"contacts":packet["contacts"],
                "unresolved":packet["unresolved"]})


def archived(physical, pinned, case, group, integration, baseline, review):
    event = study.parent_events(pinned)
    held = records.unseal(records.read(integration/"verification/holdout.json"))
    prior = records.unseal(records.read(baseline/"surface"/"fresh-roster.json"))[case]
    for row in group:
        p,q,probes,marks = endpoints.physical_cut(physical,row,event[row["edge_id"]])
        yield Cut("registered",row["edge_id"],p,q,probes,tuple(marks))
    for row,(p,q,probes,marks) in fidelity.holdout_rows(held,case,physical):
        yield Cut("frozen",row["edge_id"],p,q,probes,tuple(marks))
    for row in prior["rows"]:
        p,q,probes = fresh.independently_check_probes(physical,row)
        if row["stratum"] == "oblique-rear":
            yield Cut("prior-rear",row["edge_id"],p,q,probes,tuple(tuple(map(Q,m)) for m in row["proof"]))
        else:
            yield typed(physical,"prior-seam",p,q,tuple(probes))
    with (review/"observed"/"latitude.csv").open(newline="") as stream:
        for row in DictReader(stream):
            if row["case"] != case or row["format"] != "JS":
                continue
            p,q = [V.vector(row[key].split()) for key in ("p","q")]
            depth = Q(row["depth"])
            ref = rear_reference(physical,p,q,depth,int(row["sign"]))
            if ref is None:
                raise ValueError("review chord is detached from the physical rear chart")
            probes,marks = ref
            yield Cut("review" if row["group"]=="new" else "calibration",fresh.segment_id(physical,p,q),
                      p,q,probes,marks,note={"depth":str(depth),"elevation":row["u"]})
    for label,(p,q,probes,_) in study.contact_controls(case,physical):
        yield typed(physical,"rear-singletons",p,q,tuple(probes),label)
    if case == "02-typical90":
        yield from lateral_controls(physical)


def lateral_controls(physical):
    height=Q(physical["abc"][0])
    xs=("0.98165","0.98170","0.98172","0.98173","0.98174","0.98175","0.98176","0.981769")
    for x,sy,sz in product(map(Q,xs),(-1,1),(-1,1)):
        p,q=tuple((-x,sy*y,sz*height) for y in (Q(1,100),Q(3,10)))
        yield typed(physical,"lateral",p,q,tuple(map(Q,(0,"1/2","137/200",1))))
    for sy,sz in product((-1,1),repeat=2):
        yield typed(physical,"genuine-gap",(Q("-.99"),0,sz*height),(Q("-.99"),sy*Q(".30"),sz*height))


def rear_reference(physical, p, q, depth, sign):
    chart = typical.bind(physical)
    a,b,c = chart.lengths
    radius = b-c
    delta = V.subtract(q,p)
    if not V.dot(delta,delta) == (2*radius*fresh.SPAN)**2:
        return None
    middle = V.segment_point(p,q,Q(1,2))
    normal = V.subtract(middle,(0,0,sign*a))
    if V.dot(normal,delta) != 0 or V.dot(normal,normal) != (radius*(1-depth))**2:
        return None
    minimum = min(Q(1),max(Q(0),-V.dot(p,delta)/V.dot(delta,delta)))
    bottom = V.segment_point(p,q,minimum)
    if not (chart.lower.hi**2 < V.dot(bottom,bottom)
            and max(V.dot(p,p),V.dot(q,q)) < chart.outer**2
            and all(x < 0 and sign*z > 0 and (typical.S10.scale(x)+typical.C10.scale(abs(y))).hi < 0
                    for x,y,z in (p,q))):
        return None
    probes = {Q(0):"NO",Q(1,2):"YES",Q(1):"NO"}
    if any(read_point(physical,V.segment_point(p,q,t))[1] != g for t,g in probes.items()):
        return None
    spread = root(I.point(depth*(2-depth))).scale(1/(2*fresh.SPAN))
    return probes, ((Q(1,2)-spread.hi,Q(1,2)-spread.lo),(Q(1,2)+spread.lo,Q(1,2)+spread.hi))


def new_roster(physical, seed, excluded):
    a,b,c = map(Q,physical["abc"])
    scale = a+b+c
    radius = b-c
    sign_seed = 1 if int(seed[:2],16)%2 else -1
    seen = set(excluded)
    attempts = []
    for u,code,depth,sign in product(map(Q,(".28",".34",".41")),(-21,37),(Q(1,125000),Q(1,60000)),(-1,1)):
        depth *= 1+sign_seed*Q(1,64)
        bearing = Q(code*sign_seed,1000)
        co,si = (1-bearing*bearing)/(1+bearing*bearing),2*bearing/(1+bearing*bearing)
        h,v = (1-u*u)/(1+u*u),2*u/(1+u*u)
        normal = (-h*co,h*si,sign*v)
        meridian,azimuth = (v*co,-v*si,sign*h),(si,co,0)
        tangent = V.add(V.scale(meridian,Q(12,13)),V.scale(azimuth,Q(5*sign_seed,13)))
        middle = V.add((0,0,sign*a),V.scale(normal,radius*(1-depth)))
        p,q = tuple(V.add(middle,V.scale(tangent,f*radius*fresh.SPAN)) for f in (-1,1))
        reference=rear_reference(physical,p,q,depth,sign)
        note={"depth":str(depth),"elevation":str(u)}
        key=fresh.segment_id(physical,p,q)
        attempts.append(Cut("new-rear",key,p,q,*reference,note=note) if reference else
                        Cut("new-rear",key,p,q,{},(),"INAPPLICABLE",note))
    for ze,offset,sign in product(map(Q,("11/40","21/40","23/40")),map(Q,("1/96","1/235")),(-1,1)):
        h = root(I.point(1-ze*ze))
        r = radius*(h.lo+h.hi)/2
        y = Q(7,40)
        z = sign*(a+radius*ze)
        p,q = (-r*(1-offset),r*(y-Q(1,12)),z),(-r*(1+offset),r*(y+Q(1,12)),z)
        cut = typed(physical,"new-seam",p,q)
        attempts.append(cut if cut.brackets or cut.disposition != "ACCEPT" else
                        Cut(cut.group,cut.id,p,q,cut.probes,(),"INAPPLICABLE",cut.note))
    outer=a+b-c
    for depth,sy,sz in product(map(Q,("1/7000","1/25000","1/150000")),(-1,1),(-1,1)):
        z = sz*(outer-scale*depth)
        cap = root(I.point(outer*outer-z*z))
        y = sy*(cap.lo+cap.hi)/Q(800+2*sign_seed)
        # Keep the physical center and two near-pole sign copies in each chord.
        chord = 2*cap.hi
        attempts.append(typed(physical,"new-polar",(-chord,y,z),(chord,y,z),note=str(depth)))
    for cut in attempts:
        canonical=fresh.segment_id(physical,cut.p,cut.q)
        if canonical in seen:
            raise ValueError("post-seal roster duplicated a historical physical request")
        seen.add(canonical)
    return attempts


def grade(cut, measurement, scale):
    roots = list(map(Q,measurement["crossings"]))
    samples = [[str(t),g] for t,g in cut.probes.items() if g != "OPEN"]
    observed = [row for row in measurement["samples"] if row[0] in {s[0] for s in samples}]
    match = (len(roots) == len(cut.brackets) and measurement["status"] == "OK"
             and not any(measurement[field] for field in ("contacts","coplanar_candidates","endpoint_hits"))
             and all(a < b for a,b in pairwise([Q(0),*roots,Q(1)])))
    errors = [max(abs(t-lo),abs(t-hi)) for t,(lo,hi) in zip(roots,cut.brackets)] if match else []
    error = max(errors,default=Q(0))
    length2 = V.dot(V.subtract(cut.q,cut.p),V.subtract(cut.q,cut.p))
    spans = [c-b for (_,b),(c,_) in pairwise(cut.brackets)]
    if len(roots) == 1:
        spans.extend((cut.brackets[0][0],1-cut.brackets[-1][1]))
    width = min(spans,default=Q(1))
    abs_pass = match and error**2*length2 <= (scale/4000)**2
    rel_pass = match and width>0 and 10*error<=width
    eligibility = cut.disposition == "ACCEPT"
    return {"wire": measurement,"eligible":eligibility,"ordered":match,"probe_match":samples==observed,
            "within_model_error":abs_pass,"within_local_width":rel_pass,
            "max_error_model_estimate":float(error)*sqrt(float(length2)) if match else None,
            "max_error_parameter":str(error) if match else None,
            "pass":eligibility and match and samples==observed and abs_pass and rel_pass}
