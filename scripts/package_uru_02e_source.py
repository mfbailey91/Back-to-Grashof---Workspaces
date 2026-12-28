#!/usr/bin/env python3
"""Seal the tracked changes and 159-file inherited overlay for a clean-base 02E replay."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PREFIXES = ("configs/", "docs/", "scripts/", "src/", "tests/")
METADATA = ("manifest.json", "02E_SOURCE_SHA256SUMS", "parent-inputs.json")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args: str) -> bytes:
    return subprocess.check_output(("git", "-C", str(ROOT), *args))


def filenames(payload: bytes) -> set[str]:
    return {name.decode() for name in payload.split(b"\0") if name}


def canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode()


def seal(parent: Path, kit: Path, ray: Path, freeze: Path, mixed: Path, output: Path) -> None:
    original = parent.read_bytes()
    baseline = json.loads(original)
    base = baseline["base"]
    if git("rev-parse", "HEAD").decode().strip() != base:
        raise ValueError("The worktree must be at the verified common base")
    inherited = {
        name: {"parent": parent_name, "sha256": row["sha"], "base_sha256": row["old"]}
        for parent_name, spec in baseline["sources"].items()
        for name, row in spec["files"].items()
    }
    if len(inherited) != 159:
        raise ValueError("Wrong 02E baseline overlay")
    tracked = filenames(git("diff", "HEAD", "--name-only", "-z", "--"))
    untracked = filenames(git("ls-files", "--others", "--exclude-standard", "-z"))
    overlay = {name for name in tracked | untracked if name.startswith(PREFIXES)} | set(inherited)
    removed = [name for name in overlay if not (ROOT / name).is_file()]
    if removed:
        raise ValueError(f"Missing source overlay files: {sorted(removed)}")
    members = {}
    files = {}
    for name in sorted(overlay):
        path = ROOT / name
        if path.resolve() != path or not path.is_relative_to(ROOT):
            raise ValueError(f"Unexpected source path {name}")
        raw = path.read_bytes()
        members[name] = raw
        files[name] = {"sha256": sha(raw), "executable": bool(path.stat().st_mode & 0o111)}

    packaged_inputs = {
        "inputs/URU_02E_Codex_Package.zip": kit, "inputs/W-ray-reference.json": ray,
        "inputs/mixed-02d2.json": mixed, "freeze.json": freeze,
    }
    manifest = {
        "schema": "uru.02e.source-overlay.v1", "base": base,
        "branch": git("branch", "--show-current").decode().strip(),
        "parent_inputs_sha256": sha(original),
        "parents": {
            name: {"branch": spec["branch"], "release_ledger_sha256": spec["ledger_sha"]}
            for name, spec in baseline["sources"].items()
        },
        "inherited": inherited, "files": files,
        "published_inputs": {name: sha(path.read_bytes()) for name, path in packaged_inputs.items()},
    }
    ledger = "".join(f"{spec['sha256']}  overlay/{name}\n" for name, spec in files.items())
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("manifest.json", canonical(manifest))
        archive.writestr("parent-inputs.json", original)
        archive.writestr("02E_SOURCE_SHA256SUMS", ledger)
        for name, raw in members.items():
            info = zipfile.ZipInfo(f"overlay/{name}")
            info.create_system = 3
            info.external_attr = (0o100755 if files[name]["executable"] else 0o100644) << 16
            archive.writestr(info, raw, compress_type=zipfile.ZIP_DEFLATED)
    with zipfile.ZipFile(output) as archive:
        expected = set(METADATA) | {f"overlay/{name}" for name in members}
        if set(archive.namelist()) != expected:
            raise ValueError("Sealed source inventory disagrees")
        for name, spec in files.items():
            if sha(archive.read(f"overlay/{name}")) != spec["sha256"]:
                raise ValueError(f"Sealed file differs from the observed source: {name}")
            if sha((ROOT / name).read_bytes()) != spec["sha256"]:
                raise ValueError(f"Source changed during sealing: {name}")
    print(f"{output}: {len(files)} files, {len(inherited)} from the verified parent overlay")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("parent", "kit", "ray", "freeze", "mixed", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    seal(args.parent, args.kit, args.ray, args.freeze, args.mixed, args.output)


if __name__ == "__main__":
    main()
