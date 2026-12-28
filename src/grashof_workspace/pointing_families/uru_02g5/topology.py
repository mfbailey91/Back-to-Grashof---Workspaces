"""Reopen and extend the 108 calibrated topology records by physical identity."""
import csv
import json
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction as Q
from io import StringIO
from itertools import product

from ..uru_02f._predicate_math import trig
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5g import disk_cover
from ..uru_02f5g.reader import constants
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g2 import records, topology_math, topology_reader
from ..uru_02g4 import coupled, coupled_bounds
from . import topology_bounds as bounds

SCHEMA = "uru.02g5.coupled-components.v1"
TASK = "full-pointing"
REVISION = "mixed-band-four-components-02g5"
BASELINE_HASH = "ba54754b0dae702c74d24a5db737d7dd57d980f6991f21cc13a77898036ca1f5"
REACH_RAY = [-1, 0, 0]
N = bounds.N
require = topology_reader.require


@dataclass(frozen=True, slots=True)
class Trial:
    arm: str
    stops: tuple
    batch: str

    @property
    def model(self):
        return admits(profile(ARMS[self.arm], self.stops))

    @property
    def label(self):
        return "G-" + self.arm + "-" + "-".join(map(str, self.stops))


def registry():
    pairs = tuple(product((150, 165), repeat=2))
    trials = (
        *(Trial("10", (170, u, v), "T1") for u, v in ((150, 150), (165, 150))),
        *(Trial("10", (160, u, v), "T2") for u, v in pairs),
        Trial("06", (170, 150, 150), "T3"),
        *(Trial("06", (160, u, v), "T4") for u, v in pairs),
        Trial("06", (170, 150, 165), "T4"),
    )
    entries = {trial.model.identity: trial for trial in trials}
    require(len(entries)==len(trials), "duplicate physical ID in coupled profile registry")
    return entries


def wrist_prerequisite(model):
    opened = coupled.open_shoulder(model)
    if model.half_ranges[1:] == (165, 165):
        return {"method": "uniform-separation-165-165", "physical": opened.physical,
                "physical_id": opened.identity}
    return topology_math.full_shoulder(opened)


def verify_prerequisite(model, item, *, second):
    opened = coupled.open_shoulder(model)
    if model.half_ranges[1:] == (165, 165):
        require(model.lengths==ARMS["10"] and item==wrist_prerequisite(model),
                "wrong expanded wrist prerequisite")
        _, M, _, _, yaw, outward = constants(opened)
        a,b,c = opened.lengths
        K = a*a-b*b
        lo,hi = max(yaw.lo-c, outward.lo),M.hi
        cb = trig(15, True)[0]
        threshold = cb.lo**2
        worst = max((K/lo-lo)/(2*b), (hi-K/hi)/(2*b))
        require(threshold>worst and lo>0, "two wrist failures not excluded for 165/165")
        return "uniform-separation-165-165"
    checked = topology_reader.read_wrist(opened, item)
    method = "double-wrist-strip" if second else "uniform-wrist-separation"
    require(checked["method"]==method and checked["attainment"]==second,
            "wrong active wrist prerequisite")
    return method


def separator_requests(trial):
    model = trial.model
    s = Q(5, 4) if trial.arm=="06" else Q(1)
    _,_,c = model.lengths
    cg, sg, fore, normal = coupled_bounds.coordinates(model, N(s))
    dx, dz = -fore*cg+normal*sg, fore*sg+normal*cg
    ticks = 10**9

    def to_tick(value):
        return round((value.lo+value.hi)*ticks/2)

    x = Q(to_tick(-cg.scale(s)+dx.scale(c)), ticks)
    z = Q(to_tick(sg.scale(s)+dz.scale(c)), ticks)
    return tuple(((x, Q(0), sign*z), [to_tick(dx), 0, sign*to_tick(dz)]) for sign in (-1,1))


