#!/usr/bin/env python3
"""Seal, verify and recover the isolated Work 02F.4A source overlay."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
import subprocess
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

BASE = "7224bb72973600aa3d7a95a44724583a48551c7e"
BRANCH = "codex/uru-02f4a-integrity"
PARENT = {
    "archive_sha256": "96247e78224b338310f9f9cc0490d952433e12617ee33453e3a270fa62b52e0f",
    "manifest_sha256": "3069c3b5aecc623ae4c25fbc78fca0c665d11d8badeb4d4762eb083544a8d3fe",
    "ledger_sha256": "e5777aaa2ea89787e4d8be0f7fdb27213f8bbbbb38dfaed2111f92d4fb3f94e2",
    "overlay_count": 415,
    "ledger_count": 1900,
}
SCHEMA = "uru.02f4a.source.v1"
ARCHIVED_PARENT = "parent-02f4-source-manifest.json"
ROOT = Path(__file__).resolve().parents[1]
LAB = "docs/paper/interactive/pointing_lab/"
FAMILIES = "src/grashof_workspace/pointing_families/"
INHERITED_EDITS = {
    LAB + name for name in (
        "enhancements.js", "index.html", "lab_workspace_view.js",
        "uru_02f2/inspection.js", "uru_02f2/lab.js", "uru_02f2/state.js",
        "uru_02f3/pointwise.js", "uru_02f4/atlas.js", "uru_02f4/replay.js",
        "workspace_atlas/gallery.js", "workspace_atlas/index.html",
        "workspace_atlas/uru_02f4_gallery.js",
    )
} | {
    "scripts/" + name for name in (
        "build_uru_02f4_lab.py",
        "check_uru_02f3a_downloads.py", "check_uru_02f3a_scenarios.py",
        "check_uru_02f4_browser.cjs", "check_uru_02f4_release_mutations.py",
        "check_uru_02f4_spatial.py", "compare_uru_02f4_grids.py",
        "reopen_uru_02f3a_study.py", "run_uru_02f4_grids.py",
        "serve_uru_02f3.py", "serve_uru_02f4.py",
    )
} | {
    FAMILIES + name for name in (
        "uru_02f3/bridge.py", "uru_02f3/circles.py", "uru_02f3/cover.py",
        "uru_02f3/directions.py", "uru_02f3/evidence.py", "uru_02f3/full.py",
        "uru_02f3/signed_view.py", "uru_02f4/atlas.py", "uru_02f4/bank.py",
        "uru_02f4/history.py", "uru_02f4/parameters.py",
    )
} | {"tests/test_uru_02f3a_evidence.py", "tests/test_uru_02f4_grids.py"}
NEW_MODULES = {FAMILIES + "uru_02f3/transfers.py"}


def require(condition, error):
    if not condition:
        raise ValueError(error)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def is_sha(value):
    return (isinstance(value, str) and len(value) == 64
            and set(value) <= set("0123456789abcdef"))


def safe(name):
    path = PurePosixPath(name)
    return (bool(path.parts) and not path.is_absolute() and path.as_posix() == name and "\\" not in name
            and all(not part.startswith(".") for part in path.parts))


def lookup(root, name):
    path = root/name
    require(safe(name) and path.resolve() == path and path.is_relative_to(root), f"unsafe file: {name}")
    return path


def allowed_addition(name):
    return (
        name in INHERITED_EDITS or name in NEW_MODULES
        or name.startswith(("docs/pointing_program/02F4A_", "configs/uru_02f4a/",
                            "tests/test_uru_02f4a", LAB+"uru_02f4a/"))
        or (name.startswith("scripts/") and "uru_02f4a" in PurePosixPath(name).name)
    )


def git(repo, *args):
    return subprocess.check_output(("git", "-C", str(repo), *args))


def entry(path):
    require(path.is_file(), f"missing source file: {path}")
    return {"sha256": file_sha(path), "executable": bool(path.stat().st_mode & 0o111)}


def check_membership(archive, inventory, extras):
    expected = set(extras) | {"overlay/"+n for n in inventory}
    require(len(archive.namelist()) == len(expected) and set(archive.namelist()) == expected,
            "source archive inventory changed")
    for name, spec in inventory.items():
        require(safe(name) and set(spec) == {"sha256", "executable"} and is_sha(spec["sha256"])
                and type(spec["executable"]) is bool, f"invalid source entry: {name}")
        info = archive.getinfo("overlay/"+name)
        archive_mode = info.external_attr >> 16
        desired_mode = stat.S_IFREG | (0o755 if spec["executable"] else 0o644)
        require(archive_mode == desired_mode and sha(archive.read(info)) == spec["sha256"],
                f"source archive content or mode changed: {name}")


def parent_inventory(raw):
    require(sha(raw) == PARENT["manifest_sha256"], "embedded 02F.4 manifest was changed")
    m = json.loads(raw)
    require(m["base"] == BASE and m["schema"] == "uru.02f4.source.v1"
            and m["branch"] == "codex/uru-02f4-atlas"
            and len(m["files"]) == PARENT["overlay_count"], "wrong 02F.4 source generation")
    return m["files"]


def verified_parent(parent):
    ledger = lookup(parent, "SHA256SUMS")
    archive = lookup(parent, "URU_02F4_Source.zip")
    require(file_sha(ledger) == PARENT["ledger_sha256"] and file_sha(archive) == PARENT["archive_sha256"],
            "pinned 02F.4 release SHA-256 mismatch")
    names = set()
    for line in ledger.read_text(encoding="utf-8").splitlines():
        value, marker, path = line.partition("  ")
        require(marker and is_sha(value) and path not in names, f"invalid inherited ledger row: {line}")
        require(file_sha(lookup(parent, path)) == value, f"inherited release bytes changed: {path}")
        names.add(path)
    require("URU_02F4_Source.zip" in names and len(names) == PARENT["ledger_count"],
            "02F.4 parent source inventory or release row count differs")
    with zipfile.ZipFile(archive) as bundle:
        raw = bundle.read("manifest.json")
        inherited = parent_inventory(raw)
        check_membership(bundle, inherited, {"manifest.json", "parent-02f3a-source-manifest.json"})
    return raw, inherited, len(names)


def differences(current, inherited):
    require(set(inherited) <= set(current), "inherited source entry was removed")
    changes = {}
    for name in sorted(inherited):
        if current[name] == inherited[name]:
            continue
        require(name in INHERITED_EDITS and current[name]["executable"] == inherited[name]["executable"],
                f"out-of-scope inherited source edit: {name}")
        changes[name] = {"parent": inherited[name]["sha256"], "current": current[name]["sha256"]}
    additions = sorted(set(current)-set(inherited))
    for name in additions:
        require(safe(name) and allowed_addition(name), f"out-of-scope successor entry: {name}")
    return changes, additions


def write(archive, name, raw, executable=False):
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
    archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED)


def build(parent, output):
    require(git(ROOT, "rev-parse", "HEAD").decode().strip() == BASE
            and git(ROOT, "branch", "--show-current").decode().strip() == BRANCH,
            "build requires the isolated 02F.4A branch at its pinned base")
    raw, inherited, ledger_rows = verified_parent(parent)
    git_names = git(ROOT, "diff", "HEAD", "--name-only", "-z")+git(
        ROOT, "ls-files", "--others", "--exclude-standard", "-z")
    touched = {name.decode() for name in git_names.split(b"\0") if name}
    extras = {name for name in touched-set(inherited) if not name.startswith("results/")}
    current = {name: entry(lookup(ROOT, name)) for name in sorted(set(inherited) | extras)}
    changes, additions = differences(current, inherited)
    manifest = {"schema": SCHEMA, "base": BASE, "branch": BRANCH, "parent": PARENT, "files": current,
                "changes": changes, "added": additions}
    with tempfile.TemporaryDirectory(prefix=".02f4a-source-", dir=output.parent) as scratch:
        candidate = Path(scratch)/"source.zip"
        with zipfile.ZipFile(candidate, "x") as bundle:
            write(bundle, "manifest.json", encode(manifest))
            write(bundle, ARCHIVED_PARENT, raw)
            for name, spec in current.items():
                path = lookup(ROOT, name)
                original = path.read_bytes()
                require(sha(original) == spec["sha256"] and entry(path) == spec,
                        f"source changed during sealing: {name}")
                write(bundle, "overlay/"+name, original, executable=spec["executable"])
        verify(candidate)
        os.link(candidate, output)
    print(f"{len(current)} source files, {len(inherited)} inherited, {len(changes)} edits, "
          f"{len(additions)} additions, {ledger_rows} verified parent release files")
    print(f"SHA-256 {file_sha(output)}  {output}")


def verify(source):
    with zipfile.ZipFile(source) as archive:
        m = json.loads(archive.read("manifest.json"))
        inherited = parent_inventory(archive.read(ARCHIVED_PARENT))
        require((m["schema"], m["base"], m["branch"], m["parent"]) == (SCHEMA, BASE, BRANCH, PARENT),
                "wrong 02F.4A source or parent identity")
        check_membership(archive, m["files"], {"manifest.json", ARCHIVED_PARENT})
        changes, additions = differences(m["files"], inherited)
        require(m["changes"] == changes and m["added"] == additions, "source change ledger was altered")
    return m


def recover(source, repo, output):
    m = verify(source)
    require(git(repo, "rev-parse", m["base"]+"^{commit}").decode().strip() == BASE,
            "repository does not contain the pinned base")
    output.mkdir()
    with subprocess.Popen(("git", "-C", str(repo), "archive", m["base"]), stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as tree:
            tree.extractall(output, filter="data")
        require(proc.wait() == 0, "could not extract the pinned base")
    with zipfile.ZipFile(source) as archive:
        for name, spec in m["files"].items():
            path = lookup(output, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read("overlay/"+name))
            path.chmod(0o755 if spec["executable"] else 0o644)
            require(entry(path) == spec, f"recovered file differed: {name}")
    require(not (output/".git").exists(), "recovery unexpectedly has Git metadata")
    print(f"Recovered {len(m['files'])} verified source files from {m['base']} in {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for command, names in (("build", ("parent", "output")), ("verify", ("source",)),
                           ("recover", ("source", "repo", "output"))):
        sub = commands.add_parser(command)
        for name in names:
            sub.add_argument("--"+name, required=True, type=lambda p: Path(p).expanduser().resolve())
    args = parser.parse_args()
    if args.operation == "build":
        build(args.parent, args.output)
    elif args.operation == "recover":
        recover(args.source, args.repo, args.output)
    else:
        manifest = verify(args.source)
        print(f"Verified {len(manifest['files'])} source files and pinned 02F.4 manifest")
        print(f"SHA-256 {file_sha(args.source)}  {args.source}")


if __name__ == "__main__":
    main()
