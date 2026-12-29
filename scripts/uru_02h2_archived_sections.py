#!/usr/bin/env python3
"""Replay physical Arm 02 B-rep sections against the separate 02H.0 evidence."""

import argparse
import json
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02h.brep import sections
from grashof_workspace.pointing_families.uru_02h.brep.section_algebra import P, yaw

NEAR_TANGENT_ARCHIVE_ID = "1dcb03ca87d507218db64b002835c03ca6b66fbd2879cb9ce720089d03b58dca"


def _events(packet):
    return [i for i,event in enumerate(packet["events"]) if event["features"] or event["request"] not in ([],"interior")]


def _overlap(a,b):
    lo,hi = map(Q,a)
    x,y = map(Q,b)
    return max(lo,x) <= min(hi,y)


def compare(frozen,new):
    before,after = (x["events"] for x in (frozen,new))
    differences = []
    if frozen["status"] != new["status"]:
        differences.append("status")
    for kind in ("intervals","contacts"):
        a,b = (x[kind] for x in (frozen,new))
        if len(a) != len(b):
            differences.append(kind+" count")
            continue
        for x,y in zip(a,b,strict=True):
            if kind == "intervals":
                if any(x[key] != y[key] for key in ("start_closed","finish_closed","dimension")):
                    differences.append("interval closure")
                pairs = [(x[k],y[k]) for k in ("start","finish")]
            else:
                pairs = [(x,y)]
            if any(not _overlap(before[i]["parameter"],after[j]["parameter"]) for i,j in pairs):
                differences.append(kind+" enclosure")
    a,b = _events(frozen),_events(new)
    if len(a) != len(b):
        differences.append("active event count")
    else:
        for i,j in zip(a,b,strict=True):
            x,y = before[i],after[j]
            if not _overlap(x["parameter"],y["parameter"]):
                differences.append("active-event enclosure")
            if set(x["features"]) != set(y["features"]):
                differences.append("active feature")
            if any(x[side] != y[side] for side in ("left","point","right")):
                differences.append("active side or point grade")
    return sorted(set(differences))


def _read_archived(path):
    for raw in path.read_text().splitlines():
        yield json.loads(raw)


def _rows(graph, previous, layout):
    identity = graph["model"]["physical_id"]
    summaries = {}
    for group in ("registered","review","limits"):
        filename = f"{group}.jsonl" if layout == "corrected" else f"results/sections-{group}.jsonl"
        path = records.member(previous, filename)
        result, dispositions = [],Counter()
        for row in _read_archived(path):
            frozen = row["packet"]
            if frozen["physical_id"] != identity:
                continue
            start,finish = (frozen[k] for k in ("start","finish"))
            new = sections.line(graph,start,finish,root_budget=frozen["root_budget"])
            changes = compare(frozen,new)
            if not changes:
                outcome = "exact_strata_agreement" if new["status"] == "ACCEPT" else "held_agreement"
            elif frozen["status"] == "PARTIAL" and new["status"] == "ACCEPT":
                outcome = "narrowed_incomplete_reference"
            else:
                outcome = "disagreement"
            dispositions[outcome] += 1
            result.append({"reference_request_id":row["request_id"],"reference_sha256":frozen["sha256"],
                           "observed":outcome,"different_checks":changes,"section":new})
        if not result:
            raise ValueError(f"no compared requests for {group}")
        summaries[group] = {"source_sha256":records.sha(path),"count":len(result),
                            "dispositions":dict(dispositions),"requests":result}
    return summaries


def _limit_sign(graph, limits):
    [row] = [r for r in limits["requests"] if r["reference_request_id"] == NEAR_TANGENT_ARCHIVE_ID]
    precise = row["section"]
    if (row["observed"] not in {"narrowed_incomplete_reference", "exact_strata_agreement"}
            or precise["status"] != "ACCEPT" or len(precise["intervals"]) != 1
            or precise["contacts"] or not all(precise["intervals"][0][k] for k in ("start_closed", "finish_closed"))):
        raise ValueError("near-tangent request must reopen as one closed span")
    p,q = [tuple(map(Q,precise["request"][k])) for k in ("start","finish")]
    a,b,c = map(Q,graph["model"]["physical"]["abc"])
    C,_ = yaw()
    onset = C.scale(b)-P(c)
    actual = P(-p[0]); difference = actual-onset
    circle_disc = (P(c*c)-(actual-C.scale(b)).square()).scale(4)
    if p[0] != q[0] or p[2] != q[2] or abs(p[2]) != a or circle_disc.hi >= 0 or difference.hi >= 0:
        raise ValueError("reopened line lost its independent exact near-tangent sign")
    return {"request_id":precise["request_id"],"X_minus_onset":difference.json(),
            "circle_quadratic_discriminant_in_Y":circle_disc.json(),"proof":"strictly negative"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation",choices=("build","verify"))
    parser.add_argument("--graph",required=True,type=Path)
    parser.add_argument("--predecessor",required=True,type=Path)
    parser.add_argument("--reference-layout", choices=("historical", "corrected"), default="historical")
    parser.add_argument("--output",required=True,type=Path)
    args = parser.parse_args()
    graph = records.unseal(records.read(args.graph))["graph"]
    rows = _rows(graph,args.predecessor,args.reference_layout)
    wire = records.sealed({"schema":"uru.02h2.archived-line-replay.v1", "graph_sha256":records.digest(graph),
                           "rosters":rows,"near_tangent":_limit_sign(graph,rows["limits"])})
    summary = {name:{"count":group["count"],"dispositions":group["dispositions"]}
               for name,group in rows.items()}
    if args.operation == "build":
        with args.output.open("xb") as stream:
            stream.write(records.encoded(wire))
    else:
        if records.encoded(wire) != args.output.read_bytes():
            raise ValueError("independent archived section replay bytes differ")
    print(json.dumps(summary,sort_keys=True))


if __name__ == "__main__":
    main()