def witnesses(trial):
    model = trial.model
    disks, rays = [], []
    for label, tip in zip(coupled.BANDS, coupled.witness_tips(trial.arm), strict=True):
        disks.append({"band": label, "tip": list(map(str,tip)), "request": model.key(tip),
                      "disk": disk_cover.propose(model,tip,**topology_math.DISK_POLICY)})
    wider = coupled.open_swivel(model)
    for tip, ray in separator_requests(trial):
        query = model.query(tip)
        rays.append({"tip": list(map(str,tip)), "request": model.key(tip), "ray": ray,
                     "heading": heading(query,ray), "reachable": heading(query,REACH_RAY),
                     "widened": heading(wider.query(tip),ray)})
    return {"disks": disks, "rays": rays}


def read_witnesses(trial, rows, radii):
    model = trial.model
    lo, hi, yaw = radii
    require(set(rows)=={"disks","rays"}, "unexpected mixed witness roster")
    for label, tip, row in zip(coupled.BANDS, coupled.witness_tips(trial.arm), rows["disks"], strict=True):
        require(row["band"]==label and row["tip"]==list(map(str,tip)) and row["request"]==model.key(tip),
                "mixed-band disk depends on another tip")
        x,y,z = tip
        r2 = x*x+y*y+z*z
        require(y==0 and abs(x)>yaw.hi and lo.hi**2<r2<hi.lo**2,
                "component witness misses the admitted radial/yaw interior")
        if label == "positive":
            require(x>0 and z==0, "positive witness misses its signed sheet")
        elif label == "negative-central":
            require(x<0 and z==0, "negative-central witness misses its equator")
        else:
            require(x<0 and abs(z)>coupled.barrier_height(model,r2).hi and
                    (z>0)==(label=="negative-upper"), "signed polar witness misses the failure separator")
        topology_reader.admit_disk(model,tip,row["disk"])
    wider = coupled.open_swivel(model)
    for (tip, ray), row in zip(separator_requests(trial), rows["rays"], strict=True):
        require(row["tip"]==list(map(str,tip)) and row["request"]==model.key(tip) and row["ray"]==ray,
                "detached mixed-band direction")
        r2 = sum(value*value for value in tip)
        require(lo.hi**2<r2<hi.lo**2, "mixed separator control misses the active radius")
        for query, vector, name, grade in ((model.query(tip),ray,"heading","NO"),
                                          (model.query(tip),REACH_RAY,"reachable","YES"),
                                          (wider.query(tip),ray,"widened","YES")):
            proof = row[name]
            require(proof["strict_status"]==grade and verify_heading(query,vector,proof),
                    "strict separator, reach or widened swivel control failed: "+name)
    return {"disks": len(rows["disks"]), "strict_exclusions": len(rows["rays"]),
            "same_tip_reach": len(rows["rays"]), "widened_swivel": len(rows["rays"])}


def floor_controls(model, floor):
    below, above = Q(1267,1000), Q(317,250)
    closed = {"below": str(below), "at": "exact-active-root", "above": str(above),
              "equality": "no-double-wrist-failure-from-strict-radius-upper-bound"}
    require(below<floor.lo<=floor.hi<above, "floor probes do not bracket the active algebraic radius")
    opened = coupled.open_shoulder(model)
    rows = []
    for radius in (below,above):
        tip = (radius, Q(0), Q(0))
        ray = [2419,900,0]
        rows.append({"tip": list(map(str,tip)), "ray": ray,
                     "heading": heading(opened.query(tip),ray),
                     "disk": disk_cover.propose(opened,tip,**topology_math.DISK_POLICY) if radius==above else None})
    return {**closed, "control": rows}


def verify_floor_controls(model, floor, item):
    below, above = Q(1267,1000),Q(317,250)
    require(item["below"]==str(below) and item["above"]==str(above) and below<floor.lo<=floor.hi<above
            and item["at"]=="exact-active-root" and
            item["equality"]=="no-double-wrist-failure-from-strict-radius-upper-bound",
            "wrong strict/contact radius data")
    opened = coupled.open_shoulder(model)
    for radius, grade, row in zip((below,above),("NO","YES"),item["control"],strict=True):
        tip = (radius,Q(0),Q(0))
        require(row["tip"]==list(map(str,tip)) and row["ray"]==[2419,900,0] and row["heading"]["strict_status"]==grade
                and verify_heading(opened.query(tip),row["ray"],row["heading"]),
                "double-wrist radius probe did not independently verify")
        if grade=="YES":
            topology_reader.admit_disk(opened,tip,row["disk"])
        else:
            require(row["disk"] is None,"lower radius has an unsupported full-pointing disk")


