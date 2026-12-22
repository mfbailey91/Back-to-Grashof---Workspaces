#!/usr/bin/env python3
"""Generate and cold-reopen the fixed-tip C1–C2 controls."""
from __future__ import annotations

import argparse
from dataclasses import asdict
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy, full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f3.nominal import RAY_SCHEMA
from grashof_workspace.pointing_families.uru_02f4 import spatial

from check_uru_02f3a_scenarios import roster


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    with path.open("xb") as stream:
        stream.write(encoded(value))


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def register(args):
    args.out.mkdir()
    physical,expected = [],{}

    def bank(id_,x,a,want,*,y=0,z=0,branch=None,cube=None,transition=False,rays=(),shoulder=170):
        row = {"id":id_,"request":{"abc":[1,1,"1/4"],"p":[str(x),str(y),str(z)],
               "stops":[[str(-a),str(a)],[-shoulder,shoulder],[[-140,-100],[100,140]],[-165,165],[-165,165]]},
               "headings":[ray for ray,_ in rays],"cover":branch,"half_width":cube,"transition":transition}
        physical.append(row)
        expected[id_] = {"spatial":want,"cover":want if branch else None,
                         "headings":[grade for _,grade in rays],"has_cube":cube is not None,
                         "has_transition":transition,"has_profile":shoulder==170}

    plus_x = ([1,0,0],"YES")
    tangent = {"schema":RAY_SCHEMA,"rational":["5/19","0","0"],
               "radical":["0","-4/19","0"],"radicand":"21"}
    bank("axial-095",Q(19,20),15,"NO",rays=(plus_x,(tangent,"NO")))
    bank("axial-100",1,15,"YES",branch=(384,5),rays=(plus_x,))
    bank("axial-105",Q(21,20),15,"NO",rays=(plus_x,([-1,0,0],"NO")))
    bank("axial-minus-100",-1,15,"YES",branch=(384,5))
    bank("narrow-shoulder",-1,15,"OPEN",shoulder=90,rays=(([1,0,0],"NO"),))
    bank("14-unit-pin",1,14,"NO",rays=(plus_x,))
    within = (([1,0,0],"YES"),([-1,0,0],"YES"),([0,1,0],"YES"),([0,-1,0],"YES"),
              ([0,0,1],"YES"),([0,0,-1],"YES"))
    bank("14-surviving-cube",Q(517,500),14,"YES",cube="1/10000",transition=True,rays=within)
    bank("14-positive-cube-corner",Q(10341,10000),14,"YES",y=Q(1,10000),z=Q(1,10000),rays=within)
    bank("14-negative-cube-corner",-Q(10341,10000),14,"YES",y=-Q(1,10000),z=-Q(1,10000),rays=within)
    bank("13-global-exclusion",1,13,"NO",rays=(plus_x,))
    for s in (-1,1):
        bank(f"off-axis-{s}-inside",s,15,"YES",y=s*Q(1,200),z=Q(1,8),branch=(384,5))
        bank(f"off-axis-{s}-outside",s,15,"NO",y=s*Q(1,80),z=Q(1,8),branch=(768,7))
    for name,point,low,high in [
        ("global",Q("1.0355752"),Q("13.969876"),Q("13.969877")),
        ("unit",1,Q("14.477512"),Q("14.477513")),
    ]:
        bank(f"{name}-threshold-below",point,low,"NO")
        bank(f"{name}-threshold-above",point,high,"YES")
    # Axial checkpoints straddle both radial/yaw endpoints. Fractions from the
    # authored lattice remain unchanged in the candidates.
    for i in range(94,107):
        bank(f"axial-sweep-{i:03d}",Q(i,100),15,"YES" if 97<=i<=103 else "NO")
    write(args.out/"physical.json",physical)
    write(args.out/"expected.json",expected)


