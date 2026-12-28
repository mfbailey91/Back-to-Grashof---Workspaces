"""Create or reopen the seven-profile Arm 02 component and incidence ledger."""

import argparse
import csv
import io
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g2.topology_reader import read_coupled
from grashof_workspace.pointing_families.uru_02g3 import arm02_family as family
from grashof_workspace.pointing_families.uru_02g3.review import PARENT_STAGES
from grashof_workspace.pointing_families.uru_02g3.topology_read import require


def baseline(previous):
    d07 = previous / "stages/D07"
    manifest = records.member(d07, "stage.json")
    require(records.sha(manifest) == PARENT_STAGES["D07"], "incorrect parent D07")
    parent = records.unseal(records.read(manifest))

    def data(name):
        source = records.member(d07, name)
        require(records.sha(source) == parent["files"][name], "parent D07 data changed")
        return source.read_text().splitlines()

    rows = list(csv.DictReader(data("topology.csv")))
    require(len(rows) == len({r["physical_id"] for r in rows}) == 108, "invalid D07 roster")
    expected = {family.title(v) for v in family.SCOPE}
    require({r["profile"] for r in rows if r["arm"] == "02" and r["decision"] == "PARTIAL"}
            == expected, "Arm 02 scope differs from D07")
    packets = [records.unseal(v) for v in map(json.loads, data("bands.jsonl"))]
    by_id = {p["physical_id"]: p for p in packets}
    require(len(packets) == len(by_id) == 30, "unexpected D07 packet roster")
    for stops in family.SCOPE:
        model = family.target(stops)
        old = next(r for r in rows if r["physical_id"] == model.identity)
        require(old["profile"] == family.title(stops) and old["decision"] == "PARTIAL"
                and old["components"] == "", "parent decision changed")
        packet = by_id[model.identity]
        prior = read_coupled(model, packet["packet"])
        require(packet["lane"] == "coupled"
                and set(prior["eliminated"]) == {"shoulder-shoulder", "wrist-wrist"},
                "D07 mixed exclusions could not be verified")
    return rows


def evaluate(rows, directory, create):
    claims = {}
    for stops in family.SCOPE:
        name = family.title(stops)+".json"
        if create:
            records.write(directory / name, family.propose(stops))
        path = records.member(directory, name)
        claim = family.read(stops, records.read(path))
        claim["receipt"] = name
        claim["sha256"] = records.sha(path)
        claims[claim["physical_id"]] = claim
    roster = []
    for row in rows:
        updated = dict(row)
        if claim := claims.get(row["physical_id"]):
            updated.update(decision="ACCEPT", components=str(claim["components"]),
                           basis=claim["receipt"])
        roster.append(updated)
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(roster)
    totals = Counter(r["decision"] for r in roster)
    components = Counter(r["components"] for r in roster if r["decision"] == "ACCEPT")
    summary = records.sealed({
        "schema": "uru.02g3.arm02-family-report.v1", "parent_D07": PARENT_STAGES["D07"],
        "task": "continuous-full-pointing-components",
        "counts": dict(totals), "components": dict(components),
        "claims": list(claims.values()),
    })
    return {"topology.csv": out.getvalue().encode(), "summary.json": records.encoded(summary)}


def run(previous, output, verify):
    rows = baseline(previous)
    if not verify:
        output.parent.mkdir(exist_ok=True, parents=True)
        if output.exists() or output.is_symlink():
            raise FileExistsError("use --verify or a new destination")
        with TemporaryDirectory(dir=output.parent) as folder:
            work = Path(folder) / "family"
            work.mkdir()
            for name, content in evaluate(rows, work, True).items():
                (work / name).write_bytes(content)
            work.rename(output)
    report = evaluate(rows, output, False)
    files = set(report) | {family.title(v)+".json" for v in family.SCOPE}
    require({p.name for p in output.iterdir()} == files, "unexpected output inventory")
    for name, content in report.items():
        require(records.member(output, name).read_bytes() == content, "changed replay summary")
    return json.loads(report["summary.json"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    result = run(args.previous, args.output, args.verify)
    print(json.dumps({k: result[k] for k in ("counts", "components", "sha256")}, sort_keys=True))
