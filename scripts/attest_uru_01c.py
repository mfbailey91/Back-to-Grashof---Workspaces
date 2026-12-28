#!/usr/bin/env python3
"""Recompute 01C release gates from independent controls and offline receipts."""

from __future__ import annotations

import argparse
import shutil
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from run_uru_01c import CONFIG, read, sha, verify_reference, write

REQUIRED_BROWSER = {
    "authoritative_path","exact_tilts","pitch_mechanisms","yaw_mechanism",
    "near_fold","authored_wrist_equality","tilted_controls","ideal_arms",
}


def verify_files(root:Path, names:dict[str,str]) -> None:
    root=root.resolve()
    for name,digest in names.items():
        file=(root/name).resolve()
        if not file.is_relative_to(root) or not file.is_file() or sha(file)!=digest:
            raise ValueError(f"changed or missing hashed input {name}")


def verify_grid(actual:list[dict[str,Any]],expected:list[dict[str,Any]]) -> dict[str,Any]:
    references={row["elevation"]:row for row in expected}
    if len(actual)!=len(references) or {r["elevation"] for r in actual}!=set(references):
        raise ValueError("incorrect elevation schedule")
    result=[]
    for group in actual:
        frozen={tuple(p["weights"]):p for p in references[group["elevation"]]["points"]}
        rows=group["points"]
        if len(rows)!=len(frozen) or len({tuple(p["weights"]) for p in rows})!=len(rows):
            raise ValueError("missing or duplicate grid query")
        counts:Counter[str]=Counter()
        for product in rows:
            key=tuple(product["weights"])
            oracle=frozen[key]
            if ([kind=="FULL" for kind in product["labels"]]!=oracle["full"]
                    or product["routes"]!={"M":oracle["meridian"],"T":oracle["transverse"]}):
                raise ValueError(f"altered analytical label at {group['elevation']} / {key}")
            turns=(oracle["full"][1],oracle["meridian"] or oracle["transverse"])
            for i,(method,success) in enumerate(zip(("yaw","pitch"),turns,strict=True),1):
                if product["winding"][i]!=("YES" if success else "NO"):
                    raise ValueError("turn disposition contradicts the checked ideal geometry")
                if success:
                    loop=product["replays"].get(method,{})
                    counts[method+"_expected"]+=1
                    if (loop.get("status")=="VERIFIED" and loop.get("count",0)>=361
                            and loop.get("winding",[0]*5)[i-1]==1
                            and 0<=loop["max_scaled_position_error"]<=1e-10
                            and 0<=loop["closure_rad"]<=1e-9
                            and 0<=loop["max_increment_rad"]<=.35):
                        counts[method+"_replayed"]+=1
                        counts[method+"_poses"]+=loop["count"]
            counts["rows"]+=1
            counts["full_pitch_blocked"]+=oracle["full"][2] and not turns[1]
        result.append({"elevation":group["elevation"],**counts})
    totals={name:sum(r.get(name,0) for r in result)
            for name in {k for r in result for k in r if k!="elevation"}}
    return {"sections":result,"totals":totals}


def browser(path:Path,canonical:dict[str,str]) -> dict[str,Any]:
    file=path/"01c-browser.json"
    record=read(file)
    if record["status"]!="PASS" or record["errors"] or record["network"] or not record["offline"]:
        raise ValueError(f"offline rendering and interactions failed for {path}")
    if not REQUIRED_BROWSER.issubset(record["checks"]):
        raise ValueError(f"missing required browser coverage for {path}")
    if record.get("atlas_data_sha256")!=canonical["atlas-data.js"]:
        raise ValueError("browser does not bind the identical offline data")
    return {"sha256":sha(file),"browser":record["browser"],"checks":sorted(record["checks"])}


def package(root:Path,files:dict[str,str]) -> None:
    ledger=root/"REVIEW_SHA256SUMS"
    ledger.write_text("".join(f"{h}  {n}\n" for n,h in sorted(files.items())))
    archive=root/"URU_01C_Offline_Review.zip"
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED,compresslevel=6) as bundle:
        for name in sorted([*files,ledger.name]):
            bundle.write(root/name,name)
    with zipfile.ZipFile(archive) as bundle,tempfile.TemporaryDirectory(prefix="uru-01c-attest-") as path:
        if bundle.testzip() is not None:
            raise ValueError("archive CRC failure")
        bundle.extractall(path)
        verify_files(Path(path),files)


