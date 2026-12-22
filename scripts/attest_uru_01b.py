"""Bind two reproducible builds and real offline browser receipts to a release."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

REQUIRED_BROWSER = {
    "contacts","ideal_arms","off_plane_pitch","periodic_seam",
    "pitch_comparison","w_angle_images","wrist_elevation",
}


def read(path: Path) -> Any:
    return json.loads(path.read_text())


def sha(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file,"sha256").hexdigest()


def write(path: Path,data: Any) -> None:
    with path.open("x",encoding="utf-8") as file:
        json.dump(data,file,sort_keys=True,allow_nan=False,indent=2)
        file.write("\n")


def browser(path: Path) -> dict[str,Any]:
    data: dict[str,Any]=read(path)
    if (data["status"]!="PASS" or data["errors"] or data["network"]
            or not REQUIRED_BROWSER.issubset(data["checks"])):
        raise ValueError(f"incomplete offline browser evidence {path}")
    return {"receipt_sha256":sha(path),"browser":data["browser"],"checks":sorted(data["checks"])}


def main() -> None:
    cli=argparse.ArgumentParser(description=__doc__)
    for option in ("review","repeat","evidence","source_tests","math"):
        cli.add_argument("--"+option.replace("_","-"),type=Path,required=True)
    args=cli.parse_args()
    out=args.review.resolve()
    recorded=read(out/"manifest.json")
    repeat=read(args.repeat/"manifest.json")
    current=recorded["canonical_data"]
    if repeat["canonical_data"]!=current or repeat["source"]["files"]!=recorded["source"]["files"]:
        raise ValueError("canonical data or executable source differs between the two builds")
    for name,digest in current.items():
        if sha(out/name)!=digest or sha(args.repeat/name)!=digest:
            raise ValueError(f"changed canonical data {name}")
    browser_receipts={name:browser(out/name/"01b-browser.json")
                      for name in ("browser-live","browser-unpacked")}
    extras=out/"independent-checks"
    extras.mkdir(exist_ok=False)
    for name in (
        "arm-controls-final.json","arm-controls.py","arm-biased-controls-run3.json",
        "arm-biased-controls.py","wrist_proof.md","wrist_turn_diagnostic.json",
        "browser-native-check.json","new-foundation-red.log","atlas-dev.log",
    ):
        if (args.evidence/name).is_file():
            shutil.copy2(args.evidence/name,extras/name)
    shutil.copy2(args.source_tests,extras/"final-source-tests.log")
    shutil.copy2(args.math,extras/"final-lab-math.log")
    data=read(out/"verification.json")
    gates=recorded["initial_gates"]|{"G4":"PASS","G5":"PASS_SCOPED"}
    write(out/"gates.json",{
        "gates":gates,"browser":browser_receipts,"canonical_replay":"IDENTICAL",
        "constructive_turns":[row["id"] for row in data["paths"]],
        "checked_source_poses":data["random"]["samples"],
        "general_component_topology":"OPEN",
        "scope":"fixed-position unrestricted Family A",
    })
    files={file.relative_to(out).as_posix():sha(file) for file in sorted(out.rglob("*"))
           if file.is_file() and file.name!="URU_01B_Offline.zip"}
    write(out/"release-manifest.json",{
        "schema":"uru.01b.attested.v1","source":recorded["source"],
        "data":current,"gates":gates,"browser":browser_receipts,
        "commands":[
            ("PYTHONPATH=src python -m pytest -q tests/test_pointing_families_source.py "
             "tests/test_pointing_planar_slice.py tests/test_uru_01b_*.py"),
            "node docs/paper/interactive/pointing_lab/check_math.cjs",
            "PYTHONPATH=src python scripts/run_uru_01b.py --suite review --seed 1201801 --output FRESH",
            "node docs/paper/interactive/pointing_lab/ideal_joint_atlas/check_atlas.cjs INDEX CAPTURES",
        ],
        "files":files,
    })
    directory=files|{"release-manifest.json":sha(out/"release-manifest.json")}
    ledger=out/"RELEASE_SHA256SUMS"
    ledger.write_text("".join(f"{digest}  {name}\n" for name,digest in sorted(directory.items())))
    archive=out/"URU_01B_Offline_Review.zip"
    with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED,compresslevel=6) as zip_file:
        for name in sorted([*directory,ledger.name]):
            zip_file.write(out/name,name)
    with zipfile.ZipFile(archive) as zip_file,tempfile.TemporaryDirectory(prefix="uru-01b-review-") as tmp:
        if zip_file.testzip() is not None:
            raise ValueError("offline review CRC failure")
        zip_file.extractall(tmp)
        if any(sha(Path(tmp)/name)!=digest for name,digest in directory.items()):
            raise ValueError("offline review extraction changed a verified file")
    print(archive)


if __name__ == "__main__":
    main()
