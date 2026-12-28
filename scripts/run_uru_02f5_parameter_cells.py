#!/usr/bin/env python3
"""Classify adjacent URU parameter cells without inferring their interior from samples."""
from __future__ import annotations

import argparse
import csv
import gzip
import json
from collections import Counter
from fractions import Fraction
from itertools import pairwise, product
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.rays import sqrt_interval
from grashof_workspace.pointing_families.uru_02f5.bounds import cosine_sine
from grashof_workspace.pointing_families.uru_02f5.spatial import profile_theorem
from grashof_workspace.pointing_families.uru_02f5.verify import verify_profile


def load(path):
    return json.loads(path.read_bytes())


def interval(pair):
    if not isinstance(pair,(list,tuple)) or len(pair)!=2 or any(type(x) is bool for x in pair):
        raise ValueError("two explicit closed endpoints are required")
    lo,hi=map(Fraction,pair)
    if not lo<hi:
        raise ValueError("nondegenerate increasing interval required")
    return lo,hi


def geometry_bounds(share,finger,band,yaw):
    u,v=interval(share)
    cmin,cmax=interval(finger)
    l,h=interval(band)
    if type(yaw) is bool:
        raise ValueError("yaw requires an exact degree value")
    alpha=Fraction(yaw)
    if not (0<u<v<1 and 0<cmin<cmax and 0<l<h<180 and 0<alpha<90):
        raise ValueError("cell exceeds the ordered-link theorem domain")
    # For total a+b=2, ab=4s(1-s) has one stationary point at 1/2.
    products=[4*s*(1-s) for s in (u,v)]
    lo=min(products)
    hi=Fraction(1) if u<=Fraction(1,2)<=v else max(products)
    cos_l,cos_h=cosine_sine(l)[0],cosine_sine(h)[0]
    sine=cosine_sine(alpha)[1]

    def radius(ab,cosine):
        return sqrt_interval(Interval.point(4)- (Interval.point(1)-cosine).scale(2*ab))

    def radial(ab):
        M,m=radius(ab,cos_l),radius(ab,cos_h)
        return (M-m).scale(Fraction(1,2))

    def yaw_cap(ab):
        M=radius(ab,cos_l)
        return Interval(M.lo*sine.lo/(1+sine.lo),M.hi*sine.hi/(1+sine.hi))

    # M-m = 2ab(cos(l)-cos(h))/(M+m) grows with ab. M decreases
    # with ab, so the yaw cap decreases. Enclose both terms over the box.
    R=Interval(radial(lo).lo,radial(hi).hi)
    Y=Interval(yaw_cap(hi).lo,yaw_cap(lo).hi)
    T=Interval(min(R.lo,Y.lo),min(R.hi,Y.hi))
    return {"link_product":Interval(lo,hi).json(),"radial_threshold":R.json(),
            "yaw_threshold":Y.json(),"free_finger_threshold":T.json()}


def physical(profile,condition,target):
    stops=[list(s) for s in profile["stops"]]
    if condition=="free":
        for index in (1,3,4):
            stops[index]=None
    return {"abc":profile["abc"],"p":list(target),"stops":stops}


def key(profile):
    a,b,c=map(Fraction,profile["abc"])
    stops=profile["stops"]
    band=tuple(stops[2][1])
    yaw=stops[0][1]
    if (a+b!=2 or min(a,b,c)<=0 or type(yaw) is not int or stops[0]!=[-yaw,yaw]
            or stops[2]!=[[-band[1],-band[0]],list(band)] or stops[1]!=[-170,170]
            or stops[3:]!=[[-165,165],[-165,165]]):
        raise ValueError("profile roster changed the authored parameter cell domain")
    return band,yaw,a/2,c


