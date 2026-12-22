"""C07 isolated physical productions and independently verified topology claims."""
from collections import Counter
import csv
import io as csv_io
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from ..uru_02f5f import baseline as io
from ..uru_02f5f.verify_topology import reopen as reopen_anchor,verify_witness
from ..uru_02f5g import events,reader,roster,stage as previous
from ..uru_02f5g.scope import ARMS,BASE,admits,profile
from . import parameter,parameter_experiments,parameter_verify,records


G3="stages/G3/topology.json"
EVENTS="stages/G2/event-proofs.json"
HISTORICAL_KIT="stages/02G.release/inputs/Through_02G_Kit.zip"


def required(test,why):
    if not test:
        raise ValueError(why)


def input_cases(context):
    # Extract only the exact physical roster and leave the previous
    # executable kit, grade table and stage declarations out of the solve.
    archive=records.member(context.parent,HISTORICAL_KIT)
    with ZipFile(archive) as kit,TemporaryDirectory(prefix="uru-c07-input-") as district:
        root=Path(district)
        (root/"contracts").mkdir()
        for filename in ("contracts/stop_sweep.csv","contracts/event_brackets.csv"):
            require_member=kit.getinfo(filename)
            required(require_member.file_size<100_000,"oversized original physical roster")
            (root/filename).write_bytes(kit.read(filename))
        return roster.freeze(root)


def inventory(frozen):
    answer={}
    for datum in frozen["sweep"]+frozen["events"]:
        kind=("scalar-bracket-profile" if "event" in datum else
              "near-turn" if datum["stage"]=="edge-limit" else "factorial")
        model=admits(datum["physical"])
        identity=model.identity
        required(identity==datum["physical_id"] and identity not in answer,
                 "moved or duplicate physical topology identity")
        answer[identity]=(kind,datum,model)
    required(Counter(k[0] for k in answer.values())=={"factorial":81,"near-turn":9,"scalar-bracket-profile":18},
             "physical topology denominator changed")
    return answer


def historical_topology(context,frozen):
    produced=io.reopen(io.read(records.member(context.parent,G3)))
    named=produced["anchors"]
    required(named.keys()==ARMS.keys(),"missing original continuous anchor")
    for arm,series in named.items():
        physical=profile(ARMS[arm],BASE)
        required(physical==series["physical"] and reopen_anchor(physical,series["cover"])==series["readback"],
                 "prior continuous locus did not reopen")
        components={"positive","negative-central"} if arm=="02" else {
            "positive","negative-upper","negative-central","negative-lower"}
        found=set()
        for row in series["witnesses"]:
            verify_witness(physical,row)
            required(row["band"] in components and row["band"] not in found,"duplicate anchor component witness")
            found.add(row["band"])
        required(found==components,"missing old anchor component witness")
    rebuilt=previous.topology_rows(frozen,parent=named,partitions=produced["arm10_partitions"],
                                   open06=produced["arm06_opening_box"])
    required(rebuilt==produced,"prior topology differs from independent range readback")
    return produced


def historical_events(context,frozen):
    packet=io.reopen(io.read(records.member(context.parent,EVENTS)))
    rebuilt=previous.scalar_rows(frozen)
    required(packet==rebuilt and len(packet["rows"])==18,"old scalar events did not reopen")
    for row in packet["rows"]:
        model=admits(row["physical"])
        required(reader.read_event(model,row["event"],row["side"]),"strict scalar bracket disallowed")
    return packet


def outside_wrist_packet():
    from fractions import Fraction as Q

    # Backward local direction has the two exact isolated wrist inverse
    # forms (180,0) and (0,180). Neither admits a near-turn short pair.
    raw=[]
    for wire in ("179","1799/10","17999/100","180"):
        bend=Q(wire)
        for U,V in [(bend,Q(150)),(Q(150),bend)]:
            legal=[abs(q4)<=U and abs(q5)<=V for q4,q5 in [(180,0),(0,180)]]
            raw.append({"wrist":[str(U),str(V)],"local_ray":[-1,0,0],"principal_legal":legal[0],
                        "alternate_legal":legal[1]})
    return io.seal({"checks":raw})


def stage_dependency(upstream):
    dependency=upstream.get("C02")
    if not dependency:
        return False
    science=dependency["science"]
    return science["stage"]=="C02" and science["status"] in (
        "ACCEPT","PARTIAL") and records.digest(science)==dependency["science_sha256"]


