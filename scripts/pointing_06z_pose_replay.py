#!/usr/bin/env python3
"""Replay bounded full-pose IK on selected sealed 06Z pilot bins."""

import argparse
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path
from time import perf_counter

import numpy as np

from grashof_workspace.pointing_families.lwr06k import benchmark06z as bench
from grashof_workspace.pointing_families.lwr06k import model, pose_ik, screws
from grashof_workspace.pointing_families.uru_02g2 import records

METHODS = ("direction-circle-plus-roll", "independent-pose-reference")
CODES = {"NO":0,"YES":1,"OPEN":2}
KINDS = {
    "reference-open":("YES","OPEN"), "reduction-open":("OPEN","YES"),
    "reference-contradiction":("YES","NO"), "reduction-contradiction":("NO","YES"),
    "matching-witness":("YES","YES"), "matching-exclusion":("NO","NO"),
}
SCHEMA = "pointing.06z.full-pose-discordance-selection.v1"
BANK_SEED = 60_620_097
BANK_SIZE = 128
MAX_EVALS = 80


def select(cases, grades):
    """Take the first frozen bin per ordered grade pair, tool, task and stratum."""
    selected = {}
    population = Counter()
    for case_index, (case, values) in enumerate(zip(cases,grades,strict=True)):
        group = (case["tool"],case["task"],case["voxel"]["stratum"])
        for kind, (a,b) in KINDS.items():
            matching = (values[0] == CODES[a]) & (values[1] == CODES[b])
            key = (kind,*group)
            count = int(np.count_nonzero(matching))
            if not count:
                continue
            population[key] += count
            if key not in selected:
                d,r = map(int,np.argwhere(matching)[0])
                selected[key] = {"kind":kind,"case_index":case_index,"case_id":case["case_id"],
                                 "tool_mm":group[0],"task":group[1],"stratum":group[2],
                                 "heading_index":d,"roll_index":r,"parent_grades":[a,b]}
    return [{"population":population[key],**selected[key]} for key in sorted(selected)]


def _selection(pilot):
    requests = records.read(pilot/"requests.json")
    science = records.unseal(records.read(pilot/"science.json"))
    tensor_sha = records.sha(pilot/"tensor.npz")
    if (requests != bench.roster() or science["physical_id"] != model.physical_id() or
            science["stage"] != "06Z" or science["schema"] != "pointing.06z.paired-pilot.v1" or
            science["requests_sha256"] != requests["sha256"] or science["tensor_sha256"] != tensor_sha or
            science["methods"] != list(METHODS) or science["grade_codes"] != CODES):
        raise ValueError("full-pose replay requires the sealed 06Z pilot identity")
    cases = science["cases"]
    frozen_cases = []
    for tool in bench.OFFSETS_MM:
        for task in bench.REPLICATES:
            for voxel in requests["tools"][str(tool)]["grid"]+requests["auxiliary_centers"]:
                row = {"tool":tool,"task":task,"voxel":voxel}
                key = {"physical_id":model.physical_id(),"tool_mm":tool,"task":task,"voxel":voxel}
                frozen_cases.append({**row,"case_id":records.digest(key)})
    if cases != frozen_cases:
        raise ValueError("full-pose replay voxel order changed")
    with np.load(pilot/"tensor.npz",allow_pickle=False) as tensor:
        grades = tensor["grade"]
    if (grades.shape != (len(cases),len(METHODS),len(requests["inward_exact_unit_directions"]),
                         len(requests["roll_deg"])) or not np.isin(grades,tuple(CODES.values())).all()):
        raise ValueError("full-pose replay pilot grades changed")
    rows = []
    for item in select(cases,grades):
        center = cases[item["case_index"]]["voxel"]["center_mm"]
        ray_source = requests["inward_exact_unit_directions"][item["heading_index"]]
        ray = tuple(map(Q,ray_source))
        point = bench.surface_tip(center,ray,item["task"])
        roll = requests["roll_deg"][item["roll_index"]]
        rotation = bench.pose_frames(ray,(roll,))[0]
        physical = {"physical_id":model.physical_id(), "tool_mm":item["tool_mm"],"case_id":item["case_id"],
                    "tip_mm":list(map(str,point)),"heading_ray":ray_source,"roll_deg":roll}
        rows.append({**item,**physical,"rotation":rotation.tolist(),"request_id":records.digest(physical)})
    return {"schema":SCHEMA,"scientific_scope":"registered sample bins selected after pilot seal",
            "sampling_rule":"first frozen case, heading and roll per ordered grade pair, tool, task and stratum",
            "input_sha256":{name:records.sha(pilot/name) for name in ("requests.json","science.json","tensor.npz")},
            "rows":rows}


