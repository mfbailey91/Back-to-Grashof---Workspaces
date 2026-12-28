#!/usr/bin/env python3
"""Seal a Git tree delta and recover it over its exact pinned parent."""
from __future__ import annotations

import argparse
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import tarfile
import zipfile

from package_uru_02f4a_source import check_membership, encode, entry, git, lookup, require, sha, write

SCHEMA = "uru.pointing.source-checkpoint.v1"
OID = re.compile(r"[0-9a-f]{40}")
SOURCE = ("configs/", "docs/", "scripts/", "src/", "tests/", "results/pointing_program/")


def tree(repo, spec):
    return git(repo, "rev-parse", spec+"^{tree}").decode().strip()


def files(repo, parent, checkpoint):
    changes = git(repo, "diff-tree", "--no-commit-id", "-r", "--name-status", "-z",
                  "--no-renames", parent, checkpoint).split(b"\0")
    require(changes[-1:] == [b""] and len(changes)>1 and len(changes)%2==1, "expected a nonempty source delta")
    result={}
    for status, raw in zip(changes[:-1:2], changes[1:-1:2], strict=True):
        name=raw.decode()
        require(status in {b"A",b"M"} and name.startswith(SOURCE), f"unexpected change {name}")
        line=git(repo,"ls-tree",checkpoint,"--",name).split(b"\t",1)[0].split()
        require(len(line)==3 and line[0] in {b"100644",b"100755"} and line[1]==b"blob",
                f"expected a regular source file {name}")
        result[name]=(git(repo,"cat-file","blob",line[2].decode()),line[0]==b"100755")
    return result


def build(repo,parent,checkpoint,output):
    require(OID.fullmatch(parent) is not None and
            git(repo,"rev-parse",parent+"^{commit}").decode().strip()==parent,"use the complete parent commit")
    checkpoint=tree(repo,checkpoint)
    delta=files(repo,parent,checkpoint)
    inventory={name:{"sha256":sha(raw),"executable":mode} for name,(raw,mode) in delta.items()}
    manifest={"schema":SCHEMA,"parent_commit":parent,"source_tree":checkpoint,"files":inventory}
    with zipfile.ZipFile(output,"x") as bundle:
        write(bundle,"manifest.json",encode(manifest))
        for name,(raw,mode) in sorted(delta.items()):
            write(bundle,"overlay/"+name,raw,executable=mode)
    verify(output,repo)


def verify(source,repo=None):
    import json

    with zipfile.ZipFile(source) as bundle:
        manifest=json.loads(bundle.read("manifest.json"))
        require(set(manifest)=={"schema","parent_commit","source_tree","files"} and manifest["schema"]==SCHEMA and
                all(OID.fullmatch(manifest[k]) for k in ("parent_commit","source_tree")),"invalid checkpoint envelope")
        inventory=manifest["files"]
        require(inventory and all(n.startswith(SOURCE) for n in inventory),"invalid checkpoint scope")
        check_membership(bundle,inventory,{"manifest.json"})
        if repo is not None:
            parent,target=(manifest[k] for k in ("parent_commit","source_tree"))
            require(git(repo,"rev-parse",parent+"^{commit}").decode().strip()==parent,"parent mismatch")
            delta=files(repo,parent,target)
            require(set(inventory)==set(delta) and all(
                inventory[n]=={"sha256":sha(raw),"executable":mode} for n,(raw,mode) in delta.items()
            ),"overlay does not reproduce its published Git tree")
    print(f"Verified {len(inventory)} checkpoint files from {manifest['parent_commit']} to tree {manifest['source_tree']}")
    return manifest


def recover(source,repo,output):
    manifest=verify(source)
    parent=manifest["parent_commit"]
    require(git(repo,"rev-parse",parent+"^{commit}").decode().strip()==parent,"repository lacks the pinned parent")
    output.mkdir()
    with subprocess.Popen(("git","-C",str(repo),"archive",parent),stdout=subprocess.PIPE) as process:
        with tarfile.open(fileobj=process.stdout,mode="r|") as archive:
            archive.extractall(output,filter="data")
        require(process.wait()==0,"could not extract pinned parent")
    with zipfile.ZipFile(source) as bundle:
        for name,spec in manifest["files"].items():
            path=lookup(output,name)
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(bundle.read("overlay/"+name))
            path.chmod(stat.S_IMODE(0o755 if spec["executable"] else 0o644))
            require(entry(path)==spec,f"recovered source differs at {name}")
    require(not (output/".git").exists(),"unexpected Git metadata")
    print(f"Recovered checkpoint into {output}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="operation",required=True)
    p=commands.add_parser("build")
    p.add_argument("--repo",type=Path,required=True)
    p.add_argument("--parent",required=True)
    p.add_argument("--checkpoint",required=True)
    p.add_argument("--output",type=Path,required=True)
    for operation in ("verify","recover"):
        p=commands.add_parser(operation)
        p.add_argument("--source",type=Path,required=True)
        p.add_argument("--repo",type=Path,required=operation=="recover")
        if operation=="recover":
            p.add_argument("--output",type=Path,required=True)
    args=vars(parser.parse_args())
    operation=args.pop("operation")
    globals()[operation](**{k:(v.resolve() if isinstance(v,Path) else v) for k,v in args.items()})


if __name__=="__main__":
    main()
