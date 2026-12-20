#!/usr/bin/env python3
"""Pre-draw freeze and isolated post-freeze physical challenge replays."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime,timezone
from fractions import Fraction as Q
from math import asin,degrees,radians,sin,sqrt
from pathlib import Path
from random import Random
from secrets import token_hex

from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5c.boundary import STOPS
from grashof_workspace.pointing_families.uru_02f5d import balanced,balanced_verify,contact,dispatch,families
from uru_02f5c_disk import file_hash,read,sealed,store_json

ROSTERS=("P155 contact","wrist-ratio equality","W5 critical yaw","balanced rear gap",
         "reordered or perturbed stops","unsupported architecture")
SIGNED=([1,0,0],[-1,0,0],[0,0,1],[0,0,-1])
REF=FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)


def source():
    root=Path(__file__).resolve().parents[1]
    code=root/"src/grashof_workspace/pointing_families"
    modules=[Path(__file__),*(code/"uru_02f5c").glob("*.py"),*(code/"uru_02f3").glob("*.py"),
             *[(code/"uru_02f5d")/name for name in dispatch_sources()]]
    return {p.relative_to(root).as_posix():file_hash(p) for p in sorted(modules)}


def dispatch_sources():
    return ("scope.py","axial.py","symmetry.py","verify_transport.py","families.py",
            "contact.py","verify_contact.py","dispatch.py","balanced.py","balanced_verify.py")


def frozen(path):
    obj=read(path)
    if (obj!=sealed({k:v for k,v in obj.items() if k!="sha256"}) or obj["source"]!=source()
            or obj["groups"]!=list(ROSTERS)):
        raise ValueError("scientific method or draw design changed after freeze")
    return obj


def input_record(abc,p,stops,**details):
    return {"abc":list(map(str,abc)),"p":list(map(str,p)),"stops":stops,**details}


def rational(value,den=10**8):
    return Q(round(value*den),den)


def physics(seed):
    rng=Random(seed)
    campaigns=[]
    coaxial={"axes":list(balanced.AXES),"slots":list(balanced.SLOTS),"task":balanced.TASK,
             "flange":balanced.COAXIAL,"family":"A"}
    for s in range(6):
        for j in range(32):
            perturb=Q(rng.randrange(176,803),10**6)
            sign=(-1 if j&2 else 1)
            across=(-1 if j&1 else 1)
            if s==0:
                r=Q(rng.randrange(89000,95300),100000)
                t=contact.evaluate_squared(r*r)[1]
                z=sign*(float((t.lo+t.hi)/2)+across*float(perturb)/3)
                p=(-sqrt(float(r*r)-z*z),0.,z)
                row=input_record((Q(4,3),Q(2,3),Q(1,5)),[rational(v) for v in p],STOPS)
            elif s==1:
                a=rational(sin(radians(15)))+across*perturb
                c=Q(1,15)
                row=input_record((a,1,c),(sign*(Q(19,20)+perturb),perturb,-sign*perturb),
                                 [[-170,170],[-170,170],[-160,160],[-165,165],[-165,165]])
            elif s==2:
                c=Q(1,4)
                radius=families.w5_constants()[0]
                v=float((radius.lo+radius.hi)/2)
                yaw=rational(degrees(asin(float(c)/v)))+across*perturb
                row=input_record((1,1,c),(sign*(rational(v)-perturb/50),0,perturb/3),
                                 [[str(-yaw),str(yaw)],[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]])
            elif s==3:
                c=(Q(1,25),Q(1,10),Q(1,5))[j%3]
                rear=(Q(2)-c)*Q(7,8)
                y=rational(float(rear)*sin(radians(10)),10**6)+across*perturb
                elbow=[-135,135]
                shoulder=(90 if j%4<2 else 180)
                row=input_record((1,1,c),(-rear,y,sign*3*perturb),
                    [[-170,170],[-shoulder,shoulder],elbow,[-180,180],[-120,120],[-360,360]],
                    architecture="ZYYZYX",task_geometry=coaxial)
            elif s==4:
                abc=(Q(4,3),Q(2,3),Q(1,5)) if j%4<2 else (Q(2,3),Q(4,3),Q(1,5))
                wide=120+(j%8)
                row=input_record(abc,(sign*(Q(93,100)+perturb),across*perturb,sign*(Q(1,40)+3*perturb)),
                                 [[-14,14],[-170,170],[[-175,-wide],[wide,175]],[-165,165],[-165,165]])
            else:
                row=input_record((1,1,Q(1,10)),(sign*(Q(7,8)+perturb),perturb,across*perturb),
                                 [[-170,170],[-180,180],[-135,135],[-180,180],[-120,120]],
                                 architecture=("ZYYZX" if j%3 else "ZYYZYZ"))
            campaigns.append(row)
    return campaigns



def query(raw):
    if not isinstance(raw,dict) or set(raw)-{"abc","p","stops","angles","architecture","task_geometry"}:
        raise ValueError("physical input contains presentation names or verdict hints")
    arch=raw.get("architecture","ZYYZY")
    if arch=="ZYYZYX":
        task=raw["task_geometry"]
        reduced=balanced.five_axis({**task,"stops_deg":raw["stops"],"abc":raw["abc"]})
        return physical_input({**reduced,"p":raw["p"]}),True
    if arch!="ZYYZY":
        return None,False
    stripped={k:raw[k] for k in ("abc","p","stops","angles") if k in raw}
    return physical_input(stripped),False


def identity(raw):
    q,extended=query(raw)
    if extended:
        return digest({"five_axis":q.identity,"architecture":"ZYYZYX","task":raw["task_geometry"],
                       "sixth_stop":raw["stops"][5]})
    return q.identity if q is not None else digest({"unsupported":raw})


def draw(a):
    method=frozen(a.freeze)
    seed=token_hex(16)
    rows=physics(seed)
    kernels=[identity(row) for row in rows]
    if len(rows)!=192 or len(set(kernels))!=len(rows):
        raise ValueError("duplicate fresh physical requests")
    a.out.mkdir()
    store_json(a.out/"physical.json",rows)
    store_json(a.out/"audit.json",sealed({"method":method["sha256"],"seed":seed,
                "physical":file_hash(a.out/"physical.json"),"strata":[{"group":name,"ids":kernels[i*32:(i+1)*32]}
                    for i,name in enumerate(ROSTERS)]}))


def draw_readback(a):
    method=frozen(a.freeze)
    audit=read(a.draw/"audit.json")
    rows=physics(audit["seed"])
    exact=(a.draw/"physical.json").read_bytes()
    physical_ids=[identity(r) for r in rows]
    strata=[{"group":name,"ids":physical_ids[i*32:(i+1)*32]} for i,name in enumerate(ROSTERS)]
    if (encoded(rows)!=exact or audit["strata"]!=strata or audit["method"]!=method["sha256"]
            or file_hash(a.draw/"physical.json")!=audit["physical"]):
        raise ValueError("seed, ordered physical draw or strata changed")
    known=set()
    for path in a.history or []:
        data=read(path)
        for candidate in data:
            if isinstance(candidate,list):
                candidate=input_record((Q(4,3),Q(2,3),Q(1,5)),candidate,STOPS)
            known.add(identity({k:v for k,v in candidate.items() if k!="id"}))
    windows=[]
    for path in a.windows or []:
        windows.extend(read(path))
    registered=[]
    for win in windows:
        declared=physical_input({"abc":win["abc"],"p":[0,0,0],"stops":win["stops"]})
        registered.append((declared.query.exact_lengths,declared.physical_profile.key,win))
    overlaps=[]
    for raw,pid in zip(rows,physical_ids,strict=True):
        if pid in known:
            overlaps.append(pid)
            continue
        q,_=query(raw)
        if q is None:
            continue
        for abc,profile,win in registered:
            if q.query.exact_lengths!=abc or q.physical_profile.key!=profile:
                continue
            if all(v*win["denominator"] in win["axes"][axis]
                   for v,axis in zip(q.query.exact_target,"xyz",strict=True)):
                overlaps.append(pid)
    if overlaps:
        raise ValueError(f"fresh draw overlap must be independently handled: {overlaps}")
    store_json(a.out,sealed({"gate":"PASS","input_count":len(rows),"prior_identities":len(known),
                             "matched_windows_checked":len(windows),"overlaps":overlaps,
                             "regenerated_exact_bytes":True,"strata":list(ROSTERS)}))


def blind(entry):
    q,extended=query(entry)
    pid=identity(entry)
    if q is None:
        return {"physical_id":pid,"grade":"OPEN","method":"unsupported architecture",
                "packet":None,"axis_proofs":[],"reference":None}
    if extended:
        grades=balanced_verify.read_point(q.query.exact_lengths,entry["stops"][:5],q.query.exact_target)
        if grades is None:
            raise ValueError("balanced challenge exceeded exact query adapter scope")
        grade={"Y":"YES","N":"NO","O":"OPEN"}[grades[1]]
        science={"kind":"balanced-coaxial","reason":"isolated J6 roll invariant under pointing",
                 "verified_reach":grades[0],"verified_full":grades[1]}
        method="balanced independent directed geometry"
    else:
        result=dispatch.Dispatcher("analytical").run(q)
        if not dispatch.verify(q,result):
            raise ValueError("fresh automatic grade failed its independent reader")
        science=result.receipt
        grade=science["grade"]
        method=science["method"]
    base=full_pointing(q,REF)
    if not verify_full(q,base):
        raise ValueError("reference proof did not reopen")
    checks=[]
    for ray in SIGNED:
        result=heading(q,ray)
        if not verify_heading(q,ray,result):
            raise ValueError("signed physical heading reader disagreed")
        checks.append({"ray":ray,"proof":result})
    if ({"YES","NO"}<={base["strict_status"],grade} or grade=="YES"
            and any(item["proof"]["strict_status"]=="NO" for item in checks)):
        raise ValueError(f"independent challenge contradiction at {pid}")
    return {"physical_id":pid,"grade":grade,"method":method,"packet":science,
            "reference":base,"axis_proofs":checks}


def solve(a):
    method=frozen(a.freeze)
    if a.fresh:
        stage=read(a.draw_audit)
        if not stage["regenerated_exact_bytes"] or stage["overlaps"]:
            raise ValueError("fresh draw was not independently checked before score")
    rows=read(a.physical)
    a.out.mkdir()
    manifests={}
    for order,work in (("forward",rows),("reverse",list(reversed(rows)))):
        with ProcessPoolExecutor(max_workers=a.workers) as pool:
            results=list(pool.map(blind,work,chunksize=4))
        output=sealed({"order":order,"method":method["sha256"],"items":results})
        store_json(a.out/(order+".json"),output)
        manifests[order]=output["sha256"]
        if order=="forward":
            baseline=results
        elif baseline!=list(reversed(results)):
            raise ValueError("separate cold challenge orders differ by exact physical proof")
    tally=lambda subset:Counter(item["grade"] for item in subset)
    summary={"count":len(rows),"outcomes":tally(baseline),"order_manifests":manifests,
             "references":Counter((item["reference"]["strict_status"] if item["reference"] else "UNSUPPORTED")
                                  for item in baseline),"headings":sum(len(item["axis_proofs"]) for item in baseline)}
    if a.fresh:
        summary["strata"]={name:tally(baseline[i*32:(i+1)*32]) for i,name in enumerate(ROSTERS)}
    store_json(a.out/"summary.json",sealed(summary))
    print(summary,flush=True)


def main():
    p=ArgumentParser(description=__doc__)
    modes=p.add_subparsers(dest="command",required=True)
    for action,paths in (("freeze",("out",)),("draw",("freeze","out")),("audit",("freeze","draw","out")),
                         ("solve",("freeze","physical","out"))):
        sub=modes.add_parser(action)
        for key in paths:
            sub.add_argument("--"+key,type=Path,required=True)
        if action=="audit":
            sub.add_argument("--history",type=Path,nargs="+")
            sub.add_argument("--windows",type=Path,nargs="+")
        if action=="solve":
            sub.add_argument("--workers",type=int,default=6)
            sub.add_argument("--fresh",action="store_true")
            sub.add_argument("--draw-audit",type=Path)
    a=p.parse_args()
    if a.command=="freeze":
        import dataclasses
        store_json(a.out,sealed({"schema":"uru.02f5d.challenge-freeze.v1","UTC":datetime.now(timezone.utc).isoformat(),
                  "source":source(),"groups":list(ROSTERS),"per_group":32,"reference":dataclasses.asdict(REF),
                  "strata_generation":"independent frozen seed replay","budget":"disk 12000/depth 24, strict fixed-tip direction task"}))
    else:
        {"draw":draw,"audit":draw_readback,"solve":solve}[a.command](a)


if __name__=="__main__":
    main()
