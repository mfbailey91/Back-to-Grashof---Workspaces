#!/usr/bin/env python3
"""Independently verify actual parent downloads and successor transfer mutations."""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import Pointwise,reopen_point
from grashof_workspace.pointing_families.uru_02f3.evidence import verify_map
from grashof_workspace.pointing_families.uru_02f3.transfers import check_direction,check_study


def data(path):
    return json.loads(path.read_bytes())


def run(release):
    source=release/"evidence/browser-controls"
    cases=[]
    def decision(name, action, expected):
        try:
            readback=action()
            outcome="PASS"
        except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError) as problem:
            readback=str(problem)
            outcome="REJECTED"
        cases.append({"name":name,"observed":outcome,"expected":expected,
                      "pass":outcome==expected,"readback":readback})
    for key in ("R007-192","R009"):
        folder=source/key
        study=data(folder/"cleared.study.json")
        actual=(folder/"checked-point.json").read_bytes()
        direction=data(folder/"checked-direction.json")
        decision(key+"-study",lambda:check_study(study,detached=actual)["sphere"]["strict_status"],"PASS")
        decision(key+"-direction",lambda:check_direction(direction),"PASS")
        for field,mutate in (
            ("physical", lambda d:d["input"]["p"].__setitem__(0,.123)),
            ("receipt", lambda d:d["evidence"].__setitem__("receipt_json","{}")),
            ("effective-identity", lambda d:d["identities"].__setitem__("full_pointing_id","0"*64)),
        ):
            attack=copy.deepcopy(study)
            mutate(attack)
            decision(key+"-"+field,lambda:check_study(attack,detached=actual),"REJECTED")
        probe=copy.deepcopy(direction)
        probe["checked"]={}
        decision(key+"-missing-direction-envelope",lambda:check_direction(probe),"REJECTED")
        if direction["circle"] is not None:
            probe=copy.deepcopy(direction)
            claim=json.loads(probe["checked"]["circle_json"])
            claim["azimuth_degrees"]="193"
            probe["checked"]["circle_json"]=encoded(claim).decode()
            probe["circle"]={**claim,"record_json":probe["checked"]["circle_json"]}
            decision(key+"-wrong-circle-azimuth",lambda:check_direction(probe),"REJECTED")

    original=data(source/"R007-192/checked-direction.json")
    engine=Pointwise()
    row=original["physical"]
    _,q=engine.problem(row,True)
    authentic={"union":json.loads(original["checked"]["map_json"])}
    for branch in ("positive","negative"):
        authentic[branch]=engine.map(row,True,branch,{"cells":768,"depth":7})
    for true_branch,packet in authentic.items():
        def read_map(proof):
            if not verify_map(q,proof):
                raise ValueError("map verification failed on the declared scope")
            return {"status":proof["status"],"missing_ray":proof["certificate"]["missing_ray"],
                    "digest":proof["certificate"]["sha256"]}
        decision("map-"+true_branch,lambda:read_map(packet),"PASS")
        assert packet["status"]==("YES" if true_branch=="union" else "NO")
        for branch in {"positive","negative","union"}-{true_branch}:
            probe=copy.deepcopy(original)
            proof={**packet,"branch":branch}
            probe["checked"]["map_json"]=encoded(proof).decode()
            probe["map"]={**proof,"record_json":probe["checked"]["map_json"]}
            decision(true_branch+"-relabeled-as-"+branch,lambda:check_direction(probe),"REJECTED")

    bank=data(release/"evidence/scenarios/rows/candidates.json")
    item=next(row for row in bank if row["id"]=="R009")
    current=item["record"]
    early=item["initial"]["effective_full"]
    requested=current["heading"]["requested"]
    physical={**early["position"]["authored"],"heading":requested}
    spliced=Pointwise._decorate(current["checked_position"],early,current["heading"]["checked_heading"],requested)
    decision("R009-spliced-older-OPEN",lambda:reopen_point(physical,spliced,binary64=True),"REJECTED")
    return cases


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parent",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    result=run(args.parent)
    status=all(item["pass"] for item in result)
    with args.output.open("x") as out:
        json.dump({"gate":"PASS" if status else "HOLD","rows":result},out,indent=2)
        out.write("\n")
    print(f'{sum(item["pass"] for item in result)}/{len(result)} transfer checks')
    return int(not status)


if __name__=="__main__":
    raise SystemExit(main())
