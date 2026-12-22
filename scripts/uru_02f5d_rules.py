#!/usr/bin/env python3
"""Evaluate proposed mechanism rules from physics, then compare in a separate command."""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction as Q
from itertools import product
from pathlib import Path
from shutil import copytree
import math
import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import Request,digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify_domain
from grashof_workspace.pointing_families.uru_02f5c import boundary,disk,verify_disk,missing
from grashof_workspace.pointing_families.uru_02f5d import families,contact,verify_contact
from uru_02f5b_spatial import indexed_point,read_json,seal,write
from uru_02f5c_disk import read_rows,roster,physical


def origin(window):
    return Request.create(tuple(map(Q,window["abc"])),(0,0,0),stops=window["stops"],units="degrees")


def certified_bits(window):
    q=origin(window)
    rule=families.geometry(q)
    nx,ny,nz=(len(window["axes"][k]) for k in "xyz")
    count=nx*ny*nz
    if rule is None:
        raise ValueError("unsupported mechanism entered family campaign")
    family,_,yaw=rule
    if family=="long-forearm":
        packet=families.classify(q)
        if not families.verify(q,packet):
            raise ValueError("profile-level exclusion did not independently reopen")
        return "N"*count
    c=0.25
    # Binary64 is a batched prefilter only. The deliberately wide explicit
    # error includes every arithmetic operation on bounded window axes and
    # either independently enclosed physical trigonometric representation.
    den=window["denominator"]
    z,y,x=np.meshgrid(*(np.array(window["axes"][k],dtype=float)/den for k in "zyx"),indexing="ij",sparse=True)
    outer=families.w5_constants()[0]
    centre=float((outer.lo+outer.hi)/2)
    a,b=families.sin(yaw),families.cos(yaw)
    wedge=np.abs(x)*float((a.lo+a.hi)/2)-np.abs(y)*float((b.lo+b.hi)/2)-c
    sphere=centre*centre-(x*x+y*y+z*z)
    error=128*np.finfo(float).eps*(2+np.max(np.abs(x))+np.max(np.abs(y))+np.max(np.abs(z)))**2
    codes=np.where((wedge>error)&(sphere>error),"Y",np.where((wedge < -error)|(sphere < -error),"N","O")).flatten()
    for index in np.flatnonzero(codes=="O"):
        point=indexed_point(window,int(index))
        request=Request.from_profile(q.query.exact_lengths,tuple(map(Q,point)),q.physical_profile)
        candidate=families.classify(request)
        if candidate is not None and families.verify(request,candidate):
            codes[index]=candidate["grade"][0]
    return "".join(codes.tolist())


def audit_sections(path):
    reports=[]
    for case in sorted(path.glob("r-*.json")):
        datum=read_json(case)
        if datum["status"]!="VERIFIED":
            raise ValueError("parent section not admitted")
        r2=Q(datum["radius"])**2
        _,prediction,residual=contact.evaluate_squared(r2)
        second=verify_contact.monotone_height(r2)
        lower,upper=map(Q,(datum["lower"],datum["upper"]))
        if not lower<prediction.lo<=prediction.hi<upper or not lower<second.lo<=second.hi<upper:
            raise ValueError("proposed height does not lie in both independent section checks")
        if max(prediction.lo,second.lo)>min(prediction.hi,second.hi) or 0 not in residual:
            raise ValueError("different physical contact roots")
        reports.append({"radius":datum["radius"],"threshold":prediction.json(),"independent":second.json(),
                        "old_bracket":[datum["lower"],datum["upper"]],"unsquared":residual.json(),
                        "inside":datum["inside"]["tip"],"outside":datum["outside"]["tip"]})
    if len(reports)!=5:
        raise ValueError("wrong section control family")
    return reports


def solve_families(windows, fields):
    index = {}
    scopes = []
    seen = set()
    for window in windows:
        q = origin(window)
        geometry = families.geometry(q)
        if geometry is None:
            continue
        # Registration names attach evidence to destinations after physical classification.
        codes = certified_bits(window)
        name = window["id"]
        index[name] = Counter(codes)
        write(fields / (name + ".json"), seal({"physical_window": digest(window), "finite": codes,
                                               "counts": index[name]}))
        if q.identity in seen:
            continue
        seen.add(q.identity)
        family, _, yaw = geometry
        if family == "long-forearm":
            certificate = families.classify(q)
            kind, authority = "empty", "directed long-forearm cone obstruction"
        else:
            certificate = seal(families.w5_domain(yaw))
            kind = "empty" if certificate["status"] == "EMPTY" else "wedge"
            authority = "equal-link directed proof of yaw wedge and outer sphere"
        scopes.append({"physical_id": q.identity, "status": "VERIFIED", "kind": kind,
                       "authority": authority, "proof": certificate["sha256"], "certificate": certificate})
    return index, scopes


def run(a):
    a.out.mkdir()
    fields = a.out / "fields"
    fields.mkdir()
    registrations, scopes = solve_families(read_json(a.windows), fields)
    controls = []
    for item in roster(a.matched, "forward"):
        q = physical(item["request"])
        if not boundary.recognized(q) or not q.query.exact_target[0] < 0:
            continue
        packet = contact.classify(q)
        if packet is None or not verify_contact.verify(q, packet):
            raise ValueError(f"contact or independent unsquared root failed at {q.identity}")
        controls.append({"physical_id": q.identity, "request": item["request"], "proof": packet})
    p155 = boundary.profile()
    _, _, _, _, bounds = contact.constants()
    domain = {"schema": "uru.02f5d.p155-continuous.v1", "scope": "ordered matched positive/negative sheets",
              "profile": p155.identity, "bounds": {k: v.json() for k, v in bounds.items()},
              "negative_threshold": "unique planar opposing wrist infimum and closed equality"}
    negatives = seal({"cases": controls})
    write(a.out / "p155-negative.json", negatives)
    field_hashes = {name: read_json(fields / (name + ".json"))["sha256"] for name in registrations}
    write(a.out / "candidate.json", seal({"registrations": registrations, "families": scopes,
                                          "contact": domain, "negative_proofs": negatives["sha256"],
                                          "field_hashes": field_hashes}))
    print("Physical rule streams sealed", list(registrations), len(controls), flush=True)


