"""Immutable stage records for the local URU through-02G campaign."""
from collections import Counter
from hashlib import file_digest
from pathlib import Path
import csv
import json
import os
import subprocess
import sys

from ..uru_02f.request import digest, encoded

BASE="49d566e2ffd6883bae433740096cf772f0b94d77"
STAGES=("00","F1a","F1b","F1c","G1","G2","G3","H1","H2","H3","02G.1","02G.2","02G.3","02G.release")
# A failed experimental hypothesis only constrains claims that need that evidence.
DEPENDENCIES={
    "00":(), "F1a":("00",), "F1b":("F1a",), "F1c":("F1a","F1b"),
    "G1":("00",), "G2":("G1",), "G3":("G1","G2"), "H1":("G3",),
    "H2":("F1b",), "H3":("H1","H2"), "02G.1":("00","F1b"),
    "02G.2":("00","02G.1"), "02G.3":("G3","H3","02G.1","02G.2"),
    "02G.release":STAGES[:-1],
}
NAMESPACE={"F":"uru_02f5f1","G":"uru_02f5g","H":"uru_02f5h"}

def sha(path):
    with Path(path).open("rb") as stream:
        return file_digest(stream,"sha256").hexdigest()

def inventory(path,exclude=()):
    found={}
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            raise ValueError(f"unexpected symlink {item}")
        name=item.relative_to(path).as_posix()
        if item.is_file() and name not in exclude and "__pycache__" not in item.parts and item.name!=".DS_Store":
            found[name]={"sha256":sha(item),"bytes":item.stat().st_size}
    return found

def read(path):
    with Path(path).open() as stream:
        def unique(fields):
            value=dict(fields)
            if len(fields)!=len(value):
                raise ValueError(f"duplicate JSON key in {path}")
            return value
        return json.load(stream,object_pairs_hook=unique)

def csv_rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))

def write(path,body):
    with path.open("xb") as stream:
        stream.write(encoded(body))

def seal(body):
    return {**body,"sha256":digest(body)}

def reopen(body):
    if body!=seal({key:value for key,value in body.items() if key!="sha256"}):
        raise ValueError("detached evidence envelope")
    return body

def check_map(path,expected):
    for name,checksum in expected.items():
        target=(path/name).resolve()
        if not target.is_relative_to(path) or target.is_symlink() or sha(target)!=checksum:
            raise ValueError(f"changed immutable input at {target}")

def check_ledger(path):
    values=(line.split("  ",1) for line in (path/"SHA256SUMS").read_text().splitlines())
    inventory={}
    for checksum,name in values:
        if name in inventory:
            raise ValueError(f"duplicate ledger entry {name}")
        inventory[name]=checksum
    check_map(path,inventory)
    return len(inventory)

def inputs(context,full=False):
    ctx=context
    expected=read(ctx["kit"]/"contracts/inputs.json")
    if expected["base"]!=BASE:
        raise ValueError("different reviewed 5F lineage")
    count=check_ledger(ctx["kit"])
    check_map(ctx["kit"]/"reference",expected["reference"])
    counts={"kit":count}
    for parent in ("release5e","release5f"):
        check_map(ctx[parent],expected[parent])
        if full:
            counts[parent]=check_ledger(ctx[parent])
    return {"base":BASE,"digests":{name:sha(ctx[name]/"SHA256SUMS")
                                  for name in ("kit","release5e","release5f")},"counts":counts}

def source_files(stage,context):
    base=context["source"]
    families=base/"src/grashof_workspace/pointing_families"
    core=families/"uru_02g_atlas"
    group=NAMESPACE.get(stage[0])
    folders=[families/group] if group else []
    specific={"02G.3":("gallery_stage.py",),"02G.release":("release_stage.py",),
              "02G.1":("mesh_stage.py","signed*.py"),
              "02G.2":("mesh_stage.py","signed*.py","inventory*.py","partial*.py")}
    if stage=="02G.3":
        folders.append(base/"docs/paper/interactive/uru_joint_workspace_atlas_02g")
    files=[path for root in folders for path in root.rglob("*") if path.is_file()
           and path.suffix in (".py",".js",".html",".css")]
    files.extend(path for pattern in specific.get(stage,()) for path in core.glob(pattern))
    if stage in ("02G.1","02G.2"):
        files.extend(path for path in core.glob("*.py") if path.name not in
                     {"gallery_stage.py","release_stage.py","run_state.py","__init__.py"})
    modules=[base/"scripts/uru_through_02g.py",core/"run_state.py"]
    files.extend(path for path in modules if path.is_file())
    return {p.relative_to(base).as_posix():sha(p) for p in sorted(set(files))}

def fingerprint(stage,context,parents):
    return seal({"stage":stage,"base":BASE,"source":source_files(stage,context),
                 "inputs":parents,"dependencies":{key:stage_record(context["output"]/ "stages"/key)["sha256"]
                       for key in DEPENDENCIES[stage]},"workers":context["workers"],
                 "numerics":{"arithmetic":"outward exact where established","process_threads":1}})

def stage_record(path):
    record=reopen(read(path/"stage.json"))
    if record["stage"]!=path.name:
        raise ValueError("stage evidence published in wrong slot")
    if record["files"]!=inventory(path,("stage.json",)):
        raise ValueError(f"stage inventory differs for {path.name}")
    return record

def git_text(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],text=True,stderr=subprocess.DEVNULL).strip()

def environment():
    from importlib.metadata import version
    from platform import platform
    return {"python":sys.version.split()[0],"platform":platform(),"libraries":{
        key:version(key) for key in ("numpy","scipy","matplotlib","pytest")},
        "threads":{key:os.environ.get(key) for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS")}}

def parent_stage(destination,context):
    fact=inputs(context,full=True)
    ctx=context
    run=[sys.executable,str(ctx["source"]/"scripts/verify_uru_02f5f.py"),
         "--release",str(ctx["release5e"]),"--output",str(ctx["release5f"]),
         "--workers",str(ctx["workers"])]
    with (destination/"parent-replay.json").open("xb") as stream:
        subprocess.run(run,check=True,stdout=stream)
    result=reopen(read(destination/"parent-replay.json"))
    if (result["gate"]!="PASS" or result["physical_registrations"]!=47034
           or result["candidate_replayed"]!=46950 or result["topology"]!={"02":2,"06":4,"10":4}):
        raise ValueError("historical comparison failed its pinned reader")
    write(destination/"inputs.json",seal(fact))
    write(destination/"environment.json",seal(environment()))
    return {"decision":"ACCEPT","summary":"Pinned 5E and 5F inventories and historical replay verified",
            "work":{"files":fact["counts"],"registrations":result["physical_registrations"]}}

def verify_parent(destination,context):
    result=reopen(read(destination/"parent-replay.json"))
    if (reopen(read(destination/"inputs.json"))!=seal(inputs(context,full=True)) or result["gate"]!="PASS"
            or result["classification"]["conflicts"] or result["classification"]["unresolved"]
            or result["physical_registrations"]!=47034 or result["candidate_replayed"]!=46950):
        raise ValueError("parent receipt changed")
    return {"registrations":result["physical_registrations"]}
