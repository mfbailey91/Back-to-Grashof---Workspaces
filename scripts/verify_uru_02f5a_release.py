#!/usr/bin/env python3
"""Verify the 02F.5A offline inventory and required semantic registrations."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import zipfile

from grashof_workspace.pointing_families.uru_02f.request import digest

ATLAS="lab/uru_02f5a/atlas/"
REQUIRED=("index.html","lab/index.html","lab/v3.css","lab/uru_02f5a/research-replay.js",
          "lab/uru_02f5a/figures/xy.png","lab/uru_02f5a/figures/xz.png","lab/uru_02f5a/figures/parameters.png",
          *(ATLAS+name for name in ("index.html","atlas.css","model.js","visual.js","atlas.js",
                                    "atlas-data.js","manifest.json","atlas-replay.json","stories.json")))
PREBUILT={"P001","P046","P047","P154","P155","P163","W5-13","W5-14","W5-15"}


def path_ok(name):
    path=PurePosixPath(name)
    return (name==path.as_posix() and bool(path.parts) and not path.is_absolute()
            and all(not token.startswith(".") for token in path.parts) and "\\" not in name)


def safe_manifest(archive):
    ledger={}
    for line in archive.read("SHA256SUMS").decode().splitlines():
        sha,mark,name=line.partition("  ")
        if not mark or re.fullmatch("[0-9a-f]{64}",sha) is None or not path_ok(name) or name in ledger:
            raise ValueError("malformed offline checksum inventory")
        ledger[name]=sha
    if set(archive.namelist())!=set(ledger)|{"SHA256SUMS"} or len(archive.namelist())!=len(ledger)+1:
        raise ValueError("offline member and checksum inventories differ")
    for name,expected in ledger.items():
        with archive.open(name) as stream:
            if hashlib.file_digest(stream,"sha256").hexdigest()!=expected:
                raise ValueError(f"offline digest changed for {name}")
    manifest=json.loads(archive.read("offline-manifest.json"))
    if manifest["files"]!={k:v for k,v in ledger.items() if k!="offline-manifest.json"}:
        raise ValueError("offline manifest disagrees with its members")
    return ledger


def verify_archive(path):
    with zipfile.ZipFile(path) as archive:
        ledger=safe_manifest(archive)
        for name in REQUIRED:
            if name not in ledger:
                raise ValueError(f"required offline asset absent: {name}")
        atlas=json.loads(archive.read(ATLAS+"manifest.json"))
        if atlas["sha256"]!=digest({k:v for k,v in atlas.items() if k!="sha256"}):
            raise ValueError("workspace generation seal differs")
        profiles={row["id"]:row for row in atlas["profiles"]}
        if (atlas["registered_profile_count"]!=189 or len(atlas["profiles"])!=192
                or len(profiles)!=192 or atlas["sampled_profiles"]!=9
                or set(row["id"] for row in profiles.values() if row["grids"])!=PREBUILT):
            raise ValueError("required prebuilt profile roster differs")
        count=0
        for name in sorted(PREBUILT):
            grids=profiles[name]["grids"]
            expected={"detail","overview","lens"} if name=="W5-14" else {"detail","overview"}
            if grids.keys()!=expected:
                raise ValueError(f"required voxel windows missing for {name}")
            for window,spec in grids.items():
                slug=f"{name}-{window}"
                if spec["id"]!=slug:
                    raise ValueError("wrong required registration ID")
                for key,suffix in (("json","json"),("script","js")):
                    if spec[key]!=f"data/{slug}.{suffix}" or ATLAS+spec[key] not in ledger:
                        raise ValueError(f"required voxel proof or viewer shard absent: {slug}.{suffix}")
                count+=1
        if atlas["boundary"]["traced"]!=14 or len(atlas["boundary"]["benchmark"]["disappearing_cuts"])!=2:
            raise ValueError("required verified parameter boundary data absent")
        return {"gate":"PASS","members":len(ledger),"voxel_windows":count,"profile_index":189}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    args=parser.parse_args()
    try:
        print(json.dumps(verify_archive(args.archive),sort_keys=True))
    except (KeyError,ValueError,OSError,zipfile.BadZipFile) as failure:
        parser.exit(1,f"REJECTED: {failure}\n")


if __name__=="__main__":
    main()
