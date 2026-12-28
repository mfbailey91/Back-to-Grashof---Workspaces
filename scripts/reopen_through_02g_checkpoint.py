#!/usr/bin/env python3
"""Adopt one earlier through-02G stage after its scientific evidence reopens.

The only admitted code difference is the orchestration script. Measurements
and scientific results remain the values recorded in the original stage.
"""
from argparse import ArgumentParser
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from shutil import copy2
import os
import re
import subprocess
import sys
from tempfile import mkdtemp
from time import perf_counter

from grashof_workspace.pointing_families.uru_02g_atlas import run_state as run
from uru_through_02g import context_from, independent


RUNNER = "scripts/uru_through_02g.py"
KIT_LEDGER = "2e780366dded5747ba56cd17e5c170babc4bdb207746d8ce9d3d5b7da301e811"
OUTER_METADATA = {"sha256", "identity", "elapsed_s", "command", "provenance"}
FOCUSED_LOG = "focused-tests.log"
PYTEST_ELAPSED = re.compile(rb"(?m)^(?P<passed>[1-9][0-9]* passed) in [0-9]+\.[0-9]+s(?P<newline>\n?)\Z")


def stage_receipt(path, stage):
    """Read unpublished or preserved stage slots without trusting folder names."""
    receipt = run.reopen(run.read(path/"stage.json"))
    identity = run.reopen(receipt["identity"])
    if (receipt["schema"] != "uru.through-02g.stage.v1" or receipt["stage"] != stage
            or identity["stage"] != stage or set(identity["dependencies"]) != set(run.DEPENDENCIES[stage])
            or receipt["files"] != run.inventory(path, ("stage.json",))):
        raise ValueError(f"invalid {stage} stage checkpoint at {path}")
    return receipt


def equal_identity(prior, current, stage):
    """Require exact scientific inputs, methods, study policy and worker policy."""
    absent = set(prior["source"]) ^ set(current["source"])
    changed = {name for name in prior["source"].keys() & current["source"].keys()
               if prior["source"][name] != current["source"][name]}
    if absent or changed - {RUNNER}:
        differences = sorted(absent | (changed - {RUNNER}))
        raise ValueError(f"{stage} scientific source changed: {', '.join(differences)}")
    omit = {"source", "dependencies", "sha256"}
    if ({k:v for k,v in prior.items() if k not in omit}
            != {k:v for k,v in current.items() if k not in omit}):
        raise ValueError(f"{stage} physical inputs, work policy or identity changed")
    if prior["dependencies"].keys() != current["dependencies"].keys():
        raise ValueError(f"{stage} dependency roster changed")


def normalized_focus(raw):
    """Remove only the measured seconds on the final successful pytest line."""
    footer = PYTEST_ELAPSED.search(raw)
    if footer is None:
        raise ValueError("focused suite lacks a canonical successful elapsed footer")
    return (PYTEST_ELAPSED.sub(rb"\g<passed>\g<newline>",raw),
            int(footer["passed"].split()[0]))


def equal_payload(prior,current,stage,old_path,current_path):
    scientific = lambda row: {key:value for key,value in row.items() if key not in OUTER_METADATA}
    before,after = scientific(prior),scientific(current)
    normalization = None
    if (stage=="F1a" and FOCUSED_LOG in before["files"] and FOCUSED_LOG in after["files"]
            and before["files"][FOCUSED_LOG]!=after["files"][FOCUSED_LOG]):
        logs = (old_path/FOCUSED_LOG,current_path/FOCUSED_LOG)
        left,right = (path.read_bytes() for path in logs)
        a,b = ({"sha256":sha256(raw).hexdigest(),"bytes":len(raw)} for raw in (left,right))
        if a != before["files"][FOCUSED_LOG] or b != after["files"][FOCUSED_LOG]:
            raise ValueError("focused test log bytes differ from their saved inventory")
        left_word,count = normalized_focus(left)
        right_word,_ = normalized_focus(right)
        if left_word != right_word:
            raise ValueError("focused test results differ after removing elapsed time")
        before["files"] = {k:v for k,v in before["files"].items() if k!=FOCUSED_LOG}
        after["files"] = {k:v for k,v in after["files"].items() if k!=FOCUSED_LOG}
        normalization = {"file":FOCUSED_LOG,"before_sha256":a["sha256"],"current_sha256":b["sha256"],
                         "normalized_sha256":sha256(left_word).hexdigest(),"count":count}
    if before != after:
        raise ValueError(f"{stage} scientific files, outcome or prior verification changed")
    return normalization