def prove(trial):
    model = trial.model
    second = trial.batch=="T3"
    radii_wire = [topology_math.outward(item) for item in bounds.radial_floor(model,second=second)]
    radii = tuple(bounds.I(*map(Q,item)) for item in radii_wire)
    if trial.batch=="T1":
        margins = coupled_bounds.global_checks(model)
        covers = {mode: coupled_bounds.produce_cover(model,mode,box)
                  for mode,box in coupled_bounds.starting_boxes(model).items()}
    else:
        margins, slope = bounds.geometry_guards(model,radii)
        margins = {**margins,"forward_residual_slope": slope}
        covers = {mode: bounds.cover(model,mode,box,radii)
                  for mode,box in bounds.starting_boxes(model,radii).items()}
    require(all(isinstance(wire,str) for wire in covers.values()), f"unresolved mixed cells {covers}")
    return records.sealed({
        "schema": SCHEMA, "physical": model.physical, "physical_id": model.identity,
        "task": TASK, "proof_revision": REVISION, "components": 4, "profile": trial.label,
        "wrist_prerequisite": wrist_prerequisite(model), "radii": radii_wire,
        "contact": "closed-stops-strict-failure-bands", "margins": {key: str(v) for key,v in margins.items()},
        "covers": covers, "witnesses": witnesses(trial),
        "floor_controls": floor_controls(model,radii[0]) if second else None,
    })


def reopen(wire):
    accepted_keys = {
        "schema", "physical", "physical_id", "task", "proof_revision", "components", "profile",
        "wrist_prerequisite", "radii", "contact", "margins", "covers", "witnesses", "floor_controls",
    }
    packet = records.unseal(wire)
    require(set(packet)==accepted_keys, "invalid coupled proof schema")
    trial = registry().get(packet["physical_id"])
    require(trial is not None and trial.batch in {"T1","T2","T3"}, "unregistered promotion scope")
    model = trial.model
    second = trial.batch=="T3"
    require(packet["schema"]==SCHEMA and packet["physical"]==model.physical
            and packet["task"]==TASK and packet["proof_revision"]==REVISION and packet["components"]==4
            and packet["profile"]==trial.label and packet["contact"]=="closed-stops-strict-failure-bands",
            "changed coupled proof identity, contact policy or scope")
    method = verify_prerequisite(model,packet["wrist_prerequisite"],second=second)
    independent_radius = bounds.radial_floor(model,second=second,independent=True)
    require(len(packet["radii"])==3 and all(topology_reader.fits(wire, item)
            for wire,item in zip(packet["radii"],independent_radius,strict=True)), "stale or narrowed radial floor")
    radii = tuple(bounds.I(*map(Q,item)) for item in packet["radii"])
    if second:
        verify_floor_controls(model,radii[0],packet["floor_controls"])
    else:
        require(packet["floor_controls"] is None, "second wrist floor outside its physical scope")
    read = {}
    if trial.batch=="T1":
        margins = coupled_bounds.global_checks(model)
        boxes = coupled_bounds.starting_boxes(model)
        require(set(boxes)==set(packet["covers"]), "incomplete radial cover")
        for mode,box in boxes.items():
            read[mode] = coupled_bounds.reopen_cover(model,mode,box,packet["covers"][mode])
    else:
        margins, slope = bounds.geometry_guards(model,radii,independent=True)
        margins = {**margins,"forward_residual_slope": slope}
        boxes = bounds.starting_boxes(model,radii)
        require(set(boxes)==set(packet["covers"]), "incomplete radial cover")
        for mode,box in boxes.items():
            read[mode] = bounds.reopen_cover(model,mode,box,radii,packet["covers"][mode])
    require(packet["margins"]=={key:str(value) for key,value in margins.items()}, "altered continuous guard")
    return {"profile": trial.label, "physical_id": model.identity, "batch": trial.batch,
            "decision": "ACCEPT", "components": 4, "scope": "whole-calibrated-profile",
            "wrist_prerequisite": method, "radii": packet["radii"],
            "cover": read, "controls": read_witnesses(trial,packet["witnesses"],radii),
            "exact_height_envelope": "OPEN"}