def groups(context,frozen,prior):
    # Read the comparison labels only after the physical-only proof attempts.
    info=(context.kit/"contracts/held_profiles.csv").read_text()
    entries=list(csv.DictReader(csv_io.StringIO(info)))
    source=inventory(frozen)
    old={row["physical_id"]:row for row in prior["rows"]}
    expected={key for key,value in old.items() if value["decision"]=="PARTIAL"}
    subset={entry["physical_id"]:entry for entry in entries}
    required(len(entries)==len(subset) and set(subset)==expected,"held comparison left an orphan physical ID")
    required(Counter(x["lane"] for x in entries)=={"A":20,"B":2,"C":5,"D":12,"E":8,"F":10},
             "held comparison denominator changed")
    for key,item in subset.items():
        _,datum,model=source[key]
        required(datum.get("profile")==item["profile"] and datum["arm"]==item["arm"]
                 and list(map(str,model.half_ranges))==[item["S"],item["W4"],item["W5"]]
                 and old[key]["mixed_scope"]["status"] in (item["prior_guard"],"OPEN"),
                 "held comparison detached from physical inputs")
    return subset


def produce(directory,context,upstream):
    frozen=input_cases(context)
    source=inventory(frozen)
    new={}
    diagnostics={}
    for key,(_,datum,model) in source.items():
        if parameter.scope(model):
            trial=parameter.produce(model)
            if trial is not None:
                new[key]=trial
    # Earlier outcomes are comparison only. Local geometric guards for
    # tightened models are then recorded without a topology promotion.
    before=historical_topology(context,frozen)
    selected=groups(context,frozen,before)
    for key,entry in selected.items():
        if entry["lane"] in ("D","E","F"):
            diagnostics[key]=parameter_experiments.propose(source[key][2])
    records.write(directory/"profiles.json",frozen)
    records.write(directory/"full_turn.json",records.sealed({"packets":new,"near_turn_wrist":outside_wrist_packet()}))
    records.write(directory/"held_guards.json",records.sealed({"packets":diagnostics,
                                                              "matched_stops":parameter_experiments.comparisons()}))
    records.write(directory/"prior_verified.json",before)
    records.write(directory/"scalar_events.json",historical_events(context,frozen))
    rows=assemble(directory,context,upstream)[0]
    records.write(directory/"topology.json",records.sealed({"rows":rows}))
    write_tables(directory,rows,records.read(directory/"scalar_events.json"))


