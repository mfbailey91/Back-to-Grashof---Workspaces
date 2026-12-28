"""Freeze the independently reopened registration roster for Work 02F.5F."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
import gzip
from hashlib import file_digest
from itertools import product
import json
from math import gcd, lcm
from pathlib import Path

import numpy as np

from ..uru_02f.request import digest, encoded
from ..uru_02f1.request import physical_input
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5c import disk, verify_disk
from ..uru_02f5e import narrow, registry


CASES = ("02", "06", "10")
INITIAL = (12_000, 24)
RETRY = (120_000, 28)


def sha(path):
    with Path(path).open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def seal(value):
    return {**value, "sha256":digest(value)}


def reopen(value):
    if not isinstance(value, dict) or value.get("sha256")!=digest({key: item for key,item in value.items() if key!="sha256"}):
        raise ValueError("detached evidence")
    return value


def write(path, value):
    with Path(path).open("xb") as file:
        file.write(encoded(value))


def read(path):
    def unique(items):
        result=dict(items)
        if len(result)!=len(items):
            raise ValueError(f"duplicate key in {path}")
        return result

    return json.loads(Path(path).read_bytes(),object_pairs_hook=unique)


def read_stream(path):
    with gzip.open(path,"rt") as file:
        yield from map(json.loads,file)


def write_stream(path, records):
    with Path(path).open("xb") as file, gzip.GzipFile(filename="",fileobj=file,mode="wb",mtime=0) as stream:
        for row in records:
            stream.write(encoded(row))


def outward(tip):
    """Return a signed positive integer multiple of the exact Cartesian tip."""
    xyz=tuple(map(Q,tip))
    denominator=lcm(*(v.denominator for v in xyz))
    numerators=[int(v*denominator) for v in xyz]
    factor=gcd(*numerators)
    if not factor:
        raise ValueError("zero tip has no outward direction")
    return [v//factor for v in numerators]


def valid_policy(policy):
    budget,depth=policy
    if type(budget) is not int or type(depth) is not int or not 1<=budget<=120_000 or not 0<=depth<=28:
        raise ValueError("disk policy outside the 5F bounds")
    return budget,depth


def disk_fallback(q, policies=(INITIAL,RETRY)):
    policies=tuple(map(valid_policy,policies))
    attempts=[]
    for budget,depth in policies:
        packet=disk.produce(q,budget=budget,depth=depth)
        if not verify_disk.verify(q,packet):
            raise ValueError("independent disk readback failed")
        attempts.append({"policy":[budget,depth],"packet":packet})
        if packet["strict_status"]!="OPEN":
            break
    if not attempts:
        raise ValueError("at least one disk policy required")
    return attempts


def authority(release):
    release=Path(release)
    file=release/"prepared/registry.json"
    sealed=registry.read_registry(file)
    roster={}
    for arm in CASES:
        match=[member for member in sealed["members"] if member["case"]==arm+"-narrow"]
        if len(match)!=1:
            raise ValueError("5E registration lacks one expected signed profile")
        roster[arm]=match[0]
    return roster


def make_request(physical, tip):
    reduced=narrow.describe(physical)
    if reduced is None:
        raise ValueError("unsupported physical profile")
    return physical_input({**reduced,"p":list(map(str,map(Q,tip)))})


def immutable_refs(release):
    path=Path(release)/"SHA256SUMS"
    if sha(path)!="46de9bed37d74e7cf7bf047f9e67de447b24f4c72cd62461cc38f48be2d3b5a8":
        raise ValueError("different pinned 5E release ledger")
    records={}
    for line in path.read_text().splitlines():
        digest_value,name=line.split("  ",1)
        if name in records:
            raise ValueError("duplicate release filename")
        target=path.parent/name
        if not target.resolve().is_relative_to(path.parent.resolve()) or sha(target)!=digest_value:
            raise ValueError(f"5E release evidence changed at {name}")
        records[name]=digest_value
    return records


def profile_grid(args):
    arm, physical, sample_path=args
    specimen=read(sample_path)
    positive={}
    for packet in specimen["packets"]:
        tip=tuple(map(Q,packet["physical"]["p"]))
        q=make_request(physical,tip)
        if packet["full"]["grade"]!="YES" or not verify_disk.verify(q,packet["full"]["proof"]):
            raise ValueError("saved small-budget YES failed exact replay")
        positive[tip]=True

    cache={}
    trials=[]
    controls=[]
    for meta in specimen["registrations"]:
        seen=cache.setdefault(meta["sheet"],{})
        grid=meta["grid"]
        if grid["order"]!="xyz" or len(grid["ticks"])!=3:
            raise ValueError("noncanonical grid axis order")
        order=[]
        material=[]
        for index,ticks in enumerate(product(*grid["ticks"])):
            point=tuple(Q(n,grid["denominator"]) for n in ticks)
            if point[0]*meta["sheet"]<=0:
                raise ValueError("registration migrated between signed sheets")
            order.append(point)
            if point in seen:
                continue
            initial=narrow.necessary(physical,point)
            if initial["full"]=="NO":
                if not narrow.read_necessary(physical,point,initial):
                    raise ValueError("necessary exclusion failed original independent reader")
                seen[point]=("NO","necessary")
            else:
                material.append(point)
        positions=np.linspace(0,len(material)-1,min(160,len(material)),dtype=int).tolist()
        for i in positions:
            point=material[i]
            packet=narrow.point(physical,point,disk_budget=384)["full"]
            grade=packet["grade"]
            if grade not in ("OPEN","YES") or (grade=="YES")!=(point in positive):
                raise ValueError(f"original 384-box outcome changed at {arm} {point}")
            seen[point]=(grade,"attempted-384")
        counts=Counter()
        for index,point in enumerate(order):
            grade,policy=seen.get(point,("OPEN","skipped"))
            counts[grade[0]]+=1
            tip=list(map(str,point))
            row={"arm":arm,"tip":tip,"sheet":meta["sheet"],"pitch":meta["pitch"],"index":index}
            trials.append(row)
            controls.append({"arm":arm,"sheet":meta["sheet"],"pitch":meta["pitch"],
                             "index":index,"grade":grade,"policy":policy})
        if dict(counts)!=meta["counts"]:
            raise ValueError(f"old {arm} {meta['sheet']} {meta['pitch']} counts differ")
    return trials, controls


def supplement_packet(args):
    raw, physical=args
    q=make_request(physical,raw["tip"])
    proof=raw["packet"]
    if raw["grade"]=="NO":
        valid=verify_heading(q,raw["ray"],proof)
    elif raw["grade"]=="YES":
        valid=proof["policy"]=={"budget":12_000,"depth":24} and verify_disk.verify(q,proof)
    else:
        valid=False
    if not valid or proof["strict_status"]!=raw["grade"]:
        raise ValueError(f"invalid supplemental proof at {q.identity}")
    return raw


def freeze(release, packet_path, out, workers):
    release=Path(release)
    manifest=immutable_refs(release)
    physical=authority(release)
    jobs=((arm,physical[arm]["physical"],release/f"atlas/evidence/{arm}-narrow/narrow-samples.json")
          for arm in CASES)
    roster=[]
    prior={}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for trials,controls in pool.map(profile_grid,jobs):
            roster.extend(trials)
            for row in controls:
                prior[key(row)]=row
        if sha(packet_path)!="1fbbaf6a73fda14aec580097cc214c1a513ebf8dcd2de86046876dea2332129d":
            raise ValueError("changed independent supplement packet archive")
        packets=pool.map(supplement_packet,((row,physical[row["arm"]]["physical"])
                         for row in read_stream(packet_path)),chunksize=12)
        new={}
        by_key={key(row):row for row in roster}
        for item in packets:
            for tier,index in item["index_by_pitch"]:
                sheet=1 if Q(item["tip"][0])>0 else -1
                ident=(item["arm"],sheet,tier,index)
                row=by_key.get(ident)
                if ident in new or row is None or row["tip"]!=item["tip"] or prior[ident]["grade"]!="OPEN":
                    raise ValueError("moved or orphan independent proof")
                new[ident]={"grade":item["grade"],"cause":item["cause"]}
    previous=Counter(r["grade"] for r in prior.values())
    if len(roster)!=len(prior) or len(new)!=previous["OPEN"]:
        raise ValueError("incomplete registration ledger")
    prior_rows=[]
    residual=[]
    for row in roster:
        index=key(row)
        old=prior[index]
        appended=new.get(index)
        if appended is not None:
            residual.append(row)
        prior_rows.append({**old,"after":appended["grade"] if appended else old["grade"],
                           "supplement":appended})
    out=Path(out)
    out.mkdir()
    write_stream(out/"registrations.jsonl.gz",roster)
    write_stream(out/"former-open.jsonl.gz",residual)
    write_stream(out/"reference-labels.jsonl.gz",prior_rows)
    write(out/"summary.json",seal({"schema":"uru.02f5f.baseline.v1","registrations":len(roster),
          "original":dict(previous),"counts":dict(Counter(r["after"] for r in prior_rows)),
          "original_open_policy":dict(Counter(r["policy"] for r in prior_rows if r["grade"]=="OPEN")),
          "supplement":dict(Counter(x["grade"] for x in new.values())),"profiles":{
              arm:dict(Counter(x["grade"] for k,x in new.items() if k[0]==arm)) for arm in CASES},
          "release_ledger":sha(release/"SHA256SUMS"),"release_files":len(manifest),
          "packet_archive":sha(packet_path),"policy":{"baseline":[384,24],"initial":list(INITIAL),"retry":list(RETRY)},
          "files":{p.name:sha(p) for p in sorted(out.iterdir())}}))


def key(row):
    return row["arm"],row["sheet"],row["pitch"],row["index"]
