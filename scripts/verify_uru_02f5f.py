#!/usr/bin/env python3
"""Reopen the 02F.5F scientific release independently of its analytical producers."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
import gzip
from itertools import zip_longest
import json
from math import isfinite
from pathlib import Path
from statistics import median

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f3.directions import verify_heading
from grashof_workspace.pointing_families.uru_02f5c import verify_disk
from grashof_workspace.pointing_families.uru_02f5d.verify_discovery import verify_discovery
from grashof_workspace.pointing_families.uru_02f5f import baseline as io, campaign, scope, verify_domain, verify_point
from grashof_workspace.pointing_families.uru_02f5f.verify_edges import check as read_edges
from report_uru_02f5f import verify_manifest
from uru_02f5f_topology import verify_package


ARCHIVE="1fbbaf6a73fda14aec580097cc214c1a513ebf8dcd2de86046876dea2332129d"
PREVIOUS="25660fa747a7e4e018f03b52b608374b79dc8379633e2dddfee3677bfb7b84e3"
EDGE_FIXTURE="d8fc5717c70ff32e9189127014279a3a0b7831d124ce8708bcc1477a7fa0b920"
BASE_FILES={"registrations.jsonl.gz","former-open.jsonl.gz","reference-labels.jsonl.gz"}
REF_FIELDS={"arm","tip","request","reference"}
CANDIDATE_FIELDS={"arm","tip","destinations","receipt"}
_STATE=None


def demand(condition,detail):
    if not condition:
        raise ValueError(detail)


def document(path):
    return io.reopen(io.read(path))


def same(saved,expected,label):
    demand(encoded(saved)==encoded(expected),f"{label} differs from independent replay")


def records(path):
    """Require the canonical wire, catching duplicate fields and lexical substitutions."""
    with gzip.open(path,"rb") as stream:
        for index,line in enumerate(stream,1):
            item=json.loads(line)
            demand(isinstance(item,dict) and encoded(item)==line,f"{path.name} invalid record {index}")
            yield item


def joined(left,right,label):
    missing=object()
    for a,b in zip_longest(left,right,fillvalue=missing):
        demand(a is not missing and b is not missing,f"{label} has missing or extra rows")
        yield a,b


def snapshot(root,name,want):
    options=(root/"input-snapshot"/name,root/"kit/research/evidence"/name,root/"kit/research"/name)
    selected=next((path for path in options if path.is_file()),options[0])
    demand(selected.is_file() and io.sha(selected)==want,f"missing or changed immutable {name} snapshot")
    return selected


def registry_context(release):
    registry=release/"prepared/registry.json"
    catalog=scope.load_registry(registry)
    members={arm:row["physical"] for arm,row in io.authority(release).items()}
    for physical in members.values():
        demand(scope.request(physical,(0,0,0),registry=catalog).reason is None,
               "old registry member does not reopen at its full calibrated scope")
    return registry,catalog,members


def initialize(catalog,members,topology):
    global _STATE
    _STATE=(catalog,members,topology)


def query_for(row):
    catalog,members,_=_STATE
    return scope.request(members[row["arm"]],row["tip"],registry=catalog)


def recheck_candidate(row):
    query=query_for(row)
    demand(verify_point.verify(query,row["receipt"],topology=_STATE[2][row["arm"]]),
           f"analytical proof did not reopen for {row['arm']} {row['tip']}")
    return digest(row),row["receipt"]["grade"],row["receipt"]["reason"]


def verify_baseline(release,root,members,pool):
    frozen=io.immutable_refs(release)
    root_base=root/"baseline"
    stored=document(root_base/"summary.json")
    supplement=snapshot(root,"grid_packets.jsonl.gz",ARCHIVE)
    demand(stored["files"].keys()==BASE_FILES,"baseline file inventory changed")
    same(stored["files"],{name:io.sha(root_base/name) for name in BASE_FILES},"baseline file ledger")
    inputs=((arm,members[arm],release/f"atlas/evidence/{arm}-narrow/narrow-samples.json") for arm in io.CASES)
    positions=[]
    initial=[]
    for physical,labels in pool.map(io.profile_grid,inputs):
        positions.extend(physical)
        initial.extend(labels)
    for expected,published in joined(positions,records(root_base/"registrations.jsonl.gz"),"registered positions"):
        same(published,expected,"exact registered position")
    registered={io.key(row):row for row in positions}
    originals={io.key(row):row for row in initial}
    demand(len(registered)==len(positions)==len(originals)==47034,"old registration identity count changed")
    new={}
    for validated in pool.map(io.supplement_packet,((row,members[row["arm"]]) for row in records(supplement)),chunksize=12):
        point=validated["tip"]
        sheet=1 if Q(point[0])>0 else -1
        for tier,index in validated["index_by_pitch"]:
            key=(validated["arm"],sheet,tier,index)
            demand(key in registered and key not in new and registered[key]["tip"]==point
                   and originals[key]["grade"]=="OPEN",f"duplicate, moved, or orphan supplemental packet at {key}")
            new[key]={"grade":validated["grade"],"cause":validated["cause"]}
    labels=[]
    remaining=[]
    for row in positions:
        key=io.key(row)
        old=originals[key]
        addition=new.get(key)
        demand((old["grade"]=="OPEN")==bool(addition),f"missing or mistaken supplementary coverage at {key}")
        labels.append({**old,"after":addition["grade"] if addition else old["grade"],"supplement":addition})
        if addition:
            remaining.append(row)
    for expected,published in joined(labels,records(root_base/"reference-labels.jsonl.gz"),"reference grades"):
        same(published,expected,"independently reconstructed reference label")
    for expected,published in joined(remaining,records(root_base/"former-open.jsonl.gz"),"former open"):
        same(published,expected,"formerly open physical registration")
    actual={"schema":"uru.02f5f.baseline.v1","registrations":len(positions),
            "original":dict(Counter(row["grade"] for row in labels)),
            "counts":dict(Counter(row["after"] for row in labels)),
            "original_open_policy":dict(Counter(row["policy"] for row in labels if row["grade"]=="OPEN")),
            "supplement":dict(Counter(row["grade"] for row in new.values())),
            "profiles":{arm:dict(Counter(row["grade"] for k,row in new.items() if k[0]==arm)) for arm in io.CASES},
            "release_ledger":io.sha(release/"SHA256SUMS"),"release_files":len(frozen),"packet_archive":ARCHIVE,
            "policy":{"baseline":[384,24],"initial":list(io.INITIAL),"retry":list(io.RETRY)},"files":stored["files"]}
    same(stored,io.seal(actual),"baseline summary")
    return positions,labels,actual


def candidate_rows(directory,expected):
    for item,physical in joined(records(directory/"candidate.jsonl.gz"),expected,directory.name):
        demand(item.keys()==CANDIDATE_FIELDS,"candidate row has additional or missing fields")
        same({k:item[k] for k in ("arm","tip","destinations")},physical,f"{directory.name} physical order")
        yield item


def candidate_run(directory,expected,pool,prior=None):
    saved=document(directory/"summary.json")
    stream=directory/"candidate.jsonl.gz"
    demand(saved["schema"]=="uru.02f5f.candidate-run.v1" and saved["stream"]==io.sha(stream)
           and saved["unique"]==len(expected) and saved["order"]==digest(expected)
           and type(saved["workers"]) is int and saved["workers"]>0,
           f"{directory.name} summary or actual proof-stream metadata changed")
    result={}
    count=defaultdict(Counter)
    rows=candidate_rows(directory,expected)
    if prior is None:
        verified=pool.map(recheck_candidate,rows,chunksize=24)
    else:
        # All proof bytes have already undergone independent mathematical replay.
        # The reverse stream must preserve each complete original by physical key.
        verified=((digest(row),row["receipt"]["grade"],row["receipt"]["reason"]) for row in rows)
    for job,(wire,grade,reason) in joined(expected,verified,directory.name+" receipt inventory"):
        key=campaign.key(job)
        demand(key not in result,f"duplicate physical query {key}")
        if prior is not None:
            demand(prior[key]==(wire,grade,reason),f"cold reversal changed the complete proof for {key}")
        count[job["arm"]][grade]+=max(1,len(job["destinations"]))
        result[key]=(wire,grade,reason)
    same(saved,io.seal({"schema":"uru.02f5f.candidate-run.v1","unique":len(expected),"counts":dict(count),
                       "order":digest(expected),"stream":io.sha(stream),"workers":saved["workers"]}),
         directory.name+" aggregate")
    return result,saved


def grading(root,jobs,reference,forward,first,last):
    labels={io.key(row):row for row in reference}
    scores=defaultdict(Counter)
    residual=defaultdict(Counter)
    unresolved=[]
    for job in jobs:
        arm=job["arm"]
        _,grade,reason=forward[campaign.key(job)]
        for sheet,pitch,index in job["destinations"]:
            key=arm,sheet,pitch,index
            demand(key in labels,f"duplicate or orphan grading destination {key}")
            target=labels.pop(key)
            scores[arm][grade]+=1
            if target["grade"]=="OPEN":
                residual[arm][grade]+=1
            demand(grade in ("OPEN",target["after"]),f"analytical/reference conflict at {key} and {job['tip']}")
            if grade=="OPEN":
                unresolved.append({"arm":arm,"tip":job["tip"],"sheet":sheet,"pitch":pitch,
                    "index":index,"reason":reason,"prior_grade":target["grade"]})
    demand(not labels,"missing registered grade destinations")
    grading=root/"grading"
    body={"analytical_by_arm":dict(scores),"former_open_by_arm":dict(residual),"conflicts":0,
          "unresolved":len(unresolved),"exact_order_parity":True,"forward":first["stream"],"reverse":last["stream"]}
    same(document(grading/"classification.json"),io.seal(body),"classification report")
    demand(not list(records(grading/"conflicts.jsonl.gz")),"unreported registered conflict")
    for expected,saved in joined(unresolved,records(grading/"open.jsonl.gz"),"reported analytical OPEN"):
        same(saved,expected,"analytical OPEN disposition")
    return body


def reference_proof(query,data):
    method,grade=data["method"],data["grade"]
    if method=="heading":
        return (data.keys()=={"method","grade","ray","proof"} and grade==data["proof"]["strict_status"]=="NO"
                and verify_heading(query.q,data["ray"],data["proof"]))
    packet=data["disk"]
    policy=packet["policy"]
    policies=[{"budget":budget,"depth":depth} for budget,depth in (io.INITIAL,io.RETRY)]
    if method=="disk":
        return (data.keys()=={"method","grade","disk"} and policy in policies
                and grade==packet["strict_status"]=="YES" and verify_disk.verify(query.q,packet))
    if method!="search" or policy!=policies[0] or packet["strict_status"]=="YES":
        return False
    attempt=data["search"]
    if grade!=attempt["strict_status"] or not verify_discovery(query.q,packet,attempt,exhaustive_general=True):
        return False
    if grade=="OPEN":
        retry=data["retry"]
        return (data.keys()=={"method","grade","disk","search","retry"} and retry["policy"]==policies[1]
                and retry["strict_status"]=="OPEN" and verify_disk.verify(query.q,retry))
    return data.keys()=={"method","grade","disk","search"}


def replay_reference(row):
    query=query_for(row)
    demand(row.keys()==REF_FIELDS and row["request"]==query.query_id and reference_proof(query,row["reference"]),
           f"independent reference proof detached for {row['arm']} {row['tip']}")
    return row


def reference_run(directory,jobs,candidates,pool,blind=False):
    summary=document(directory/"summary.json")
    actual=defaultdict(Counter)
    unassisted=defaultdict(Counter)
    challenger=Counter()
    candidate=Counter()
    seen={}
    stream=directory/"independent.jsonl.gz"
    reopened=pool.map(replay_reference,records(stream),chunksize=8)
    for job,ref in joined(jobs,reopened,directory.name):
        key=campaign.key(job)
        demand(key==campaign.key(ref) and key not in seen,f"orphan or duplicate {directory.name} request {key}")
        grade=ref["reference"]["grade"]
        evaluated=candidates[key][1]
        demand({grade,evaluated}!={"YES","NO"},f"decisive challenge disagreement for {key}")
        seen[key]=grade
        actual[key[0]][f"{evaluated}/{grade}"]+=1
        unassisted[key[0]][f"OPEN/{grade}"]+=1
        challenger[grade]+=1
        candidate[evaluated]+=1
    demand(not list(records(directory/"conflicts.jsonl.gz")),f"unreported challenge conflict in {directory.name}")
    body={"grades":dict(actual),"conflicts":0,"reference_only":dict(challenger),
          "candidate_only":dict(candidate),"count":len(seen),"proofs":io.sha(stream)}
    alternative={**body,"grades":dict(unassisted),"candidate_only":{}}
    if not (blind and encoded(summary)==encoded(io.seal(alternative))):
        same(summary,io.seal(body),directory.name+" summary")
    return {"grades":dict(actual),"reference":dict(challenger),"count":len(seen),"proofs":io.sha(stream)},seen


def challenges(release,root,registry,members,positions,pool):
    directory=root/"challenge"
    methods=document(directory/"method.json")
    namespace=Path(scope.__file__).parent
    required={"__init__.py","baseline.py","benchmark.py","campaign.py","domain.py","domain_contract.py",
              "edge_math.py","edges.py","mixed.py","point.py","rays.py","receipts.py","references.py","scope.py",
              "shoulders.py","slabs.py","topology.py","verify_domain.py","verify_edges.py","verify_point.py",
              "verify_shoulders.py","verify_topology.py"}
    recorded=methods["source"]
    demand(required<=recorded.keys() and all(Path(name).name==name and name.endswith(".py") for name in recorded),
           "incomplete or invalid frozen challenge method inventory")
    current={name:io.sha(namespace/name) for name in recorded}
    same(methods,io.seal({"registry":io.sha(registry),"source":current}),"frozen challenge method")
    prior=io.read(snapshot(root,"crosscheck.json",PREVIOUS))["cases"]
    axis=campaign.axis_controls()
    protected={campaign.key(row) for row in positions+prior+axis}
    draw=document(directory/"physical.json")
    expected=campaign.draw(members,protected)
    same(draw,expected,"seed reconstruction for 300 fresh physical tips")
    demand(len(prior)==619 and draw["count"]==300 and len(axis)==8,"unexpected challenge population")
    sets=((campaign.physical_jobs(draw["rows"]),"analytical","fresh-reference"),
          (campaign.physical_jobs(prior+axis),"previous-analytical","previous-reference"))
    report={}
    pairs={}
    for jobs,candidate,reference in sets:
        frame,_=candidate_run(directory/candidate,jobs,pool)
        report[reference],pairs[reference]=reference_run(directory/reference,jobs,frame,pool)
        if candidate=="analytical" and (directory/"blind-reference").exists():
            report["blind-reference"],_=reference_run(directory/"blind-reference",jobs,frame,pool,blind=True)
    return report,pairs["previous-reference"]


def switch(root,previous):
    packet=document(root/"contact-switch.json")
    lower,upper=campaign.axis_controls()[-2:]
    query=query_for(lower)
    demand(packet.keys()=={"attempts","grades","sha256","task","tip"} and
           packet["tip"]==lower["tip"] and packet["task"]==query.query_id,"contact-switch request changed")
    demand(packet["grades"]==["OPEN","YES"],"contact-switch grades differ")
    for attempt,(budget,grade) in joined(packet["attempts"],[(12000,"OPEN"),(120000,"YES")],"contact-switch attempts"):
        receipt=attempt["packet"]
        demand(attempt.keys()=={"policy","packet"} and attempt["policy"]==[budget,28] and
               receipt["policy"]=={"budget":budget,"depth":28} and receipt["strict_status"]==grade and
               verify_disk.verify(query.q,receipt),"contact-switch budget or proof did not reopen")
    demand(previous[campaign.key(upper)]=="NO","opposite side of contact switch failed independent exclusion")
    return {"lower":["OPEN","YES"],"upper":"NO","budgets":[[12000,28],[120000,28]],"proof":packet["sha256"]}


def registered_headings(root,jobs,reference,proofs,pool):
    directory=root/"registered-headings"
    if not directory.exists():
        return None
    wanted={io.key(row) for row in reference if row["grade"]=="OPEN"}
    chosen=[job for job in jobs if proofs[campaign.key(job)][1]=="NO" and
            any((job["arm"],*d) in wanted for d in job["destinations"])]
    stream=directory/"headed.jsonl.gz"
    statuses=Counter()
    for job,row in joined(chosen,pool.map(reopen_registered_heading,records(stream),chunksize=10),"registered headings"):
        key=campaign.key(job)
        demand(key==campaign.key(row) and row["reason"]==proofs[key][2],f"misbound registered heading for {key}")
        statuses[row["grade"]]+=1
    expected={"count":len(chosen),"grades":dict(statuses),"proofs":io.sha(stream)}
    same(document(directory/"summary.json"),io.seal(expected),"registered heading grade summary")
    return expected


def reopen_registered_heading(row):
    query=query_for(row)
    demand(row["request"]==query.query_id,"misaddressed registered heading")
    base={"arm","tip","request","grade","reason"}
    if row["grade"]=="NO":
        valid=(row.keys()==base|{"proof","ray"} and row["proof"]["strict_status"]=="NO"
               and verify_heading(query.q,row["ray"],row["proof"]))
    else:
        valid=row["grade"]=="OPEN" and row.keys()==base
    demand(valid,f"unverified registered heading at {row['arm']} {row['tip']}")
    return row


def slabs(root,topology,members):
    path=root/"radial-slabs.json"
    if not path.is_file():
        return None
    packet=document(path)
    demand(packet["schema"]=="uru.02f5f.radial-slabs.v1" and
           packet["certified"].keys()==packet["withheld"].keys()==members.keys(),"radial slab scope changed")
    result={}
    for arm,m in members.items():
        verified=topology[arm]
        lower,upper=(tuple(map(Q,end)) for end in verified["radius"])
        low,high=lower[1]**2+Q(1,10**10),upper[0]**2-Q(1,10**10)
        nodes=[low+(high-low)*Q(i,20) for i in range(21)]
        expected=set(zip(nodes,nodes[1:]))
        open_=[]
        for item in packet["withheld"][arm]:
            waiting=tuple(map(Q,item))
            demand(waiting in expected,"duplicate or out-of-range withheld radial slab")
            expected.remove(waiting)
            open_.append(waiting)
        rows=packet["certified"][arm]
        for slab in rows:
            window=tuple(map(Q,slab["radius_squared"]))
            demand(window in expected,"duplicate, stale, or out-of-range radial slab")
            expected.remove(window)
            claim=read_edges(m["abc"],window,slab["edge_cover"])
            shoulder=["0","3/10"] if arm=="06" else ["0","0"]
            demand(claim is not None and all(slab[key]==claim[key] for key in ("L","U")) and
                   slab["B"]==shoulder and slab["topology_admission"]==verified["proof"],"invalid radial cache proof")
        demand(not expected,f"radial slab cover or explicit hold omitted for arm {arm}")
        result[arm]={"certified":len(rows),"withheld":len(open_)}
    return result


def guard_controls(root):
    packet=document(root/"guards.json")
    demand(packet.keys()=={"rows","sha256"},"invalid signed guard control report")
    grades=[]
    for job,row in joined(campaign.axis_controls()[:4],packet["rows"],"signed arm 06 controls"):
        demand(row.keys()=={"arm","tip","receipt"} and campaign.key(job)==campaign.key(row),
               "misaddressed signed domain control")
        query=query_for(job)
        demand(verify_domain.verify(query,row["receipt"]),"signed domain control failed independent readback")
        grades.append(row["receipt"]["grade"])
    same(grades,["NO","OPEN","NO","YES"],"signed arm 06 radius bracket")
    return {"grades":grades,"proof":packet["sha256"]}


def edge_control(root,previous):
    record=io.read(snapshot(root,"edge_control.json",EDGE_FIXTURE))
    query=query_for({"arm":"06","tip":record["tip"]})
    demand(record["physical_id"]==query.physical_id and previous["06",tuple(record["tip"])]=="NO",
           "misaddressed interior-edge counterexample")
    grades=[]
    for row in record["directed_checks"]:
        demand(row["grade"]==row["proof"]["strict_status"] and verify_heading(query.q,row["ray"],row["proof"]),
               "edge counterexample directed FK proof did not reopen")
        grades.append(row["grade"])
    same(grades,["YES","NO"],"edge counterexample reach and exclusion")
    nearby=record["nearby"]
    close=query_for({"arm":"06","tip":nearby["tip"]})
    demand(previous["06",tuple(nearby["tip"])]=="YES" and nearby["disk"]["strict_status"]=="YES" and
           verify_disk.verify(close.q,nearby["disk"]),"new interior-edge adjacent positive disk did not reopen")
    return {"nearby":"YES","directed":grades,"archive":EDGE_FIXTURE}


def fallback_run(root,jobs,verified,pool):
    pending=[job for job in jobs if verified[campaign.key(job)][1]=="OPEN"]
    report,_=reference_run(root/"fallback",pending,verified,pool)
    return report


def timing(root,positions,reference,verified):
    modes=("current","analytical","combined")
    by_index={io.key(r):r["after"] for r in reference}
    before={io.key(r) for r in reference if r["grade"]=="OPEN"}
    groups={}
    for row in positions:
        if io.key(row) in before:
            groups.setdefault((row["arm"],row["sheet"]),[]).append(row)
    population=campaign.physical_jobs([rows[len(rows)*i//4] for rows in groups.values() for i in (1,2,3)])
    expected=io.seal({"schema":"uru.02f5f.benchmark-roster.v1","rows":population})
    same(document(root/"benchmark/physical.json"),expected,"timing physical workload")
    saved=document(root/"benchmark/timing.json")
    demand(saved["workers"]==1 and saved["requests"]==len(population),"timing population or worker count differs")
    registered=[]
    analytical=[]
    for row in population:
        q=query_for(row)
        grades={by_index[(row["arm"],*dest)] for dest in row["destinations"]}
        demand(len(grades)==1,"registered timing grade differs by destination")
        registered.append((q.query_id,grades.pop()))
        analytical.append((q.query_id,verified[campaign.key(row)][1]))
    expected_grades={"current":registered,"analytical":analytical,
                     "combined":[old if new[1]=="OPEN" else new for old,new in zip(registered,analytical,strict=True)]}
    repetitions=saved["repetitions"]
    demand(len(repetitions)==3,"missing paired timing repetitions")
    for index,repetition in enumerate(repetitions,1):
        demand(repetition["repetition"]==index and
               repetition["mode_order"]==list(modes if index%2 else reversed(modes)) and
               repetition["results"].keys()==set(modes),"different timing route schedule")
        for mode,readings in repetition["results"].items():
            demand(readings.keys()=={"cold","warm"},"missing timing cache state")
            for state,obs in readings.items():
                expected_science=digest(sorted(expected_grades[mode]))
                counts=dict(Counter(grade for _,grade in expected_grades[mode]))
                fallback=sum(grade=="OPEN" for _,grade in analytical) if mode=="combined" else 0
                demand(obs["counts"]==counts and obs["science"]==expected_science and obs["fallbacks"]==fallback,
                       f"timing science or route coverage changed for {mode}/{state}")
                for key in ("preparation_s","producer_s","readback_s","wall_s","cpu_s"):
                    demand(type(obs[key]) in (int,float) and isfinite(obs[key]) and obs[key]>=0,
                           "nonfinite or negative timing observation")
                demand(obs["wall_s"]>0 and obs["cpu_s"]>0 and obs["worst_rss_platform_units"]>0 and
                       (state!="warm" or obs["preparation_s"]==0),"inconsistent timing resource observation")
    ratios={}
    for mode in modes[1:]:
        ratios[mode]={}
        for state in ("cold","warm"):
            paired=[(r["results"]["current"][state],r["results"][mode][state]) for r in repetitions]
            if any(a["science"]!=b["science"] for a,b in paired):
                ratios[mode][state]={"status":"held-unequal-decisive-coverage"}
            else:
                ratios[mode][state]={"wall_ratio":median(a["wall_s"]/b["wall_s"] for a,b in paired),
                                     "cpu_ratio":median(a["cpu_s"]/b["cpu_s"] for a,b in paired)}
    same(saved["comparisons"],ratios,"timing ratio calculation")
    return {"requests":len(population),"repetitions":len(repetitions),"comparisons":ratios,"proof":saved["sha256"]}

def verify(release,output,workers=4):
    release,root=Path(release),Path(output)
    demand(release.resolve()!=root.resolve() and not root.resolve().is_relative_to(release.resolve()),
           "05E source and 05F verification evidence must be separate")
    manifest=None
    if (root/"manifest.json").exists() or (root/"SHA256SUMS").exists():
        manifest=verify_manifest(root)
        demand(manifest["schema"]=="uru.02f5f.release.v1" and
               manifest["parent"]=="e9187c309b677754ebec584b055ef844cff12065","wrong release lineage")
    registry,catalog,members=registry_context(release)
    topology=document(root/"topology/topology_package.json")
    admitted=verify_package(registry,topology)
    covers={arm:row["cover"] for arm,row in topology["profiles"].items()}
    initialize(catalog,members,covers)
    slab_result=slabs(root,admitted,members)
    guards=guard_controls(root)
    with ProcessPoolExecutor(max_workers=workers,initializer=initialize,initargs=(catalog,members,covers)) as pool:
        registered,reference,base=verify_baseline(release,root,members,pool)
        jobs=campaign.physical_jobs(registered)
        first,a=candidate_run(root/"analytical-forward",jobs,pool)
        _,b=candidate_run(root/"analytical-reverse",list(reversed(jobs)),pool,prior=first)
        scored=grading(root,jobs,reference,first,a,b)
        challenge,previous=challenges(release,root,registry,members,registered,pool)
        switch_result=switch(root,previous)
        edge_result=edge_control(root,previous)
        fallback=fallback_run(root,jobs,first,pool)
        benchmark=timing(root,registered,reference,first)
        headed=registered_headings(root,jobs,reference,first,pool)
    return io.seal({"gate":"PASS","source_release":base["release_ledger"],"physical_registrations":len(registered),
        "candidate_replayed":len(jobs),"reverse_exact_receipt_matches":len(jobs),"classification":scored,
        "challenge":challenge,"registered_headings":headed,"contact_switch":switch_result,"radial_slabs":slab_result,
        "guard_controls":guards,"benchmark":benchmark,"fallback":fallback,"interior_edge":edge_result,
        "manifest":None if manifest is None else manifest["sha256"],
        "topology":{arm:result["component_count"] for arm,result in admitted.items()}})


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--release",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--workers",type=int,default=4)
    args=parser.parse_args()
    if args.workers<1:
        parser.error("--workers must be positive")
    print(encoded(verify(args.release,args.output,args.workers)).decode(),end="")


if __name__=="__main__":
    main()
