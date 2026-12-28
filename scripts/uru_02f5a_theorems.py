#!/usr/bin/env python3
"""Generate and independently reopen the physical-only 02F.5A proof experiments."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction as Q
from itertools import product
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from grashof_workspace.pointing_families.uru_02f5.spatial import profile_theorem
from grashof_workspace.pointing_families.uru_02f5.verify import verify_profile
from grashof_workspace.pointing_families.uru_02f5a import axial,boundary,independent,reversal
from grashof_workspace.pointing_families.uru_02f5a.geometry import CENTRAL_BANDS,axial_family,cell_input,seal
from run_uru_02f5_parameter_cells import geometry_bounds


def load(path):
    return json.loads(path.read_bytes())


def unique(rows):
    index={r["id"]:r for r in rows}
    if len(index)!=len(rows):
        raise ValueError("repeated physical record ID")
    return index


def records(path):
    keys=("profiles","tips","cells","extra_cells","boundary_profiles","challenges")
    return {key:unique(load(path/(key+".json"))) for key in keys}


def request(row,target=None,free=False):
    raw={key:value for key,value in row.items() if key!="id"}
    if target is not None:
        raw["p"]=list(target)
    if free:
        raw["stops"]=[value if axis in (0,2) else None for axis,value in enumerate(raw["stops"])]
    return physical_input(raw)


def closed_profile(q):
    return reversal.profile(q) or axial.profile(q) or profile_theorem(q)


def reopen_profile(q,proof):
    schema=proof["schema"]
    check={"uru.02f5a.reversal.v1":independent.verify_reversal,
           "uru.02f5a.finite-axial-profile.v1":independent.verify_axial,
           "uru.02f5.ordered-profile.v1":verify_profile}.get(schema)
    if check is None or not check(q,proof):
        raise ValueError(f"invalid or unsupported profile theorem at {q.identity}")
    return proof["status"]


def corner_input(cell,share,c):
    total=Q(cell["total"])
    return {"abc":[str(share*total),str((1-share)*total),str(c)],"p":[0,0,0],
            "stops":cell["stops"],**({"angles":cell["angles"]} if "angles" in cell else {})}


def corners(cell):
    return [corner_input(cell,share,c) for share,c in product(*[tuple(map(Q,cell[k])) for k in ("share","finger")])]


def cell_packet(cell,profiles=None,finite=None):
    authored=corners(cell)
    q,total,_,_=cell_input(cell)
    family=axial_family(q)
    if not family:
        raise ValueError("unregistered finite parameter-family box")
    if profiles is None:
        finite=axial.cell(cell)
    bounds=geometry_bounds(cell["share"],[str(2*Q(c)/total) for c in cell["finger"]],
                           [str(family.low),str(family.high)],str(family.yaw))
    lo,hi=map(Q,bounds["free_finger_threshold"])
    c_lo,c_hi=(2*Q(x)/total for x in cell["finger"])
    uniform_empty=c_lo>hi
    uniform_free=c_hi<=lo
    outcomes={}
    for condition in ("finite","free"):
        free=condition=="free"
        proofs=[closed_profile(request(row,free=free)) for row in authored] if profiles is None else profiles[condition]
        grades=[reopen_profile(request(row,free=free),record) for row,record in zip(authored,proofs,strict=True)]
        if uniform_empty and "NONEMPTY" in grades:
            raise ValueError("corner contradicts uniform empty cell")
        if ((free and uniform_free) or (not free and finite is not None)) and "EMPTY" in grades:
            raise ValueError("corner contradicts uniform nonempty cell")
        if uniform_empty:
            status,method="EMPTY","inherited-global-shell-or-yaw-exclusion"
        elif not free and finite is not None:
            status,method="NONEMPTY","verified-finite-positive-axial-construction"
        elif free and uniform_free:
            status,method="NONEMPTY","inherited-free-threshold"
        elif {"EMPTY","NONEMPTY"}<=set(grades):
            status,method="MIXED","opposite-verified-mechanisms"
        else:
            status,method="OPEN","unproved-uniformity-and-no-opposite-corner-pair"
        outcomes[condition]={"status":status,"method":method,"grades":grades,"corners":proofs}
    if finite is not None and not independent.verify_axial_cell(cell,finite):
        raise ValueError(f"independent finite axial cell readback failed at {cell['id']}")
    return seal({"schema":"uru.02f5a.cell-evidence.v1","physical_input_sha256":digest(cell),
                 "bounds":bounds,"finite_uniform":finite,"conditions":outcomes})


def boundary_domains(inputs,cells):
    return [name for name,row in inputs.items() if cells[name]["conditions"]["finite"]["status"]=="MIXED"
            and (family:=axial_family(cell_input(row)[0]))
            and (family.low,family.high) in CENTRAL_BANDS
            and Q(1,3)<=Q(row["share"][0])<Q(row["share"][1])<=Q(2,3)]


def finger_cuts(row,physical_controls):
    lo,hi=map(Q,row["finger"])
    authored={lo+(hi-lo)*i/32 for i in range(33)}
    for control in physical_controls.values():
        a,b,c=map(Q,control["abc"])
        if control["stops"]==row["stops"] and a+b==Q(row["total"]) and lo<=c<=hi:
            authored.add(c)
    return list(map(str,sorted(authored)))


def proof_roster(path):
    inputs=records(path)
    profiles={}
    for name,row in inputs["profiles"].items():
        q=request(row,[0,0,0])
        old=profile_theorem(q)
        if not verify_profile(q,old):
            raise ValueError("inherited profile control did not reopen")
        finite=closed_profile(q)
        free=closed_profile(request(row,[0,0,0],free=True))
        profiles[name]={"parent":old,"finite":finite,"free":free}
    changed={name for name,proof in profiles.items() if proof["finite"]["schema"]==reversal.SCHEMA
             and proof["parent"]["status"]=="OPEN"}
    blockers={}
    for name,row in inputs["tips"].items():
        if row["profile"] not in changed:
            continue
        q=request(inputs["profiles"][row["profile"]],row["p"])
        proof=reversal.point(q)
        oriented=heading(q,proof["missing_ray"])
        blockers[name]={"request_id":q.identity,"global":proof,"direct":oriented}
    cells={name:cell_packet(row) for name,row in (inputs["cells"]|inputs["extra_cells"]).items()}
    boundaries={name:[boundary.cut(inputs["cells"][name],c) for c in finger_cuts(inputs["cells"][name],inputs["boundary_profiles"])]
                for name in boundary_domains(inputs["cells"],cells)}
    d_profiles={name:axial.profile(request(row,[0,0,0])) for name,row in inputs["boundary_profiles"].items()}
    controls={}
    for key,row in inputs["challenges"].items():
        q=request(row)
        proof=reversal.point(q)
        controls[key]={"reversal":proof,"direct":heading(q,proof["missing_ray"]) if proof else None}
    return seal({"schema":"uru.02f5a.theorem-campaign.v1","source_physicals":digest(inputs),"profiles":profiles,
                 "antipodal":blockers,"cells":cells,"boundaries":boundaries,"fixed_profiles":d_profiles,
                 "controls":controls})


def _checked_compact(q,record):
    proof=record["global"]
    exact=record["direct"]
    if (record["request_id"]!=q.identity or not independent.verify_reversal(q,proof)
            or not verify_heading(q,proof["missing_ray"],exact) or exact["strict_status"]!="NO"):
        raise ValueError(f"antipodal checker failed at {q.identity}")


def readback(path,evidence):
    inputs=records(path)
    if (evidence["schema"]!="uru.02f5a.theorem-campaign.v1" or evidence["source_physicals"]!=digest(inputs)
            or evidence["sha256"]!=digest({k:v for k,v in evidence.items() if k!="sha256"})):
        raise ValueError("physical-only mathematical evidence inventory changed")
    for source,proof in (("profiles","profiles"),("boundary_profiles","fixed_profiles"),("challenges","controls")):
        if set(inputs[source])!=set(evidence[proof]):
            raise ValueError(f"unexpected {source} evidence roster")
    changes={}
    profiles={}
    for name,row in inputs["profiles"].items():
        item=evidence["profiles"][name]
        q=request(row,[0,0,0])
        if not verify_profile(q,item["parent"]):
            raise ValueError("inherited profile control changed")
        finite=reopen_profile(q,item["finite"])
        free=reopen_profile(request(row,[0,0,0],free=True),item["free"])
        if item["finite"]["schema"]==reversal.SCHEMA and item["parent"]["status"]=="OPEN":
            changes[name]={"before":"OPEN","after":finite,"proof_id":item["finite"]["sha256"]}
        profiles[name]={"finite":finite,"free":free}
    expected={key:request(inputs["profiles"][row["profile"]],row["p"]) for key,row in inputs["tips"].items()
              if row["profile"] in changes}
    if expected.keys()!=evidence["antipodal"].keys():
        raise ValueError("anti-radial inspection inventory differs")
    for key,q in expected.items():
        _checked_compact(q,evidence["antipodal"][key])
    cells={}
    for name,row in (inputs["cells"]|inputs["extra_cells"]).items():
        packet=evidence["cells"][name]
        if packet["finite_uniform"] is not None and not independent.verify_axial_cell(row,packet["finite_uniform"]):
            raise ValueError(f"invalid uniformly finite mechanism set {name}")
        recalculated=cell_packet(row,{key:item["corners"] for key,item in packet["conditions"].items()},
                                 finite=packet["finite_uniform"])
        if recalculated!=packet:
            raise ValueError(f"cell evidence or its result changed at {name}")
        cells[name]={k:v["status"] for k,v in packet["conditions"].items()}
    if set(cells)!=set(evidence["cells"]):
        raise ValueError("parameter evidence omits or adds a cell")
    cut_names=set(boundary_domains(inputs["cells"],evidence["cells"]))
    if cut_names!=set(evidence["boundaries"]):
        raise ValueError("cut inventory omits or adds a MIXED mechanism set")
    cuts={}
    for name,items in evidence["boundaries"].items():
        if [item["finger"] for item in items]!=finger_cuts(inputs["cells"][name],inputs["boundary_profiles"]):
            raise ValueError(f"missing, duplicated or misordered finger cut at {name}")
        if not all(independent.verify_cut(inputs["cells"][name],item) for item in items):
            raise ValueError(f"cut side signs or mirror interval invalid at {name}")
        cuts[name]=len(items)
    fixed={}
    for name,row in inputs["boundary_profiles"].items():
        proof=evidence["fixed_profiles"][name]
        q=request(row,[0,0,0])
        if not independent.verify_axial(q,proof):
            raise ValueError(f"central existence fixture failed at {name}")
        fixed[name]=proof["status"]
    control_votes={}
    for name,row in inputs["challenges"].items():
        item=evidence["controls"][name]
        q=request(row)
        if item["reversal"] is not None:
            _checked_compact(q,{"request_id":q.identity,"global":item["reversal"],"direct":item["direct"]})
        elif item["direct"] is not None:
            raise ValueError("unbound selected ray in theorem evidence")
        control_votes[name]="PROVED_EMPTY" if item["reversal"] else "ABSTAIN"
    return {"gate":"PASS","profile_changes":changes,"profile_theorem_only":{
                k:Counter(row[k] for row in profiles.values()) for k in ("free","finite")},
            "antipodal_tip_readbacks":len(expected),
            "registered_cell_counts":{k:Counter(row[k] for n,row in cells.items() if n in inputs["cells"])
                                      for k in ("free","finite")},
            "additional_cells":{k:cells[k] for k in inputs["extra_cells"]},
            "finite_axial_by_band":Counter(str(inputs["cells"][name]["stops"][2][1]) for name in cells
                                           if name in inputs["cells"] and cells[name]["finite"]=="NONEMPTY"),
            "all_cell_grades":cells,"boundary_cuts":cuts,
            "untraced_mixed":[key for key,row in cells.items() if key in inputs["cells"]
                              and row["finite"]=="MIXED" and key not in cuts],
            "fixed_profiles":fixed,"reversal_controls":control_votes}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_subparsers(dest="mode",required=True)
    solve=modes.add_parser("solve")
    solve.add_argument("--inputs",type=Path,required=True)
    solve.add_argument("--output",type=Path,required=True)
    check=modes.add_parser("verify")
    check.add_argument("--inputs",type=Path,required=True)
    check.add_argument("--evidence",type=Path,required=True)
    check.add_argument("--output",type=Path,required=True)
    cut=modes.add_parser("inspect-cut")
    cut.add_argument("--inputs",type=Path,required=True)
    cut.add_argument("--cell",required=True)
    cut.add_argument("--finger",required=True)
    cut.add_argument("--output",type=Path,required=True)
    grade=modes.add_parser("score")
    grade.add_argument("--review",type=Path,required=True)
    grade.add_argument("--checked",type=Path,required=True)
    grade.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.mode=="solve":
        result=proof_roster(args.inputs)
    elif args.mode=="verify":
        result=readback(args.inputs,load(args.evidence))
    elif args.mode=="inspect-cut":
        row=records(args.inputs)["cells"][args.cell]
        proof=boundary.cut(row,args.finger)
        if not independent.verify_cut(row,proof):
            raise ValueError("the requested cut did not independently reopen")
        result={"gate":"PASS","cell":args.cell,"physical":row,"proof":proof}
    else:
        result=load(args.checked)
        if result["gate"]!="PASS":
            raise ValueError("scoring requires independently verified evidence")
        controls={r["id"]:r["reversal_guard"] for r in load(args.review/"challenge_grades.json") if "reversal_guard" in r}
        boundaries={r["id"]:r["profile"] for r in load(args.review/"boundary_grades.json")}
        cells={r["id"]:r["finite_target"] for r in load(args.review/"cell_keys.json")}
        traced={r["id"] for r in load(args.review/"cell_keys.json") if r["boundary_cut"]}
        if (any(result["reversal_controls"][key]!=expected for key,expected in controls.items())
                or result["fixed_profiles"]!=boundaries or set(result["boundary_cuts"])!=traced
                or any(result["all_cell_grades"][key]["finite"]!=expected for key,expected in cells.items())):
            raise ValueError("checked evidence disagrees with scoring controls")
        result["separate_reference_score"]="PASS"
    with args.output.open("xb") as out:
        out.write(encoded(result))
    print(args.mode,args.output)


if __name__=="__main__":
    main()