def solve(args):
    args.out.mkdir()
    answers = []
    for row in roster(read(args.physical),31).values():
        q = physical_input(row["request"])
        cover = row["cover"]
        policy = (FullPolicy(*cover,use_family=False,use_obstructions=False,use_probes=False,auto_refine=False)
                  if cover else None)
        answers.append({"id":row["id"],"case":row,"spatial":spatial.evaluate(q),
                        "cover":full_pointing(q,policy) if policy else None,
                        "headings":[heading(q,ray) for ray in row["headings"]],
                        "cube":spatial.cube(q,row["half_width"]) if row["half_width"] else None,
                        "transition":spatial.transitions(q) if row["transition"] else None,
                        "profile":spatial.profile_theorem(q)})
    candidates = args.out/"candidates.json"
    write(candidates,answers)
    write(args.out/"seal.json",{"physical_sha256":sha(args.physical),"candidate_sha256":sha(candidates),
                               "rows":len(answers)})


def reopen(q,row,answer):
    if encoded(row) != encoded(answer["case"]):
        raise ValueError("spatial candidate substituted its physical inputs or proof policy")
    if set(answer) != {"id","case","spatial","cover","headings","cube","transition","profile"}:
        raise ValueError("unexpected spatial evidence fields")
    spatial_record,cover = answer["spatial"],answer["cover"]
    if (cover is not None) != (row["cover"] is not None):
        raise ValueError("omitted or unexpected independent cover packet")
    if not spatial.verify(q,spatial_record):
        raise ValueError("spatial record did not reopen")
    if cover is not None:
        required = FullPolicy(*row["cover"],use_family=False,use_obstructions=False,
                              use_probes=False,auto_refine=False)
        if not verify_full(q,cover) or cover["policy"] != asdict(required):
            raise ValueError("independent cover packet did not reopen")
    headings = []
    for ray,record in zip(row["headings"],answer["headings"],strict=True):
        if not verify_heading(q,ray,record) or record["strict_status"]=="YES" and record["witness"] is None:
            raise ValueError("heading and independent pose check did not reopen")
        headings.append(record["strict_status"])
    cube, transition = answer["cube"],answer["transition"]
    if (cube is not None) != (row["half_width"] is not None):
        raise ValueError("omitted or unexpected cube packet")
    if cube is not None and (not spatial.verify_cube(q,cube) or cube["half_width"]!=row["half_width"]):
        raise ValueError("closed cube receipt did not reopen")
    if (transition is not None) != row["transition"]:
        raise ValueError("omitted or unexpected transition packet")
    if transition is not None and not spatial.verify_transitions(q,transition):
        raise ValueError("symbolic transition receipt did not reopen")
    profile = answer["profile"]
    if profile is not None and not spatial.verify_profile_theorem(q,profile):
        raise ValueError("whole-profile domain receipt did not reopen")
    return {"spatial":spatial_record["status"],"cover":cover["status"] if cover else None,
            "headings":headings,"has_cube":cube is not None,"has_transition":transition is not None,
            "has_profile":profile is not None}


def score(args):
    rows = roster(read(args.physical),31)
    source = args.candidates/"candidates.json"
    answers, expected = roster(read(source),31),read(args.expected)
    if rows.keys() != answers.keys() or rows.keys() != expected.keys():
        raise ValueError("spatial input, receipt and grading rosters do not form a one-to-one join")
    if read(args.candidates/"seal.json")!={"physical_sha256":sha(args.physical),"candidate_sha256":sha(source),
                                         "rows":len(rows)}:
        raise ValueError("fixed-tip controls differ from the sealed candidates")
    failures, evidence = [],[]
    for id_,row in rows.items():
        answer=answers[id_]
        try:
            measured = reopen(physical_input(row["request"]),row,answer)
            if measured!=expected[id_]:
                failures.append(id_)
            evidence.append({"id":id_,"measured":measured,"expected":expected[id_]})
        except (ArithmeticError,KeyError,TypeError,ValueError) as error:
            failures.append(id_)
            evidence.append({"id":id_,"error":str(error)})
    write(args.out,{"gate":"HELD" if failures else "PASS","cases":len(rows),"failures":failures,
                    "results":evidence})
    return int(bool(failures))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation",required=True)
    fields = {"register":("out",),"solve":("physical","out"),"score":("physical","expected","candidates","out")}
    for name,keys in fields.items():
        command = sub.add_parser(name)
        for key in keys:
            command.add_argument("--"+key,type=Path,required=True)
    args = parser.parse_args()
    raise SystemExit({"register":register,"solve":solve,"score":score}[args.operation](args))


if __name__=="__main__":
    main()
