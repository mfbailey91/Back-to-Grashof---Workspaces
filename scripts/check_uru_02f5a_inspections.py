#!/usr/bin/env python3
"""Seal 5A's automatic inspections before selected rays and challenge scoring."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path
import random

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise, reopen_point
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.evidence import merge, verify_effective
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from serve_uru_02f5a import SuccessorPointwise

SEED=502051920
SCHEMA="uru.02f5a.inspection.v1"
CHALLENGE_SCHEMA="uru.02f5a.challenge-inputs.v1"
INDEPENDENT_POLICY=FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,
                              use_probes=False,auto_refine=False)
ROOT=Path(__file__).resolve().parents[1]


def load(path):
    return json.loads(path.read_bytes())


def sealed(body):
    return {**body,"sha256":digest(body)}


def reopen_seal(record,schema):
    if (record.get("schema")!=schema or
            record.get("sha256")!=digest({k:v for k,v in record.items() if k!="sha256"})):
        raise ValueError(f"unexpected or altered {schema}")


def write(path,record):
    with path.open("xb") as out:
        out.write(encoded(record))


def solver_code():
    base=ROOT/"src/grashof_workspace/pointing_families"
    modules=(ROOT/"scripts/serve_uru_02f5a.py",Path(__file__).resolve(),
             base/"uru_02f3/full.py",base/"uru_02f3/directions.py",
             *sorted((base/"uru_02f5a").glob("*.py")))
    return {str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in modules}


def physical_roster(rows,expected):
    if (not isinstance(rows,list) or len(rows)!=expected or len({r["id"] for r in rows})!=expected
            or any(set(r)!={"id","abc","p","stops"} for r in rows)):
        raise ValueError("expected the unique physical-only inspection roster")
    return rows


def payload(row):
    return {k:v for k,v in row.items() if k!="id"}


def initial(row):
    request=payload(row)
    record,_=SuccessorPointwise().point(request,False)
    exact=reopen_point(request,record,binary64=False)
    if exact.get("heading") is not None or any(claim["kind"]=="selected"
                                               for claim in exact["effective_full"]["claims"]):
        raise ValueError("unexpected selected direction in automatic receipt")
    return {"id":row["id"],"input":request,"point":exact}


def check_initial(row,packet):
    request=payload(row)
    if packet["id"]!=row["id"] or packet["input"]!=request:
        raise ValueError("automatic pin order or physical request changed")
    result=reopen_point(request,packet["point"],binary64=False)
    if result.get("heading") is not None or any(c["kind"]=="selected" for c in result["effective_full"]["claims"]):
        raise ValueError("forbidden selected-direction contribution to automatic result")
    return result


def automatic(args):
    rows=physical_roster(load(args.physical),24)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        packets=list(pool.map(initial,rows))
    proofs={"schema":SCHEMA,"physics":digest(rows),"solver_code":solver_code(),"packets":packets}
    write(args.output,sealed(proofs))


def direction_replay(row,packet,ray_row,frozen):
    _,q=Pointwise.problem(payload(row),False)
    clean=check_initial(row,packet)
    if {k:v for k,v in ray_row.items() if k!="rays"}!=row or frozen["physical_id"]!=q.identity:
        raise ValueError(f"selected headings refer to a different pin {row['id']}")
    initial_full=clean["effective_full"]
    checks=[]
    claims=[]
    for ray in ray_row["rays"]:
        checked=heading(q,ray)
        if not verify_heading(q,ray,checked):
            raise ValueError(f"native FK or inverse exclusion did not reopen on {row['id']}")
        direct=checked["strict_status"]
        effective="YES" if direct=="OPEN" and initial_full["strict_status"]=="YES" else direct
        checks.append({"ray":ray,"direct":direct,"effective":effective,"proof":checked})
        claims.append({"kind":"selected","proof":checked})
    final=merge(q,initial_full["base"],initial_full["position"],[*initial_full["claims"],*claims],internal=True)
    if not verify_effective(q,final):
        raise ValueError(f"merged evidence did not reopen on {row['id']}")
    observed=[item["effective"] for item in checks]
    if observed!=frozen["rays"] or final["strict_status"]!=frozen["combined"]:
        raise ValueError(f"independent frozen pin grades contradict {row['id']}: {observed}, {final['strict_status']}")
    return {"id":row["id"],"physical_id":q.identity,"clean_grade":initial_full["strict_status"],
            "clean_method":initial_full["base"]["method"],"post_ray_grade":final["strict_status"],
            "installed_claims":len(final["claims"]),"checks":checks,"post_ray_proof":final}


def directions(args):
    rows=physical_roster(load(args.physical),24)
    candidate=load(args.automatic)
    reopen_seal(candidate,SCHEMA)
    if (candidate["physics"]!=digest(rows) or len(candidate["packets"])!=len(rows)
            or candidate["solver_code"]!=solver_code()):
        raise ValueError("automatic seal belongs to a different physical roster or implementation")
    # Grading inputs are read only in this second process, after establishing
    # that the clean output has exactly one physical receipt per requested pin.
    for row,packet in zip(rows,candidate["packets"],strict=True):
        check_initial(row,packet)
    rays=load(args.rays)
    frozen=load(args.reference)
    if not [r["id"] for r in rows]==[r["id"] for r in rays]==[r["id"] for r in frozen]:
        raise ValueError("separate reference inventory changed")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results=list(pool.map(direction_replay,rows,candidate["packets"],rays,frozen))
    observed=[item for r in results for item in r["checks"]]
    if len(observed)!=148:
        raise ValueError("selected direction inventory changed")
    write(args.output,sealed({"schema":"uru.02f5a.directed-inspections.v1","automatic":candidate["sha256"],
          "physical_sha256":digest(rows),"separate_ray_input_sha256":digest(rays),
          "separate_reference_sha256":digest(frozen),"pin_count":len(results),"directed_count":len(observed),
          "clean":Counter(r["clean_grade"] for r in results),"post_ray":Counter(r["post_ray_grade"] for r in results),
          "direct":Counter(r["direct"] for r in observed),"effective_rays":Counter(r["effective"] for r in observed),
          "results":results,"gate":"PASS"}))


def transform(row,rng,index):
    ratio=Q(rng.choice((-9,-7,-4,-2,1,3,6,8)),2500)
    u,v=(1-ratio*ratio)/(1+ratio*ratio),2*ratio/(1+ratio*ratio)
    scale=rng.choice((Q(1,10),Q(7,8),Q(11,9),Q(7,3),Q(10)))
    perturb=1+Q(rng.choice((-3,-2,-1,1,2,3)),10**7)
    a,b,c=map(Q,row["abc"])
    x,y,z=map(Q,row["p"])
    reflected=z*rng.choice((-1,1))
    return {"id":f"N{index:02d}","abc":[str(scale*q) for q in (a,b,c)],
            "p":[str(scale*perturb*q) for q in (u*x-v*y,v*x+u*y,reflected)],
            "stops":row["stops"]}


def freeze(args):
    pin_rows=physical_roster(load(args.physical),24)
    rng=random.Random(SEED)
    generated=[transform(raw,rng,index) for index,raw in enumerate(pin_rows,1)]
    # A separate exact wrist contact stratum stresses the strict ratio rule
    # from both sides with independently seeded dimensional scaling.
    for i,k in enumerate((-3,-2,-1,1,2,3),25):
        scale=rng.choice((Q(2,7),Q(1),Q(5,3)))
        a=Q(1,2)+Q(k,10**7)
        generated.append({"id":f"N{i:02d}","abc":[str(a*scale),str(scale),str(scale/20)],
                          "p":[str(Q(4,5)*scale),"0","0"],
                          "stops":[[-15,15],[-170,170],[[-140,-100],[100,140]],[-150,150],[-150,150]]})
    write(args.output,sealed({"schema":CHALLENGE_SCHEMA,"seed":SEED,"input_hash":digest(generated),
          "source_pin_hash":digest(pin_rows),"method":"exact sign bearing, unit scale and contact perturbations",
          "code_at_freeze":solver_code(),"inputs":generated}))


def challenge(row):
    exact=initial(row)
    candidate=check_initial(row,exact)
    _,q=Pointwise.problem(payload(row),False)
    base=full_pointing(q,INDEPENDENT_POLICY)
    if not verify_full(q,base):
        raise ValueError(f"independent cover failed physical readback at {row['id']}")
    full=candidate["effective_full"]
    proposed=full["missing_ray"]
    checked=None
    if proposed is not None:
        checked=heading(q,proposed)
        if not verify_heading(q,proposed,checked):
            raise ValueError(f"candidate direction failed independent readback at {row['id']}")
    return challenge_row(row,q,candidate,base,checked)


def challenge_row(row,q,candidate,base,checked):
    full=candidate["effective_full"]
    reference=base["strict_status"]
    if reference=="OPEN" and checked is not None and checked["strict_status"]=="NO":
        reference="NO"
    state=("OPEN" if reference=="OPEN" else "AGREES" if reference==full["strict_status"]
           else "CANDIDATE_ABSTAINS" if full["strict_status"]=="OPEN" else "CONFLICT")
    return {"id":row["id"],"physical_id":q.identity,"candidate":candidate,"candidate_grade":full["strict_status"],
            "candidate_method":full["base"]["method"],"strict_position":candidate["position_evidence"]["strict_status"],
            "numerical_only_position":candidate["position_evidence"]["status"]=="YES" and
            candidate["position_evidence"]["strict_status"]=="OPEN",
            "shortcuts_disabled_cover":base,"visited_cells":base["certificate"]["visited"],
            "checked_proposed_ray":checked,"independent_grade":reference,"decision":state}


def challenge_report(args):
    manifest=load(args.freeze)
    reopen_seal(manifest,CHALLENGE_SCHEMA)
    rows=physical_roster(manifest["inputs"],30)
    if manifest["input_hash"]!=digest(rows) or manifest["code_at_freeze"]!=solver_code():
        raise ValueError("fresh challenge code or physical inputs changed after freeze")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        results=list(pool.map(challenge,rows))
    report=challenge_summary(manifest,results)
    write(args.output,report)
    return 1 if report["gate"]=="HOLD" else 0


def challenge_summary(manifest,results):
    states=Counter(row["decision"] for row in results)
    return sealed({"schema":"uru.02f5a.challenge-results.v1","input_seal":manifest["sha256"],
           "independent_policy":{"cells":384,"depth":5,"family":False,"obstructions":False,"probes":False,"refine":False},
           "results":results,"decisions":states,"candidate_grades":Counter(row["candidate_grade"] for row in results),
           "strict_position_grades":Counter(row["strict_position"] for row in results),
           "numerical_only_position":sum(row["numerical_only_position"] for row in results),
           "independent_grades":Counter(row["independent_grade"] for row in results),
           "independent_cells_visited":sum(row["visited_cells"] for row in results),
           "gate":"HOLD" if states["CONFLICT"] else "PASS"})


def verify_challenges(args):
    manifest=load(args.freeze)
    archive=load(args.results)
    reopen_seal(manifest,CHALLENGE_SCHEMA)
    reopen_seal(archive,"uru.02f5a.challenge-results.v1")
    inputs=physical_roster(manifest["inputs"],30)
    if manifest["input_hash"]!=digest(inputs) or manifest["code_at_freeze"]!=solver_code():
        raise ValueError("fresh challenge code or physical inputs changed after freeze")
    results=[]
    for row,saved in zip(inputs,archive["results"],strict=True):
        request=payload(row)
        candidate=check_initial(row,{"id":saved["id"],"input":request,"point":saved["candidate"]})
        _,q=Pointwise.problem(request,False)
        base=saved["shortcuts_disabled_cover"]
        if base["policy"]!=asdict(INDEPENDENT_POLICY) or not verify_full(q,base):
            raise ValueError(f"altered independent policy or proof at {row['id']}")
        proposed=candidate["effective_full"]["missing_ray"]
        checked=saved["checked_proposed_ray"]
        if ((proposed is None)!=(checked is None)
                or checked is not None and not verify_heading(q,proposed,checked)):
            raise ValueError(f"unbound challenger ray at {row['id']}")
        results.append(challenge_row(row,q,candidate,base,checked))
    if archive!=challenge_summary(manifest,results):
        raise ValueError("stored challenge summary disagrees with reopened receipts")
    write(args.output,sealed({"schema":"uru.02f5a.challenge-replay.v1","gates":archive["decisions"],
                             "gate":archive["gate"],"results_sha256":archive["sha256"]}))
    return 1 if archive["gate"]=="HOLD" else 0


def mutation(args):
    rows=physical_roster(load(args.physical),24)
    archive=load(args.automatic)
    reopen_seal(archive,SCHEMA)
    check_initial(rows[0],archive["packets"][0])
    request=payload(rows[0])
    point,_=SuccessorPointwise().point({**request,"heading":[1,0,0]},False)
    if reopen_point({**request,"heading":[1,0,0]},point,binary64=False)["heading"] is None:
        raise ValueError("mutation did not exercise a genuine selected evidence packet")
    copy=dict(archive["packets"][0],point=point)
    invalid=sealed({k:v for k,v in archive.items() if k not in {"packets","sha256"}}|
                   {"packets":[copy,*archive["packets"][1:]]})
    reopen_seal(invalid,SCHEMA)
    try:
        check_initial(rows[0],invalid["packets"][0])
    except ValueError as error:
        write(args.output,sealed({"schema":"uru.02f5a.automatic-inspection-mutation.v1","mutation":"M27",
             "gate":"PASS","valid_control":archive["sha256"],"invalid_resealed":invalid["sha256"],
             "physical_id":point["request_id"],"typed_failure":str(error)}))
        return
    raise ValueError("authentic selected direction was incorrectly admitted into the automatic ledger")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    options={"automatic":("physical","output"),"directions":("physical","automatic","rays","reference","output"),
             "freeze":("physical","output"),"challenge":("freeze","output"),
             "verify-challenges":("freeze","results","output"),"mutation":("physical","automatic","output")}
    methods={"automatic":automatic,"directions":directions,"freeze":freeze,"challenge":challenge_report,
             "verify-challenges":verify_challenges,"mutation":mutation}
    for mode,keys in options.items():
        tool=sub.add_parser(mode)
        for key in keys:
            tool.add_argument("--"+key,type=Path,required=True)
        tool.add_argument("--workers",type=int,default=4)
    args=p.parse_args()
    return methods[args.mode](args)


if __name__=="__main__":
    raise SystemExit(main())
