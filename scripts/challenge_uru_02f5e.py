#!/usr/bin/env python3
"""Freeze, draw, solve and independently reopen the crossed 02F.5E challenges."""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from fractions import Fraction as Q
from hashlib import sha256
from itertools import product
from math import lcm, radians, sin, sqrt, tan
from pathlib import Path
from random import Random
from secrets import token_hex

import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import (
    DIRECTED_HEADING, FULL_POINTING, REACH, Request, digest, encoded,
)
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f5c import reach, verify_reach
from grashof_workspace.pointing_families.uru_02f5d import balanced, dispatch
from grashof_workspace.pointing_families.uru_02f5e import narrow, radial_admission, registry, typical_verify
from uru_02f5c_disk import read
from uru_02f5d_challenge import blind, identity as historical_identity


SCHEMA = "uru.02f5e.crossed-physical.v1"
MATRIX = (("02","narrow"),("06","narrow"),("10","narrow"),
          ("02","typical90"),("04","typical90"),("10","typical90"),
          ("02","wide"),("04","wide"))
PROFILES = {"family","abc","axes","slots","flange","task","stops_deg"}
NAMES = ("axes","slots","flange","task","family","offsets","signs","tool")
STATUS = {"Y":"YES","N":"NO","O":"OPEN"}
DIRECTIONS = ((1,0,0),(-1,0,0),(0,0,1),(0,0,-1))


def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def seal(body):
    return {**body,"sha256":digest(body)}


def save(path, item):
    with path.open("xb") as stream:
        stream.write(encoded(item))


def verified(path):
    value = read(path)
    if value != seal({k:v for k,v in value.items() if k!="sha256"}):
        raise ValueError(f"unsealed challenge artifact {path}")
    return value


def method():
    root = Path(__file__).resolve().parents[1]
    core = root/"src/grashof_workspace/pointing_families"
    paths = [Path(__file__), root/"scripts/uru_02f5d_challenge.py", root/"scripts/uru_02f5c_disk.py"]
    for folder in ("uru_02f","uru_02f1","uru_02f3","uru_02f5c","uru_02f5d"):
        paths.extend(sorted((core/folder).glob("*.py")))
    paths.extend(core/"uru_02f5e"/name for name in
                 ("narrow.py","radial_admission.py","registry.py","typical.py","typical_verify.py"))
    return {p.relative_to(root).as_posix():file_hash(p) for p in paths}


def check_freeze(path):
    freeze = verified(path)
    if freeze["schema"]!=SCHEMA or freeze["method"]!=method():
        raise ValueError("source changed after independent challenge method freeze")
    return freeze


def pack(profile, xyz):
    return {"physical":profile, "tip":list(map(str,xyz))}


def mutate(profile, field):
    changed = deepcopy(profile)
    if field=="axes":
        changed["axes"][3]="X"
    elif field=="slots":
        changed["slots"][3]=1
    elif field=="flange":
        changed["flange"]="offset 1/80 in local Y before tool translation"
    elif field=="task":
        changed["task"]="complete SO(3) orientation with commanded tool roll"
    elif field=="family":
        changed["family"]="B"
    elif field=="offsets":
        changed["offsets_deg"]=[0,0,"1/10",0,0,0]
    elif field=="signs":
        changed["axis_sign"]=[1,-1,1,1,1,1]
    elif field=="tool":
        changed["tool_rotation"]=["0","0","1/10"]
    else:
        raise ValueError("unknown architecture challenge")
    return changed


