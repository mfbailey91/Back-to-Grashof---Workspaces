#!/usr/bin/env python3
"""Independently reopen, compare and optionally package Work 02G.2."""
from argparse import ArgumentParser
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from grashof_workspace.pointing_families.uru_02g2 import dependencies as dep, records, release
from uru_02g2 import ROOT, walk


def run(kit,parent,older,output,workers,stages,snapshot=None):
    context=dep.load_context(ROOT,kit,parent,output,output.name,workers,older=older,snapshot=snapshot)
    checked,errors=walk(context,stages)
    if errors:
        raise ValueError(f"independent run reader failed: {errors}")
    return context,checked


def main():
    parser=ArgumentParser(description=__doc__)
    for name in ("kit","parent","older","output","compare","portable","snapshot"):
        parser.add_argument("--"+name,type=Path)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--stage",choices=(*dep.DAG,"all"),default="all")
    parser.add_argument("--pack",action="store_true")
    args=parser.parse_args()
    if args.portable:
        with TemporaryDirectory(prefix="URU 02G2 fresh portable ") as temp:
            root=Path(temp)
            manifest=release.verify_archive(args.portable.resolve(strict=True),root)
            parent,older=release.restore_parent(root)
            src=root/"source"
            command=[sys.executable,str(src/"scripts/verify_uru_02g2.py"),"--kit",str(root/"kit"),
                     "--parent",str(parent),"--older",str(older),"--output",str(root/"run"),
                     "--snapshot",str(root/"manifest.json"),"--workers",str(args.workers)]
            env={**os.environ,"PYTHONPATH":str(src/"src")+os.pathsep+str(src/"scripts"),
                "PYTHONDONTWRITEBYTECODE":"1","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1"}
            replay=subprocess.check_output(command,cwd=src,env=env)
            result=json.loads(replay)
            if result["scientific_digests"]!=manifest["stages"]:
                raise ValueError("portable readback changed canonical science")
            result["archived_comparison"]=manifest["comparison"]["status"] if manifest["comparison"] else None
            print(records.encoded(result).decode(),end="")
        return
    if not args.kit or not args.parent or not args.output:
        parser.error("--kit, --parent and --output are required")
    stages=tuple(dep.DAG) if args.stage=="all" else (args.stage,)
    snapshot=records.read(args.snapshot)["source"] if args.snapshot else None
    context,checked=run(args.kit,args.parent,args.older,args.output,args.workers,stages,snapshot)
    comparison=None
    if args.compare:
        _,other=run(args.kit,args.parent,args.older,args.compare,args.workers,stages)
        comparison=release.compare(args.output,args.compare,checked,other)
    if args.pack:
        release.pack(context,checked,comparison)
    response={"verification":"PASS","scientific_digests":{key:r["science_sha256"] for key,r in checked.items()},
              "stages":{key:r["science"]["status"] for key,r in checked.items()},"comparison":comparison}
    print(records.encoded(response).decode(),end="")


if __name__=="__main__":
    main()
