#!/usr/bin/env python3
"""Build and independently reopen representative exact cut receipts."""

import argparse
import json
from copy import deepcopy
from fractions import Fraction as Q
from itertools import product
from pathlib import Path

from uru_02h2 import pilot, pin_parent, read_arm, read_primitive

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import arm02, sections, symbolic


def line(name, graph, p, q, spans, contacts=0, *, budget=None, status="ACCEPT"):
    args = {"start": list(p), "finish": list(q)}
    if budget is not None:
        args["root_budget"] = budget
    return {"id": name, "method": "line", "graph": graph, "args": args, "status": status,
            "spans": spans, "contacts": contacts}


def plane(name, graph, normal, offset, dimension, *, status="ACCEPT"):
    return {"id": name, "method": "plane", "graph": graph,
            "args": {"normal": list(normal), "offset": offset}, "status": status,
            "dimension": dimension}


def inventory():
    rows = [
        line("sphere-diameter", "sphere", (-3,0,0), (3,0,0), 1),
        line("sphere-tangent", "sphere", (-3,2,0), (3,2,0), 0, 1),
        line("shell-diameter", "shell", (-3,0,0), (3,0,0), 2),
        line("clipped-rim", "clipped-sphere", (-6,0,3), (6,0,3), 1),
        {**line("clipped-rim-tangent", "clipped-sphere", (4,-6,3), (4,6,3), 0, 1),
         "expected_owners": ["clip", "sphere"]},
        line("torus-diameter", "ring-torus", (-6,0,0), (6,0,0), 2),
        line("primitive-contact", "point-contact", (-1,0,0), (1,0,0), 0, 1),
        line("empty-control", "empty", (-1,0,0), (1,0,0), 0),
        plane("shell-annulus", "shell", (0,0,1), 0, 2),
        plane("clipped-cap-disk", "clipped-sphere", (0,0,1), 3, 2),
        plane("torus-circle", "ring-torus", (0,0,1), 1, 1),
        plane("torus-meridian", "ring-torus", (0,1,0), 0, 2),
        line("outer-endpoint", "arm", ("13/5",0,0), ("27/10",0,0), 0, 1),
        line("outer-endpoint-reversed", "arm", ("27/10",0,0), ("13/5",0,0), 0, 1),
        line("rear-tangent", "arm", (-1,0,"3/2"), (-1,0,"17/10"), 0, 1),
        line("oblique-closed", "arm", (-1,"1/10","-3/2"), (2,"-1/7","11/10"), None),
        line("zero-budget", "arm", (-1,0,"8/5"), (-1,"3/10","8/5"), 0, budget=0, status="PARTIAL"),
        plane("arm-equator", "arm", (0,0,1), 0, 2),
        plane("arm-shoulder-height", "arm", (0,0,1), "8/5", 2),
        plane("arm-central", "arm", (0,1,0), 0, 2),
        plane("arm-upper-pole", "arm", (0,0,1), "13/5", 0),
        plane("arm-lower-pole", "arm", (0,0,1), "-13/5", 0),
        plane("arm-outside", "arm", (0,0,1), "261/100", None),
        plane("arm-oblique-held", "arm", (1,-2,12), 3, None, status="PARTIAL"),
    ]
    for sz in (-1, 1):
        sign = "p" if sz > 0 else "n"
        z = str(sz*Q(13, 5))
        vertex = {"expected_vertex": f"pole-{sign}"}
        rows.extend([
            {**line(f"arm-pole-x-{sign}", "arm", (-1,0,z), (1,0,z), 0, 1), **vertex},
            {**line(f"arm-pole-y-{sign}", "arm", (0,-1,z), (0,1,z), 0, 1), **vertex},
            {**line(f"arm-pole-axial-{sign}", "arm", (0,0,sz*2), (0,0,sz*3), 1), **vertex},
        ])
    for sy, sz in product((-1, 1), repeat=2):
        signs = f"{'p' if sy > 0 else 'n'}{'p' if sz > 0 else 'n'}"
        z, y = str(sz*Q(8,5)), str(sy*Q(3,10))
        for name, x, spans in (("true-gap", "-99/100", 2), ("connected", "-3068/3125", 1)):
            p, q = (x,0,z), (x,y,z)
            rows.extend([line(f"{name}-{signs}", "arm", p, q, spans),
                         line(f"{name}-{signs}-reverse", "arm", q, p, spans)])
        for reverse in (False, True):
            start, finish = ("3/10", "0") if reverse else ("0", "3/10")
            rows.append({"id": f"exact-circle-tangent-{signs}" + ("-reverse" if reverse else ""),
                         "method": "symbolic", "graph": "arm", "status": "ACCEPT",
                         "args": {"start_y": start, "finish_y": finish, "y_sign": sy, "z_sign": sz}})
    return rows