def reroll(arms, seed):
    rng = Random(seed)
    by_name = {row["id"]:tuple(map(Q,row["abc"])) for row in arms}
    rows = []
    draws = []
    for arm,kind in MATRIX:
        a,b,c = by_name[arm]
        delta = Q(rng.randrange(11,89),100_000)
        if kind=="wide":
            sites = [(a+b-c+i*delta,Q(0),Q(0)) for i in (-1,0,1)]
            field, limit = 2, Q(175)-Q(1,4)
        elif kind=="narrow":
            radial = sqrt(float(a*a+b*b-a*b))-float(c)
            wedge = float(c)/sin(radians(13))
            center = (radial+wedge)/2
            x = Q(round(center*100_000),100_000)
            sites = [(x,delta,delta*3)]
            field, limit = 0, Q(13)+Q(1,4)
        else:
            x=(a+b-c)*Q(7,8)+delta
            y=Q(round(float(x)*tan(radians(10))*100_000),100_000)
            sites = [(x,y+delta,delta*2)]
            field, limit = 1, Q(90)+Q(1,4)
        for x,y,z in sites:
            start = len(rows)
            for reverse, sheet, perturb in product((False,True),(-1,1),(False,True)):
                abc = (b,a,c) if reverse else (a,b,c)
                profile = registry.make_profile(abc,registry.CLASSES[kind])
                if perturb:
                    profile["stops_deg"][field]=[str(-limit),str(limit)]
                rows.append(pack(profile,(sheet*x,y,z)))
            draws.append({"row_range":[start,len(rows)],"class":kind,"base_arm":arm,"changed_stop":field+1,
                          "wide_outer_candidate":kind=="wide" and x==a+b-c})
    for field in NAMES:
        start=len(rows)
        for arm in ("02","04","06","10"):
            abc=by_name[arm]
            profile = registry.make_profile(abc,registry.CLASSES["wide"])
            shift = Q(rng.randrange(101,890),100_000)
            rows.append(pack(mutate(profile,field),(sum(abc)*Q(1,3)+shift,shift,-shift)))
        draws.append({"row_range":[start,len(rows)],"unsupported_field":field})
    ids = [case_identity(row) for row in rows]
    if len(ids)!=128 or len(set(ids))!=len(ids):
        raise ValueError("fresh paired challenge draw contains repeated physical tasks")
    return rows,draws


def case_identity(raw):
    payload = registry.calibration(raw["physical"])
    tip = list(map(str,map(Q,raw["tip"])))
    return digest({"schema":SCHEMA,"physical":payload,"tip":tip,"task":FULL_POINTING})


def adapt(row):
    if set(row)!={"physical","tip"}:
        raise ValueError("challenge contains a label or outcome")
    try:
        physical = row["physical"]
        if set(physical)!=PROFILES:
            return None
        reduced = balanced.five_axis(physical)
    except (KeyError,TypeError,ValueError):
        return None
    raw = {**reduced,"p":row["tip"]}
    return physical_input(raw),raw


def match_key(raw):
    admitted=adapt(raw)
    return None if admitted is None else admitted[0].identity


def check_overlap(rows, files):
    historical = {historical_identity(raw) for path in files for raw in read(path)}
    joined = {match_key(raw) for raw in rows} - {None}
    if historical & joined:
        raise ValueError("fresh physical challenge reused an earlier decision")
    return {"retained_comparator_identities":len(historical),"overlap":0}


def check_draw(path, freeze, original):
    observed=verified(path/"draw.json")
    physics,groups=reroll(read(original),observed["seed"])
    if (observed["method"]!=freeze["sha256"] or observed["groups"]!=groups
            or observed["source"]!=file_hash(original)
            or observed["raw_physical"]!=file_hash(path/"physical.json")
            or encoded(physics)!=(path/"physical.json").read_bytes()):
        raise ValueError("physical draw bytes, pair membership or method freeze changed")
    return physics,observed


def distance_membership(intervals, radius2):
    possibilities = []
    for lo,hi in intervals:
        small,big = tuple(map(Q,lo)),tuple(map(Q,hi))
        if small[1]**2 <= radius2 <= big[0]**2:
            return "YES"
        possibilities.append(small[0]**2 <= radius2 <= big[1]**2)
    return "OPEN" if any(possibilities) else "NO"


def radial_answer(q, raw):
    model = balanced.describe(raw["stops"],raw["abc"])
    if model is None or model["kind"]!="radial":
        return None
    rl,fl = balanced.radial_sets(*q.query.exact_lengths,model["elbow"])
    result = {"RL":rl,"FL":fl}
    r2 = sum(v*v for v in q.query.exact_target)
    grades = [distance_membership([(v["lo"]["bounds"],v["hi"]["bounds"]) for v in interval],r2)
              for interval in (result["RL"],result["FL"])]
    return {"workspace":grades,"radius_squared":str(r2),"sets":result}


def check_radial(q, raw, proof):
    model = balanced.describe(raw["stops"],raw["abc"])
    if not model or model["kind"]!="radial" or proof["radius_squared"]!=str(sum(v*v for v in q.query.exact_target)):
        return False
    reference = radial_admission.shell_layers(q.query.exact_lengths,model["elbow"])
    grades = []
    for key,intervals in zip(("RL","FL"),reference,strict=True):
        original = proof["sets"][key]
        if len(original)!=len(intervals):
            return False
        for item,(lo,hi) in zip(original,intervals,strict=True):
            radial_admission.check_endpoint(item["lo"],lo,max(q.query.exact_lengths),"challenge lower")
            radial_admission.check_endpoint(item["hi"],hi,max(q.query.exact_lengths),"challenge upper")
        grades.append(distance_membership([(lo.json(),hi.json()) for lo,hi in intervals],Q(proof["radius_squared"])))
    return proof["workspace"]==grades


