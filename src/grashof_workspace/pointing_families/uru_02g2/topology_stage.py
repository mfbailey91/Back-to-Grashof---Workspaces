"""D07 presentation of reopened topology, disjoint wrist proofs and held cells."""
from collections import Counter
from contextlib import contextmanager
import csv
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile

from ..uru_02f5g.scope import ARMS
from ..uru_02g1 import c07, records as old_records
from . import records
from .topology_math import WRIST_PAIRS, coupled, full_shoulder, ray_controls
from .topology_reader import read_coupled, read_heading_controls, read_matched, read_wrist, require

PRIOR_C07 = "stages/C07"
OLDER_KIT_FILE = "kit/contracts/held_profiles.csv"
CURRENT_LANES = {"separation":6,"wrist06":3,"coupled":21}
PACKET = "bands.jsonl"


def as_csv(rows, fields):
    dest=io.StringIO(newline="")
    writer=csv.DictWriter(dest,fieldnames=fields,lineterminator="\n")
    writer.writeheader()
    writer.writerows({key:row[key] for key in fields} for row in rows)
    return dest.getvalue()


def read_csv(directory, name):
    return list(csv.DictReader(io.StringIO(old_records.member(directory,name).read_text())))


@contextmanager
def old_context(context):
    """Open the pinned predecessor kit and the verified older run separately."""
    pin=old_records.read(context.kit/"contracts/baseline.json")
    archive_name=pin["archive"]
    archive_path=old_records.member(context.parent,archive_name)
    with TemporaryDirectory(prefix="uru-02g2-d07-old-kit-") as temp, ZipFile(archive_path) as archive:
        root=Path(temp)
        manifest=old_records.unseal(json.loads(archive.read("manifest.json"),
                                              object_pairs_hook=old_records.unique_object))
        require(archive.namelist().count(OLDER_KIT_FILE)==1 and
                archive.getinfo(OLDER_KIT_FILE).file_size<100_000,"unbound predecessor held profile list")
        expected=manifest["members"][OLDER_KIT_FILE]
        if isinstance(expected,dict):
            expected=expected["sha256"]
        target=root/"contracts/held_profiles.csv"
        target.parent.mkdir()
        target.write_bytes(archive.read(OLDER_KIT_FILE))
        require(old_records.sha(target)==expected,"predecessor held-profile ledger digest differs")
        yield SimpleNamespace(parent=context.older,kit=root)


def prior_roster(context):
    with old_context(context) as replay:
        source=c07.input_cases(replay)
        return c07.inventory(source)


def prior_proofs(context):
    """Reconstruct the archived positive results and check all six matched disks."""
    old=context.parent/PRIOR_C07
    former=old_records.unseal(old_records.read(context.parent/"stages/C02/stage.json"))
    published=old_records.unseal(old_records.read(old/"stage.json"))
    guard=old_records.unseal(old_records.read(old/"held_guards.json"))
    # M09 must fail semantically even before relying on the predecessor
    # stage's immutable outer inventory hash.
    controls=read_matched(guard["matched_stops"])
    with old_context(context) as replay:
        checked=c07.read(old,replay,{"C02": former})
    expected={key:published["science"][key] for key in checked}
    require(checked==expected,"predecessor topology receipt changed under physical replay")
    rows={r["physical"]:r for r in checked["claims"] if r["task"]=="continuous-full-pointing-components"}
    physical={name:proof["detail"] for name,proof in rows.items()}
    require(len(physical)==108 and Counter(x["decision"] for x in physical.values())=={"ACCEPT":78,"PARTIAL":30}
            and checked["work"]["scalar_checks"]==18,"predecessor denominators changed")
    return physical, controls


def lane_for(model):
    S,U,V=model.half_ranges
    if S==180 and (U,V) in WRIST_PAIRS:
        return "wrist06" if model.lengths==ARMS["06"] else "separation"
    if S in (160,170) and U in (150,165) and V in (150,165):
        return "coupled"
    return None


def make_packet(model,lane):
    packet=coupled(model) if lane=="coupled" else full_shoulder(model)
    return old_records.sealed({"lane":lane,"physical_id":model.identity,"packet":packet})


def physical_concordance(context,source,old):
    held=read_csv(context.kit,"contracts/held_profiles.csv")
    by_id={row["physical_id"]:row for row in held}
    require(len(held)==len(by_id) and set(by_id)=={x for x,r in old.items() if r["decision"]=="PARTIAL"},
            "review held roster detached from reopened physical cohort")
    require(Counter(row["lane"] for row in held)==CURRENT_LANES,"changed reviewed topology grouping")
    retained=read_csv(context.kit,"contracts/retained_topology.csv")
    seen=set()
    for row in retained:
        model_id=row["physical_id"]
        expected=old[model_id]
        _,datum,model=source[model_id]
        require(model_id not in seen and expected["decision"]=="ACCEPT"
                and row["arm"]==datum["arm"] and int(row["proven_count"])==expected["proven_count"],
                "retained topology audit differs from physical reconstruction")
        seen.add(model_id)
    require(seen=={key for key,row in old.items() if row["decision"]=="ACCEPT"},"incomplete retained topology audit")
    for key,item in by_id.items():
        _,datum,model=source[key]
        require(item["profile"]==datum["profile"] and item["arm"]==datum["arm"]
                and list(map(str,model.half_ranges))==[item[i] for i in ("J2","J4","J5")]
                and item["lane"]==lane_for(model),"compared topology row references a different mechanism")
    return by_id