def check_row(row, packet):
    if packet["status"] != row["status"]:
        raise ValueError(f"unexpected analytical status for {row['id']}: {packet['status']}")
    if row["method"] == "line" and row["spans"] is not None and (
            len(packet["intervals"]), len(packet["contacts"])) != (row["spans"], row["contacts"]):
        raise ValueError(f"lost known section stratum: {row['id']}")
    if row["method"] == "plane" and row["status"] == "ACCEPT" and packet["dimension"] != row["dimension"]:
        raise ValueError(f"plane dimension changed: {row['id']}")
    if row["method"] == "symbolic" and (len(packet["touches"]), len(packet["spans"])) != (1, 1):
        raise ValueError(f"touch should remain in one allowed span: {row['id']}")
    if "expected_owners" in row and not any(
            sorted(event["supports"]) == row["expected_owners"] for event in packet["events"]):
        raise ValueError(f"missing coincident physical owners: {row['id']}")
    if "expected_vertex" in row and not any(
            row["expected_vertex"] in event["graph_vertices"] and event["point"] == "YES"
            for event in packet["events"]):
        raise ValueError(f"missing closed pole vertex: {row['id']}")


def choose(graphs, row):
    fn = {"line": sections.line, "plane": sections.plane, "symbolic": symbolic.circle_tangent}
    return fn[row["method"]](graphs[row["graph"]], **row["args"])


def hostile(graph, examples):
    """Apply one scientific change per resealed mutation."""
    def wrong_curve(g):
        g["faces"][0]["loops"][0][0]["pcurve"] = {"kind": "false-pcurve"}

    def flip(g):
        use = g["faces"][0]["loops"][0][0]
        use["direction"] *= -1

    def wrong_sign(g):
        support = next(s for s in g["supports"] if "z_sign" in s)
        support["z_sign"] *= -1

    def hide_face(g):
        face = deepcopy(g["faces"][0])
        face["id"] = "extra-hidden-face"
        g["faces"].append(face)

    mutations = (
        ("coedge direction", flip), ("pcurve", wrong_curve),
        ("missing shared edge", lambda g: g["edges"].pop()), ("reflected sign", wrong_sign),
        ("removed contact", lambda g: g["strata"].pop()), ("extra face", hide_face),
    )
    result = []
    for label, alter in mutations:
        raw = deepcopy(graph)
        alter(raw)
        candidate = records.unseal(json.loads(records.encoded(records.sealed(raw))))
        try:
            arm02.reopen(candidate, graph["model"]["physical"])
        except ValueError as error:
            result.append({"mutation": label, "status": "REJECTED", "reason": str(error)})
        else:
            raise ValueError(f"mutated boundary reopened: {label}")

    for name, operation, field, value in (
            ("outer-endpoint", sections.reopen, "contacts", []),
            ("arm-upper-pole", sections.reopen, "dimension", 2),
            ("exact-circle-tangent-pp", symbolic.reopen, "touches", [])):
        body = records.unseal(examples[name])
        body[field] = value
        try:
            operation(graph, records.sealed(body))
        except ValueError as error:
            result.append({"mutation": f"{name} {field}", "status": "REJECTED", "reason": str(error)})
        else:
            raise ValueError(f"mutated section reopened: {name}")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--parent-receipt", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--receipt", type=Path)
    args = parser.parse_args()
    parent = pin_parent(args.parent_receipt)
    folder = args.output
    primitive_path = records.member(folder, "results/primitives/graph.json")
    arm_path = records.member(folder, "results/arm/graph.json")
    read_primitive(primitive_path, parent)
    read_arm(arm_path, parent, pilot(args.models))
    graphs = records.unseal(records.read(primitive_path))["graphs"]
    graphs["arm"] = records.unseal(records.read(arm_path))["graph"]
    rows = inventory()
    request_path = folder / "requests" / "cut-controls.json"
    target = folder / "results" / "cut-controls"
    if args.action == "build":
        target.mkdir()
        with request_path.open("xb") as stream:
            stream.write(records.encoded(records.sealed({"requests": rows})))
    elif records.unseal(records.read(request_path)) != {"requests": rows}:
        raise ValueError("detached section control roster")

    examples = {}
    for row in rows:
        key = row["id"]
        path = target / f"{key}.json"
        if args.action == "build":
            packet = choose(graphs, row)
            check_row(row, packet)
            with path.open("xb") as stream:
                stream.write(records.encoded(packet))
        else:
            packet = records.read(path)
            reopen = symbolic.reopen if row["method"] == "symbolic" else sections.reopen
            reopen(graphs[row["graph"]], packet)
            if records.encoded(packet) != records.encoded(choose(graphs, row)):
                raise ValueError(f"detached cut from registered request: {key}")
            check_row(row, packet)
        examples[key] = packet

    result = {
        "requests": len(rows), "accepted": sum(row["status"] == "ACCEPT" for row in examples.values()),
        "partial": [key for key, row in examples.items() if row["status"] == "PARTIAL"],
        "mutations": hostile(graphs["arm"], examples) if args.action == "verify" else [],
    }
    if args.receipt:
        with args.receipt.open("xb") as stream:
            stream.write(records.encoded(result))
    print(records.encoded(result).decode().strip())


if __name__ == "__main__":
    main()
