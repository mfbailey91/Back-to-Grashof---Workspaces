"""Reopen the exact two-circle contract and strict signed-square side probes."""

import argparse
import json
from fractions import Fraction
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading


def replay():
    cases, probes = [], []
    for yaw in (14,15):
        authored = {"abc": [1,1,"1/4"], "p": [1,0,0],
                    "stops": [[-yaw,yaw],None,[80,140],None,None]}
        q = physical_input(authored)
        for azimuth in (0,90):
            result = circle(q, azimuth)
            want = "NO" if yaw == 14 and azimuth == 90 else "YES"
            if not verify_circle(q, azimuth, result) or result["status"] != want:
                raise ValueError("meridian receipt did not reopen")
            cases.append({"authored": authored, "physical_azimuth_degrees": azimuth, "record": result})
        if yaw != 14:
            continue
        for sign in (-1,1):
            for term, want in ((Fraction("99/100"), "YES"), (Fraction("999/1000"), "NO")):
                ray = {"schema":"uru.02f3.signed-squares.v1", "squares":["0", str(sign*term), str(1-term)]}
                answer = heading(q, ray)
                if not verify_heading(q, ray, answer) or answer["strict_status"] != want:
                    raise ValueError("strict side probe did not reopen")
                probes.append({"authored": authored, "exact_ray": ray, "record": answer})
    return {"gate":"PASS", "circles":cases, "strict_side_probes":probes}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    evidence = replay()
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"gate":evidence["gate"], "circles":len(evidence["circles"]),
                      "strict_side_probes":len(evidence["strict_side_probes"])}))