def assemble(directory,context,upstream):
    wanted=input_cases(context)
    stored=records.read(directory/"profiles.json")
    required(stored==wanted,"changed C07 physical roster")
    source=inventory(wanted)
    packet=historical_topology(context,wanted)
    required(packet==records.read(directory/"prior_verified.json"),"prior snapshot omitted or substituted")
    accepted_prerequisite=stage_dependency(upstream)
    old={r["physical_id"]:r for r in packet["rows"]}
    required(set(old)==set(source) and len(packet["rows"])==len(old),"previous component roster changed")
    treatments=groups(context,wanted,packet)
    fresh=records.unseal(records.read(directory/"full_turn.json"))
    required(fresh["near_turn_wrist"]==outside_wrist_packet(),"near-turn representative or exact turn changed")
    required(set(fresh["packets"])<={key for key,item in source.items() if parameter.scope(item[2])},
             "foreign or short wrist in full-turn packet")
    locally=records.unseal(records.read(directory/"held_guards.json"))
    expected_local={key for key,info in treatments.items() if info["lane"] in ("D","E","F")}
    required(locally["packets"].keys()==expected_local
             and parameter_experiments.verify_comparisons(locally["matched_stops"]),
             "incomplete held diagnostics or contradictory matched stop")
    for key,proof in fresh["packets"].items():
        required(parameter_verify.reopen(source[key][2],proof),"full-turn geometric proof did not reopen")
    old_events=historical_events(context,wanted)
    required(records.read(directory/"scalar_events.json")==old_events,"scalar events detached or omitted")
    rows=[]
    for key,(kind,datum,model) in source.items():
        previous_value=old[key]
        lane=treatments.get(key,{}).get("lane")
        count=None
        proof=None
        info=None
        comparison=None
        if lane=="B" and key in fresh["packets"]:
            S,U,V=model.half_ranges
            limits=(S,180,165) if U==180 else (S,165,180)
            counter=admits(profile(model.lengths,limits)).identity
            other=fresh["packets"].get(counter)
            packet_for_key=fresh["packets"][key]
            required(old[counter]["decision"]=="ACCEPT" and old[counter]["upper_component_count"]==2
                     and other is not None and packet_for_key["rule"]==other["rule"]
                     and packet_for_key["enclosures"]==other["enclosures"],
                     "same-shoulder full-turn equality comparison lost")
            comparison=counter
        if previous_value["decision"]=="ACCEPT":
            count=previous_value["upper_component_count"]
            status="ACCEPT"
            reason="reopened continuous range cover and every component witness"
            proof="prior_verified.json"
        elif key in fresh["packets"] and lane in ("A","B","C"):
            count=2
            status="ACCEPT"
            reason=fresh["packets"][key]["rule"]
            proof="full_turn.json"
        elif key in locally["packets"]:
            status="PARTIAL"
            info=parameter_experiments.reopen(model,locally["packets"][key])
            reason=info["first_unsupported"]
            proof="held_guards.json"
        else:
            status="PARTIAL"
            reason="full-turn topology proof absent"
            proof="full_turn.json"
        if status=="ACCEPT" and not accepted_prerequisite:
            status="BLOCKED"
            reason="C02 authenticated scientific disposition missing"
        rows.append({"physical_id":key,"profile":datum.get("profile",datum.get("event")),
                     "arm":datum["arm"],"cohort":kind,"held_lane":lane,
                     "half_ranges":list(map(str,model.half_ranges)),"prior":previous_value["decision"],
                     "decision":status,"proven_count":count if status=="ACCEPT" else None,
                     "conditional_count":count if status=="BLOCKED" else None,"reason":reason,
                     "proof":proof,"local_diagnostic":info,"same_shoulder_comparison":comparison})
    return rows,old_events


def table_rows(rows,events):
    keys=("physical_id","profile","arm","cohort","held_lane","half_ranges","prior","decision",
          "proven_count","conditional_count","reason","proof")
    file=csv_io.StringIO(newline="")
    writer=csv.DictWriter(file,fieldnames=keys,lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({**{k:row[k] for k in keys},"half_ranges":"/".join(row["half_ranges"])})
    topology=file.getvalue()
    keys=("physical_id","arm","event","side","step_deg","S_deg","W4_deg","W5_deg","theorem")
    file=csv_io.StringIO(newline="")
    writer=csv.DictWriter(file,fieldnames=keys,lineterminator="\n",extrasaction="ignore")
    writer.writeheader()
    writer.writerows(events["rows"])
    return topology,file.getvalue()


def write_tables(directory,rows,events):
    for name,table in zip(("topology.csv","scalar_events.csv"),table_rows(rows,events),strict=True):
        (directory/name).write_text(table)


def read(directory,context,upstream):
    rows,events=assemble(directory,context,upstream)
    stored=records.unseal(records.read(directory/"topology.json"))
    required(stored=={"rows":rows},"published topology differs from replayed intervals")
    for name,table in zip(("topology.csv","scalar_events.csv"),table_rows(rows,events),strict=True):
        required((directory/name).read_text()==table,"published C07 table differs from proof data")
    claims=[records.claim("continuous-full-pointing-components",r["decision"],r["reason"],physical=r["physical_id"],
                          proof=(r["proof"],"profiles.json"),detail=r) for r in rows]
    for reported in events["rows"]:
        status="ACCEPT" if stage_dependency(upstream) else "BLOCKED"
        claims.append(records.claim("scalar-stop-event",status,reported["theorem"] if status=="ACCEPT"
            else "C02 authenticated scientific disposition missing",physical=reported["physical_id"],
            proof=("scalar_events.json",),detail={"event":reported["event"],"side":reported["side"]}))
    topology=Counter(r["decision"] for r in rows)
    acquisitions=Counter(r["held_lane"] for r in rows if r["prior"]=="PARTIAL" and r["decision"]=="ACCEPT")
    return records.result("C07",claims,{"topology_profiles":len(rows),"topology":dict(topology),
                          "newly_supported":dict(acquisitions),"scalar_checks":len(events["rows"]),
                          "preserved_unresolved":sum(r["held_lane"] in ("D","E","F") for r in rows)})
