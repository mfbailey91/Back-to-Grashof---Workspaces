#!/usr/bin/env python3
"""Solve, reopen and project direct position evidence on the physical 02F.5C lattice."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
import gzip
import json
from pathlib import Path
import resource
from time import perf_counter, process_time

import numpy as np

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Profile, digest, encoded
from grashof_workspace.pointing_families.uru_02f3.inner_alignment import BoundaryEngine
from grashof_workspace.pointing_families.uru_02f5c.reach import candidate_codes, fallback
from grashof_workspace.pointing_families.uru_02f5c.reach_geometry import CIRCLE_START, FALLBACK
from grashof_workspace.pointing_families.uru_02f5c.verify_reach import (
    read_codes, read_fallback, recover_angles,
)
from uru_02f5b_spatial import file_hash, physical, physical_windows, read_json, seal, write

SCHEMA = "uru.02f5c.position-campaign.v1"
MODULE = "src/grashof_workspace/pointing_families/uru_02f5c"
CODE = Path(__file__).resolve().parents[1]
SOURCE = ("scripts/uru_02f5c_reach.py", "scripts/uru_02f5b_spatial.py", "src/grashof_workspace/pointing_families/source.py",
          *(f"{MODULE}/{name}.py" for name in ("reach", "reach_geometry", "verify_reach")))
OPEN_REASON = "yaw-circle construction and inherited directed position attempts unresolved"


def xyz_ticks(grid):
    axes = [grid["axes"][axis] for axis in grid["order"]]
    if grid["order"] != ["x","y","z"]:
        raise ValueError("wrong registered flattening convention")
    return np.stack(np.meshgrid(*axes, indexing="ij"),axis=-1).reshape(-1,3,order="F")


def physical_groups(windows):
    groups = {}
    for grid in windows:
        source = {key:grid[key] for key in ("abc","stops","units","denominator")}
        key = digest(source)
        group = groups.setdefault(key, {"key":key,"source":source,"windows":[]})
        group["windows"].append(grid)
    return list(groups.values())


def inventory(group):
    grids = group["windows"]
    layouts = [xyz_ticks(grid) for grid in grids]
    points, inverse = np.unique(np.concatenate(layouts,axis=0), axis=0, return_inverse=True)
    return points, np.split(inverse, np.cumsum([len(grid) for grid in layouts])[:-1])


def literals(group):
    source = group["source"]
    if source["units"] != "model":
        raise ValueError("unrecognized length convention")
    return source, tuple(map(Fraction, source["abc"])), Profile.create(source["stops"])


def raw_request(source, point):
    return {"abc":source["abc"],"stops":source["stops"],
            "p":[str(Fraction(int(v),source["denominator"])) for v in point]}


def files(root, key):
    return (root/key).with_suffix(".npz"), (root/key).with_suffix(".jsonl.gz"), (root/key).with_suffix(".json")


def hash_list(bundle):
    return {p.name:file_hash(p) for p in bundle}


def seal_header(windows, args):
    return seal({"schema":SCHEMA,"windows_bytes":file_hash(args.windows),
                 "source":{path:file_hash(CODE/path) for path in SOURCE},
                 "registration_keys":[digest(grid) for grid in windows],
                 "run_nonce":args.run_nonce, "reverse":args.reverse,
                 "policy":{"normalization":"total-length proposal and exact calibrated verification",
                           "normalized_proposal_margin":"2e-12", "fallback":"all six canonical rays then inherited BoundaryEngine",
                           "records":"one exact numerator tuple per summed registration class and all destination joins"}})


def visit(job):
    group,out,reverse,header = job
    start, cpu = perf_counter(), process_time()
    points,maps = inventory(group)
    source, lengths, profile = literals(group)
    order = slice(None,None,-1) if reverse else slice(None)
    processing = points[order]
    codes = candidate_codes(lengths,profile,processing,source["denominator"])
    if reverse:
        codes = codes[::-1]
    sparse = []
    engine = None
    for index in np.flatnonzero(codes==0)[order]:
        raw = raw_request(source, points[index])
        q = physical(raw)
        engine = engine or BoundaryEngine()
        grade, receipt = fallback(q,raw,engine)
        row = {"index":int(index),"physical_id":q.identity,"grade":grade,
               "proof":receipt,"reason":None if receipt else OPEN_REASON}
        if receipt:
            codes[index] = FALLBACK
        sparse.append(row)
    grid_count = sum(map(len,maps))
    path,stream,metadata = files(out,group["key"])
    # The destination and sorted coordinate order are independent of visit order.
    # Write complete buffers before committing a shard seal.
    temp = path.with_name(path.stem+".writing.npz")
    np.savez_compressed(temp, points=points, codes=codes,
                        **{f"destinations_{i}":item for i,item in enumerate(maps)})
    temp.replace(path)
    temp = stream.with_name(stream.stem+".writing.gz")
    with temp.open("xb") as handle,gzip.GzipFile(filename="",fileobj=handle,mode="wb",mtime=0) as output:
        for row in sparse:
            output.write(encoded(row))
    temp.replace(stream)
    report = seal({"binding":header,"key":group["key"],"source":source,
                   "physical_groups":len(points),"registered":grid_count,
                   "windows":[grid["id"] for grid in group["windows"]],
                   "data":hash_list((path,stream)),
                   "sparse":len(sparse),"reverse":reverse,
                   "attempt_counts":dict(Counter(str(k) for k in codes.tolist())),
                   "cost":{"elapsed_seconds":perf_counter()-start,"cpu_seconds":process_time()-cpu,
                           "max_rss":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}})
    write(metadata,report)
    return report


def reopen_shard(group, run, header):
    path,stream,metadata = files(run,group["key"])
    report = read_json(metadata)
    if (report!=seal({k:v for k,v in report.items() if k!="sha256"})
            or report["binding"]!=header["sha256"] or report["data"]!=hash_list((path,stream))
            or report["source"]!=group["source"] or report["reverse"]!=header["reverse"]
            or report["windows"]!=[grid["id"] for grid in group["windows"]]):
        raise ValueError("reach shard not sealed against this run and physical roster")
    points,maps = inventory(group)
    names = [f"destinations_{i}" for i in range(len(maps))]
    with np.load(path,allow_pickle=False) as data:
        if set(data.files)!={"points","codes",*names} or not np.array_equal(data["points"],points):
            raise ValueError("changed exact reach points")
        if any(not np.array_equal(data[name],canonical) for name,canonical in zip(names,maps,strict=True)):
            raise ValueError("changed reach destinations")
        codes = data["codes"]
    if (codes.shape!=(len(points),) or codes.dtype!=np.uint16 or report["registered"]!=sum(map(len,maps))
            or report["physical_groups"]!=len(points)):
        raise ValueError("wrong reach proof or physical inventory")
    return report, points, maps, codes, stream


def solve(args):
    original = physical_windows(args.windows)
    header = seal_header(original,args)
    groups = physical_groups(original)
    if args.window:
        if args.window not in {w["id"] for w in original}:
            raise ValueError("pilot window name is not registered")
        groups = [g for g in groups if any(w["id"]==args.window for w in g["windows"])]
        for g in groups:
            g["windows"] = [w for w in g["windows"] if w["id"]==args.window]
    if args.reverse:
        groups = list(reversed(groups))
    args.out.mkdir(exist_ok=args.resume)
    policy = args.out/"policy.json"
    if args.resume:
        if read_json(policy)!=header:
            raise ValueError("resume requested for a different reach policy/source")
    else:
        write(policy,header)
    complete = {}
    pending = []
    for g in groups:
        path,stream,metadata = files(args.out,g["key"])
        if metadata.exists():
            complete[g["key"]]=reopen_shard(g,args.out,header)[0]
        else:
            for unsealed in (path,stream,path.with_name(path.stem+".writing.npz"),stream.with_name(stream.stem+".writing.gz")):
                if unsealed.exists():
                    retained = unsealed.with_suffix(unsealed.suffix+".partial")
                    if retained.exists():
                        raise ValueError("already retained an unfinished reach shard at that name")
                    unsealed.rename(retained)
            pending.append((g,args.out,args.reverse,header["sha256"]))
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for report in pool.map(visit,pending):
            complete[report["key"]] = report
            print(report["windows"],report["physical_groups"],report["sparse"],report["cost"],flush=True)
    summary = seal({"schema":SCHEMA,"policy":header["sha256"],"pilot":args.window,
                    "members":{g["key"]:complete[g["key"]]["sha256"] for g in groups},
                    "visit_order":[g["key"] for g in groups],"reverse":args.reverse})
    manifest = args.out/"manifest.json"
    if manifest.exists():
        if read_json(manifest)!=summary:
            raise ValueError("completed reach inventory changed")
    else:
        write(manifest,summary)


def verify_member(task):
    g,run,header = task
    report,points,maps,codes,stream = reopen_shard(g,run,header)
    source,lengths,profile = literals(g)
    direct = read_codes(lengths,profile,points,source["denominator"],codes)
    with gzip.open(stream,"rt") as src:
        sparse = [json.loads(row) for row in src]
    expected = np.flatnonzero((codes==0) | (codes==FALLBACK))
    if header["reverse"]:
        expected = expected[::-1]
    if [row["index"] for row in sparse] != expected.tolist() or len(sparse)!=report["sparse"]:
        raise ValueError("missing, duplicate or reordered fallback row")
    residuals = []
    for row in sparse:
        index = row["index"]
        raw = raw_request(source,points[index])
        q = physical(raw)
        if q.identity!=row["physical_id"]:
            raise ValueError("position proof belongs to a different request")
        if codes[index]==FALLBACK:
            literal = read_fallback(q,raw,row["proof"])
            if literal!=row["grade"] or row["reason"] is not None:
                raise ValueError("fallback grade or source changed")
            direct[index] = ord(literal)
        elif row["grade"]!="O" or row["proof"] is not None or row["reason"]!=OPEN_REASON:
            raise ValueError("unresolved attempt has no decisive proof")
        else:
            residuals.append({**raw,"physical_id":q.identity,"index":index,"reason":row["reason"],"destinations":[]})
    # Reconstruct and cross-check source FK on the first direct witness of
    # every used proof subtype. The exact positive proof is the independent
    # algebraic reader on every row, without a floating residual threshold.
    sample = []
    for code in np.unique(codes):
        if CIRCLE_START<=code<FALLBACK:
            index = np.flatnonzero(codes==code)[0]
            angles = recover_angles(lengths,profile,points[index:index+1],source["denominator"],int(code))
            true_pose = fk("A",tuple(map(float,lengths)),angles[0])
            raw = raw_request(source,points[index])
            error = float(np.max(np.abs(true_pose.position-np.array(list(map(lambda v:float(Fraction(v)),raw["p"])),dtype=float))))
            if not error<2e-10*max(map(float,lengths)):
                raise ValueError(f"original FK did not reproduce reopened analytic witness {raw}")
            sample.append({"code":int(code),"index":int(index),"error":error,
                           "angles_degrees":list(np.rad2deg(angles[0])),"request":raw})
    return g, report, codes, maps, direct, sparse, sample, residuals


def verify(args):
    windows = physical_windows(args.windows)
    groups = physical_groups(windows)
    header = read_json(args.run/"policy.json")
    baseline = read_json(args.run/"manifest.json")
    if (baseline!=seal({k:v for k,v in baseline.items() if k!="sha256"})
            or baseline["policy"]!=header["sha256"]):
        raise ValueError("invalid reach run envelope")
    args.reverse = header["reverse"]
    args.run_nonce = header["run_nonce"]
    if seal_header(windows,args)!=header:
        raise ValueError("physical input or reach method changed")
    pilot = baseline["pilot"]
    if pilot:
        groups = [g for g in groups if any(w["id"]==pilot for w in g["windows"])]
        for g in groups:
            g["windows"] = [w for w in g["windows"] if w["id"]==pilot]
    groups = list(reversed(groups)) if args.reverse else groups
    if [g["key"] for g in groups]!=baseline["visit_order"] or {g["key"] for g in groups}!=baseline["members"].keys():
        raise ValueError("wrong full reach solve roster or traversal order")
    args.out.mkdir()
    (args.out/"data").mkdir()
    summary, samplings, residual = {}, [], []
    scientific = {}
    totals = Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for g,proof,codes,maps,direct,sparse,samples,residuals in pool.map(
                verify_member, [(g,args.run,header) for g in groups]):
            if baseline["members"][g["key"]]!=proof["sha256"]:
                raise ValueError("header did not bind the exact reach shard")
            totals.update(chr(k) for k in direct)
            samplings.extend(samples)
            residues = {row["index"]:row for row in residuals}
            for grid,index in zip(g["windows"],maps,strict=True):
                values = direct[index].tobytes().decode("ascii")
                count = dict(Counter(values))
                namespace = "reach:"+g["key"]
                entry = seal({"id":grid["id"],"position_direct":values,"proof_namespace":namespace,
                              "canonical_codes_sha256":digest(codes[index].tolist()),
                              "grids_positions":len(values),"counts":count,"registration":digest(grid)})
                write(args.out/"data"/f"{grid['id']}.json",entry)
                scientific[grid["id"]] = entry["sha256"]
                summary[grid["id"]] = {"counts":count,"sha256":entry["sha256"]}
                # Rank by registration index rather than grading order.
                for index_in_grid,idx in enumerate(index):
                    if int(idx) in residues:
                        residues[int(idx)]["destinations"].append([grid["id"],index_in_grid])
            residual.extend(residues.values())
            print(proof["windows"],Counter(chr(k) for k in direct),flush=True)
    with (args.out/"residuals.jsonl.gz").open("xb") as handle,gzip.GzipFile(filename="",fileobj=handle,mode="wb",mtime=0) as output:
        for row in sorted(residual,key=lambda row:row["physical_id"]):
            output.write(encoded(row))
    write(args.out/"source-fk-samples.json",samplings)
    output = seal({"schema":SCHEMA,"run":baseline["sha256"],"physical":header["windows_bytes"],
                   "scientific_sha256":digest(scientific),"views":summary,"complete":pilot is None,
                   "totals_distinct":dict(totals),"residual":len(residual),"source_FK_sample_size":len(samplings)})
    write(args.out/"manifest.json",output)
    print(json.dumps(output["totals_distinct"],sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command",required=True)
    for name in ("solve","verify"):
        part = sub.add_parser(name)
        part.add_argument("--windows",type=Path,required=True)
        part.add_argument("--out",type=Path,required=True)
        part.add_argument("--workers",type=int,default=6)
        if name=="solve":
            part.add_argument("--reverse",action="store_true")
            part.add_argument("--resume",action="store_true")
            part.add_argument("--window")
            part.add_argument("--run-nonce",required=True)
        else:
            part.add_argument("--run",type=Path,required=True)
    args = parser.parse_args()
    if args.workers<1:
        parser.error("worker count must be positive")
    (solve if args.command=="solve" else verify)(args)


if __name__ == "__main__":
    main()
