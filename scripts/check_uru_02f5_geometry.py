"""Reopen directed point packets and cross-check measured poses with physical FK."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Request
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.rays import parse_ray
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate, profile_theorem
from grashof_workspace.pointing_families.uru_02f5.verify import verify, verify_profile


AXES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
PAIRED = ((-175, -120), (120, 175))


def row(q, direction):
    result = heading(q, direction)
    if not verify_heading(q, direction, result):
        raise ValueError("direction receipt did not reopen")
    recorded = {"ray":parse_ray(direction)[0], "grade":result["strict_status"]}
    if result["witness"] is None:
        return {**recorded, "all_branch_receipt":result}
    witness = result["witness"]
    physical = fk("A", q.query.lengths, tuple(witness["source"]))
    fk_position = math.dist(physical.position, q.query.target)/q.query.scale
    fk_direction = math.dist(physical.direction, parse_ray(direction)[2])
    if max(fk_position, fk_direction)>1e-10 or not q.profile.admits_literal(tuple(witness["source"])):
        raise ValueError("independent FK and physical membership check failed")
    return {**recorded, "witness":witness, "physical_fk_position":fk_position,
            "physical_fk_direction":fk_direction}


def checked(q, measured=()):
    packet = evaluate(q)
    profile = profile_theorem(q)
    if not verify(q,packet) or not verify_profile(q,profile):
        raise ValueError("analytical certificate did not reopen")
    return {"request":q.as_dict(), "analytic_point":packet, "analytic_profile":profile,
            "measured_rays":[row(q,d) for d in measured]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    stops = ((-13, 13),(-170, 170),PAIRED,(-165, 165),(-165, 165))
    results = {}
    for name,sign in (("P046-PY",""),("P046-NY","-")):
        target = (sign+"934214853/1025000000","913211/16015625",0)
        q = Request.create(("2/3","4/3","1/25"),target,stops=stops)
        results[name] = checked(q,(*AXES,(1,2,3)))
    b01 = Request.create((1,"4/5","1/5"),("7/8",0,0),
                         stops=((-13,13),(-170,170),((-140,-100),(100,140)),(-165,165),(-165,165)))
    missing = evaluate(b01)["missing_ray"]
    results["B01"] = checked(b01,(*AXES,(1,-4,0),missing))
    d04 = Request.create((1,"1/2","1/50"),("21/40",0,0),
                         stops=((-15,15),*stops[1:]))
    results["D04"] = checked(d04,AXES)
    with args.output.open("x") as output:
        json.dump(results,output,indent=2,sort_keys=True)
        output.write("\n")


if __name__=="__main__":
    main()
