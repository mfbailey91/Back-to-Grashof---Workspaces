#!/usr/bin/env python3
"""Independently reopen every recorded through-02G stage and the release."""
from argparse import ArgumentParser
from contextlib import redirect_stdout
import sys
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02g_atlas import run_state as run
from uru_through_02g import independent


def verify(context,work_only=False,portable=False):
    roots=context["output"]/"stages"
    if run.sha(context["kit"]/"SHA256SUMS")!="2e780366dded5747ba56cd17e5c170babc4bdb207746d8ce9d3d5b7da301e811":
        raise ValueError("different through-02G acceptance kit")
    authority=run.inputs(context)
    results={}
    for stage in run.STAGES[:-1] if (work_only or portable) else run.STAGES:
        directory=roots/stage
        record=run.stage_record(directory)
        saved=record["identity"]
        fresh=run.fingerprint(stage,{**context,"workers":saved["workers"]},authority)
        if saved!=fresh:
            raise ValueError(f"{stage} changed a dependency or code input after its recorded run")
        result=independent(stage,directory,context)
        if encoded(result)!=encoded(record["verification"]):
            raise ValueError(f"{stage} independent result differs from its sealed receipt")
        results[stage]={"decision":record["result"]["decision"],"sha256":record["sha256"],"checked":result}
    if portable:
        from grashof_workspace.pointing_families.uru_02g_atlas.release_stage import verify_manifest
        released=verify_manifest(context["output"]/"handoff",context,portable=True)
        results["02G.release"]={"decision":released["decision"],"sha256":released["sha256"],
                                "checked":{"source":released["source"],"files":len(released["files"])}}
    return run.seal({"gate":"PASS","stages":results,"work_only":work_only,"portable":portable,"pinned_parent":run.BASE})


def main():
    p=ArgumentParser(description=__doc__)
    for name in ("kit","release5e","release5f","output"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--workers",type=int,default=4)
    mode=p.add_mutually_exclusive_group()
    mode.add_argument("--work-only",action="store_true",help="verify the 13 scientific and gallery stages before packaging")
    mode.add_argument("--portable",action="store_true",help="verify an extracted portable bundle with local parents")
    a=p.parse_args()
    if not 1<=a.workers<=32:
        p.error("workers out of range")
    context={name:getattr(a,name).resolve(strict=True) for name in ("kit","release5e","release5f","output")}
    context.update(source=Path(__file__).resolve().parents[1],workers=a.workers,run_id=context["output"].name)
    with redirect_stdout(sys.stderr):
        receipt=verify(context,a.work_only,a.portable)
    print(encoded(receipt).decode(),end="")


if __name__=="__main__":
    main()
