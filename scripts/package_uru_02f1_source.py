#!/usr/bin/env python3
"""Seal the 02F.1 source overlay and recover it onto the pinned Git base."""
from __future__ import annotations

import argparse
import json
import subprocess
import tarfile
import zipfile
from pathlib import Path

from package_uru_02f_source import BASE, LAB, ROOT, canonical, git, names, safe_name, sha

BRANCH = "research/uru-02f1-analytical-closure"
ROUTES = (LAB+"index.html", LAB+"workspace_atlas/index.html")


def fresh(name):
    return safe_name(name) and (name.startswith((LAB+"uru_02f1/", "docs/pointing_program/02F1_",
          "src/grashof_workspace/pointing_families/uru_02f1/", "tests/test_uru_02f1_"))
          or name == LAB+"uru_02f1_route.js" or name.startswith("scripts/") and "uru_02f1" in Path(name).name)


def write_member(archive, name, raw, executable=False):
    info = zipfile.ZipInfo(name)
    info.create_system = 3
    info.external_attr = (0o100755 if executable else 0o100644) << 16
    archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED)


def package(parent, kit, output):
    if git("rev-parse", "HEAD").decode().strip() != BASE or git("branch", "--show-current").decode().strip() != BRANCH:
        raise ValueError("source overlay must come from the isolated 02F1 worktree")
    ledger = dict(reversed(line.split("  ", 1)) for line in (parent / "SHA256SUMS").read_text().splitlines())
    old = parent / "evidence/URU_02F_Source.zip"
    parent_bytes = old.read_bytes()
    if sha(parent_bytes) != ledger["evidence/URU_02F_Source.zip"]:
        raise ValueError("parent source archive changed")
    with zipfile.ZipFile(old) as archive:
        raw_manifest = archive.read("manifest.json")
        inherited = json.loads(raw_manifest)["files"]
        if len(inherited) != 218:
            raise ValueError("parent overlay count changed")
        original_routes = {n: archive.read("overlay/"+n).decode().splitlines() for n in ROUTES}
        for n, spec in inherited.items():
            if sha(archive.read("overlay/"+n)) != spec["sha256"]:
                raise ValueError(f"parent source changed: {n}")
    extras = (names(git("diff", "HEAD", "--name-only", "-z"))
              | names(git("ls-files", "--others", "--exclude-standard", "-z"))) - inherited.keys()
    if any(not fresh(name) and not name.startswith("results/") for name in extras):
        raise ValueError("unexpected work outside the 02F1 source scope")
    added = sorted(n for n in extras if fresh(n))
    changes = {}
    entries = {}
    payloads = {}
    for n in sorted((*inherited.keys(), *added)):
        path = ROOT / n
        if not safe_name(n) or path.resolve() != path or not path.is_file():
            raise ValueError(f"unsafe source path: {n}")
        raw = path.read_bytes()
        entry = {"sha256": sha(raw), "executable": bool(path.stat().st_mode & 0o111)}
        if n in inherited and entry != inherited[n]:
            if n not in ROUTES or entry["executable"] != inherited[n]["executable"]:
                raise ValueError(f"unrelated inherited edit: {n}")
            lines = raw.decode().splitlines()
            delta = [line for line in lines if "02f1" in line.lower()]
            if not delta or [line for line in lines if line not in delta] != original_routes[n]:
                raise ValueError(f"inherited route changed beyond the 02F1 link: {n}")
            changes[n] = {"before": inherited[n]["sha256"], "after": entry["sha256"]}
        entries[n], payloads[n] = entry, raw
    manifest = {"schema": "uru.02f1.source-overlay.v1", "base": BASE, "branch": BRANCH,
                "parent_archive_sha256": sha(parent_bytes), "parent_manifest_sha256": sha(raw_manifest),
                "kit_sha256": sha(kit.read_bytes()), "inherited": inherited,
                "changed_parent": changes, "new_files": added, "files": entries}
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as out:
        write_member(out, "manifest.json", canonical(manifest))
        write_member(out, "parent-02f-source-manifest.json", raw_manifest)
        for name, raw in payloads.items():
            write_member(out, "overlay/"+name, raw, entries[name]["executable"])
    verify(output)
    print(f"{output}: {len(entries)} files, {len(inherited)} inherited, {len(changes)} route edits, {len(added)} new")


def verify(source):
    with zipfile.ZipFile(source) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        files = manifest["files"]
        expected = {"manifest.json", "parent-02f-source-manifest.json"} | {"overlay/"+n for n in files}
        if set(archive.namelist()) != expected or len(archive.namelist()) != len(expected):
            raise ValueError("source archive has a missing or extra file")
        if manifest["base"] != BASE or manifest["branch"] != BRANCH:
            raise ValueError("unexpected source base")
        original = archive.read("parent-02f-source-manifest.json")
        if sha(original) != manifest["parent_manifest_sha256"] or json.loads(original)["files"] != manifest["inherited"]:
            raise ValueError("source overlay parent inventory changed")
        for name, spec in files.items():
            if not safe_name(name) or sha(archive.read("overlay/"+name)) != spec["sha256"]:
                raise ValueError(f"changed source member: {name}")
            is_executable = bool(archive.getinfo("overlay/"+name).external_attr >> 16 & 0o111)
            if is_executable != spec["executable"]:
                raise ValueError(f"source executable mode changed: {name}")
    return manifest


def recover(source, repo, destination):
    manifest = verify(source)
    destination.mkdir()
    with subprocess.Popen(("git", "-C", str(repo), "archive", BASE), stdout=subprocess.PIPE) as proc:
        with tarfile.open(fileobj=proc.stdout, mode="r|") as archive:
            archive.extractall(destination, filter="data")
        if proc.wait():
            raise ValueError("pinned git base could not be recovered")
    with zipfile.ZipFile(source) as archive:
        for name, spec in manifest["files"].items():
            path = destination / name
            if path.resolve() != path.absolute():
                raise ValueError("unsafe destination in source overlay")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read("overlay/"+name))
            path.chmod(0o755 if spec["executable"] else 0o644)
            if sha(path.read_bytes()) != spec["sha256"]:
                raise ValueError("recovered source bytes differ")
    print(f"{destination}: {len(manifest['files'])} verified-source files")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_subparsers(dest="command", required=True)
    build = group.add_parser("build")
    for k in ("parent", "kit", "output"):
        build.add_argument("--"+k, type=Path, required=True)
    restore = group.add_parser("recover")
    for k in ("source", "repo", "output"):
        restore.add_argument("--"+k, type=Path, required=True)
    a = p.parse_args()
    if a.command == "build":
        package(a.parent, a.kit, a.output)
    else:
        recover(a.source, a.repo, a.output.resolve())


if __name__ == "__main__":
    main()
