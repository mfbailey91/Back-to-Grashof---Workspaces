#!/usr/bin/env python3
"""Start or resume a fixed single-run-at-a-time 02F.5E timing campaign."""
from argparse import ArgumentParser, Namespace
from pathlib import Path
from subprocess import run
from sys import executable
from uuid import uuid4

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from uru_02f5c_disk import file_hash,read,roster,sealed,store_json
from uru_02f5d_benchmark import ROOT, roots, seal_matches, verify_run

ROUTE_SCHEDULE=(
    ("direct","analytical","axial","combined","symmetry"),
    ("axial","symmetry","direct","analytical","combined"),
    ("combined","direct","symmetry","axial","analytical"),
)


def schedule(repetitions):
    for rep,routes in enumerate(ROUTE_SCHEDULE[:repetitions],1):
        for order,modes in (("forward",routes),("reverse",routes[::-1])):
            for route in modes:
                yield f"rep-{rep}-{route}-{order}",route,order


def checkpoint_identity(path,route,order,inputs,build):
    declared=read(path/"manifest.json")
    if (not seal_matches(declared) or declared["input"]!=file_hash(inputs)
            or declared["workers"]!=4 or declared["route"]!=route
            or declared["order"]!=order or declared["pilot_groups"]!=0
            or declared["source"]!=build
            or declared["observation"]!=file_hash(path/"observations.json")
            or declared["proofs"]!=file_hash(path/"proofs.jsonl.gz")):
        raise ValueError(f"{path}: incompatible completed timing directory")
    return declared


def invoke(args):
    inputs=args.inputs.resolve()
    build=roots()
    phases=list(schedule(args.repetitions))
    study=sealed({"schema":"uru.02f5e.timing-schedule.v1","source":digest(build),
                  "inputs":file_hash(inputs),"positions":len(roster(inputs,"forward")),
                  "workers":4,"schedule":[list(entry) for entry in phases]})
    if args.dry_run:
        print(encoded(study).decode(),end="")
        return
    out=args.out.resolve()
    if out.exists() and not args.resume:
        raise ValueError("timing output already exists; use a fresh directory or verified resume")
    out.mkdir(exist_ok=args.resume,parents=True)
    config=out/"schedule.json"
    if config.exists():
        if read(config)!=study:
            raise ValueError("resumed timing source, roster or planned order differs")
    else:
        store_json(config,study)
    readbacks=out/"readbacks"
    if args.readback or args.resume:
        readbacks.mkdir(exist_ok=True)
    for name,route,order in phases:
        if roots()!=build:
            raise ValueError("input method changed during the pinned campaign")
        target=out/name
        if target.exists():
            manifest=checkpoint_identity(target,route,order,inputs,build)
            verification=readbacks/(name+".json")
            if verification.exists():
                receipt=read(verification)
                if (not seal_matches(receipt) or receipt["run"]!=manifest["sha256"]
                        or receipt["gate"]!="PASS" or receipt["scientific_gate"]!="PASS"
                        or receipt["accounting_gate"]!="PASS" or receipt["measurement"]["gate"]!="PASS"):
                    raise ValueError(f"{name}: previous release admission is invalid")
            else:
                if verify_run(Namespace(run=target,inputs=inputs,out=verification))["gate"]!="PASS":
                    raise ValueError(f"{name}: existing records failed independent resume")
            print(f"{name} independently reopened",flush=True)
            continue
        if args.readback:
            raise ValueError(f"{name}: measurement files missing; complete the timing campaign first")
        pending=out/(name+".incomplete-"+uuid4().hex)
        run([executable,str(ROOT/"scripts/uru_02f5d_benchmark.py"),"solve","--inputs",str(inputs),
             "--route",route,"--order",order,"--workers","4","--out",str(pending)],check=True,cwd=ROOT)
        checkpoint_identity(pending,route,order,inputs,build)
        pending.rename(target)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--inputs",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--repetitions",type=int,choices=(1,2,3),default=3)
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--readback",action="store_true")
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    if args.readback and not args.resume:
        parser.error("readback reopens an existing campaign with --resume")
    invoke(args)


if __name__=="__main__":
    main()
