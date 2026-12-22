"""Complete disjoint batches of the original Narrow RL registrations."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from gzip import compress,decompress
from pathlib import Path
from os import link
from tempfile import NamedTemporaryFile
import json

import numpy as np

from ..uru_02f.request import REACH,Profile,Request,digest,encoded
from ..uru_02f3.inner_alignment import BoundaryEngine
from ..uru_02f5e.reach_replay import record_for,verify_record
from ..uru_02f5e.registry import load,write
from ..uru_02g_atlas import partial
from . import records


POLICY=128
CASE="08-narrow"
LEVELS=partial.LEVELS
STATE=None


def authority(parent):
    root=Path(parent)/"stages"
    atlas=load(root/"02G.3/atlas/atlas.json")
    member=next(p for p in atlas["cases"] if p["case"]==CASE)
    old=root/"02G.2/attempts/08-narrow-RL"
    study=load(old/"study.json")
    partial.recheck_lattices(CASE,"RL",member["physical"],old,study)
    return old,member


def assignments(old,physical,n):
    grid=partial.coordinates(physical,"narrow",CASE,n)
    known=np.frombuffer(decompress((old/f"L{n}-grades.txt.gz").read_bytes()),dtype=np.uint8).copy()
    if len(known)!=len(grid.coordinates()):
        raise ValueError("changed parent shape")
    pending=np.flatnonzero(known==ord("O"))
    return grid,known,pending


def initialize(physical):
    global STATE
    STATE=(tuple(map(Q,physical["abc"])),Profile.create(physical["stops_deg"][:5],units="degrees"),
           physical,BoundaryEngine())


def address(index,ticks,denominator,lengths,profile,physical):
    point=tuple(Q(int(v),denominator) for v in ticks)
    raw={"abc":physical["abc"],"stops":physical["stops_deg"][:5],"p":list(map(str,point))}
    request=Request.from_profile(lengths,point,profile)
    return index,raw,request


def readback(payload,batch,member):
    tier,position,den,rows=batch
    if set(payload)!={"schema","model","task","level","offset","denominator","rows","sha256"}:
        raise ValueError("changed batch fields")
    if (payload["schema"]!="uru.02g1.reach-recovery.v1"
        or payload["model"]!=member["physical_id"] or payload["task"]!=REACH
        or (payload["level"],payload["offset"],payload["denominator"])!=(tier,position,den)
        or payload["sha256"]!=digest({k:v for k,v in payload.items() if k!="sha256"})):
        raise ValueError("detached reach batch")
    physical=member["physical"]
    abc=tuple(map(Q,physical["abc"]))
    profile=Profile.create(physical["stops_deg"][:5],units="degrees")
    grades=[]
    for (index,ticks),result in zip(rows,payload["rows"],strict=True):
        if set(result)!={"ticks","receipt"} or result["ticks"]!=list(ticks):
            raise ValueError("detached registered integer tick")
        i,raw,request=address(index,ticks,den,abc,profile,physical)
        grade=verify_record(result["receipt"],i,raw,request)
        grades.append((i,grade))
    return grades


def produce(job):
    batch,member=job
    tier,position,den,rows=batch
    abc,profile,physical,engine=STATE
    outputs=[]
    for i,ticks in rows:
        args=address(i,ticks,den,abc,profile,physical)
        receipt=record_for(*args,engine)
        outputs.append({"ticks":list(ticks),"receipt":receipt})
    body={"schema":"uru.02g1.reach-recovery.v1","model":member["physical_id"],"task":REACH,
          "level":tier,"offset":position,"denominator":den,"rows":outputs}
    result={**body,"sha256":digest(body)}
    readback(result,batch,member)
    return result


def seal_batch(path,value):
    # The complete verified bytes are linked only after the temporary is closed.
    with NamedTemporaryFile(dir=path.parent,suffix=".unpublished",delete=False) as f:
        temp=Path(f.name)
        f.write(compress(encoded(value),compresslevel=4,mtime=0))
    try:
        link(temp,path)
    finally:
        temp.unlink()


def decode(path):
    def unique(keys):
        out=dict(keys)
        if len(keys)!=len(out):
            raise ValueError("duplicate batch record field")
        return out
    return json.loads(decompress(path.read_bytes()),object_pairs_hook=unique)


def batches(grid,pending,n):
    coordinates=grid.coordinates()
    for start in range(0,len(pending),POLICY):
        ids=pending[start:start+POLICY]
        yield n,start,grid.denominator,tuple((int(i),tuple(map(int,coordinates[i]))) for i in ids)


def complete(parent,work,workers,*,only_verify=False,checkpoint=None):
    work=Path(work)
    if not only_verify:
        work.mkdir(exist_ok=True,parents=True)
    old,member=authority(parent)
    frozen={}
    missing=[]
    identity={}
    ordinal=0
    for n in LEVELS:
        grid,grades,pending=assignments(old,member["physical"],n)
        accepted=list(batches(grid,pending,n))
        frozen[n]=(grid,grades,pending,accepted)
        identity[str(n)]={"parent_grades_sha256":records.sha(old/f"L{n}-grades.txt.gz"),
                          "coordinates_sha256":digest(grid.wire()),"pending_indices_sha256":digest(pending.tolist())}
        for batch in accepted:
            ordinal+=1
            path=work/f"L{n}-{batch[1]:05d}.json.gz"
            if not path.exists():
                missing.append((ordinal,batch,path))
            else:
                readback(decode(path),batch,member)
    scope=records.sealed({"schema":"uru.02g1.reach08-checkpoint.v1","method":"strict-position-replay-v1",
                         "physical_id":member["physical_id"],"task":REACH,"batch_size":POLICY,
                         "levels":identity})
    manifest=work/"roster.json"
    if manifest.exists():
        if records.read(manifest)!=scope:
            raise ValueError("stale arm 08 recovery checkpoint roster")
    elif only_verify or any(work.glob("*.json.gz")):
        raise ValueError("missing arm 08 recovery checkpoint roster")
    else:
        records.write(manifest,scope)
    expected={f"L{n}-{b[1]:05d}.json.gz" for n,(_,_,_,rows) in frozen.items() for b in rows}
    if {p.name for p in work.glob("*.json.gz")}-expected:
        raise ValueError("orphan reach batch")
    if only_verify and missing:
        raise ValueError("missing required reach batch")
    if missing:
        jobs=((batch,member) for _,batch,_ in missing)
        with ProcessPoolExecutor(max_workers=workers,initializer=initialize,initargs=(member["physical"],)) as pool:
            try:
                for (position,batch,path),payload in zip(missing,pool.map(produce,jobs),strict=True):
                    readback(payload,batch,member)
                    if checkpoint:
                        checkpoint("half",position,path,payload)
                    seal_batch(path,payload)
                    if checkpoint:
                        checkpoint("batch",position,path,payload)
            except BaseException:
                pool.shutdown(wait=False,cancel_futures=True)
                raise
    result={}
    samples={}
    for n,(grid,grades,pending,roster) in frozen.items():
        reasons=Counter()
        for batch in roster:
            for i,grade in readback(decode(work/f"L{n}-{batch[1]:05d}.json.gz"),batch,member):
                if grades[i]!=ord("O"):
                    raise ValueError("repeated registered position")
                grades[i]=ord(grade)
                reasons[grade]+=1
        if sum(reasons.values())!=len(pending):
            raise ValueError("incomplete reach attempt coverage")
        samples[n]=(grid,grades.reshape(tuple(map(len,grid.ticks))))
        result[str(n)]={"prior_pending":len(pending),"candidate_results":dict(reasons),
                        "attempted_open":reasons["O"],"unattempted":0,
                        "exact_input_sha256":digest(grid.wire()),"batch_count":len(roster)}
    return member,samples,result