def baseline(previous, integration, prior):
    folder = prior/"topology"
    inherited = coupled.verify(previous,integration,folder)
    require(inherited["counts"]=={"ACCEPT":96,"PARTIAL":12}
            and inherited["components"]=={"2":65,"4":31}, "changed baseline component counts")
    ledger = records.member(folder,"topology.csv")
    require(records.sha(ledger)==BASELINE_HASH,"different frozen 02G.4 topology ledger")
    with ledger.open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    ids = {r["physical_id"] for r in rows}
    entries = registry()
    by_id = {r["physical_id"]:r for r in rows if r["decision"]=="PARTIAL"}
    require(len(ids)==len(rows)==108 and set(by_id)==set(entries), "duplicate or missing physical profile")
    historical = {}
    path = records.member(previous,"stages/D07/bands.jsonl")
    previous_stage = records.unseal(records.read(previous/"stages/D07/stage.json"))
    require(records.sha(path)==previous_stage["files"]["bands.jsonl"],"changed historical hold evidence")
    for line in path.read_text().splitlines():
        receipt = records.unseal(json.loads(line))
        physical_id = receipt["physical_id"]
        if physical_id not in entries:
            continue
        trial = entries[physical_id]
        row = by_id[physical_id]
        require(physical_id not in historical and receipt["lane"]=="coupled" and row["profile"]==trial.label
                and not row["components"], "conflicting or substituted historical held row")
        historical[physical_id] = topology_reader.read_coupled(trial.model,receipt["packet"])
    require(set(historical)==set(entries),"missing prior coupled hold")
    return rows,historical


def results(previous, integration, prior, output):
    from . import topology_holds

    rows, historical = baseline(previous,integration,prior)
    entries = registry()
    accepted, held = {}, {}
    for physical_id,trial in entries.items():
        packet = records.read(output/(physical_id+".json"))
        if trial.batch=="T4":
            held[physical_id] = topology_holds.reopen(trial, packet)
        else:
            accepted[physical_id] = reopen(packet)
    require(set(accepted)|set(held)==set(entries), "not every baseline hold was attempted")
    observed = []
    changes = []
    for row in rows:
        physical_id = row["physical_id"]
        old, improved = row["decision"], physical_id in accepted
        new = "ACCEPT" if improved else old
        if improved:
            row = {**row,"decision": new,"components":"4","basis":"independent-02G5-mixed-band-cover"}
        observed.append(row)
        changes.append({"physical_id":physical_id,"profile":row["profile"],"before":old,"after":new,
                        "components":row["components"],"batch":entries[physical_id].batch if physical_id in entries else ""})

    def to_csv(items):
        text = StringIO(newline="")
        writer = csv.DictWriter(text,fieldnames=list(items[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(items)
        return text.getvalue()

    summary = {"schema": SCHEMA, "scopes": accepted, "holds": held, "baseline_holds": historical,
               "retained_accepted": 96, "counts": dict(Counter(row["decision"] for row in observed)),
               "components": dict(Counter(row["components"] for row in observed if row["decision"]=="ACCEPT"))}
    return summary,to_csv(observed),to_csv(changes)


def produce(previous, integration, prior, output):
    from . import topology_holds

    baseline(previous,integration,prior)
    output.mkdir(parents=True,exist_ok=False)
    for physical_id,trial in registry().items():
        packet = topology_holds.propose(trial) if trial.batch=="T4" else prove(trial)
        records.write(output/(physical_id+".json"),packet)
    summary, rows, changes = results(previous,integration,prior,output)
    records.write(output/"summary.json",records.sealed(summary))
    (output/"topology.csv").write_text(rows)
    (output/"before-after.csv").write_text(changes)
    return summary


def verify(previous, integration, prior, output):
    summary,rows,changes = results(previous,integration,prior,output)
    require(records.unseal(records.read(output/"summary.json"))==summary
            and (output/"topology.csv").read_text()==rows and (output/"before-after.csv").read_text()==changes,
            "changed topology overlay or before/after ledger")
    names = {p.name for p in output.iterdir()}
    require(names=={identity+".json" for identity in registry()} | {"summary.json","topology.csv","before-after.csv"},
            "unexpected topology proof file")
    return summary