def reopen_focus(normalized,context,checked):
    if checked["work"]["tests"]!=normalized["count"]:
        raise ValueError("F1a checked test denominator differs from the admitted log")
    source=context["source"]
    env=dict(os.environ,PYTHONPATH=os.pathsep.join(str(source/part) for part in ("src","scripts")),
             PYTHONDONTWRITEBYTECODE="1")
    command=(sys.executable,"-m","pytest","-p","no:cacheprovider","-o","addopts=","-q",
             "tests/test_uru_02f5f1_foundation.py")
    result=subprocess.run(command,cwd=source,env=env,capture_output=True,check=True)
    observed,count=normalized_focus(result.stdout+result.stderr)
    if count!=normalized["count"] or sha256(observed).hexdigest()!=normalized["normalized_sha256"]:
        raise ValueError("F1a fresh focused replay differs after removing elapsed time")
    return {**normalized,"fresh_replay":True}


def independent_result(stage,path,context):
    result = independent(stage,path,context)
    if result is not True and (not isinstance(result,dict) or not result):
        raise ValueError(f"{stage} did not yield an independent verification receipt")
    return result


class Audit:
    def __init__(self, context, authority):
        self.context = context
        self.authority = authority
        self.root = context["output"]
        self.checked = set()
        self.controls = []

    def archived(self,stage,wanted):
        current = self.root/"stages"/stage
        candidates = (current,*sorted((self.root/"attempts").glob(stage+"-*")))
        for path in candidates:
            if path.is_symlink() or not (path/"stage.json").is_file():
                continue
            raw = run.read(path/"stage.json")
            if raw.get("sha256") == wanted:
                received = stage_receipt(path,stage)
                if received["sha256"] == wanted:
                    return path,received
        raise ValueError(f"preserved {stage} receipt {wanted} not found")

    def dependency(self,stage,before,after):
        key = stage,before,after
        if key in self.checked:
            return
        current_path = self.root/"stages"/stage
        fresh = run.stage_record(current_path)
        if fresh["sha256"] != after:
            raise ValueError(f"{stage} current dependency was replaced during audit")
        previous_path,previous = self.archived(stage,before)
        equal_identity(previous["identity"],fresh["identity"],stage)
        normalized = equal_payload(previous,fresh,stage,previous_path,current_path)
        expected = run.fingerprint(stage,{**self.context,"workers":fresh["identity"]["workers"]},self.authority)
        if expected != fresh["identity"]:
            raise ValueError(f"{stage} current dependency is stale")
        self.dependencies(previous["identity"],fresh["identity"])
        checked = independent_result(stage,current_path,self.context)
        if run.encoded(checked) != run.encoded(fresh["verification"]):
            raise ValueError(f"{stage} independently checked dependency disagrees with both sealed versions")
        control={"stage":stage,"before":before,"current":after,
                 "previous_path":previous_path.relative_to(self.root).as_posix(),
                 "unchanged_files":len(fresh["files"])-(normalized is not None)}
        if normalized is not None:
            control["timing_normalization"]=reopen_focus(normalized,self.context,checked)
        self.controls.append(control)
        self.checked.add(key)

    def dependencies(self,before,after):
        for stage,prior in before["dependencies"].items():
            self.dependency(stage,prior,after["dependencies"][stage])


