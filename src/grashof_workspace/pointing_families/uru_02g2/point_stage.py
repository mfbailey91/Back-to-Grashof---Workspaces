"""D02 evaluation with frozen physical inputs and separate evidence channels."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

from ..uru_02f5f import baseline as io, campaign
from ..uru_02f5f.scope import vector
from ..uru_02f5g import points as gate
from ..uru_02f5g.scope import admits
from ..uru_02f5h.transfer import query as shoulder_request
from ..uru_02g1 import point_stage as legacy, points

from . import point_binding, point_cohort, point_evidence, point_search, point_timing, point_transfer, records

COHORT_SCHEMA="uru.02g2.point-campaign.v1"


def _plain(physical, tip):
    location=vector(tip)
    model=admits(physical)
    return model,location


def _jobs(context):
    c02=context.parent/"stages/C02"
    c03=context.parent/"stages/C03"
    c07=context.parent/"stages/C07"
    roster=records.read(c02/"blind-roster.json")["requests"]
    shoulder=records.read(c03/"transfer-challenges.json")["jobs"]
    profiles=records.read(c07/"profiles.json")
    old_tasks=[]
    for file in (c02/"original.jsonl.gz",c02/"blind-candidate.jsonl.gz"):
        old_tasks.extend((row["physical"],row["tip"]) for row in io.read_stream(file))
    old_tasks.extend((row["physical"],row["tip"]) for row in shoulder)
    excluded={point_binding.task_record(physical,tip)["task_id"] for physical,tip in old_tasks}
    fresh=point_cohort.generate([*profiles["sweep"],*profiles["events"]],excluded,seed=point_cohort.SEED)
    if len(roster)!=3240 or len(shoulder)!=19:
        raise ValueError("frozen evaluation denominator changed")
    return roster,shoulder,fresh


def _job(row):
    return row["physical"],row["tip"]


def _narrow(job):
    physical,tip=job
    model,location=_plain(physical,tip)
    base=points.solve(job)
    event=point_search.find(model,location) if base["combined"]=="OPEN" else None
    grade=event["grade"] if event is not None and event["grade"]=="NO" else base["combined"]
    task=point_binding.task_record(physical,tip)
    return records.sealed({"task":task,"candidate":base,"event_search":event,"grade":grade})


def _comparison(job):
    """Receive only a physical job. Run the scheduled disk and heading channels."""
    return legacy.independent(job)


def _shoulder(job):
    return point_transfer.produce(*job)


def _shoulder_comparison(job):
    """Receive only a physical job and run the independent reference route."""
    return campaign.independent_reference(SimpleNamespace(q=shoulder_request(*job),reason=None))


def _pool_output(directory, name, work, producer, workers):
    with ProcessPoolExecutor(max_workers=workers) as pool:
        io.write_stream(directory/name,pool.map(producer,work,chunksize=12))


def _wire(rows):
    return b"".join(records.encoded(row) for row in rows)


def _csv(rows):
    if not rows:
        raise ValueError("empty comparison roster")
    out=StringIO(newline="")
    writer=csv.DictWriter(out,tuple(rows[0]),lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def _proof_policy(context):
    root=Path(__file__).parent
    names=("point_stage.py","point_cohort.py","point_search.py","point_transfer.py",
           "point_evidence.py","point_binding.py")
    return {name:records.sha(root/name) for name in names}


def produce_points(directory,context):
    original,shoulder,fresh=_jobs(context)
    (directory/"new_challenges.jsonl").write_bytes(_wire(fresh))
    records.write(directory/"cohort-admission.json", {
        "schema":COHORT_SCHEMA,"seed":point_cohort.SEED,"frozen_policy":_proof_policy(context),
        "fresh_count":len(fresh),"fresh_roster_sha256":records.sha(directory/"new_challenges.jsonl"),
        "candidate_receives":"physical model and exact tip",
        "reader_receives":"physical model and exact tip independently of candidate grade",
    })
    for group,rows,solver,reader in (
        ("c02",original,_narrow,_comparison),
        ("c03",shoulder,_shoulder,_shoulder_comparison),
        ("fresh",[row["task"] for row in fresh],_narrow,_comparison),
    ):
        work=[_job(row) for row in rows]
        _pool_output(directory,f"{group}-candidate.jsonl.gz",work,solver,context.workers)
        _pool_output(directory,f"{group}-comparison.jsonl.gz",work,reader,context.workers)
    audited, matrix=_review_points(directory,context,original,shoulder,fresh)
    records.write(directory/"blind_audit.json",audited)
    (directory/"point_comparison.csv").write_text(_csv(matrix))


def produce(directory,context,upstream):
    produce_points(directory,context)
    # Keep the solo measurement beneath its own provenance. The fixed
    # scientific comparison is complete before the first clock starts.
    point_timing.produce(directory,context)


def _same_dependencies(base,reference):
    for channel in (base["first"],base["supplemental"]):
        if channel is None:
            continue
        if channel["method"]=="bounded-variable-disk" and channel["proof"]==reference["disk"]:
            return "shared-variable-disk"
        if channel["method"]=="exact-directed" and channel==reference["heading"]:
            return "shared-directed-heading"
    return "no-identical-decisive-packet"


def _read_narrow(payload):
    job,saved,comparison=payload
    record=records.unseal(saved)
    model,tip=_plain(*job)
    subject=point_binding.task_record(*job)
    base=record["candidate"]
    event=record["event_search"]
    if (set(record)!={"task","candidate","event_search","grade"} or record["task"]!=subject
            or not points.verify(*job,base)):
        raise ValueError("detached narrow candidate proof")
    # A true certificate for the same point does not prove it was obtained
    # through the scheduled channels. Reopen the order, budget and work too.
    if records.encoded([base["first"], base["supplemental"]]) != records.encoded(
            points.compare(model, tip, base["analytical"])):
        raise ValueError("candidate channel order, budget or work differs from policy")
    if base["combined"]=="OPEN":
        if event is None or not point_search.verify(model,tip,event):
            raise ValueError("unverified contact-ray search")
    elif event is not None:
        raise ValueError("contact refinement was not registered on this candidate")
    current=event["grade"] if event is not None and event["grade"]=="NO" else base["combined"]
    if current!=record["grade"]:
        raise ValueError("candidate grade disagrees with checked proof")
    ref=point_evidence.read_archived_blind(job,comparison)
    return (base["analytical"]["grade"], base["combined"],current,ref,
            None if event is None else event["grade"],_same_dependencies(base,comparison))


def _read_shoulder(payload):
    (physical,tip),packet,comparison=payload
    if not point_transfer.verify(physical,tip,packet):
        raise ValueError("failed independent readback of shoulder transfer")
    reference=SimpleNamespace(q=shoulder_request(physical,tip),reason=None)
    if not campaign.verify_reference(reference,comparison):
        raise ValueError("failed independent shoulder outcome")
    if (comparison["grade"] == "OPEN" and "retry" not in comparison or
            records.encoded(comparison) != records.encoded(campaign.independent_reference(reference))):
        raise ValueError("shoulder comparison did not replay its registered retries")
    return packet["grade"],comparison["grade"]


def _regression_requests(context):
    # Expected grades are ignored. Compare the sealed results against the
    # listed physical regression requests after the campaign has run.
    return {(row["cohort"],point_binding.task_record(row["physical"],row["tip"])["task_id"])
            for row in records.read(context.kit/"contracts/challenge_inputs.json")}


def _read_rows(pool, directory, group, roster, fn):
    candidates=io.read_stream(directory/f"{group}-candidate.jsonl.gz")
    refs=io.read_stream(directory/f"{group}-comparison.jsonl.gz")
    jobs=(_job(row) for row in roster)
    return list(pool.map(fn,zip(jobs,candidates,refs,strict=True),chunksize=12))


def _review_points(directory,context,original,shoulder,fresh):
    with ProcessPoolExecutor(max_workers=context.workers) as pool:
        a=_read_rows(pool,directory,"c02",original,_read_narrow)
        b=_read_rows(pool,directory,"c03",shoulder,_read_shoulder)
        c=_read_rows(pool,directory,"fresh",[row["task"] for row in fresh],_read_narrow)
    old_records=list(io.read_stream(context.parent/"stages/C02/blind-candidate.jsonl.gz"))
    old_comparisons=list(io.read_stream(context.parent/"stages/C02/blind-independent.jsonl.gz"))
    old_shoulder=list(io.read_stream(context.parent/"stages/C03/transfer-challenges.jsonl.gz"))
    report={}
    table=[]
    named_requests=_regression_requests(context)
    for group, roster, observations, historic, historic_independent in (
        ("C02",original,a,old_records,old_comparisons),
        ("C03",shoulder,b,old_shoulder,None),
        ("fresh",[row["task"] for row in fresh],c,None,None),
    ):
        count, cross, dependencies=Counter(),Counter(),Counter()
        strata={}
        gaps,contradictions,regressions=[],[],[]
        for index,(request, result) in enumerate(zip(roster,observations,strict=True)):
            task=point_binding.task_record(*_job(request))
            profile=task["physical_id"]
            tip=" ".join(task["tip"])
            if group=="C03":
                candidate,reference=result
                old=historic[index]["candidate"]
                old_reference=historic[index]["reference"]["grade"]
                analytical,combined,event,dependency=old["grade"],old["grade"],candidate,"auxiliary disk checked separately"
                old_request=shoulder_request(*_job(request)).task_id("full-pointing")
                if old["request"]!=old_request or comparison_before(old,old_reference)=="CONFLICT":
                    raise ValueError("historical shoulder roster detached")
                prior=gate.combine(old["grade"],old_reference)
            else:
                analytical,combined,candidate,reference,event,dependency=result
                prior=""
                if historic is not None:
                    old=historic[index]
                    frozen_observation=historic_independent[index]
                    if (old["request"]!=request["request"] or old["physical_id"]!=profile or old["tip"]!=task["tip"]
                            or frozen_observation["request"]!=old["request"]
                            or old["combined"]!=combined or old["analytical"]["grade"]!=analytical):
                        raise ValueError("candidate's unchanged algorithm disagrees with the historical roster")
                    prior=old["combined"]
                    old_reference=gate.combine(frozen_observation["disk"]["grade"],frozen_observation["heading"]["grade"])
                    if old_reference!=reference:
                        raise ValueError("independent historical observations changed")
            aggregate=gate.combine(candidate,reference)
            cross[analytical,candidate,reference,aggregate]+=1
            count[aggregate]+=1
            dependencies[dependency]+=1
            if group=="fresh":
                stratum=fresh[index]["stratum"]
                bucket=strata.setdefault(stratum,Counter())
                bucket[candidate,reference,aggregate]+=1
            else:
                stratum=group
            if aggregate=="OPEN":
                gaps.append({"task":task["task_id"],"physical_id":profile,"tip":task["tip"],
                               "stops":task["physical"]["stops_deg"],"stratum":stratum})
            if {candidate,reference}=={"YES","NO"} or "CONFLICT" in (candidate,reference,aggregate):
                contradictions.append(task["task_id"])
            if (group,task["task_id"]) in named_requests:
                regressions.append({"task":task["task_id"],"physical_id":profile,"tip":task["tip"],"grade":aggregate})
            table.append({"cohort":group,"stratum":stratum,"physical_id":profile,"request":task["task_id"],
                          "tip":tip,"prior":prior,"analytical":analytical,"original_combined":combined,
                          "candidate":candidate,"candidate_event":event or "","reference":reference,
                          "combined":aggregate,"proof_dependency":dependency})
        report[group]={"registered":len(roster),"combined":dict(count),"cross_tabs":[[*key,n] for key,n in sorted(cross.items())],
                       "proof_dependencies":dict(dependencies),"open_first":gaps[:3],"unresolved_count":len(gaps),
                       "contradictions":contradictions,"registered_regressions":regressions,
                       "strata":{key:[[*k,n] for k,n in sorted(values.items())] for key,values in strata.items()}}
    return report,table


def comparison_before(candidate,ref):
    return gate.combine(candidate["grade"],ref)


def read_stage(directory,context,upstream):
    original,shoulder,fresh=_jobs(context)
    if (directory/"new_challenges.jsonl").read_bytes()!=_wire(fresh):
        raise ValueError("fresh point roster changed after scoring")
    admission=records.read(directory/"cohort-admission.json")
    if admission!={"schema":COHORT_SCHEMA,"seed":point_cohort.SEED,"frozen_policy":_proof_policy(context),
                   "fresh_count":len(fresh),"fresh_roster_sha256":records.sha(directory/"new_challenges.jsonl"),
                   "candidate_receives":"physical model and exact tip",
                   "reader_receives":"physical model and exact tip independently of candidate grade"}:
        raise ValueError("changed generation method or independent physical-only channel")
    audit, expected=_review_points(directory,context,original,shoulder,fresh)
    if records.read(directory/"blind_audit.json")!=audit or (directory/"point_comparison.csv").read_text()!=_csv(expected):
        raise ValueError("saved cohort dispositions differ from checked proof and comparison")
    timing=point_timing.read(directory,context)
    claims=[]
    for group,results in audit.items():
        status="REJECT" if results["contradictions"] else "PARTIAL" if results["unresolved_count"] else "ACCEPT"
        claims.append(records.claim(group+" point cohort",status,"same-task candidate and independent channel readback",
                                    proof=("blind_audit.json","point_comparison.csv"),detail=results["open_first"]))
    claims.append(records.claim("solo matched benchmark","REJECT" if timing["proof_conflicts"] else "ACCEPT",
                                "physical schedules, receipts, cold and warm costs checked independently",
                                proof=("timing-science.json",)))
    return records.result("D02",claims,{"cohorts":audit,"timing":timing})
