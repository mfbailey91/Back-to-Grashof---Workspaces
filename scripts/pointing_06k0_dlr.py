#!/usr/bin/env python3
"""Preserve and reproduce the two source readings of the distinct DLR/Justin arm."""

import argparse
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.uru_02g2 import records

TUM = "https://mediatum.ub.tum.de/doc/1004822/1004822.pdf"
DLR = "https://www.dlr.de/en/rm/research/robotic-systems/arms/lwr-iii"
ARCHIVED = {
    "zacharias-tum.pdf": "43dbd9334f6e321680a9a9ccb86a6893234861e1881c925b7947f682fc1417ee",
    "appendix-139.png": "2050757f2f517d77d42e734f3351f4ec4605f1841ce726f4b96d58f337125eaf",
    "appendix-140.png": "e356f1686e6966d3bbb6d8d2e97868671fa24757fe5a089ed8b315ab5b5b7bbe",
    "appendix-141.png": "a3ddd5d9c0a5be666419b822e40c7995c5b2650ced430ddbbd2cb37fc7a5840b",
    "appendix-143.png": "12fda2ec89b786185102288dfd96ceba0c6984db8daa5688542ccfc87b21bf8f",
    "dlr-lwr-iii.html": "e64dd3b9be23e2016f633a799c2f0683aac8f1882a875f502e3ad8977509d612",
}
SCHEMA = "pointing.06k0.dlr-source-comparison.v1"
AXIAL = (0, 0, 400, 0, 390, 0, 0)
COMMON = ((-170,170), (-120,120), (-170,170), (-120,120), (-170,170))
RX_QUARTER = np.asarray(((1,0,0), (0,0,-1), (0,1,0)), dtype=np.int64)
RZ_QUARTER = np.asarray(((0,-1,0), (1,0,0), (0,0,1)), dtype=np.int64)
Z = np.asarray((0,0,1), dtype=np.int64)


def archive_manifest(folder):
    for name, digest in ARCHIVED.items():
        if records.sha(records.member(folder, name)) != digest:
            raise ValueError(f"changed 06K.0 primary reference: {name}")
    return {"files":ARCHIVED, "primary_sources":{
        "TUM":{"url":TUM, "pages":{"139":"Craig convention", "140":"Tables B.1 and B.2",
                                  "141":"Figures B.1 and B.2", "143":"Equations B.4 and B.5"},
               "render":"pdftoppm -r 155 with the named PDF page number"},
        "DLR":{"url":DLR, "scope":"platform variants, including two wrist arrangements"},
    }}


def _identity(card):
    return records.digest({key:card[key] for key in ("joints","tcp","base_frame","pointing_axis")})


def _card(name, alpha, theta, stops, tcp, admission):
    def link(twist, displacement, fixed, length=0):
        return {"alpha_deg":twist, "a_mm":length, "d_mm":displacement, "theta_deg":fixed}

    joints = [{**link(a, d, t), "index":j, "source_row":j-1, "closed_limits_deg":list(travel)}
              for j, (a, d, t, travel) in enumerate(zip(alpha, AXIAL, theta, stops, strict=True), 1)]
    record = {"name":name, "joints":joints, "tcp":link(*tcp),
              "base_frame":"shoulder XYZ", "pointing_axis":"TCP +Z", "admission":admission}
    return {**record, "physical_id":_identity(record)}


def interpretations():
    """Retain the dimensional table reading and the explicit terminal-axis alternative."""
    theta = (0, 0, -90, 0, 180, 90, 90)
    alpha = (0, 90, -90, 90, -90, 90, -90)
    stops = (*COMMON, (-45,80), (-45,135))
    tcp = (-90, 118, -180)
    return (
        _card("DLR-B1-B4-dimension-corrected-printed-sign", alpha, theta, stops, tcp, "HOLD"),
        _card("DLR-B1-B4-Figure-B1-terminal-frame", (*alpha[:-1],90), (*theta[:-1],-90), stops, tcp, "HOLD"),
    )


def kuka_control():
    """Independent home datum from Figure B.2 and the inline B.5 TCP."""
    return _card("KUKA-B2-B5-independent-quarter-turn-control",
                 (0,90,-90,-90,90,90,-90), (0,)*7, (*COMMON,(-130,130),(-170,170)),
                 (0,118,0), "SOURCE_CONTROL")


