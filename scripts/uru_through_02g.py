#!/usr/bin/env python3
"""Run the isolated URU 02F.5F.1 through 02G research campaign."""
from argparse import ArgumentParser
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path
import re
import sys
from tempfile import mkdtemp
from time import perf_counter

from grashof_workspace.pointing_families.uru_02g_atlas import run_state as run

PACKAGE="grashof_workspace.pointing_families."
ROOT=Path(__file__).resolve().parents[1]
HOOKS={"F":"uru_02f5f1.stage","G":"uru_02f5g.stage","H":"uru_02f5h.stage","02G.1":"uru_02g_atlas.mesh_stage",
       "02G.2":"uru_02g_atlas.mesh_stage","02G.3":"uru_02g_atlas.gallery_stage","02G.release":"uru_02g_atlas.release_stage"}


def hook(stage,what):
    if stage=="00":
        if what=="stage":
            return lambda _,dst,ctx:run.parent_stage(dst,ctx)
        return lambda _,dst,ctx:run.verify_parent(dst,ctx)
    return getattr(import_module(PACKAGE+HOOKS.get(stage,HOOKS.get(stage[0]))),what)


def independent(stage,path,context):
    result=hook(stage,"verify")(stage,path,context)
    if result is not True and (not isinstance(result,dict) or not result):
        raise ValueError(f"{stage} independent verifier declined the evidence")
    return result


def context_from(args):
    root=args.output.expanduser().resolve()
    if args.run_id!=root.name or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*",args.run_id):
        raise ValueError("output basename must equal the explicit run ID")
    result={"output":root,"source":ROOT,"workers":args.workers,"run_id":args.run_id,
            "argv":sys.argv[1:]}
    for name in ("kit","release5e","release5f"):
        path=getattr(args,name).resolve(strict=True)
        if path.is_relative_to(root) or root.is_relative_to(path):
            raise ValueError("output cannot overlap read-only inputs")
        result[name]=path
    return result


def execute(stage,context,parent,resume):
    target=context["output"]/"stages"/stage
    identity=run.fingerprint(stage,context,parent)
    if target.exists():
        old=run.stage_record(target)
        if not resume:
            raise ValueError(f"{stage} already published. Use --resume to compare dependencies.")
        if old["identity"]==identity:
            checked=independent(stage,target,context)
            if run.encoded(checked)!=run.encoded(old["verification"]):
                raise ValueError(f"{stage} resumed result differs from its receipt")
            print(stage,"reopened",old["result"]["decision"],flush=True)
            return old
    scratch=Path(mkdtemp(prefix=stage+"-",dir=context["output"]/ "attempts"))
    started=perf_counter()
    try:
        result=hook(stage,"stage")(stage,scratch,context)
        if result["decision"] not in {"ACCEPT","PARTIAL","REJECT","BLOCKED"}:
            raise ValueError(f"invalid stage disposition {result}")
        receipt=independent(stage,scratch,context)
    except Exception as error:
        run.write(scratch/"failure.json",run.seal({"stage":stage,"code":type(error).__name__,"error":str(error),
                                                   "identity":identity}))
        raise
    record=run.seal({"schema":"uru.through-02g.stage.v1","stage":stage,"identity":identity,
                     "result":result,"verification":receipt,"command":context["argv"],
                     "elapsed_s":perf_counter()-started,"files":run.inventory(scratch)})
    run.write(scratch/"stage.json",record)
    if target.exists():
        stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        target.rename(context["output"]/"attempts"/f"{stage}-superseded-{stamp}")
    scratch.rename(target)
    print(stage,"published",result["decision"],flush=True)
    return run.stage_record(target)


def parse():
    parser=ArgumentParser(description=__doc__)
    for name in ("kit","release5e","release5f","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--stage",choices=(*run.STAGES,"all"),default="all")
    parser.add_argument("--resume",action="store_true")
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    if not 1<=args.workers<=32:
        parser.error("workers must be between 1 and 32")
    return args


def main():
    args=parse()
    ctx=context_from(args)
    authority=run.inputs(ctx)
    stages=run.STAGES if args.stage=="all" else (args.stage,)
    if args.dry_run:
        print("Run",args.run_id,"stages",*stages,"output",ctx["output"])
        return
    ctx["output"].mkdir(parents=True,exist_ok=True)
    for part in ("stages","attempts"):
        (ctx["output"]/part).mkdir(exist_ok=True)
    results={}
    for stage in stages:
        missing=[key for key in run.DEPENDENCIES[stage]
                 if results.get(key) in ("ERROR","BLOCKED") or not (ctx["output"]/"stages"/key).is_dir()]
        if missing:
            print(stage,"dependency not published",*missing,flush=True)
            results[stage]="BLOCKED"
            continue
        try:
            results[stage]=execute(stage,ctx,authority,args.resume)["result"]["decision"]
        except Exception as error:
            if args.stage!="all":
                raise
            print(stage,type(error).__name__,str(error),file=sys.stderr,flush=True)
            results[stage]="ERROR"
    if any(state in ("ERROR","BLOCKED") for state in results.values()):
        raise SystemExit(f"Run retained unresolved stage errors: {results}")


if __name__=="__main__":
    main()
