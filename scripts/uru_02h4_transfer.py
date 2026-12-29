#!/usr/bin/env python3
"""Build or independently reopen the three calibrated Typical90 analytical graphs."""

import argparse
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path

from uru_02h2 import reopen_trims

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import (
    arm02,
    arm_support,
    coverage,
    inspection,
    sections,
)

STAGE = "02H.4"
ARM02 = "02-typical90"
ARM02_FILE = "d78fd07f8fe6c12ca85576448ce0d84a2c1e9c79c8ba229fc7e67dc6eb8c7c74"


def cards(model_path):
    models = records.read(model_path)
    for case in arm_support.CASES:
        author = models[case]
        physical = make_profile(author["ordered_lengths"], author["literal_stops_deg"])
        if (physical_id(physical) != author["physical_id"] or arm_support.physical_case(physical) != case):
            raise ValueError("a physical request differs from its registered Typical90 mechanism")
        yield case, physical


def envelope(physical):
    return records.sealed({"stage":STAGE, "phase":"arm", "parent":ARM02_FILE, "physical":physical,
                           "graph":arm02.build(physical), "coverage":coverage.certify_transfer(physical)})


def source_graph(path, archived):
    packet = records.read(path)
    body = records.unseal(packet)
    if archived and records.sha(path) != ARM02_FILE:
        raise ValueError("the historical Arm 02 graph differs from its immutable admitted envelope")
    return packet, body


def build(graph_directory, old, models):
    graph_directory.mkdir()
    for case, physical in cards(models):
        with (graph_directory/(case+".json")).open("xb") as f:
            if case == ARM02:
                source_graph(old, True)
                f.write(old.read_bytes())
            else:
                f.write(records.encoded(envelope(physical)))


def analytical_sections(graph, lengths):
    a, b, c = lengths
    outer = a+b-c
    delta = sum(lengths)/300
    line_requests, plane_requests = [], []
    for sign in (-1, 1):
        for direction in ((1,0), (0,1)):
            start = (-direction[0], -direction[1], sign*outer)
            finish = (direction[0], direction[1], sign*outer)
            packet = sections.line(graph, start, finish)
            reread = records.unseal(sections.reopen(graph, packet))
            event, = (reread["events"][i] for i in reread["contacts"])
            if (reread["status"] != "ACCEPT" or reread["intervals"] or event["parameter"] != ["1/2", "1/2"]
                    or set(event["graph_vertices"]) != {"pole-p" if sign > 0 else "pole-n"}
                    or not len(event["supports"]) == 4):
                raise ValueError("the signed outer-pole section lost its exact contact")
            line_requests.append(packet)
        for normal, offset, dimension in (((0,0,1), sign*outer, 0),
                                           ((0,0,1), sign*(outer-delta), 2)):
            packet = sections.plane(graph, normal, offset)
            reread = records.unseal(sections.reopen(graph, packet))
            if (reread["status"], reread["dimension"]) != ("ACCEPT", dimension):
                raise ValueError("signed pole or nearby cap plane lost its dimension")
            plane_requests.append(packet)
    central = sections.plane(graph, (0, 1, 0), 0)
    if records.unseal(sections.reopen(graph, central))["dimension"] != 2:
        raise ValueError("central exact meridian must have a positive-area component")
    oblique = sections.plane(graph, (1, 1, 1), outer/4)
    if records.unseal(sections.reopen(graph, oblique))["status"] != "PARTIAL":
        raise ValueError("an oblique loop certificate cannot be supplied by direct carriers alone")
    return {"signed_pole_lines":line_requests, "signed_cap_planes":plane_requests,
            "central_plane":central, "oblique_arrangement":oblique}


def mutations(graph, physical):
    actions = {
        "flip_directed_use": lambda g: g["faces"][0]["loops"][0][0].update(direction=0),
        "replace_parameter_curve": lambda g: g["faces"][0]["loops"][0][0].update(pcurve={}),
        "remove_edge": lambda g: g["edges"].pop(),
        "change_reflected_sign": lambda g: next(f for f in g["supports"] if "z_sign" in f).update(z_sign=0),
        "remove_contact": lambda g: g["strata"].pop(),
        "add_extraneous_face": lambda g: g["faces"].append(deepcopy(g["faces"][0])),
    }
    result = {}
    for name, change in actions.items():
        hostile = deepcopy(graph)
        change(hostile)
        resealed = records.unseal(records.sealed({"candidate":hostile}))["candidate"]
        try:
            arm02.reopen(resealed, physical)
        except ValueError as error:
            result[name] = {"status":"REJECT", "error":str(error)}
        else:
            raise ValueError(f"accepted an invalid analytical graph mutation: {name}")
    for name, field, transform in (("changed_joint_stop", "stops_deg", lambda v: v[1].__setitem__(0, -179)),
                                    ("changed_units_scale", "abc", lambda v: v.__setitem__(0, "211/100"))):
        unbound = deepcopy(physical)
        transform(unbound[field])
        try:
            coverage.certify_transfer(unbound)
        except ValueError as error:
            result[name] = {"status":"REJECT", "error":str(error)}
        else:
            raise ValueError(f"accepted a physical mutation: {name}")
    return result


def readback(graph_directory, models):
    roster = {}
    for case, physical in cards(models):
        path = records.member(graph_directory, case+".json")
        packet, body = source_graph(path, case == ARM02)
        if (body["phase"] != "arm" or body["physical"] != physical
                or (case != ARM02 and (body["stage"], body["parent"]) != (STAGE, ARM02_FILE))):
            raise ValueError("transfer file does not bind the named physical input and predecessor")
        graph = body["graph"]
        checked = arm02.reopen(graph, physical)
        if records.encoded(body["coverage"]) != records.encoded(coverage.certify_transfer(physical)):
            raise ValueError("the transfer coverage ledger differs from independent rederivation")
        roster[case] = {"physical_id":physical_id(physical), "file_sha256":records.sha(path),
                        "envelope_sha256":packet["sha256"], "checks":checked,
                        "trim_evaluations":reopen_trims(graph),
                        "physical_side_probes":inspection.exposure_controls(physical),
                        "sections":analytical_sections(graph, tuple(map(Q, physical["abc"]))),
                        "mutations":mutations(graph, physical)}
    return {"schema":"uru.02h4.analytical-transfer.v1", "stage":STAGE, "records":roster}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--graph-directory", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    if args.action == "build":
        if args.archive is None:
            parser.error("--archive is required to recover Arm 02 in a fresh graph directory")
        build(args.graph_directory, args.archive, args.models)
        return
    result = readback(args.graph_directory, args.models)
    if args.receipt:
        with args.receipt.open("xb") as f:
            f.write(records.encoded(records.sealed(result)))
    summary = {case: {"status":row["checks"]["status"], "faces":row["checks"]["incidence"]["counts"]["faces"],
                      "file_sha256":row["file_sha256"], "sections":sum(
                           len(items) if isinstance(items, list) else 1 for items in row["sections"].values()),
                      "rejected_mutations":len(row["mutations"])}
               for case, row in result["records"].items()}
    print(records.encoded(summary).decode().strip())


if __name__ == "__main__":
    main()
