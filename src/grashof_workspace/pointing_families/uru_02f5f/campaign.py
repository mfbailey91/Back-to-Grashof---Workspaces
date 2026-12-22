"""Run physical-only signed boundary campaigns and grade sealed packets afterwards."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from hashlib import sha256
from itertools import product
from pathlib import Path
import random

from ..uru_02f.request import digest, encoded
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5c import disk, missing, verify_disk
from . import baseline as io
from . import scope


def physical_context(release):
    catalog=scope.load_registry(Path(release)/"prepared/registry.json")
    return catalog,{arm:data["physical"] for arm,data in io.authority(release).items()}


def request_for(job,context):
    catalog,profiles=context
    return scope.request(profiles[job["arm"]],job["tip"],registry=catalog)


def physical_jobs(rows):
    """Coalesce only identical exact tips with a common physical profile."""
    jobs={}
    for row in rows:
        key=row["arm"],tuple(map(str,map(Q,row["tip"])))
        group=jobs.setdefault(key,{"arm":key[0],"tip":list(key[1]),"destinations":[]})
        if "index" in row:
            group["destinations"].append([row["sheet"],row["pitch"],row["index"]])
    for row in jobs.values():
        row["destinations"].sort()
    return list(jobs.values())


def strict_ray(q, ray):
    packet=heading(q,ray)
    if not verify_heading(q,ray,packet):
        raise ValueError("direction packet did not reopen")
    return {"ray":ray,"proof":packet} if packet["strict_status"]=="NO" else None


def independent_reference(query, *, hinted_ray=None, retry=True):
    q=query.q
    if q is None or query.reason:
        return {"grade":"OPEN","reason":"unsupported-physical-request"}
    # A signed axial miss can cheaply exclude incoming/outgoing shell failures.
    if hinted_ray is not None:
        result=strict_ray(q,hinted_ray)
        if result:
            return {"grade":"NO","method":"heading",**result}
    packet=disk.produce(q,budget=io.INITIAL[0],depth=io.INITIAL[1])
    if not verify_disk.verify(q,packet):
        raise ValueError("independent reference disk failed")
    if packet["strict_status"]=="YES":
        return {"grade":"YES","method":"disk","disk":packet}
    excluded=missing.search(q,packet,exhaustive_general=True)
    if not missing.verify(q,packet,excluded):
        raise ValueError("independent blocked direction search failed")
    if excluded["strict_status"]!="OPEN":
        return {"grade":excluded["strict_status"],"method":"search","disk":packet,"search":excluded}
    if retry:
        next_packet=disk.produce(q,budget=io.RETRY[0],depth=io.RETRY[1])
        if not verify_disk.verify(q,next_packet):
            raise ValueError("independent retry failed")
        if next_packet["strict_status"]=="YES":
            return {"grade":"YES","method":"disk","disk":next_packet}
        return {"grade":"OPEN","method":"search","disk":packet,"search":excluded,"retry":next_packet}
    return {"grade":"OPEN","method":"search","disk":packet,"search":excluded}


def verify_reference(query, record):
    if record["method"]=="heading":
        proof=record["proof"]
        return record["grade"]==proof["strict_status"]=="NO" and verify_heading(query.q,record["ray"],proof)
    packet=record["disk"]
    if not verify_disk.verify(query.q,packet):
        return False
    if record["method"]=="disk":
        return packet["strict_status"]==record["grade"]=="YES"
    if record["method"]=="search":
        retry=record.get("retry")
        return (record["search"]["strict_status"]==record["grade"] and missing.verify(query.q,packet,record["search"])
                and (retry is None or (retry["strict_status"]=="OPEN" and verify_disk.verify(query.q,retry))))
    return False


_STATE=None


def init(release,topology_path):
    global _STATE
    top={} if topology_path is None else {arm:row["cover"] for arm,row in io.read(topology_path)["profiles"].items()}
    _STATE=(physical_context(release),top)


def solve_one(job):
    from .point import classify
    from .verify_point import verify
    context,top=_STATE
    q=request_for(job,context)
    proof=classify(q,topology=top.get(job["arm"]))
    if not verify(q,proof,topology=top.get(job["arm"])):
        raise ValueError(f"candidate's exact point receipt failed at {q.query_id}")
    return {**job,"receipt":proof}


def candidate_run(jobs,release,topology_path,out,workers):
    proof_dir=Path(out)
    proof_dir.mkdir()
    counts={}
    proofs=proof_dir/"candidate.jsonl.gz"
    with ProcessPoolExecutor(max_workers=workers,initializer=init,initargs=(release,topology_path)) as pool:
        def results():
            for item in pool.map(solve_one,jobs,chunksize=24):
                grade=item["receipt"]["grade"]
                counts.setdefault(item["arm"],Counter())[grade]+=max(1,len(item["destinations"]))
                yield item
        io.write_stream(proofs,results())
    result=io.seal({"schema":"uru.02f5f.candidate-run.v1","unique":len(jobs),"counts":counts,
                    "order":digest(jobs),"stream":io.sha(proofs),"workers":workers})
    io.write(proof_dir/"summary.json",result)
    return result


def post_grade(forward,reverse,labels,output):
    left={key(row):row for row in io.read_stream(forward/"candidate.jsonl.gz")}
    right={key(row):row for row in io.read_stream(reverse/"candidate.jsonl.gz")}
    if left!=right:
        raise ValueError("same physical input changed with traversal order")
    old={io.key(r):r for r in io.read_stream(labels)}
    all_data=Counter()
    residual=Counter()
    difficult=[]
    conflicts=[]
    for row in left.values():
        actual=row["receipt"]["grade"]
        for sheet,pitch,index in row["destinations"]:
            registered=(row["arm"],sheet,pitch,index)
            target=old.pop(registered)
            all_data[row["arm"],actual]+=1
            if target["grade"]=="OPEN":
                residual[row["arm"],actual]+=1
            if actual not in (target["after"],"OPEN"):
                conflicts.append({"request":row,"reference":target})
            if actual=="OPEN":
                difficult.append({"arm":row["arm"],"tip":row["tip"],"sheet":sheet,"pitch":pitch,
                                  "index":index,"reason":row["receipt"]["reason"],"prior_grade":target["grade"]})
    if old:
        raise ValueError("candidate omitted baseline registrations")
    io.write(output/"classification.json",io.seal({"analytical_by_arm":pack_counts(all_data),
             "former_open_by_arm":pack_counts(residual),"conflicts":len(conflicts),"unresolved":len(difficult),
             "exact_order_parity":True,"forward":io.sha(forward/"candidate.jsonl.gz"),
             "reverse":io.sha(reverse/"candidate.jsonl.gz")}))
    io.write_stream(output/"conflicts.jsonl.gz",conflicts)
    io.write_stream(output/"open.jsonl.gz",difficult)


def pack_counts(items):
    result={}
    for (key,value),count in items.items():
        result.setdefault(key,{})[value]=count
    return result


def key(row):
    return row["arm"],tuple(row["tip"])


def axis_controls():
    """Frozen physical regressions with their reference data read separately."""
    return [
        {"arm":"06","tip":[str(sign*Q(rad)),"0","0"]}
        for sign,rad in product((-1,1),("1.21633","1.21634"))
    ]+[
        {"arm":"06","tip":tip} for tip in (
            ["-4976269/5000000","0","8320621/10000000"],
            ["-2487089/2500000","0","8325621/10000000"],
            ["-657082273/500000000","0","200493087/500000000"],
            ["-657082273/500000000","0","200493187/500000000"],
        )
    ]


def draw(registry, old_tips, count=100, seed=202612205):
    """Draw off-axis physical inputs straddling yaw and radial contacts."""
    from ..uru_02f._predicate_math import trig
    protected=set(old_tips)
    rng=random.Random(seed)
    result=[]
    for arm,physical in registry.items():
        a,b,c=map(Q,physical["abc"])
        cos,sin=trig(Q(13),True)
        for i in range(count):
            sign_x=1 if i%2 else -1
            sign_z=1 if i//2%2 else -1
            sign_y=1 if i//4%2 else -1
            span=float(a*a+b*b-a*b)**.5-float(c)
            h0=float(c/sin.lo)
            while True:
                radius_ratio=rng.uniform(.04,.97)
                x=h0+(span-h0)*radius_ratio
                y=sign_y*rng.uniform(.12,.87)*max(.0001,(x*float(sin.lo)-float(c))/float(cos.hi))
                z=sign_z*rng.uniform(.06,.92)*max(.0002,span*span-x*x-y*y)**.5
                if i%5==0:
                    cutoff=(float(c)+abs(y)*float(cos.hi))/float(sin.lo)
                    epsilon=10**(-(3+i//5%4))
                    x=cutoff+(epsilon if i%10 else -epsilon)
                if i%5==1:
                    extent=max(.0001,span*span-x*x-y*y)**.5
                    z=sign_z*(extent+(1 if i%10==1 else -1)*10**(-(3+i//5%4)))
                point=[str(Q(round(value*10**9),10**9)) for value in (sign_x*x,y,z)]
                physical_key=(arm,tuple(point))
                if physical_key not in protected and Q(point[1]) and Q(point[2]):
                    protected.add(physical_key)
                    result.append({"arm":arm,"tip":point,"challenge_kind":["yaw-bracket","shell-bracket","interior",
                                                                         "interior","interior"][i%5]})
                    break
    return io.seal({"schema":"uru.02f5f.fresh-physical-roster.v1","seed":seed,"rows":result,"count":len(result)})
