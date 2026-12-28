"""Assemble and reopen the URU 02D.2 offline visual review."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from typing import Any

SLOT = re.compile(r"^(B2|C-seeded|A-refined)-(09|10|W)-(52|76)-([0-3])-(1|4|T|4T)$")
HASH = re.compile(r"^[0-9a-f]{64}$")


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"), parse_constant=invalid_number)


def invalid_number(value: str) -> None:
    raise ValueError(f"invalid JSON number {value}")


def script(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def product(slot: Path, match: re.Match[str], data: dict[str, Any], out: Path) -> dict[str, Any]:
    method, arm, n, phase, budget = match.groups()
    budget = {"1": "T", "4": "4T"}.get(budget, budget)
    sidecar_file, audit_file = slot / "sidecar.json", slot / "audit.json"
    obj = slot / "surface.obj"
    trial = {"method": method, "arm": arm, "resolution": int(n), "phase": int(phase), "budget": budget}
    cut_only = slot.parent.name == "diagnostic-cut"
    selection = "B2-cut" if cut_only else method
    identity = f"{selection}|{arm}|{n}|{phase}|{budget}"
    row: dict[str, Any] = {**trial, "id": identity, "selection": selection, "status": "UNAVAILABLE",
                           "reason": "No trial surface and audit for this slot.", "probes": []}
    if not audit_file.is_file():
        return row
    try:
        audit = read(audit_file)
        sidecar = read(sidecar_file) if sidecar_file.is_file() else {}
    except (ValueError, OSError) as error:
        row["reason"] = f"Unreadable slot receipt. {error}"
        return row
    stamps = sidecar.get("slot", {})
    trial_stamp = audit.get("slot", {})
    expected_stamp = {"method": method, "arm": arm, "n": int(n), "phase": int(phase),
                      "ceiling_T": 4 if budget == "4T" else 1}
    cut = next(item for item in data["cuts"] if item["arm"] == arm and item["kind"] == "candidate")
    cells = slot / "cells.json.gz"
    declared = sidecar.get("surface_sha256")
    source = sidecar.get("source")
    consistent = (stamps == trial_stamp and all(stamps.get(key) == value
                    for key, value in expected_stamp.items()) and
                  type(source) is str and source == audit.get("source") and
                  sidecar.get("profile") == cut["limits"] and sidecar.get("frame") == data["frame"] and
                  audit.get("sidecar_sha256") == sha(sidecar_file) and cells.is_file() and
                  sidecar.get("cell_sha256") == sha(cells) and
                  ((type(declared) is str and HASH.fullmatch(declared) and obj.is_file() and declared == sha(obj))
                   or (declared is None and not obj.exists())))
    if cut_only and (method != "B2" or stamps.get("split") != "diagnostic-cut"):
        consistent = False
    if not consistent:
        row["reason"] = "Trial artifact, slot provenance or hash does not match its audit."
        return row
    probes = audit.get("probes", [])
    failed = [item.get("name", "probe") for item in probes if not item.get("passed")]
    reason = audit.get("reason") or (f"{len(failed)} of {len(probes)} audited probes held. "
                                     if failed else "Audited trial geometry. ")
    if audit.get("on_budget") is False:
        reason += "Matched cost was not established for this slot."
    geometry_scope = audit.get("extra", {}).get("geometry_scope")
    if cut_only:
        reason = "Clipped local cut window from the completed blind partition. " + reason
    row.update(status=str(audit.get("status", "HELD")), reason=reason, probes=probes,
               cut_only=cut_only, geometry_scope=geometry_scope,
               source=source, geometry_status=audit.get("geometry_status"), audit_sha256=sha(audit_file),
               mesh_valid=audit.get("mesh", {}).get("valid") is True,
               cell_sha256=sidecar.get("cell_sha256"), proof_scope=sidecar.get("proof_scope"))
    if not obj.is_file() or not row["mesh_valid"]:
        row["reason"] += " No valid OBJ for download."
        return row
    return bind(row, obj, sidecar, cut, sidecar_file, out)


def bind(row: dict[str, Any], obj: Path, sidecar: dict[str, Any], cut: dict[str, Any],
         sidecar_file: Path, out: Path) -> dict[str, Any]:
    digest = sha(obj)
    text = obj.read_bytes().decode("utf-8")
    alias = row["id"].replace("|", "-")
    asset = f"review-meshes/{alias}.js"
    row.update(asset=asset, sha256=digest, filename=f"{alias}.obj", sidecar_sha256=sha(sidecar_file),
               source_sidecar=str(sidecar_file.relative_to(out)))
    bound = {"schema": "uru02d2.review-obj.v1", "sha256": digest, "identity": row["id"],
             "method": row["method"], "arm": row["arm"], "resolution":row["resolution"],
             "phase": row["phase"], "budget": row["budget"], "units": "common_length_and_degrees",
             "frame": "base_xyz", "lengths": cut["lengths"], "limits": cut["limits"],
             "evidence_class": "Numerical approximation",
             "scope": sidecar.get("scope", "Reconstructed position-solid trial"),
             "proof_scope": sidecar.get("proof_scope", "frozen numerical comparator"),
             "geometry_scope": row.get("geometry_scope"), "local_cut_only": row.get("cut_only", False),
             "status": row["status"], "warning": "See the separate physical point and coverage evidence.",
             "source_sidecar_sha256": row["sidecar_sha256"], "source_sidecar": sidecar}
    payload = {"identity": row["id"], "obj": text, "sidecar": bound}
    (out / asset).write_text(f"window.Uru02D2Mesh[{script(row['id'])}]={script(payload)};\n", encoding="utf-8")
    return row


def references(data: dict[str, Any], source: Path, out: Path) -> list[dict[str, Any]]:
    rows = []
    target = out / "reference-meshes"
    target.mkdir()
    for cut in data["cuts"]:
        if cut["kind"] != "candidate":
            continue
        arm = cut["arm"]
        names = (f"{arm}_A-refined.obj", f"{arm}_A-refined.json")
        if not all((source / name).is_file() for name in names):
            continue
        for name in names:
            shutil.copy2(source / name, target / name)
        obj, metadata = (target / name for name in names)
        historical = read(metadata)
        if (historical.get("method"), historical.get("arm"), historical.get("effective_grid"),
            historical.get("sha256"), historical.get("lengths"), historical.get("stops")) != (
            "A-refined", arm, 52, sha(obj), cut["lengths"], cut["limits"]):
            raise ValueError(f"Archived reference identity mismatch for {arm}")
        for budget in ("T", "4T"):
            row = {
                "id": f"A-refined|{arm}|52|0|{budget}", "method": "A-refined", "arm": arm,
                "resolution": 52, "phase": 0, "budget": budget, "status": "REFERENCE",
                "reason": "Frozen 02C A-refined comparator. Reopen the OBJ to check these exact probes.",
                "probes": [],
            }
            rows.append(bind(row, obj, historical, cut, metadata, out))
    return rows


def bundle(out: Path, unpacked: Path, paths: list[Path]) -> Path:
    unique = sorted(set(paths))
    index = {p.relative_to(out).as_posix(): sha(p) for p in unique}
    manifest = out / "offline-manifest.json"
    write_json(manifest, {"schema": "uru02d2.offline.v1", "files": index})
    archive = out / "URU_02D2_Offline.zip"
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zipped:
        for source in unique + [manifest]:
            name = source.relative_to(out).as_posix()
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            zipped.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
    unpacked.mkdir(exist_ok=False, parents=True)
    with zipfile.ZipFile(archive) as zipped:
        if zipped.testzip() is not None or len(zipped.namelist()) != len(index) + 1:
            raise ValueError("offline archive membership or CRC differs")
        zipped.extractall(unpacked)
    if any(sha(unpacked / name) != digest for name, digest in index.items()):
        raise ValueError("offline archive reopened bytes differ")
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--unpack", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--disposition", default="Research trial · the production reconstruction remains 02C.")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    lab = repo / "docs/paper/interactive/pointing_lab"
    out = args.run.resolve()
    check = repo / "scripts/uru_02d2_product_points.cjs"
    data = json.loads(subprocess.check_output(["node", check, lab, args.cases], text=True))
    files = [out / "index.html", out / "review-data.js", out / "URU_02D2_Offline.zip", out / "lab"]
    if any(file.exists() for file in files):
        raise FileExistsError("use a fresh review path within the run")
    out.mkdir(parents=True, exist_ok=True)
    (out / "review-meshes").mkdir()
    shutil.copytree(lab, out / "lab", ignore=shutil.ignore_patterns("__pycache__", ".DS_Store", "captures", "family_captures*"))
    if args.reference:
        mesh_data = args.reference.parent / "lab/mesh-data"
        if mesh_data.is_dir() and not (out / "lab/mesh-data").exists():
            shutil.copytree(mesh_data, out / "lab/mesh-data")
    shutil.copy2(lab / "workspace_atlas/uru_02d2_review.html", out / "index.html")
    folders = sorted(path for directory in ("provisional", "diagnostic-cut")
                     for path in (out / directory).glob("*"))
    rows = [product(path, match, data, out) for path in folders
            if path.is_dir() and (match := SLOT.match(path.name))]
    registered = {r["id"] for r in rows}
    if args.reference:
        rows.extend(row for row in references(data, args.reference, out) if row["id"] not in registered)
    data.update(products=rows, disposition=args.disposition)
    (out / "review-data.js").write_text("window.Uru02D2Data=" + script(data) + ";\n", encoding="utf-8")
    payload = [out / "index.html", out / "review-data.js"]
    for name in ("gates.json", "pilot.csv", "decision.md", "commands.json", "paired.csv"):
        if (out / name).is_file():
            payload.append(out / name)
    for directory in ("lab", "review-meshes", "reference-meshes"):
        payload.extend(file for file in (out / directory).rglob("*") if file.is_file())
    for row in rows:
        if not row.get("asset") or not row.get("source_sidecar", "").startswith(("provisional/", "diagnostic-cut/")):
            continue
        identity = out / row["source_sidecar"]
        payload.extend(file for file in (identity, identity.with_name("surface.obj"), identity.with_name("audit.json")) if file.is_file())
    archive = bundle(out, args.unpack, payload)
    print(f"Reopened {archive} at {args.unpack}")


if __name__ == "__main__":
    main()
