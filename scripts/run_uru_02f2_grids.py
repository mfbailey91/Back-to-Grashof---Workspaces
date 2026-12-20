#!/usr/bin/env python3
"""Seal sampled volume points on physical-only inputs and score them separately."""
from __future__ import annotations

import argparse
import csv
import json
import os
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f2.engine import Engine, Grid, grid_rows

ENGINE = Engine()


def read(path):
    return json.loads(path.read_bytes())


def save(path, value):
    with path.open("xb") as stream:
        stream.write(encoded(value))


def solve_chunk(task):
    name, spec, start = task
    grid = Grid.create(spec)
    return name, start, grid_rows(ENGINE, grid, start, min(grid.n**2, grid.total-start))


def shard_path(output, name, start):
    return output / name / f"{start:06d}.json"


def read_shard(path, grid, start, meta):
    blob = read(path)
    if digest(blob["rows"]) != blob["sha256"] or blob["grid_id"] != meta["grid_id"]:
        raise ValueError(f"changed grid shard {path.name}")
    if len(blob["rows"]) != min(grid.n**2, grid.total-start):
        raise ValueError(f"incomplete grid shard {path.name}")
    for index, row in enumerate(blob["rows"], start):
        if (row["index"] != index or encoded(row["p"]) != encoded(grid.point(index)["p"])
                or row["profile_id"] != meta["profile_id"] or not row["calculation_id"]
                or len(row["evidence_hash"]) != 64):
            raise ValueError(f"sample at index {index} changed identity")
        if row["status"] not in {"YES", "NO", "OPEN"} or (row["status"] == "NO" and row["strict_status"] != "NO"):
            raise ValueError(f"invalid or conflicting sample at index {index}")
    return blob


def generation(registry, output, workers, resume, take=None):
    specs = read(registry)
    if not isinstance(specs, dict) or not specs or any(set(spec) - {
        "abc", "stops", "angles", "axis", "offset", "n", "numeric", "span"
    } for spec in specs.values()):
        raise ValueError("provide a nonempty physical grid registry")
    if any(not name.replace("-", "").isalnum() for name in specs):
        raise ValueError("invalid registered grid name")
    grids = {name: Grid.create(spec) for name,spec in specs.items()}
    metadata = {name: g.metadata() for name,g in grids.items()}
    registration = {"specs": specs, "metadata": metadata, "sha256": digest(specs)}
    if not resume:
        output.mkdir(parents=True)
        save(output/"registration.json", registration)
        for name in specs:
            (output/name).mkdir()
    elif encoded(read(output/"registration.json")) != encoded(registration):
        raise ValueError("resume grid identities changed")
    pending = []
    for name, grid in grids.items():
        for start in range(0,grid.total,grid.n**2):
            path = shard_path(output,name,start)
            if path.exists():
                read_shard(path,grid,start,metadata[name])
            else:
                pending.append((name,specs[name],start))
    began=time.perf_counter()
    batch = pending if take is None else pending[:take]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for name,start,rows in pool.map(solve_chunk,batch):
            path = shard_path(output,name,start)
            tmp = path.with_suffix(f".{os.getpid()}.tmp")
            save(tmp, {"grid_id":metadata[name]["grid_id"],"start":start,"rows":rows,"sha256":digest(rows)})
            os.replace(tmp,path)
    if len(batch) < len(pending):
        save(output/"checkpoint.json", {"finished_this_run": len(batch), "pending": len(pending)-len(batch)})
        return
    inventories={}
    for name,grid in grids.items():
        counts=Counter()
        hashes={}
        for start in range(0,grid.total,grid.n**2):
            path=shard_path(output,name,start)
            blob=read_shard(path,grid,start,metadata[name])
            hashes[path.name]=blob["sha256"]
            counts.update(row["status"] if row["ideal"] else "OUTSIDE_IDEAL" for row in blob["rows"])
        inventories[name]={"counts":dict(counts),"rows":grid.total,"shards":hashes}
    sealed={"schema":"uru.02f2.volume-seal.v1","registry":registration["sha256"],"datasets":inventories}
    if not (output/"seal.json").exists():
        save(output/"seal.json", sealed)
    elif read(output/"seal.json")!=sealed:
        raise ValueError("replayed volume seal changed")
    report=output/"timing.json"
    if not report.exists():
        save(report,{"workers":workers,"new_shards":len(pending),"seconds":time.perf_counter()-began})
    print(sum(d["rows"] for d in inventories.values()),[(k,v["counts"]) for k,v in inventories.items()],flush=True)