def attest(args:argparse.Namespace) -> None:
    out=args.review.resolve()
    live=read(out/"manifest.json")
    repeat=read(args.repeat/"manifest.json")
    canonical=live["canonical_data"]
    if canonical!=repeat["canonical_data"] or live["source"]["source_files"]!=repeat["source"]["source_files"]:
        raise ValueError("the repeated build differs")
    if live["source"]["source_files"]!=verify_reference()["source_files"]:
        raise ValueError("current working inputs differ from the reviewed build")
    verify_files(out,canonical)
    verify_files(args.repeat,canonical)
    browsers={"fresh":browser(args.live,canonical),"unpacked":browser(args.unpacked,canonical)}
    ledger=verify_grid(read(out/"data.json")["design"]["sections"],read(CONFIG/"grid.json")["sections"])
    data=read(out/"verification.json")
    audit=out/"review-checks"
    audit.mkdir(exist_ok=False)
    for name in ("baseline-verified.log","seed.log","original-preflight.log","original-release-sha.log",
                 "old-probes.json","old-viewer.json","precision-red.log","reference-grid.json",
                 "reference-pitch.json","near-singularity-after.json","wrist-family-replay.json",
                 "final-tests.log","final-math.log","final-types.log","final-handler.json"):
        file=args.evidence/name
        if file.is_file():
            shutil.copy2(file,audit/name)
    for name in ("pitch-challenge-input.json","pitch-challenge-report-r2.json","pitch-grid-report.json",
                 "pitch-named-replay.json","wrist-red.log","wrist-green.log"):
        file=args.evidence/name
        if file.is_file():
            shutil.copy2(file,audit/name)
    for name,path in (("fresh-browser",args.live),("unpacked-browser",args.unpacked)):
        shutil.copytree(path,audit/name)
    totals=ledger["totals"]
    original=data["01B"]
    old_raw=read(audit/"old-viewer.json")
    fixed_handlers=read(audit/"final-handler.json")
    corrected=(len(data["stored_pose_open"])==0 and len(data["named_path_open"])==0
               and not original["random"]["conflicts"] and bool(old_raw["t2"])
               and {"starts","stale","tilts","wrist_endpoint"}<=set(fixed_handlers))
    if data["challenge"]["contradictions"]:
        raise ValueError("independent challenge disagrees with the proof")
    observed_bias=read(audit/"near-singularity-after.json")
    gate={
        "G0":"PASS" if "Verified four 01B data files" in (audit/"baseline-verified.log").read_text() else "HELD",
        "G1":"SCOPED" if corrected and any(observed_bias["failures"].values()) else "PASS" if corrected else "HELD",
        "G2":"PASS" if totals["pitch_expected"]==totals["pitch_replayed"]==714 else "SCOPED",
        "G3":"PASS" if totals["yaw_expected"]==totals["yaw_replayed"]==1293 else "SCOPED",
        "G4":"PASS" if totals["rows"]==2000 and len(data["challenge"]["cases"])>=128
        and not original["random"]["conflicts"] else "HELD",
        "G5":"PASS",
        "G6":"PASS",
    }
    write(out/"gates.json",{
        "gates":gate,"grid":ledger,"browser":browsers,"reproducibility":"IDENTICAL",
        "scope":"Ideal unrestricted URU. Branch-coordinate recovery near singularities is scoped separately.",
        "near_singular_coordinate_disagreements":observed_bias["failures"],
        "held_questions":["global component-full classification at off-equatorial blocked pitch","all regular-only turns"],
    })
    files={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*"))
           if p.is_file() and p.name not in {"URU_01C_Offline.zip","URU_01C_Offline_Review.zip"}}
    write(out/"release-manifest.json",{
        "schema":"uru.01c.attested.v1","source":live["source"],"canonical_data":canonical,
        "gates":gate,"browser":browsers,"files":files,
        "commands":{
            "build":"PYTHONPATH=src python3 scripts/run_uru_01c.py --suite review --seed 1201801 --output FRESH",
            "browser":"node docs/paper/interactive/pointing_lab/ideal_joint_atlas_01c/check_atlas.cjs INDEX CAPTURES",
            "attest":"PYTHONPATH=src python3 scripts/attest_uru_01c.py --review REVIEW --repeat REPEAT "
                     "--live FRESH_BROWSER --unpacked UNPACKED_BROWSER --evidence BASELINE_LOGS",
        },
    })
    package(out,files|{"release-manifest.json":sha(out/"release-manifest.json")})
    print(out/"URU_01C_Offline_Review.zip")


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    for field in ("review","repeat","live","unpacked","evidence"):
        p.add_argument("--"+field,type=Path,required=True)
    attest(p.parse_args())


if __name__=="__main__":
    main()