def pack_answer(answer):
    return {"receipt":answer.receipt,"source":None if answer.source is None else answer.source.as_dict(),
            "original":answer.original}


def unpack_answer(packet):
    source = Request.reopen(packet["source"]) if packet["source"] is not None else None
    return dispatch.Answer(packet["receipt"],source,packet["original"])


def directed(q):
    checks = []
    solver = dispatch.Dispatcher("direct")
    for direction in DIRECTIONS:
        heading = Request.from_profile(q.query.exact_lengths,q.query.exact_target,q.physical_profile,heading=direction)
        checks.append(solver.run(heading,task=DIRECTED_HEADING).receipt)
    return checks


def reach_basis(q,raw):
    denominator = lcm(*(v.denominator for v in q.query.exact_target))
    integer = [int(v*denominator) for v in q.query.exact_target]
    args = q.query.exact_lengths,q.physical_profile,np.asarray([integer],dtype=np.int64),denominator
    codes = reach.candidate_codes(*args)
    value = STATUS[chr(int(verify_reach.read_codes(*args,codes)[0]))]
    if value!="OPEN":
        return {"grade":value,"code":int(codes[0]),"fallback":None}
    code,packet = reach.fallback(q,raw)
    return {"grade":STATUS[code],"code":None,"fallback":packet}


def check_reach(q,raw,proof):
    if proof["code"] is None:
        packet=proof["fallback"]
        grade=STATUS[verify_reach.read_fallback(q,raw,packet)] if packet is not None else "OPEN"
    else:
        denominator = lcm(*(v.denominator for v in q.query.exact_target))
        xyz = [[int(v*denominator) for v in q.query.exact_target]]
        outcome = verify_reach.read_codes(q.query.exact_lengths,q.physical_profile,np.asarray(xyz,dtype=np.int64),
                                          denominator,np.asarray([proof["code"]],dtype=np.uint32))
        grade=STATUS[chr(int(outcome[0]))]
    return proof["grade"]==grade


def measured(row):
    identity = case_identity(row)
    item = adapt(row)
    if item is None:
        return {"case_key":identity,"method":"unsupported-calibrated-architecture","reach":"OPEN","full":"OPEN",
                "packet":None,"headings":[],"tasks":None}
    q,raw = item
    profile,tip = row["physical"],row["tip"]
    formula = radial_answer(q,raw)
    if formula is not None:
        reach_grade, full_grade = formula["workspace"]
        method, packet = "radial-shell", formula
    else:
        section = typical_verify.receipt(profile,tip)
        if section is not None:
            reach_grade,full_grade = section["reach"],section["full"]
            method,packet = "typical-meridian",section
        else:
            basis = reach_basis(q,raw)
            geometric = narrow.necessary(profile,tip)
            if geometric is not None and geometric["full"]=="NO":
                reach_grade,full_grade = basis["grade"],"NO"
                method,packet = "narrow-necessary",{"reach":basis,"full":geometric}
            else:
                solver = dispatch.Dispatcher("analytical")
                answer = dispatch.admitted(q,solver,solver.run(q,task=FULL_POINTING))
                reach_grade,full_grade = basis["grade"],answer.receipt["grade"]
                method,packet = "pointwise-proof",{"reach":basis,"full":pack_answer(answer)}
    if full_grade=="YES" and reach_grade=="OPEN":
        reach_grade="YES"
    return {"case_key":identity,"method":method,"reach":reach_grade,"full":full_grade,"packet":packet,
            "headings":directed(q),"tasks":{"reach":q.task_id(REACH),"full":q.task_id(FULL_POINTING)}}


