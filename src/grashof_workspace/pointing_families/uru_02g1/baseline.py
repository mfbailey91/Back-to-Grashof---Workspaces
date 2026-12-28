"""Record the frozen input population without promoting old results."""
from collections import Counter
import csv

from .dependencies import BASE, REVIEWED, DAG
from .records import claim, read, result, write


def inventory_parent(context):
    stages = context.parent / "stages"
    with (stages / "02G.release/coverage.csv").open(newline="") as source:
        rows = list(csv.DictReader(source))
    registered = {(row["case"], row["layer"], row["physical_id"]) for row in rows}
    if len(registered) != len(rows):
        raise ValueError("duplicate parent layer")
    with (context.kit / "contracts/atlas_work.csv").open(newline="") as source:
        planned = {(row["case"], row["layer"], row["physical_id"]) for row in csv.DictReader(source)}
    if registered != planned:
        raise ValueError("parent atlas registration differs")
    initial = read(stages / "F1c/classification.json")
    topology = read(stages / "G3/topology.json")
    return {"base": BASE, "reviewed": REVIEWED,
            "frozen_release": read(stages / "02G.release/manifest.json")["decision"],
            "parent_stage_roster": sorted({name.split("/")[0] for name in context.authority["parent"]}),
            "parent_layers": dict(Counter(row["status"] for row in rows)),
            "point_counts": {key: initial[key] for key in ("registrations", "distinct", "grades")},
            "parameter_counts": dict(Counter(row["decision"] for row in topology["rows"])),
            "successor_dag": {key: list(value) for key, value in DAG.items()},
            "input_authority": context.authority}


def produce(directory, context, upstream):
    write(directory / "parent.json", inventory_parent(context))


def read_stage(directory, context, upstream):
    fresh = inventory_parent(context)
    if read(directory / "parent.json") != fresh:
        raise ValueError("parent provenance summary differs")
    layers = sum(fresh["parent_layers"].values())
    return result("C00", [
        claim("parent-inputs", "ACCEPT", "pinned-source-and-evidence-verified",
              proof=("parent.json",), detail={"frozen_release": fresh["frozen_release"]}),
    ], {"layers": layers, "historical_stages": len(fresh["parent_stage_roster"]),
        "registrations": fresh["point_counts"]["registrations"]})