def admit_sections(a):
    candidate = read_json(a.run / "candidate.json")
    negatives = read_json(a.run / "p155-negative.json")
    for packet in (candidate, negatives):
        if packet != seal({key: value for key, value in packet.items() if key != "sha256"}):
            raise ValueError("candidate rule stream has an invalid seal")
    if candidate["negative_proofs"] != negatives["sha256"]:
        raise ValueError("candidate summary and exact negative proof stream differ")
    controls = negatives["cases"]
    radii = {row["proof"]["proof"]["radius_squared"] for row in controls}
    if len(controls) != 739 or len(radii) != 236:
        raise ValueError("P155 exact signed replay roster differs")
    for name, expected in candidate["field_hashes"].items():
        field = read_json(a.run / "fields" / (name + ".json"))
        if field != seal({key: value for key, value in field.items() if key != "sha256"}) or field["sha256"] != expected:
            raise ValueError("candidate field has an invalid seal or changed identity")
    sections = audit_sections(a.sections)
    domain = seal({**candidate["contact"], "positive": "matched region by independently verified 5C proof",
                   "certified_brackets": sections})
    scopes = [*candidate["families"],
              {"physical_id": domain["profile"], "status": "VERIFIED", "kind": "p155",
               "authority": "verified planar infimum and unsquared bracket", "proof": domain["sha256"],
               "certificate": domain}]
    a.out.mkdir()
    copytree(a.run / "fields", a.out / "fields")
    write(a.out / "p155-domain.json", domain)
    write(a.out / "p155-negative.json", negatives)
    write(a.out / "rules.json", seal({"rules": scopes}))
    write(a.out / "summary.json", seal({"registrations": candidate["registrations"],
                                        "p155_grade": Counter(row["proof"]["grade"] for row in controls),
                                        "p155_negative": len(controls), "p155_radius_keys": len(radii),
                                        "independent_sections": len(sections)}))


def compare(a):
    old=a.parent/"evidence/spatial/final/data"
    rule_report=read_json(a.run/"summary.json")
    for name in rule_report["registrations"]:
        expected=read_json(old/f"{name}.json")["fields"]["finite"]
        candidate=read_json(a.run/"fields"/f"{name}.json")["finite"]
        if expected!=candidate:
            i=next(i for i,(u,v) in enumerate(zip(expected,candidate,strict=True)) if u!=v)
            raise ValueError(f"reference and admitted family rule differ at {name}[{i}]")
    raw=a.parent/"evidence"
    grades={r["physical_id"]:r["grade"] for r in read_rows(raw/"disk/verified-forward/grades.jsonl.gz") if r["grade"]=="YES"}
    grades.update({r["physical_id"]:r["grade"] for r in read_rows(raw/"missing/verified-forward/grades.jsonl.gz") if r["grade"]=="NO"})
    for row in read_json(a.run/"p155-negative.json")["cases"]:
        if grades[row["physical_id"]]!=row["proof"]["grade"]:
            raise ValueError("signed P155 result differs at an independently verified center")
    write(a.out,seal({"gate":"PASS","candidate":rule_report["sha256"],"posterior":rule_report["registrations"],
                      "p155_negative":rule_report["p155_grade"],"comparative_scope":"frozen reference read after sealing"}))


def examples(a):
    # Only exact tip coordinates from this separately stripped file are read.
    # No published ray or review grade is in this stage's read set.
    rows=read_json(a.physical)
    a.out.mkdir()
    results=[]
    for point in rows:
        if not isinstance(point,list) or len(point)!=3:
            raise ValueError("stress request file may contain only physical tips")
        q=boundary.profile(tuple(map(Q,point)))
        hypothesis=contact.classify(q)
        if hypothesis is None or not verify_contact.verify(q,hypothesis):
            raise ValueError(f"independent contact did not classify {q.identity}")
        sampled=disk.produce(q)
        if not verify_disk.verify(q,sampled):
            raise ValueError("different whole-sphere proof reader rejected packet")
        if sampled["strict_status"]=="YES":
            grade="YES"
            directed=None
        else:
            directed=missing.search(q,sampled)
            if not missing.verify(q,sampled,directed):
                raise ValueError("directed stress receipt failed")
            grade=directed["strict_status"]
        if grade not in {"OPEN",hypothesis["grade"]}:
            raise ValueError(f"decisive contradiction at {q.identity}")
        results.append({"input":point,"physical_id":q.identity,"formula":hypothesis,"reference":grade,
                        "disk":sampled,"directed":directed})
    write(a.out/"results.json",seal({"rows":results,"formula":Counter(row["formula"]["grade"] for row in results),
                                     "independent":Counter(row["reference"] for row in results)}))


def main():
    p=ArgumentParser(description=__doc__)
    sp=p.add_subparsers(dest="op",required=True)
    for name,args in (("solve",("windows","matched","out")),
                      ("admit-sections",("run","sections","out")),
                      ("compare",("parent","run","out")),("stress",("physical","out"))):
        command=sp.add_parser(name)
        for arg in args:
            command.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    {"solve":run,"admit-sections":admit_sections,"compare":compare,"stress":examples}[a.op](a)


if __name__=="__main__":
    main()