def rows_in(output,name):
    reg=read(output/"registration.json")
    seal=read(output/"seal.json")
    if digest(reg["specs"])!=seal["registry"]:
        raise ValueError("unsealed volume registration")
    g=Grid.create(reg["specs"][name])
    for start in range(0,g.total,g.n**2):
        path=shard_path(output,name,start)
        blob=read_shard(path,g,start,reg["metadata"][name])
        if blob["sha256"]!=seal["datasets"][name]["shards"][path.name]:
            raise ValueError("sample shard differs from its sealed digest")
        yield from blob["rows"]


def score(directory, parent, output):
    output.mkdir()
    text=(parent/"viewer/lab/uru_02f1/data.js").read_text().strip()
    if not text.startswith("window.uru02f1=") or not text.endswith(";"):
        raise ValueError("unexpected archived inventory")
    old=json.loads(text[len("window.uru02f1="):-1])["arms"]
    reg=read(directory/"registration.json")
    expected={f"{arm}-released-{n}" for arm in ("09","10","W") for n in (27,41)}
    if not expected <= reg["specs"].keys():
        raise ValueError("missing one or more of the six baseline volumes")
    mismatch=[]
    status_map={0:"OUTSIDE_IDEAL",1:"YES",2:"NO",3:"OPEN",4:"CONFLICT"}
    comparisons={}
    for name in sorted(reg["specs"]):
        arm,phase,n=name.rsplit("-",2)
        view=reg["metadata"][name]
        original=old[arm]["grids"][n]
        differences=Counter()
        total=0
        wip=output/(name+".csv")
        with wip.open("x", newline="") as csv_file:
            writer=csv.writer(csv_file)
            writer.writerow(("index","x","y","z","status","strict_status","position_id","profile_id",
                             "calculation_id","source","method","proof_sha256","reference","difference",
                             "current_stops","reference_stops"))
            for row, reference in zip(rows_in(directory,name),original,strict=True):
                total+=1
                old_status=status_map[reference[0]]
                new=row["status"] if row["ideal"] else "OUTSIDE_IDEAL"
                if phase=="released" and (new!=old_status or row["strict_status"]!=reference[-1]["strict_status"]):
                    mismatch.append({"grid":name,"index":row["index"],"p":row["p"],"old":old_status,"new":new})
                if new in {"OPEN","CONFLICT"} or old_status in {"OPEN","CONFLICT"}:
                    change="unresolved"
                elif old_status=="YES" and new=="NO":
                    change="lost"
                elif old_status=="NO" and new=="YES":
                    change="gained"
                elif new==old_status:
                    change="unchanged"
                else:
                    change="ideal mismatch"
                    mismatch.append({"grid":name,"index":row["index"],"p":row["p"],"old":old_status,"new":new})
                differences[change]+=1
                writer.writerow((row["index"],*row["p"],new,row["strict_status"],row["request_id"],row["profile_id"],
                                 row["calculation_id"],row["source_stage"],row["method"],row["evidence_hash"],
                                 old_status,change,json.dumps(view["stops"]),json.dumps(old[arm]["stops"])))
        comparisons[name]={"rows":total,"differences":dict(differences)}
    report={"gate":"PASS" if not mismatch else "HELD","released_centers":sum(comparisons[k]["rows"] for k in expected),
            "differences":comparisons,"discrepancies":mismatch}
    save(output/"score.json",report)
    print(report["gate"],report["released_centers"],len(mismatch),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest="operation", required=True)
    gen=s.add_parser("solve")
    gen.add_argument("--registry", type=Path, required=True)
    gen.add_argument("--output", type=Path, required=True)
    gen.add_argument("--resume",action="store_true")
    gen.add_argument("--take-shards",type=int)
    gen.add_argument("--workers",type=int,default=8)
    check=s.add_parser("score")
    for name in ("volumes","parent","output"):
        check.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if a.operation=="solve":
        generation(a.registry,a.output,a.workers,a.resume,a.take_shards)
    else:
        score(a.volumes,a.parent,a.output)


if __name__=="__main__":
    main()