def evidence_map(profiles,hints_path,receipts_path):
    profiles={r["id"]:r for r in profiles}
    evidence,requests={},{}
    hints=load(hints_path)
    annotations={r["id"]:r["outcomes"] for r in hints["profiles"]}
    if annotations.keys()!=profiles.keys():
        raise ValueError("figure evidence omits or adds a profile")
    for name,profile in profiles.items():
        for condition in ("finite","free"):
            q=physical_input(physical(profile,condition,["0","0","0"]))
            theorem=profile_theorem(q)
            if not verify_profile(q,theorem):
                raise ValueError(f"{name} profile proof did not reopen")
            entry={"profile":name,"condition":condition,"theorem":theorem,"witness":None}
            evidence[name,condition]=entry
            witness=annotations[name][condition]["witness"]
            if theorem["status"]=="OPEN" and witness is not None:
                requests[witness["id"],condition]=(entry,witness)
    with gzip.open(receipts_path,"rb") as stream:
        for line in stream:
            if not line.strip():
                continue
            current=json.loads(line)
            sample=current["request"]
            identity=(sample["id"],sample["condition"])
            if identity not in requests:
                continue
            entry,hint=requests.pop(identity)
            expected=physical(profiles[entry["profile"]],entry["condition"],hint["p"])
            if sample["request"]!=expected or sample["profile"]!=entry["profile"]:
                raise ValueError("cell corner witness moved to a different profile")
            point=reopen_point(expected,current["point"],binary64=False)
            if (point["effective_full"]["strict_status"]!="YES" or point["request_id"]!=hint["physical_id"]
                    or point["effective_full"]["sha256"]!=hint["receipt"]):
                raise ValueError("cell corner lacks a checked full sphere")
            entry["witness"]={"physical":expected,"point":point}
    if requests:
        raise ValueError("cell corner candidate witness not found in archived receipts")
    return evidence


def corner_grade(profile,name,condition,entry):
    q=physical_input(physical(profile,condition,["0","0","0"]))
    theorem=entry["theorem"]
    if (name!=entry["profile"] or condition!=entry["condition"] or not verify_profile(q,theorem)):
        raise ValueError("cell corner theorem did not reopen")
    witness=entry["witness"]
    if witness is None:
        return theorem["status"]
    if theorem["status"]!="OPEN":
        raise ValueError("redundant or contradictory cell corner witness")
    query=witness["physical"]
    if query!=physical(profile,condition,query["p"]):
        raise ValueError("checked tip belongs to a different cell corner")
    opened=reopen_point(query,witness["point"],binary64=False)
    if opened["effective_full"]["strict_status"]!="YES":
        raise ValueError("cell corner lacks a checked full sphere")
    return "NONEMPTY"


def roster(profiles):
    by_key={key(p):p["id"] for p in profiles}
    if len(by_key)!=len(profiles):
        raise ValueError("duplicate parameter profile")
    bands,yaws,shares,fingers=(sorted({item[index] for item in by_key}) for index in range(4))
    if set(product(bands,yaws,shares,fingers))!=by_key.keys():
        raise ValueError("parameter profiles do not cover the canonical factorial")
    for band,yaw,share,finger,condition in product(bands,yaws,pairwise(shares),pairwise(fingers),("finite","free")):
        corners=[by_key[band,yaw,s,c] for s,c in product(share,finger)]
        box={"condition":condition,"band":list(band),"yaw":yaw,"total_link_length":"2",
             "share":[str(s) for s in share],"finger":[str(c) for c in finger],"corner_profiles":corners}
        yield box


def classify(box,grades):
    bound=geometry_bounds(box["share"],box["finger"],box["band"],box["yaw"])
    fmin,fmax=map(Fraction,box["finger"])
    lower,upper=map(Fraction,bound["free_finger_threshold"])
    condition=box["condition"]
    values=[grades[name,condition] for name in box["corner_profiles"]]
    if fmin>upper:
        if "NONEMPTY" in values:
            raise ValueError("uniform empty proof contradicts a checked corner")
        grade,method="EMPTY","global-shell-or-yaw-exclusion"
    elif condition=="free" and fmax<=lower:
        if "EMPTY" in values:
            raise ValueError("uniform free proof contradicts a checked corner")
        grade,method="NONEMPTY","uniform-free-axis-threshold"
    elif "NONEMPTY" in values and "EMPTY" in values:
        grade,method="MIXED","opposite-verified-profiles"
    else:
        grade,method="OPEN","no-uniform-certificate-or-opposite-corners"
    body={"box":box,"bounds":bound,"status":grade,"method":method,
          "corner_grades":values,"uniform":grade in {"EMPTY","NONEMPTY"}}
    return {**body,"sha256":digest(body)}