def produce(directory,context,upstream):
    source=prior_roster(context)
    hypotheses={}
    for key,(_,_,model) in source.items():
        lane=lane_for(model)
        if lane is not None:
            hypotheses[key]=make_packet(model,lane)
    # Reopened earlier grades and review grouping are consulted only after
    # running the physical-only attempts, including the three prior anchors.
    old,matched=prior_proofs(context)
    held=physical_concordance(context,source,old)
    (directory/PACKET).write_bytes(b"".join(old_records.encoded(hypotheses[key]) for key in sorted(held)))
    old_records.write(directory/"wrist06.json",old_records.sealed({"near_contact_rays":ray_controls(),
        "physical_ids":[key for key in sorted(held) if held[key]["lane"]=="wrist06"]}))
    rows,events,derived=read_content(directory,context,source=source,reopened=(old,matched))
    (directory/"topology.csv").write_text(as_csv(rows,tuple(rows[0])))
    (directory/"scalar_events.csv").write_text(as_csv(events,tuple(events[0])))
    old_records.write(directory/"proof_index.json",old_records.sealed(derived))


def read_content(directory,context,*,source=None,reopened=None):
    if source is None:
        source=prior_roster(context)
    old,matched=prior_proofs(context) if reopened is None else reopened
    held=physical_concordance(context,source,old)
    wire=[json.loads(line,object_pairs_hook=old_records.unique_object)
          for line in old_records.member(directory,PACKET).read_text().splitlines()]
    seen={}
    for item in wire:
        row=old_records.unseal(item)
        key=row["physical_id"]
        require(key in held and key not in seen,"foreign, repeated or omitted topology packet")
        model=source[key][2]
        scope=lane_for(model)
        require(row["lane"]==scope and scope==held[key]["lane"],"wrist/coupled domain moved between models")
        facts=read_coupled(model,row["packet"]) if scope=="coupled" else read_wrist(model,row["packet"])
        seen[key]=(scope,facts,item["sha256"],row["packet"])
    require(set(seen)==set(held) and len(wire)==len(held),"missing calibrated topology evidence")
    wrist=old_records.unseal(old_records.read(directory/"wrist06.json"))
    require(wrist["physical_ids"]==[key for key in sorted(held) if held[key]["lane"]=="wrist06"],
            "wrist strip omitted one physical model")
    read_heading_controls(wrist["near_contact_rays"])
    rows=[]
    detailed={}
    for key in sorted(source):
        cohort,datum,model=source[key]
        state=old[key]["decision"]
        if state=="ACCEPT":
            verdict=state
            count=old[key]["proven_count"]
            evidence="verified-02G.1-C07"
        else:
            lane,facts,receipt,packet=seen[key]
            verdict="PARTIAL" if lane=="coupled" else "ACCEPT"
            count=facts.get("components","")
            evidence=facts["first_unsupported"] if lane=="coupled" else facts["method"]
            detailed[key]={"lane":lane,"accepted":verdict=="ACCEPT","facts":facts,"receipt":receipt}
            if lane=="coupled":
                detailed[key]["first_reproducer"]={
                    "wrist_edge":packet["tracked_cells"][1], "tip_radius":facts["radial_cell"],
                    "pair":facts["assembly_pair"], "planar_five_degree":packet["planar_five_degree"],
                    "physical":model.physical}
        rows.append({"physical_id":key,"profile":datum.get("profile",datum.get("event")),
                     "arm":datum["arm"],"half_ranges":"/".join(map(str,model.half_ranges)),
                     "cohort":cohort,"historical":state,"decision":verdict,"components":count,
                     "basis":evidence})
    events=read_csv(context.parent/PRIOR_C07,"scalar_events.csv")
    frozen=read_csv(context.kit,"contracts/scalar_controls.csv")
    require(len(events)==len(frozen)==18 and set(events[0])<=set(frozen[0])
            and {tuple(sorted(row.items())) for row in events}==
                {tuple(sorted((key,r[key]) for key in events[0])) for r in frozen},
            "review scalar controls differ from the independently reopened brackets")
    summary=Counter(row["decision"] for row in rows)
    counts=Counter(row["components"] for row in rows if row["decision"]=="ACCEPT")
    diagnostics=[r for r in detailed.values() if r["lane"]=="coupled"]
    removed=sum("shoulder-shoulder" in row["facts"]["eliminated"] for row in diagnostics)
    planar=sum(bool(row["first_reproducer"]["planar_five_degree"] and
                    row["first_reproducer"]["planar_five_degree"]["outside_yaw_wedge"]) for row in diagnostics)
    summary=dict(summary)
    return rows,events,{"denominator":len(rows),"retained":78,"topology":summary,
                        "components":{str(k):v for k,v in counts.items()},"lanes":CURRENT_LANES,
                        "matched_disks":matched,"scalar_events":len(events),"excluded_double_shoulder":removed,
                        "planar_five_degree_outside_wedge":planar,"new_rows":detailed}


def read_stage(directory,context,upstream):
    rows,events,derived=read_content(directory,context)
    require(old_records.unseal(old_records.read(directory/"proof_index.json"))==derived,
            "published topology index differs from the physical reader")
    for name,value in (("topology.csv",rows),("scalar_events.csv",events)):
        require((directory/name).read_text()==as_csv(value,tuple(value[0])),"reported topology or scalar grades changed")
    claims=[records.claim("continuous-component-count",row["decision"],row["basis"],
                          physical=row["physical_id"],proof=("topology.csv","proof_index.json",PACKET),
                          detail={"components":row["components"],"profile":row["profile"]}) for row in rows]
    claims.extend(records.claim("scalar-stop-event","ACCEPT",event["theorem"],physical=event["physical_id"],
                                proof=("scalar_events.csv",)) for event in events)
    return records.result("D07",claims,{key:value for key,value in derived.items() if key!="new_rows"})


read=read_stage
