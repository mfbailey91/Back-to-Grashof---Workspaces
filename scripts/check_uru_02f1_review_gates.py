"""Bind the independently checked 02F1 release gates to the final viewer bytes."""
import hashlib
import json
import pathlib
import sys


def read(path):
    return json.loads(path.read_bytes())


def status(value):
    return "PASS" if value else "HELD"


def main():
    r=pathlib.Path(sys.argv[1])
    payload=r/"samples-final/viewer-data.json"
    v=read(payload)
    dev=read(r/"development-final-score.json")
    public=read(r/"force-policy/candidates.json")
    contact=read(r/"authority-development.json")
    d=read(r/"atlas-author/landmark-independent-score.json")
    comp=read(r/"02g-comparison-final.json")
    fresh=read(r/"fresh-final/score.json")
    historic=read(r/"history-final-readback.json")
    stage=read(r/"samples-final/summary.json")
    # Layout data must use literal probe membership and all center samples.
    arm_samples={}
    for arm,a in v["arms"].items():
        sizes={f"grid-{n}":len(q) for n,q in a["grids"].items()}
        sizes.update({kind:len(plan["records"]) for kind,plan in a["planes"].items()})
        arm_samples[arm]=sizes
        if sizes!={"grid-27":19683,"grid-41":68921,"detail":14641,"meridian":14641} or len(a["pilot"])!=729:
            raise ValueError("full viewer sample inventory is incomplete")
    gates={
        "authority":dev["gate"],
        "integration":status(len(public)==928 and all(any(
            v["source_stage"]=="F2" for v in x["receipt"]["evidence"]) for x in public)
            and sum(len(x["atlas_added"]) for x in stage["arm_stats"].values())==8
            and all("OPEN" not in x["lanes"]["rules_atlas"] for x in stage["arm_stats"].values())),
        "landmarks":d["gate"],
        "contacts":status(len(contact["rows"])>=119 and all(
            row["passed"] for row in contact["rows"])),
        "transfer":status(fresh["gate"]==historic["gate"]=="PASS"),
        "samples":status(v["sample_instances"]==353658 and len(v["arms"])==3),
        "charts":status(set(read(r/"atlas-author/landmark-charts.json"))==set(d["by_name"])),
        "compatibility":comp["gate"],
        "independent_replay":status(fresh["totals"]["unchecked"]==fresh["totals"]["wrong_decisive"]==0
                                    and fresh["totals"].get("conflicts",0)==0),
    }
    with payload.open("rb") as f:
        sha=hashlib.file_digest(f,"sha256").hexdigest()
    with (r/"viewer-gates.json").open("x") as out:
        json.dump({"schema":"uru.02f1.viewer-gates.v1", "input_sha256":sha,
                   "gates":gates,"sample_counts":arm_samples,
                   "first_frozen_has_separate_record":True},out,sort_keys=True,indent=2)
    print(gates)


if __name__=="__main__":
    main()
