#!/usr/bin/env python3
"""Seal an additive 02F2 overlay onto the verified 02F1 source inventory."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

BASE="7224bb72973600aa3d7a95a44724583a48551c7e"
BRANCH="research/uru-02f2-interactive-atlas"
ROOT=Path(__file__).resolve().parents[1]
LAB="docs/paper/interactive/pointing_lab/"
EDITS={LAB+n for n in (
    "index.html","enhancements.js","lab_workspace_view.js","uru_request.js","uru_ui.js",
    "v2_direction_sphere.js","v2_preview.js","workspace_atlas/index.html",
    "workspace_atlas/gallery.js","workspace_atlas/check_gallery.cjs","workspace_atlas/mesh_view.js",
)}


def sha(value):
    return hashlib.sha256(value).hexdigest()


def encode(value):
    return (json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+"\n").encode()


def safe(name):
    path=PurePosixPath(name)
    return bool(path.parts) and not path.is_absolute() and "\\" not in name and all(
        not part.startswith(".") for part in path.parts)


def ours(name):
    return safe(name) and (name.startswith((LAB+"uru_02f2/","src/grashof_workspace/pointing_families/uru_02f2/",
                    "configs/uru_02f2/","tests/test_uru_02f2_","docs/pointing_program/02F2_"))
                    or name==LAB+"workspace_atlas/uru_02f2_gallery.js"
                    or name.startswith("scripts/") and "uru_02f2" in PurePosixPath(name).name)


def git(*args):
    return subprocess.check_output(("git","-C",str(ROOT),*args))


def entry(path):
    return {"sha256":sha(path.read_bytes()),"executable":bool(path.stat().st_mode & 0o111)}


def write(z,name,raw,executable=False):
    meta=zipfile.ZipInfo(name)
    meta.create_system=3
    meta.external_attr=(0o100755 if executable else 0o100644)<<16
    z.writestr(meta,raw,compress_type=zipfile.ZIP_DEFLATED)


def build(parent,contract,output):
    if (git("rev-parse","HEAD").decode().strip()!=BASE
            or git("branch","--show-current").decode().strip()!=BRANCH):
        raise ValueError("run from the isolated 02F2 branch at the pinned base")
    ancestor=parent/"evidence/URU_02F1_Source.zip"
    expected=json.loads(contract.read_bytes())["fingerprints"]
    for name,want in expected.items():
        if sha((parent/name).read_bytes())!=want:
            raise ValueError(f"parent fingerprint changed: {name}")
    with zipfile.ZipFile(ancestor) as arch:
        prior=arch.read("manifest.json")
        inherited=json.loads(prior)["files"]
        required={"manifest.json","parent-02f-source-manifest.json"}|{"overlay/"+n for n in inherited}
        if len(inherited)!=273 or set(arch.namelist())!=required or len(arch.namelist())!=len(required):
            raise ValueError("parent overlay inventory differs")
        for n,f in inherited.items():
            if not safe(n) or sha(arch.read("overlay/"+n))!=f["sha256"]:
                raise ValueError(f"unverified ancestor file: {n}")
    names={n.decode() for n in (git("diff","HEAD","--name-only","-z")+git(
           "ls-files","--others","--exclude-standard","-z")).split(b"\0") if n}
    extras=names-inherited.keys()
    if any(not n.startswith("results/") and n not in EDITS and not ours(n) for n in extras):
        raise ValueError(f"out of scope changes: {sorted(n for n in extras if not n.startswith('results/') and n not in EDITS and not ours(n))}")
    files={}
    changes={}
    for n in sorted(inherited.keys() | {n for n in extras if ours(n) or n in EDITS}):
        path=ROOT/n
        if not safe(n) or path.resolve()!=path or not path.is_file():
            raise ValueError(f"unsafe or missing source file {n}")
        files[n]=entry(path)
        if n in inherited and inherited[n]!=files[n]:
            if n not in EDITS or inherited[n]["executable"]!=files[n]["executable"]:
                raise ValueError(f"out of scope inherited source edit {n}")
            changes[n]={"base":inherited[n]["sha256"],"current":files[n]["sha256"]}
    m={"schema":"uru.02f2.source.v1","base":BASE,"branch":BRANCH,"parent_sha256":expected[
            "evidence/URU_02F1_Source.zip"],"parent_manifest_sha256":sha(prior),
       "parent_release_sha256":expected["SHA256SUMS"],"inherited":inherited,"changes":changes,
       "new":sorted(files.keys()-inherited.keys()),"files":files}
    with zipfile.ZipFile(output,"x",zipfile.ZIP_DEFLATED) as archive:
        write(archive,"manifest.json",encode(m))
        write(archive,"parent-02f1-source-manifest.json",prior)
        for n,spec in files.items():
            raw=(ROOT/n).read_bytes()
            if sha(raw)!=spec["sha256"]:
                raise ValueError("source changed during sealing")
            write(archive,"overlay/"+n,raw,spec["executable"])
    verified(output)
    print(f"{len(files)} source files, {len(inherited)} inherited, {len(changes)} native edits")


def verified(source):
    with zipfile.ZipFile(source) as archive:
        m=json.loads(archive.read("manifest.json"))
        names={"manifest.json","parent-02f1-source-manifest.json"}|{"overlay/"+n for n in m["files"]}
        if set(archive.namelist())!=names or len(archive.namelist())!=len(names):
            raise ValueError("wrong source members")
        if m["base"]!=BASE or m["branch"]!=BRANCH:
            raise ValueError("unexpected base")
        for n,spec in m["files"].items():
            key="overlay/"+n
            if (not safe(n) or sha(archive.read(key))!=spec["sha256"]
                    or bool(archive.getinfo(key).external_attr>>16 & 0o111)!=spec["executable"]):
                raise ValueError(f"changed source member {n}")
    return m


def recover(source, repo, output):
    m=verified(source)
    output=output.resolve()
    output.mkdir()
    with subprocess.Popen(("git","-C",str(repo),"archive",m["base"]),stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout,mode="r|") as archive:
            archive.extractall(output,filter="data")
        if proc.wait():
            raise ValueError("could not restore the pinned Git base")
    with zipfile.ZipFile(source) as archive:
        for n,spec in m["files"].items():
            path=output/n
            if path.resolve()!=path or not path.is_relative_to(output):
                raise ValueError("unsafe recovered path")
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(archive.read("overlay/"+n))
            path.chmod(0o755 if spec["executable"] else 0o644)
            if entry(path)!=spec:
                raise ValueError("recovered files differ")
    print(f"Recovered {len(m['files'])} verified source files in {output}")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    groups=p.add_subparsers(dest="command",required=True)
    for cmd,params in (("build",("parent","contract","output")),("recover",("source","repo","output"))):
        s=groups.add_parser(cmd)
        for name in params:
            s.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    if a.command=="build":
        build(a.parent,a.contract,a.output)
    else:
        recover(a.source,a.repo,a.output)


if __name__=="__main__":
    main()
