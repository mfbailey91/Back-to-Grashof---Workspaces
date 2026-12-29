#!/usr/bin/env python3
"""Build and reopen the axial proof packets and separate finite screw-FK evidence."""

import argparse
from collections import Counter
from math import cos, pi, radians, sin, sqrt
from pathlib import Path

from grashof_workspace.pointing_families.lwr06k import axial
from grashof_workspace.pointing_families.uru_02g2 import records

SWEEP_COUNT = 20_001
SCHEMA = "pointing.06k2.axial-evidence.v1"


def _requests():
    ten = radians(10)
    right = radians(170)
    return (
        ("zero-tool-interior-heading-at-elbow-contact", 0, axial.LOWER, (1, 2, 3), None, 0),
        ("lower-contact", 40, axial.LOWER, (0, 0, 1), None, 0),
        ("upper-contact", 40, axial.UPPER, (0, 0, -1), None, 0),
        ("critical-outward", axial.CRITICAL, axial.AXIAL_CONTACT, (0, 0, 1), None, 170),
        ("critical-inward", axial.CRITICAL, axial.AXIAL_CONTACT, (0, 0, -1), None, -170),
        ("critical-oblique", axial.CRITICAL, axial.AXIAL_CONTACT, (1, 2, -3), None, 0),
        ("below-critical", "C*-1/1000", axial.AXIAL_CONTACT, (0, 0, -1), None, 0),
        ("above-critical", "C*+1/1000", axial.AXIAL_CONTACT, (0, 0, -1), None, 0),
        ("positive-prefix-endpoint", 40, 450, (cos(right), sin(right), 0), 170, 170),
        ("negative-prefix-endpoint", 40, 450, (cos(ten), sin(ten), 0), -170, -170),
        ("alternate-handed-prefix", 40, 450, (cos(ten), sin(ten), 0), 10, -170),
        ("wrong-prefix-axis", 40, 450, (cos(ten), sin(ten), 0), 90, 0),
    )


def _request_id(record):
    identity = {key: record[key] for key in ("physical_id", "heading_ray", "requested_prefix_deg",
                                             "requested_roll_deg")}
    identity.update({key: record["analytic"][key] for key in ("tool_mm", "axis_height_mm")})
    return records.digest(identity)


def _controls():
    rows = []
    for tag, tool, height, direction, prefix, roll in _requests():
        result = axial.axial_witness(tool, height, direction, q1_deg=prefix, q7_deg=roll)
        rows.append({"case":tag, "request_id":_request_id(result), "result":result})
    return {"schema":"pointing.06k2.axial-finite-controls.v1", "rows":rows}


def _sweep():
    counts = Counter()
    peak_tip = peak_direction = 0.
    unresolved = []
    increment = pi*(3-sqrt(5))
    for index in range(SWEEP_COUNT):
        z = 1-2*index/(SWEEP_COUNT-1)
        transverse = sqrt(1-z*z)
        ray = (transverse*cos(increment*index), transverse*sin(increment*index), z)
        result = axial.axial_witness(40, 450, ray)
        counts[result["status"]] += 1
        if result["status"] == "WITNESSED":
            peak_tip = max(peak_tip, result["fk"]["tip_error_mm"])
            peak_direction = max(peak_direction, result["fk"]["direction_error"])
        else:
            unresolved.append({"index":index, "request_id":_request_id(result), "result":result})
    return {"schema":"pointing.06k2.axial-finite-sweep.v1", "physical_id":axial.physical_id(),
            "authority":"Finite numerical pose construction and independent screw FK",
            "tip_mm":[0,0,450], "tool_mm":40, "heading_count":SWEEP_COUNT,
            "heading_roster":"Golden-angle spiral, closed at both poles",
            "counts":dict(counts), "maximum_tip_error_mm":peak_tip,
            "maximum_direction_chord":peak_direction, "unresolved":unresolved}


def build(output):
    output.mkdir(parents=True, exist_ok=False)
    files = {
        "length-proof.json":axial.theorem_packet(),
        "long-tool-proof.json":axial.long_tool_packet(),
        "finite-controls.json":_controls(),
        "finite-sweep.json":_sweep(),
    }
    for name, body in files.items():
        records.write(output/name, records.sealed(body) if "sha256" not in body else body)
    manifest = records.sealed({"schema":SCHEMA, "files":records.inventory(output)})
    records.write(output/"manifest.json", manifest)
    return manifest


def verify(output):
    manifest = records.unseal(records.read(output/"manifest.json"))
    if manifest != {"schema":SCHEMA, "files":records.inventory(output, exclude=("manifest.json",))}:
        raise ValueError("changed axial manifest or local evidence bytes")
    main = axial.reopen_theorem(records.read(output/"length-proof.json"))
    long_tool = axial.reopen_long_tool(records.read(output/"long-tool-proof.json"))
    saved = records.unseal(records.read(output/"finite-controls.json"))
    if saved["schema"] != "pointing.06k2.axial-finite-controls.v1" or len(saved["rows"]) != len(_requests()):
        raise ValueError("wrong finite axial control roster")
    for row, request in zip(saved["rows"], _requests(), strict=True):
        case, tool, height, ray, prefix, roll = request
        reopened = axial.reopen_witness(row["result"], expected_ray=ray)
        if (row["case"] != case or row["request_id"] != _request_id(reopened)
                or reopened["analytic"] != axial.axis_grade(tool, height)
                or reopened["requested_prefix_deg"] != prefix or reopened["requested_roll_deg"] != roll):
            raise ValueError("changed finite axial request identity")
    sweep = records.unseal(records.read(output/"finite-sweep.json"))
    if sweep != _sweep():
        raise ValueError("separate-process numerical sweep changed")
    return {"schema":"pointing.06k2.axial-evidence-readback.v1", "analytical":main,
            "supplemental_long_tool":long_tool, "finite_controls":{
                "counts":dict(Counter(row["result"]["status"] for row in saved["rows"])),
                "requests":len(saved["rows"]),
            },
            "finite_sweep":{"counts":sweep["counts"], "requests":sweep["heading_count"],
                            "maximum_tip_error_mm":sweep["maximum_tip_error_mm"],
                            "maximum_direction_chord":sweep["maximum_direction_chord"]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = build(args.output) if args.action == "build" else verify(args.output)
    print(records.encoded(report).decode(), end="")


if __name__ == "__main__":
    main()