def _registered(selection):
    banks = {tool:pose_ik.forward_seed_bank(tool,BANK_SEED,BANK_SIZE) for tool in bench.OFFSETS_MM}
    for row in selection["rows"]:
        tip = tuple(map(float,map(Q,row["tip_mm"])))
        frame,tool = row["rotation"],row["tool_mm"]
        starts = pose_ik.registered_starts(row["request_id"],tip,frame,tool,banks[tool])
        yield row["request_id"],tip,frame,tool,starts


def _geometry_controls():
    q = (42,-35,78,81,-31,69,-127)
    contact = (170,-120,130,119,160,90,-170)
    target = screws.forward(q,tool_mm=143)
    at_contact = screws.forward(contact,tool_mm=40)
    return (
        ("nonzero-roll-surface-frame",target.tip,target.rotation,143,(
            pose_ik.Start("SOURCE_GEOMETRY_CONTROL","still-wrong-roll",(*q[:6],-70)),
            pose_ik.Start("SOURCE_GEOMETRY_CONTROL","perturbed-joints",(40,-32,75,82,-33,66,-120)),
        )),
        ("three-closed-stops",at_contact.tip,at_contact.rotation,40,(
            pose_ik.Start("SOURCE_GEOMETRY_CONTROL","literal-source-endpoints",contact),
        )),
        ("outside-link-sum",np.array((0,0,sum(model.LENGTHS_MM)+119)),np.eye(3),118,(
            pose_ik.Start("SOURCE_GEOMETRY_CONTROL","zero", (0.,)*7),
        )),
    )


def _results(registrations):
    return {key:pose_ik.full_pose_ik(tip,frame,tool,starts,max_nfev=MAX_EVALS)
            for key,tip,frame,tool,starts in registrations}


def _summary(selection, evidence, controls):
    kinds = Counter((row["kind"],evidence[row["request_id"]]["status"]) for row in selection["rows"])
    conflicts = [row["request_id"] for row in selection["rows"]
                 if "NO" in row["parent_grades"] and evidence[row["request_id"]]["status"] == "WITNESSED"]
    return {"selected":len(selection["rows"]), "witnesses_against_parent_exclusion":conflicts,
            "parents":{kind:sum(row["population"] for row in selection["rows"] if row["kind"] == kind)
                       for kind in KINDS},
            "replay":[{"kind":k,"status":s,"selected":v} for (k,s),v in sorted(kinds.items())],
            "source_geometry_controls":{key:result["status"] for key,result in controls.items()},
            "registered_attempts":sum(len(item["attempts"]) for item in evidence.values())}


def build(pilot, output):
    selection = _selection(pilot)
    output.mkdir(parents=True,exist_ok=False)
    records.write(output/"selection.json",records.sealed(selection))
    started = perf_counter()
    evidence = _results(_registered(selection))
    controls = _results(_geometry_controls())
    records.write(output/"attempts.json",records.sealed(evidence))
    records.write(output/"source-controls.json",records.sealed(controls))
    records.write(output/"timing.json",{"wall_s":perf_counter()-started})
    receipt = {"schema":"pointing.06z.full-pose-replay.v1", "files":records.inventory(output),
               "search_design":{"bank_seed":BANK_SEED,"bank_size":BANK_SIZE,"max_nfev":MAX_EVALS},
               "summary":_summary(selection,evidence,controls)}
    records.write(output/"receipt.json",records.sealed(receipt))
    return receipt


def _reopen_rows(results, registrations):
    registered = list(registrations)
    if set(results) != {key for key,*_ in registered}:
        raise ValueError("incomplete full-pose numerical attempt results")
    for key,tip,frame,tool,starts in registered:
        result = results[key]
        pose_ik.reopen_pose_ik(result,tip,frame,tool,starts)
        if result != pose_ik.full_pose_ik(tip,frame,tool,starts,max_nfev=MAX_EVALS):
            raise ValueError("full-pose search changed on cold replay")


def verify(pilot, output):
    receipt = records.unseal(records.read(output/"receipt.json"))
    if (receipt["schema"] != "pointing.06z.full-pose-replay.v1" or
            receipt["files"] != records.inventory(output,exclude=("receipt.json",)) or
            receipt["search_design"] != {"bank_seed":BANK_SEED,"bank_size":BANK_SIZE,"max_nfev":MAX_EVALS}):
        raise ValueError("full-pose replay receipt changed")
    selection = records.unseal(records.read(output/"selection.json"))
    if selection != _selection(pilot):
        raise ValueError("the registered discordance selection changed")
    evidence = records.unseal(records.read(output/"attempts.json"))
    controls = records.unseal(records.read(output/"source-controls.json"))
    _reopen_rows(evidence,_registered(selection))
    _reopen_rows(controls,_geometry_controls())
    compiled = _summary(selection,evidence,controls)
    if compiled != receipt["summary"]:
        raise ValueError("full-pose numerical summary changed")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("build","verify"))
    parser.add_argument("--pilot",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    report = build(args.pilot,args.output) if args.action == "build" else verify(args.pilot,args.output)
    print(records.encoded(report).decode(),end="")


if __name__ == "__main__":
    main()