def adopt(stage, origin, context, *, publish=False):
    started = perf_counter()
    run_root = context["output"]
    target = run_root/"stages"/stage
    attempts = run_root/"attempts"
    if origin != target and (origin.parent != attempts or not origin.name.startswith(stage+"-")):
        raise ValueError("origin must be the live stage or a preserved attempt within this same run")
    if not origin.is_dir() or origin.is_symlink() or not attempts.is_dir() or attempts.is_symlink():
        raise ValueError("stage or attempts directory is unavailable")
    if target.is_symlink() or (target.exists() and target != origin):
        raise ValueError("an unrelated current stage occupies the destination")
    if run.sha(context["kit"]/"SHA256SUMS") != KIT_LEDGER:
        raise ValueError("different through-02G acceptance kit")
    authority = run.inputs(context)
    old = stage_receipt(origin,stage)
    fresh = run.fingerprint(stage,context,authority)
    equal_identity(old["identity"],fresh,stage)
    audit = Audit(context,authority)
    audit.dependencies(old["identity"],fresh)
    checked = independent_result(stage,origin,context)
    if run.encoded(checked) != run.encoded(old["verification"]):
        raise ValueError(f"{stage} hardened readback differs from its original receipt")
    if old["identity"] == fresh and target == origin:
        return {"mode":"already-current","stage":stage,"origin":old["sha256"],
                "verified":checked,"dependencies":audit.controls}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    previous_path = (attempts/f"{stage}-before-adoption-{stamp}") if origin == target else origin
    provenance = {"method":"uru.through-02g.reopen-stage.v1","original_stage":old["sha256"],
                  "original_identity":old["identity"]["sha256"],"original_command":old["command"],
                  "original_elapsed_s":old["elapsed_s"],
                  "retained_at":previous_path.relative_to(run_root).as_posix(),
                  "dependencies":audit.controls,"produced_new_science":False}
    if not publish:
        return {"mode":"read-only-audit","stage":stage,"original":old["sha256"],
                "work_files":len(old["files"]),"decision":old["result"]["decision"],
                "verified":checked,"provenance":provenance}
    scratch = Path(mkdtemp(prefix=stage+"-adoption-",dir=attempts))
    for name in old["files"]:
        src = origin/name
        dst = scratch/name
        dst.parent.mkdir(parents=True,exist_ok=True)
        copy2(src,dst)
    independent_copy = independent_result(stage,scratch,context)
    if (run.inventory(scratch) != old["files"] or run.encoded(independent_copy) != run.encoded(checked)
            or stage_receipt(origin,stage)["sha256"] != old["sha256"]
            or run.fingerprint(stage,context,authority) != fresh):
        raise ValueError(f"{stage} copied payload or dependencies moved before publication")
    record = run.seal({**{k:v for k,v in old.items() if k not in OUTER_METADATA},
                       "identity":fresh,"command":context["argv"],"elapsed_s":perf_counter()-started,
                       "provenance":provenance})
    run.write(scratch/"stage.json",record)
    if origin == target:
        origin.rename(previous_path)
    else:
        if target.exists():
            raise ValueError(f"{stage} destination was populated during the readback")
    try:
        scratch.rename(target)
    except OSError:
        if origin == target and not target.exists() and previous_path.is_dir():
            previous_path.rename(target)
        raise
    verified = run.stage_record(target)
    if verified["sha256"] != record["sha256"]:
        raise ValueError(f"{stage} published record differs from the audited copy")
    return {"mode":"reopened-existing-measurement","stage":stage,"original":old["sha256"],
            "current":verified["sha256"],"decision":verified["result"]["decision"],
            "verified":independent_copy,"provenance":provenance}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("kit","release5e","release5f","output","origin"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--stage",choices=run.STAGES[1:-1],required=True)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--publish",action="store_true",help="publish the independently reopened record")
    args = parser.parse_args()
    if not 1 <= args.workers <= 32:
        parser.error("workers out of range")
    context = context_from(args)
    if args.origin.is_symlink():
        parser.error("stage origin must be an actual directory, not a symlink")
    result = adopt(args.stage,args.origin.resolve(strict=True),context,publish=args.publish)
    print(run.encoded(run.seal(result)).decode(),end="")


if __name__=="__main__":
    main()