def reopened(entry):
    row,result=entry
    item=adapt(row)
    if result["case_key"]!=case_identity(row):
        raise ValueError("challenge proof changed case identity")
    if item is None:
        if (result["packet"] is not None or result["tasks"] is not None or result["headings"]
                or result["reach"]!="OPEN" or result["full"]!="OPEN"
                or result["method"]!="unsupported-calibrated-architecture"):
            raise ValueError("incompatible architecture acquired a verdict")
        return 0
    q,raw=item
    if result["tasks"]!={"reach":q.task_id(REACH),"full":q.task_id(FULL_POINTING)}:
        raise ValueError("challenge result changed the registered question")
    if len(result["headings"])!=len(DIRECTIONS):
        raise ValueError("signed direction roster changed")
    for direction,receipt in zip(DIRECTIONS,result["headings"],strict=True):
        heading=Request.from_profile(q.query.exact_lengths,q.query.exact_target,q.physical_profile,heading=direction)
        if not dispatch.verify_direct(heading,receipt):
            raise ValueError("signed independent direction failed to reopen")
    packet,method = result["packet"],result["method"]
    if method=="radial-shell" and check_radial(q,raw,packet):
        reach_grade,full_grade=packet["workspace"]
    elif method=="typical-meridian" and typical_verify.verify(row["physical"],row["tip"],packet):
        reach_grade,full_grade=packet["reach"],packet["full"]
    elif method=="narrow-necessary" and check_reach(q,raw,packet["reach"]) and narrow.read_necessary(row["physical"],row["tip"],packet["full"]):
        reach_grade,full_grade=packet["reach"]["grade"],packet["full"]["full"]
    elif method=="pointwise-proof" and check_reach(q,raw,packet["reach"]) and dispatch.verify(q,unpack_answer(packet["full"])):
        reach_grade,full_grade=packet["reach"]["grade"],packet["full"]["receipt"]["grade"]
    else:
        raise ValueError("base challenge packet did not reopen")
    if full_grade=="YES" and reach_grade=="OPEN":
        reach_grade="YES"
    headings=[r["grade"] for r in result["headings"]]
    if (result["reach"],result["full"])!=(reach_grade,full_grade):
        raise ValueError("challenge grade disagrees with its method")
    if (full_grade=="YES" and (reach_grade=="NO" or "NO" in headings)
            or reach_grade=="NO" and "YES" in headings):
        raise ValueError(f"independent fixed-tip predicate conflict at {q.identity}")
    return len(headings)


def included(old,new):
    old,new=(list(map(registry.stop_components,limits)) for limits in (old,new))
    return all(all(any(Q(x)<=Q(a)<=Q(b)<=Q(y) for x,y in after) for a,b in before)
               for before,after in zip(old,new,strict=True))


def compare_results(rows,groups,items):
    pair_counts = Counter()
    exact_contacts = 0
    inactive = []
    for group in groups:
        lo,hi=group["row_range"]
        if "unsupported_field" in group:
            if any(v["reach"]!="OPEN" or v["full"]!="OPEN" for v in items[lo:hi]):
                raise ValueError("incompatible transformed profile decided")
            continue
        for first in range(lo,hi,2):
            a,b=rows[first:first+2]
            a_result,b_result=items[first:first+2]
            if a["tip"]!=b["tip"] or a["physical"]["abc"]!=b["physical"]["abc"]:
                raise ValueError("stop perturbation confounded physical length or exact tip")
            left,right=a["physical"]["stops_deg"],b["physical"]["stops_deg"]
            if sum(before!=after for before,after in zip(left,right,strict=True))!=1:
                raise ValueError("a matched perturbation changed multiple actuators")
            ordering=a_result,b_result
            if included(right,left):
                ordering=b_result,a_result
            elif not included(left,right):
                raise ValueError("matched one-stop perturbation was not nested")
            smaller,larger=ordering
            for tag in ("reach","full"):
                if smaller[tag]=="YES" and larger[tag]=="NO":
                    raise ValueError(f"limit inclusion violated for {a['tip']} and {a['physical']['abc']}: {tag}")
                pair_counts[f"{tag} {smaller[tag]} -> {larger[tag]}"]+=1
            if group["wide_outer_candidate"]:
                for raw,result in ((a,a_result),(b,b_result)):
                    candidate = abs(Q(raw["tip"][0]))
                    active = any(
                        endpoint["rational"] is not None and Q(endpoint["rational"])==candidate
                        for interval in result["packet"]["sets"]["FL"]
                        for endpoint in (interval["lo"],interval["hi"]))
                    if active:
                        if result["full"]!="YES":
                            raise ValueError("a closed active Wide boundary was rejected")
                        exact_contacts += 1
                    else:
                        inactive.append({"tip":raw["tip"],"lengths":raw["physical"]["abc"],
                                         "full":result["full"],"identity":result["case_key"]})
    if not exact_contacts:
        raise ValueError("challenge did not exercise any exact active contact")
    return {"monotonic_transitions":dict(pair_counts),"exact_wide_contacts":exact_contacts,
            "inactive_wide_upper_candidates":inactive}


