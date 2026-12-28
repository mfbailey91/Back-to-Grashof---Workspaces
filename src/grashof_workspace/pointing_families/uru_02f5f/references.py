"""Independently reopen direction and disk results for sealed physical rosters."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from pathlib import Path

from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5c import disk, verify_disk
from . import baseline as io, campaign, rays


def derived_hint(q,row):
    packet=row.get("receipt")
    if packet is None or packet["grade"]!="NO":
        return None
    why=packet["reason"]
    proof=packet["proof"]
    if why in ("mixed","reflected-mixed","double-shoulder"):
        family="double-shoulder" if why=="double-shoulder" else "mixed"
        witness=rays.propose(q,family,partition=proof["edges"])
        return None if witness is None else witness["ray"]
    # A physical exclusion in the original readers also checks every allowed
    # joint component of the proposed ray.
    if why=="strict-outward-wrist":
        return io.outward(q.tip)
    if why=="strict-inner-elbow" and any(q.tip):
        return io.outward(q.tip)
    if why=="strict-outer-elbow" and any(q.tip):
        return [-v for v in io.outward(q.tip)]
    if why=="strict-signed-yaw":
        from math import cos, radians, sin
        x,y,_=q.tip
        sx,sy=(1 if x>=0 else -1),(1 if y>=0 else -1)
        return [round(sx*sin(radians(13))*10**10),round(-sy*cos(radians(13))*10**10),0]
    return None


def get_reference(job):
    context,_=campaign._STATE
    q=campaign.request_for(job,context)
    hint=job.get("reference_ray")
    if hint is None and not job.get("blind"):
        hint=derived_hint(q,job)
    result=campaign.independent_reference(q,hinted_ray=hint)
    if not campaign.verify_reference(q,result):
        raise ValueError(f"candidate referee did not reopen at {q.query_id}")
    return {"arm":job["arm"],"tip":job["tip"],"request":q.query_id,"reference":result}


def compare_to_rows(jobs,references):
    left={campaign.key(row):row for row in jobs}
    right={campaign.key(row):row for row in references}
    if set(left)!=set(right):
        raise ValueError("reference roster does not match physical candidate requests")
    count=Counter()
    conflicts=[]
    for key,ref in right.items():
        analytical=left[key].get("receipt",{}).get("grade","OPEN")
        actual=ref["reference"]["grade"]
        count[key[0],f"{analytical}/{actual}"]+=1
        if {analytical,actual}=={"YES","NO"}:
            conflicts.append({"candidate":left[key],"reference":ref})
    return campaign.pack_counts(count),conflicts


def score(jobs,release,out,workers):
    out=Path(out)
    out.mkdir()
    with ProcessPoolExecutor(max_workers=workers,initializer=campaign.init,
                             initargs=(release,None)) as pool:
        io.write_stream(out/"independent.jsonl.gz",pool.map(get_reference,jobs,chunksize=4))
    records=list(io.read_stream(out/"independent.jsonl.gz"))
    compared,conflicts=compare_to_rows(jobs,records)
    io.write_stream(out/"conflicts.jsonl.gz",conflicts)
    io.write(out/"summary.json",io.seal({"grades":compared,"conflicts":len(conflicts),
                "reference_only":dict(Counter(row["reference"]["grade"] for row in records)),
                "candidate_only":dict(Counter(row["receipt"]["grade"] for row in jobs if "receipt" in row)),
                "count":len(jobs),"proofs":io.sha(out/"independent.jsonl.gz")}))


def witness_only(job):
    context,_=campaign._STATE
    q=campaign.request_for(job,context)
    hint=derived_hint(q,job)
    result=campaign.strict_ray(q.q,hint) if hint else None
    if result is None:
        return {"arm":job["arm"],"tip":job["tip"],"request":q.query_id,"grade":"OPEN",
                "reason":job["receipt"]["reason"]}
    return {"arm":job["arm"],"tip":job["tip"],"request":q.query_id,"grade":"NO",
            "reason":job["receipt"]["reason"],**result}


def verify_registered_witnesses(jobs,release,out,workers):
    out=Path(out)
    out.mkdir()
    with ProcessPoolExecutor(max_workers=workers,initializer=campaign.init,
                             initargs=(release,None)) as pool:
        io.write_stream(out/"headed.jsonl.gz",pool.map(witness_only,jobs,chunksize=10))
    records=list(io.read_stream(out/"headed.jsonl.gz"))
    io.write(out/"summary.json",io.seal({"count":len(records),"grades":dict(Counter(r["grade"] for r in records)),
               "proofs":io.sha(out/"headed.jsonl.gz")}))


def switch(release,out):
    context=campaign.physical_context(release)
    controls=campaign.axis_controls()
    q=campaign.request_for(controls[-2],context).q
    attempts=io.disk_fallback(q,((12000,28),(120000,28)))
    grades=[r["packet"]["strict_status"] for r in attempts]
    if grades!=["OPEN","YES"]:
        raise ValueError("stored exact contact-switch pair changed")
    io.write(out,io.seal({"tip":controls[-2]["tip"],"task":q.task_id("full-pointing"),
                         "grades":grades,"attempts":attempts}))