def verify_cell(packet,box,grades):
    try:
        if set(packet)!={"box","bounds","status","method","corner_grades","uniform","sha256"}:
            return False
        if packet["box"]!=box or digest({k:v for k,v in packet.items() if k!="sha256"})!=packet["sha256"]:
            return False
        numerical=geometry_bounds(box["share"],box["finger"],box["band"],box["yaw"])
        if numerical!=packet["bounds"]:
            return False
        fmin,fmax=map(Fraction,box["finger"])
        lower,upper=map(Fraction,numerical["free_finger_threshold"])
        values=[grades[name,box["condition"]] for name in box["corner_profiles"]]
        if values!=packet["corner_grades"]:
            return False
        status,method=packet["status"],packet["method"]
        empty=fmin>upper
        uniform=box["condition"]=="free" and fmax<=lower
        mixed={"EMPTY","NONEMPTY"}<=set(values)
        if packet["uniform"] is not (status in {"EMPTY","NONEMPTY"}):
            return False
        if status=="EMPTY":
            return empty and "NONEMPTY" not in values and method=="global-shell-or-yaw-exclusion"
        if status=="NONEMPTY":
            return uniform and "EMPTY" not in values and method=="uniform-free-axis-threshold"
        if status=="MIXED":
            return mixed and not empty and not uniform and method=="opposite-verified-profiles"
        return status=="OPEN" and not (empty or uniform or mixed) and method=="no-uniform-certificate-or-opposite-corners"
    except (KeyError,TypeError,ValueError,ArithmeticError):
        return False


def check_corners(profiles,evidence):
    names={p["id"]:p for p in profiles}
    if len(evidence)!=2*len(names):
        raise ValueError("wrong number of independent corner evidence records")
    grades={}
    for identity,entry in evidence.items():
        name,condition=identity
        grades[identity]=corner_grade(names[name],name,condition,entry)
    return grades


def save_csv(path,packets):
    columns=("condition","yaw_degrees","elbow_lower_degrees","elbow_upper_degrees","share_low","share_high",
             "finger_low","finger_high","status","uniform","method","corner_profiles","corner_grades",
             "threshold_low","threshold_high","proof_sha256")
    with path.open("x",newline="",encoding="utf-8") as stream:
        out=csv.writer(stream)
        out.writerow(columns)
        for packet in packets:
            b=packet["box"]
            out.writerow([b["condition"],b["yaw"],*b["band"],*b["share"],*b["finger"],
                          packet["status"],packet["uniform"],packet["method"]," ".join(b["corner_profiles"]),
                          " ".join(packet["corner_grades"]),*packet["bounds"]["free_finger_threshold"],packet["sha256"]])


def check_report(profiles,report, evidence, serialized):
    boxes=list(roster(profiles))
    grades=check_corners(profiles,evidence)
    packets=report["cells"]
    if (report["profiles_sha256"]!=digest(profiles) or report["corner_bank_sha256"]!=digest(serialized)
            or len(boxes)!=len(packets) or not all(verify_cell(p,b,grades) for p,b in zip(packets,boxes,strict=True))):
        raise ValueError("parameter cell report or proof did not reopen")
    counts={condition:Counter(p["status"] for p in packets if p["box"]["condition"]==condition)
            for condition in ("finite","free")}
    if encoded(counts)!=encoded(report["counts"]):
        raise ValueError("parameter cell summary changed")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("profiles","output"):
        parser.add_argument("--"+key,type=Path,required=True)
    for key in ("figure-evidence","campaign-receipts"):
        parser.add_argument("--"+key,type=Path)
    parser.add_argument("--verify",action="store_true")
    args=parser.parse_args()
    profiles=load(args.profiles)
    if args.verify:
        report=load(args.output/"parameter-cells.json")
        with gzip.open(args.output/"parameter-cell-receipts.json.gz","rb") as stream:
            serialized=json.load(stream)
        evidence={(p["profile"],p["condition"]):p for p in serialized}
        check_report(profiles,report,evidence,serialized)
    else:
        if args.figure_evidence is None or args.campaign_receipts is None:
            parser.error("generation requires the figure evidence and campaign receipt bank")
        args.output.mkdir(parents=True,exist_ok=False)
        evidence=evidence_map(profiles,args.figure_evidence,args.campaign_receipts)
        grades=check_corners(profiles,evidence)
        packets=[classify(box,grades) for box in roster(profiles)]
        serialized=list(evidence.values())
        report={"schema":"uru.02f5.parameter-cells.v1","profiles_sha256":digest(profiles),
                "corner_bank_sha256":digest(serialized),"cells":packets,
                "counts":{condition:Counter(p["status"] for p in packets if p["box"]["condition"]==condition)
                          for condition in ("finite","free")}}
        check_report(profiles,report,evidence,serialized)
        (args.output/"parameter-cells.json").write_bytes(encoded(report))
        with (args.output/"parameter-cell-receipts.json.gz").open("xb") as stream:
            with gzip.GzipFile(filename="",fileobj=stream,mode="wb",mtime=0) as archive:
                archive.write(encoded(serialized))
        save_csv(args.output/"parameter-cells.csv",packets)
    print(json.dumps(report["counts"],sort_keys=True))


if __name__=="__main__":
    main()