def _quarter(matrix, degrees):
    if type(degrees) is not int or degrees % 90:
        raise ValueError("this exact control is restricted to integer quarter turns")
    return np.linalg.matrix_power(matrix, (degrees//90) % 4)


def exact_fk(model, q_deg=(0,)*7):
    """Exact integer axis lines, TCP, and terminal geometric task columns."""
    if model["physical_id"] != _identity(model):
        raise ValueError("changed physical model fingerprint")
    angle = tuple(q_deg)
    if len(angle) != 7 or any(type(v) is not int for v in angle):
        raise ValueError("seven literal signed integer joint commands are required")
    if any(not row["closed_limits_deg"][0] <= q <= row["closed_limits_deg"][1]
           for row, q in zip(model["joints"], angle, strict=True)):
        raise ValueError("quarter-turn fixture is out of its source stop interval")
    rotation, point = np.eye(3, dtype=np.int64), np.zeros(3, dtype=np.int64)
    lines = []
    for link, variable in zip((*model["joints"],model["tcp"]), (*angle,0), strict=True):
        rotation = rotation @ _quarter(RX_QUARTER, link["alpha_deg"])
        point = point + rotation[:,0]*link["a_mm"]
        if "index" in link:
            lines.append({"joint":link["index"], "anchor_mm":point.tolist(), "axis":rotation[:,2].tolist()})
        rotation = rotation @ _quarter(RZ_QUARTER, variable+link["theta_deg"])
        point = point + rotation[:,2]*link["d_mm"]
    j7 = lines[-1]
    axis = np.asarray(j7["axis"])
    return {"q_deg":list(angle), "joint_lines":lines, "tcp_mm":point.tolist(), "tcp_axes":rotation.tolist(),
            "tool_axis":(rotation @ Z).tolist(),
            "j7_tip_derivative_mm_per_rad":np.cross(axis, point-np.asarray(j7["anchor_mm"])).tolist(),
            "j7_direction_derivative_per_rad":np.cross(axis, rotation @ Z).tolist()}


def evidence(reference_store):
    manifest = archive_manifest(reference_store)
    literal, pictorial = interpretations()
    nominal = kuka_control()
    results = {model["name"]:{"physical":model, "home":exact_fk(model),
                             "j7_plus_90": exact_fk(model, [0]*6+[90])}
               for model in (literal, pictorial, nominal)}
    a, b, c = (results[model["name"]]["home"] for model in (literal, pictorial, nominal))
    if (a["tcp_mm"] != [0,0,672] or b["tcp_mm"] != c["tcp_mm"] or b["tcp_axes"] != c["tcp_axes"]
            or a["tcp_axes"] == c["tcp_axes"] or a["joint_lines"][:-1] != b["joint_lines"][:-1]):
        raise ValueError("the DLR source conflict did not reproduce")
    if any(row["j7_tip_derivative_mm_per_rad"] != [118,0,0]
           or row["j7_direction_derivative_per_rad"] != [1,0,0] for row in (a,b)):
        raise ValueError("the distinct DLR terminal axis did not refute KUKA reduction reuse")
    if c["j7_tip_derivative_mm_per_rad"] != [0,0,0] or c["j7_direction_derivative_per_rad"] != [0,0,0]:
        raise ValueError("the independent nominal terminal control changed")
    twist_only = _card("DLR-change-alpha7-only", (0,90,-90,90,-90,90,90),
                       (0,0,-90,0,180,90,90), (*COMMON,(-45,80),(-45,135)),
                       (-90,118,-180), "COUNTEREXAMPLE")
    twist_answer = exact_fk(twist_only)
    if twist_answer["tcp_mm"] != a["tcp_mm"] or twist_answer["tcp_axes"] == b["tcp_axes"]:
        raise ValueError("the single-sign counterexample changed")
    tool_only = _card("DLR-change-B4-tool-twist-only", (0,90,-90,90,-90,90,-90),
                      (0,0,-90,0,180,90,90), (*COMMON,(-45,80),(-45,135)),
                      (90,118,-180), "COUNTEREXAMPLE")
    tool_answer = exact_fk(tool_only)
    if (tool_answer["tcp_mm"] != b["tcp_mm"] or tool_answer["tcp_axes"] != b["tcp_axes"]
            or tool_answer["joint_lines"][-1] == b["joint_lines"][-1]):
        raise ValueError("the home-only identity counterexample changed")
    return {
        "schema":SCHEMA, "stage":"06K.0", "references":manifest,
        "source_conflict":{
            "printed_headers":"B.1/B.2 place dimensioned twists in the column labeled a and zeros under alpha.",
            "dimensional_resolution":"Treat the ±90 entries as rotations and retain zero transverse offsets.",
            "signed_disagreement":"The printed J7 alpha=-90 and theta=+90 give Y down and Z left; Figure B.1 draws up/right.",
            "tcp_disagreement":"The dimensional printed signs plus B.4 place the home tool 236 mm below the B.5 TCP.",
            "figure_alternative":"J7 alpha=+90 and theta=-90 together restore Figure B.1 and the common home TCP with B.4.",
            "single_twist_counterexample":twist_answer,
            "equal_tcp_wrong_terminal_axis_counterexample":tool_answer,
            "literal_j6_deg":literal["joints"][-2]["closed_limits_deg"],
            "literal_j7_deg":literal["joints"][-1]["closed_limits_deg"],
            "j7_limit_if_only_sign_were_changed_deg":[-135,45],
            "nominal_j6_deg":nominal["joints"][-2]["closed_limits_deg"],
            "nominal_j7_deg":nominal["joints"][-1]["closed_limits_deg"],
            "global_admission":"HOLD",
            "resume_when":"An authoritative signed terminal-axis and asymmetric travel specification resolves B.1 versus Figure B.1.",
            "kuka_terminal_reduction_reuse":"REFUTED for both DLR interpretations at home",
        },
        "controls":results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build","verify"))
    parser.add_argument("--references", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    packet = records.sealed(evidence(args.references))
    if args.action == "build":
        with args.output.open("xb") as stream:
            stream.write(records.encoded(packet))
    else:
        original = records.read(args.output)
        records.unseal(original)
        if records.encoded(original) != records.encoded(packet):
            raise ValueError("DLR discrepancy receipt failed independent source replay")
    print(records.encoded({"stage":packet["stage"], "disposition":"HOLD", "sha256":packet["sha256"],
                           "terminal_reuse":"REFUTED"}).decode().strip())


if __name__ == "__main__":
    main()
