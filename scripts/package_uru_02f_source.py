#!/usr/bin/env python3
"""Seal the exact 02E parent overlay and the 02F source changes."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

BASE="7224bb72973600aa3d7a95a44724583a48551c7e"
ROOT=Path(__file__).resolve().parents[1]
BRANCH="research/uru-02f-kinematics"
LAB="docs/paper/interactive/pointing_lab/"
RETAINED_EDITS={LAB+"index.html",LAB+"workspace_atlas/index.html"}
EXACT_NEW={LAB+"uru_02f_route.js"}
METADATA={"manifest.json","parent-02e-source-manifest.json","parent-contract.json","02F_SOURCE_SHA256SUMS"}


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(value: Any) -> bytes:
    return (json.dumps(value,allow_nan=False,sort_keys=True,indent=2)+"\n").encode()


def git(*args: str) -> bytes:
    return subprocess.check_output(("git","-C",str(ROOT),*args))


def names(raw: bytes) -> set[str]:
    return {x.decode() for x in raw.split(b"\0") if x}


def safe_name(name: str) -> bool:
    parts=PurePosixPath(name).parts
    return bool(parts) and not (name.startswith("/") or "\\" in name or ".." in parts or
                               any(p.startswith(".") for p in parts))


def new_path(name: str) -> bool:
    pure=PurePosixPath(name)
    return safe_name(name) and (
        name in EXACT_NEW or
        name.startswith(("configs/uru_02f/",LAB+"uru_02f/",
                         "src/grashof_workspace/pointing_families/uru_02f/",
                         "tests/test_uru_02f_","docs/pointing_program/02F_"))
        or pure.parts[0]=="scripts" and len(pure.parts)==2 and "uru_02f" in pure.name
    )


def kit_contract(path: Path) -> bytes:
    with zipfile.ZipFile(path) as kit:
        files=kit.namelist()
        if len(set(files))!=len(files) or any(not p.startswith("URU_02F/") or not safe_name(p) for p in files):
            raise ValueError("unexpected input kit member")
        included={"URU_02F/SHA256SUMS"}
        for line in kit.read("URU_02F/SHA256SUMS").decode().splitlines():
            value,name=line.split("  ",1)
            name="URU_02F/"+name
            if name in included or sha(kit.read(name))!=value:
                raise ValueError(f"kit file is duplicated or altered: {name}")
            included.add(name)
        if included!=set(files):
            raise ValueError("kit inventory does not match its published ledger")
        return kit.read("URU_02F/contracts/parent.json")


def package(kit: Path,parent: Path,output: Path, *, seed: Path | None=None, freeze: Path | None=None) -> None:
    if git("rev-parse","HEAD").decode().strip()!=BASE or git("branch","--show-current").decode().strip()!=BRANCH:
        raise ValueError("run from the verified 02F worktree at the common base")
    contract_raw=kit_contract(kit)
    contract=json.loads(contract_raw)
    if contract["base"]!=BASE:
        raise ValueError("attached kit does not name this base")
    parent_source=parent/"evidence/URU_02E_Source.zip" if parent.is_dir() else parent
    parent_bytes=parent_source.read_bytes()
    if sha(parent_bytes)!=contract["files"]["evidence/URU_02E_Source.zip"]:
        raise ValueError("02E source archive differs from the parent contract")
    with zipfile.ZipFile(parent_source) as archive:
        parent_manifest_raw=archive.read("manifest.json")
        stage=json.loads(parent_manifest_raw)
        baseline=stage["files"]
        if stage["base"]!=BASE or len(baseline)!=188 or len(stage["inherited"])!=159:
            raise ValueError("02E inherited source inventory differs")
        for name,spec in baseline.items():
            if not safe_name(name) or sha(archive.read("overlay/"+name))!=spec["sha256"]:
                raise ValueError(f"invalid inherited overlay: {name}")

    tracked=names(git("diff","HEAD","--name-only","-z","--"))
    untracked=names(git("ls-files","--others","--exclude-standard","-z"))
    extra=(tracked|untracked)-set(baseline)
    unrelated=[name for name in extra if not new_path(name) and not name.startswith("results/")]
    if unrelated:
        raise ValueError(f"unexpected paths outside the 02F scope: {sorted(unrelated)}")
    overlay=set(baseline)|{name for name in extra if new_path(name)}
    members={}
    files={}
    changed={}
    for name in sorted(overlay):
        path=ROOT/name
        if not safe_name(name) or path.resolve()!=path or not path.is_file():
            raise ValueError(f"unexpected source path: {name}")
        raw=path.read_bytes()
        digest=sha(raw)
        mode=bool(path.stat().st_mode&0o111)
        inherited=baseline.get(name)
        if inherited and (digest!=inherited["sha256"] or mode!=inherited["executable"]):
            if name not in RETAINED_EDITS:
                raise ValueError(f"unexpected change to inherited source: {name}")
            changed[name]={"sha256":digest,"parent_sha256":inherited["sha256"]}
        members[name]=raw
        files[name]={"sha256":digest,"executable":mode}
    inputs={"inputs/URU_02F_Codex_Package.zip":sha(kit.read_bytes())}
    if seed:
        inputs["blind/composition.json"]=sha(seed.read_bytes())
    if freeze:
        inputs["blind-freeze.json"]=sha(freeze.read_bytes())
    manifest={
        "schema":"uru.02f.source-overlay.v1","base":BASE,"branch":BRANCH,
        "parent_branch":stage["branch"],"parent_source_archive_sha256":sha(parent_bytes),
        "parent_contract_sha256":sha(contract_raw),
        "parent_manifest_sha256":sha(parent_manifest_raw),
        "inherited":baseline,"changed_parent_files":changed,
        "new_files":sorted(overlay-set(baseline)),"files":files,"published_inputs":inputs,
    }
    ledger="".join(f"{spec['sha256']}  overlay/{name}\n" for name,spec in files.items()).encode()
    with zipfile.ZipFile(output,"x",zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        metadata={"manifest.json":canonical(manifest),"parent-02e-source-manifest.json":parent_manifest_raw,
                  "parent-contract.json":contract_raw,"02F_SOURCE_SHA256SUMS":ledger}
        for name,raw in metadata.items():
            archive.writestr(zipfile.ZipInfo(name),raw,compress_type=zipfile.ZIP_DEFLATED)
        for name,raw in members.items():
            info=zipfile.ZipInfo("overlay/"+name)
            info.create_system=3
            info.external_attr=(0o100755 if files[name]["executable"] else 0o100644)<<16
            archive.writestr(info,raw,compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        inventory=METADATA|{"overlay/"+n for n in files}
        if len(archive.namelist())!=len(inventory) or set(archive.namelist())!=inventory:
            raise ValueError("sealed source inventory differs")
        for name,spec in files.items():
            if sha(archive.read("overlay/"+name))!=spec["sha256"] or sha((ROOT/name).read_bytes())!=spec["sha256"]:
                raise ValueError(f"source bytes changed while sealing: {name}")
    print(f"{output}: {len(files)} files; {len(baseline)} inherited, {len(changed)} edited in 02F")


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("kit","parent","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--seed",type=Path)
    parser.add_argument("--freeze",type=Path)
    args=parser.parse_args()
    package(args.kit,args.parent,args.output,seed=args.seed,freeze=args.freeze)


if __name__=="__main__":
    main()
