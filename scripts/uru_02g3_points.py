"""Exercise full-pointing queries and compare their proof routes against the sealed G2 cohorts."""
import argparse
import gzip
import json
from collections import Counter
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5f.scope import vector
from grashof_workspace.pointing_families.uru_02f5g import disk_cover
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, admits, profile
from grashof_workspace.pointing_families.uru_02g2 import point_binding, records
from grashof_workspace.pointing_families.uru_02g3 import point_query

PARENT = "4a4526be224df43a185a18ae4d178faad3ecd56448e5b86c69d7e4d91d60f958"


def near_contact():
    physical = profile(ARMS["06"], (180, 150, 150))
    model = admits(physical)
    rows = []
    for x, expected in (("1.267634", "NO"), ("1.267635", "YES")):
        p = vector((x, "0", "0"))
        result = point_query.solve(physical, p)
        grade = point_query.read(physical, p, result)
        if grade != expected or result["prior"] is not None:
            raise ValueError("lost analytical boundary pair")
        if grade == "NO":
            ray = [928864749371, 370419056442, 0]
            witness = heading(model.query(p), ray)
            if witness["strict_status"] != grade or not verify_heading(model.query(p), ray, witness):
                raise ValueError("strict heading was lost")
            proof = {"ray": ray, "heading": witness}
        else:
            witness = disk_cover.propose(model, p, budget=12000, max_depth=24)
            if witness["grade"] != grade or not disk_cover.verify(model, p, witness):
                raise ValueError("full disk was lost")
            proof = {"disk": witness}
        rows.append({"query": result, "separate": proof})
    return rows


def campaign(previous):
    base = previous/"stages/D02"
    if records.sha(base/"stage.json") != PARENT:
        raise ValueError("previous D02 stage identity changed")
    digests = records.read(base/"stage.json")["files"]
    report = {}
    for cohort, total in (("c02", 3240), ("fresh", 2592)):
        path = base/(cohort+"-candidate.jsonl.gz")
        if records.sha(path) != digests[path.name]:
            raise ValueError("unexpected frozen point evidence")
        counts, changed = Counter(), []
        with gzip.open(path) as stream:
            for row in map(json.loads, stream):
                task = row["task"]
                p, v = task["physical"], task["tip"]
                if point_binding.task_record(p, v) != task:
                    raise ValueError("detached full-pointing request")
                counts["registered"] += 1
                prior = row["candidate"]["analytical"]["grade"]
                if prior != "OPEN":
                    counts["old_analytical"] += 1
                grade, method, _ = point_query.chart(p, v)
                if grade == "OPEN":
                    counts["legacy_route"] += 1
                    continue
                result = point_query.solve(p, v)
                if (point_query.read(p, v, result) != grade or grade != row["grade"] or
                        prior not in (grade, "OPEN")):
                    raise ValueError("original combined answer conflicts with " + task["task_id"])
                counts["covered"] += 1
                counts[method] += 1
                counts[grade] += 1
                if prior == "OPEN":
                    changed.append([task["task_id"], method, grade])
        if counts["registered"] != total:
            raise ValueError("incomplete campaign")
        counts["new_analytical"] = counts["old_analytical"] + len(changed)
        report[cohort] = {"counts": dict(counts), "new_decisions": changed}
        print(cohort, dict(counts), flush=True)
    return records.sealed({"schema": "uru.02g3.chart-comparison.v1", "parent": PARENT,
                           "cohorts": report, "near_contact": near_contact()})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    product = campaign(args.previous)
    path = args.output/"query-results.json"
    if args.verify:
        if records.encoded(product) != path.read_bytes():
            raise ValueError("query evidence changed")
    else:
        args.output.mkdir(parents=True, exist_ok=False)
        records.write(path, product)


if __name__ == "__main__":
    main()