def retrospective(args):
    raw=read(args.legacy_physical)
    archived=verified(args.legacy_verdict)
    grades={r["physical_id"]:r["grade"] for r in archived["items"]}
    ids=[historical_identity(row) for row in raw]
    if len(set(ids))!=len(ids) or set(ids)!=grades.keys():
        raise ValueError("5D comparison roster does not match actual physical identities")
    args.out.mkdir()
    original=None
    for order,working in (("forward",raw),("reverse",list(reversed(raw)))):
        with ProcessPoolExecutor(args.workers) as pool:
            readings=list(pool.map(blind,working,chunksize=4))
        save(args.out/(order+".json"),seal({"method":file_hash(args.freeze),"order":order,"items":readings}))
        if original is None:
            original=readings
        elif original!=list(reversed(readings)):
            raise ValueError("legacy physical proof differed by cold traversal order")
    transitions=Counter()
    for row in original:
        old,new=grades[row["physical_id"]],row["grade"]
        transitions[f"{old} -> {new}"]+=1
        if old in ("YES","NO") and old!=new:
            raise ValueError(f"5D decisive case regressed: {row['physical_id']}")
    save(args.out/"summary.json",seal({"gate":"PASS","count":len(original),"transitions":dict(transitions),
                                      "legacy_physics":file_hash(args.legacy_physical),"archived_grades":archived["sha256"]}))
    print("Retrospective", dict(transitions),flush=True)


def main():
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("freeze").add_argument("--out",type=Path,required=True)
    for action in ("draw","solve","verify","retrospective"):
        cli=sub.add_parser(action)
        cli.add_argument("--freeze",type=Path,required=True)
        cli.add_argument("--out",type=Path,required=True)
        if action!="retrospective":
            cli.add_argument("--original",type=Path,required=True)
        if action=="draw":
            cli.add_argument("--seed")
            cli.add_argument("--history",type=Path,nargs="*",default=[])
        elif action=="retrospective":
            cli.add_argument("--legacy-physical",type=Path,required=True)
            cli.add_argument("--legacy-verdict",type=Path,required=True)
            cli.add_argument("--workers",type=int,default=4)
        else:
            cli.add_argument("--inputs",type=Path,required=True)
            cli.add_argument("--workers",type=int,default=4)
            if action=="verify":
                cli.add_argument("--results",type=Path,required=True)
    args=parser.parse_args()
    if args.command=="freeze":
        save(args.out,seal({"schema":SCHEMA,"method":method(),
                            "policy":{"profiles":96,"unsupported":32,"points_are_rational":True,
                                      "method_is_frozen_before_draw":True}}))
        return
    freeze=check_freeze(args.freeze)
    if args.command=="retrospective":
        retrospective(args)
        return
    if args.command=="draw":
        seed=args.seed or token_hex(16)
        rows,groups=reroll(read(args.original),seed)
        audit=check_overlap(rows,args.history)
        args.out.mkdir()
        save(args.out/"physical.json",rows)
        save(args.out/"draw.json",seal({"seed":seed,"groups":groups,"method":freeze["sha256"],
                                      "raw_physical":file_hash(args.out/"physical.json"),
                                      "source":file_hash(args.original),"overlap_check":audit}))
        return
    rows,draw=check_draw(args.inputs,freeze,args.original)
    if args.command=="solve":
        args.out.mkdir()
        for order,working in (("forward",rows),("reverse",list(reversed(rows)))):
            with ProcessPoolExecutor(args.workers) as pool:
                items=list(pool.map(measured,working,chunksize=2))
            save(args.out/(order+".json"),seal({"order":order,"method":freeze["sha256"],
                                               "draw":draw["sha256"],"items":items}))
        return
    orders=[]
    for order in ("forward","reverse"):
        found=verified(args.results/(order+".json"))
        if found["order"]!=order or found["method"]!=freeze["sha256"] or found["draw"]!=draw["sha256"]:
            raise ValueError("cold order was detached from physical and method freeze")
        orders.append(found)
    first,last=orders
    items=first["items"]
    if items!=list(reversed(last["items"])):
        raise ValueError("the cold order changed the physical proof")
    with ProcessPoolExecutor(args.workers) as pool:
        signed_checks=sum(pool.map(reopened,zip(rows,items,strict=True),chunksize=2))
    report={"gate":"PASS","scope":"challenge and independent proof readback",
            "method":freeze["sha256"],"draw":draw["sha256"],"orders":[first["sha256"],last["sha256"]],
            "groups":compare_results(rows,draw["groups"],items),"signed_headings":signed_checks,
            "unsupported":sum(row["method"]=="unsupported-calibrated-architecture" for row in items),
            "method_counts":dict(Counter(r["method"] for r in items)),
            "supported_grades":{layer:dict(Counter(r[layer] for row,r in zip(rows,items,strict=True) if adapt(row) is not None))
                                for layer in ("reach","full")}}
    save(args.out,seal(report))
    print(report,flush=True)


if __name__=="__main__":
    main()
