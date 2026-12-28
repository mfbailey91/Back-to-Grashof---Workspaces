"""Hold ledger and historical verification receipts, separate from production."""
from collections import Counter
import csv
from io import StringIO

from ..uru_02f5e.registry import physical_id
from . import records


def csv_bytes(rows, fields):
    text = StringIO(newline="")
    writer = csv.DictWriter(text, fields, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue().encode()


def baseline_data(context):
    atlas = records.read(context.parent / "stages/C08/atlas/atlas.json")
    cases = {row["case"]: row for row in atlas["cases"]}
    if len(cases) != 40 or any(physical_id(row["physical"]) != row["physical_id"] for row in cases.values()):
        raise ValueError("invalid authenticated parent physical registry")
    with (context.kit / "contracts/atlas_ledger.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    found = set()
    for row in rows:
        key = row["case"], row["layer"]
        if key in found:
            raise ValueError("duplicate prior registration")
        found.add(key)
        case = cases[row["case"]]
        layer = case["layers"][row["layer"]]
        if ((row["cohort"], row["physical_id"], row["prior"], row["task"], row["prior_export"]) !=
            (case["cohort"], case["physical_id"], layer["qualification"], layer["task"], str(layer["solid_export"]))):
            raise ValueError(f"prior registration has diverged: {key}")
    if len(found) != 160:
        raise ValueError("incomplete initial layer roster")
    primary = [row for row in rows if row["cohort"] == "primary"]
    held = [row for row in primary if row["entry_export"] == "withheld"]
    if len(held) != 25 or sum(row["prior"] == "qualified-sampled" for row in held) != 10:
        raise ValueError("wrong initial hold policy")
    receipt = records.read(context.parent / "verification/portable-replay.json")
    if receipt["verification"] != "PASS" or receipt["scientific_digests"] != context.authority["parent_stages"]:
        raise ValueError("parent portable verification differs from the ten pinned stages")
    return {
        "input_manifest.json": records.encoded({"authority": context.authority, "runtime": context.versions}),
        "baseline_replay.json": records.encoded(receipt),
        "initial_holds.csv": csv_bytes(held, list(rows[0])),
    }, {"primary": len(primary), "controls": len(rows)-len(primary), "initial_holds": len(held),
        "parent_geometry": dict(Counter(row["prior"] for row in primary))}


def produce(directory, context, upstream):
    files, _ = baseline_data(context)
    for name, data in files.items():
        (directory / name).write_bytes(data)


def read_stage(directory, context, upstream):
    files, work = baseline_data(context)
    for name, data in files.items():
        if records.member(directory, name).read_bytes() != data:
            raise ValueError(f"historical baseline stage changed: {name}")
    return records.result("D00", [
        records.claim("pin-parent", "ACCEPT", "pinned archived source and all stage bytes",
                      proof=("input_manifest.json", "baseline_replay.json")),
        records.claim("entry-holds", "ACCEPT", "physical registry and reviewed entry disposition",
                      proof=("initial_holds.csv",)),
    ], work)
