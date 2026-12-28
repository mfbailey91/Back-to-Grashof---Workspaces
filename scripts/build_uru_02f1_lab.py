#!/usr/bin/env python3
"""Build and verify an offline 02F1 Pointing Lab copy."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "docs/paper/interactive/pointing_lab"
HISTORICAL = {
    "02e": ("section-data.js", "63fac485c1825f26b4ca9ad2a3a64b1d42e8f10eca77e92b7d44cfd072100873"),
    "02f": ("data.js", "dc7b9c4c1343e1cdbd1ea8cf29fd9af93677e889012a32e5a7f75d2c329e6c1b"),
}
ANCHORS = {
    "09": ("arm09-lower", "arm09-gap", "arm09-upper"),
    "10": ("arm10-pocket",),
    "W": ("w-ray-0.2", "w-ray-0.6", "w-ray-1.2", "w-ray-1.9", "w-ray-2.22"),
}
NAMED = {
    "09": ("09-070", "09-253", "arm09-lower-wide", "arm09-gap-wide", "arm09-upper-wide"),
    "10": ("arm10-thin",),
    "W": ("W-019",),
}
PLATES = {"arm-09-meridian.png", "arm-10-detail.png", "arm-W-contact.png"}
RELEASE_GATES = (
    "authority", "integration", "landmarks", "contacts", "transfer", "samples",
    "charts", "compatibility", "independent_replay",
)


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encoded(value: Any) -> str:
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))


def verify_data(data: dict[str, Any], source_hash: str, gate_path: Path | None, provisional: bool) -> dict[str, Any]:
    if data.get("schema") != "uru.02f1.viewer.v1" or set(data.get("arms", {})) != set(ANCHORS):
        raise ValueError("expected three 02F1 arm records")
    if "release" in data and data["release"] != source_hash:
        raise ValueError("source payload claims a different release identity")
    if provisional:
        return {}
    if gate_path is None:
        raise ValueError("a verified release requires an independent gate report")
    gate = json.loads(gate_path.read_bytes())
    if gate.get("schema") != "uru.02f1.viewer-gates.v1" or gate.get("input_sha256") != source_hash:
        raise ValueError("gate report is for another viewer payload")
    for name in RELEASE_GATES:
        if gate.get("gates", {}).get(name) != "PASS":
            raise ValueError(f"viewer release held by the {name} gate")
    for name, anchors in ANCHORS.items():
        probes = data["arms"][name]["probes"]
        indexed = {row["id"]: row for row in probes}
        if set(indexed) != {*anchors, *NAMED[name]} or len(probes) != len(indexed):
            raise ValueError(f"incorrect exact-pin inventory for {name}")
        for pin in anchors:
            row = indexed[pin]
            chart = row.get("chart")
            if not chart or chart.get("parent_request_id") != row["record"][-1]["request_id"]:
                raise ValueError(f"missing or mismatched signed chart at {pin}")
    if sum(len(a.get("misses", [])) for a in data["arms"].values()) != 8:
        raise ValueError("expected the eight registered pilot residuals")
    return gate


def prepare(root: Path, data: dict[str, Any], gate: dict[str, Any], ancestors: dict[str, Path],
            plates: dict[str, Path]) -> None:
    paths = {}
    for milestone, (name, digest) in HISTORICAL.items():
        source = ancestors[milestone]
        if sha(source) != digest:
            raise ValueError(f"{milestone.upper()} payload does not match the archived release")
        paths[f"lab/uru_{milestone}/{name}"] = digest
    lab = root / "lab"
    shutil.copytree(LAB, lab, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    route = lab / "index.html"
    html = route.read_text(encoding="utf-8")
    for milestone in (*HISTORICAL, "02f1"):
        html, count = re.subn(rf'(src="uru_{milestone}_route\.js" data-entry=")[^"]+',
                              rf'\g<1>uru_{milestone}/index.html', html)
        if count != 1:
            raise ValueError(f"missing or duplicated {milestone.upper()} route")
    route.write_text(html, encoding="utf-8")
    for milestone, (name, _) in HISTORICAL.items():
        shutil.copyfile(ancestors[milestone], lab / f"uru_{milestone}" / name)
    packed = encoded(data).replace("<", "\\u003c")
    (lab / "uru_02f1/data.js").write_text("window.uru02f1="+packed+";\n", encoding="utf-8")
    figures = ""
    if plates:
        (root / "plates").mkdir()
        for name, original in sorted(plates.items()):
            shutil.copyfile(original, root / "plates" / name)
        figures = "<h2>Inspection plates</h2><ul>"+"".join(
            f'<li><a href="plates/{name}">{name}</a></li>' for name in sorted(plates)
        )+"</ul>"
    (root / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Work 02F.1 · URU</title><h1>URU analytical closure</h1>'
        '<p><a href="lab/index.html?lab=v2&amp;family=A&amp;workspace=limited&amp;experiment=02f1">'
        'Open the 02F1 Pointing Lab</a></p>'+figures+'</html>\n', encoding="utf-8",
    )
    files = {path.relative_to(root).as_posix(): sha(path) for path in sorted(root.rglob("*")) if path.is_file()}
    if any(files.get(path) != digest for path, digest in paths.items()):
        raise ValueError("historical payload changed during the build")
    manifest = root / "offline-manifest.json"
    manifest.write_text(encoded({"schema": "uru.02f1.offline.v1", "release": data["release"],
                                 "publication": data["publication"], "gates": gate, "historical": paths,
                                 "files": files})+"\n", encoding="utf-8")
    files[manifest.name] = sha(manifest)
    (root / "SHA256SUMS").write_text("".join(f"{digest}  {name}\n" for name,digest in sorted(files.items())),
                                   encoding="utf-8")


def package(root: Path, output: Path) -> None:
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(root).as_posix())


def checks(source: Path, log: Path, *, browser: bool) -> None:
    script = "check_uru_02f1_product.cjs" if browser else "check_uru_02f1_viewer.cjs"
    command = ["node", str(ROOT / "scripts" / script), str(source)]
    if browser:
        command.append(str(log.with_suffix("")))
    result = subprocess.run(command, capture_output=True, check=False)
    log.write_bytes(result.stdout+result.stderr)
    if result.returncode:
        raise ValueError(f"{script} failed. See {log}")
    receipt = json.loads(result.stdout)
    if receipt.get("status") != "PASS":
        raise ValueError(f"{script} did not pass. See {log}")


def build(args: argparse.Namespace) -> None:
    source_hash = sha(args.data)
    data = json.loads(args.data.read_bytes())
    gate = verify_data(data, source_hash, args.gate_report, args.provisional)
    charts = json.loads(args.charts.read_bytes()) if args.charts else {}
    plates = {name: args.plates / name for name in PLATES if args.plates and (args.plates / name).is_file()}
    expected_names = {name for names in ANCHORS.values() for name in names}
    if set(charts)-expected_names:
        raise ValueError("unexpected auxiliary chart name")
    if not args.provisional and (set(charts) != expected_names or set(plates) != PLATES):
        raise ValueError("a verified release requires the nine auxiliary chart projections and all three figures")
    for arm in data["arms"].values():
        for pin in arm["probes"]:
            if pin["id"] not in charts:
                continue
            chart = charts[pin["id"]]
            if chart["parent_request_id"] != pin["record"][-1]["request_id"]:
                raise ValueError(f"auxiliary chart is for another request: {pin['id']}")
            pin["auxiliary_chart"] = chart
    release = source_hash
    if charts or plates:
        release = hashlib.sha256(encoded({
            "input": source_hash, "charts": sha(args.charts) if args.charts else None,
            "plates": {name: sha(path) for name,path in plates.items()},
        }).encode()).hexdigest()
    data.update(release=release, publication="provisional" if args.provisional else "verified")
    if args.output.exists() or args.archive.exists() or args.checks.exists():
        raise FileExistsError("viewer, ZIP and verification receipts need fresh output paths")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.archive.parent.mkdir(parents=True, exist_ok=True)
    args.checks.mkdir(parents=True)
    with tempfile.TemporaryDirectory(prefix="uru02f1-viewer-", dir=args.output.parent) as tmp:
        stage = Path(tmp)
        product = stage / "viewer"
        product.mkdir()
        prepare(product, data, gate, args.ancestors, plates)
        checks(product, args.checks / "node-fresh.json", browser=False)
        archive = stage / "offline.zip"
        package(product, archive)
        unpacked = stage / "extracted"
        with zipfile.ZipFile(archive) as source:
            if source.testzip() is not None:
                raise ValueError("offline archive checksum failure")
            source.extractall(unpacked)
        for line in (product / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
            digest, name = line.split("  ", 1)
            if sha(unpacked / name) != digest:
                raise ValueError(f"extracted data differs for {name}")
        checks(unpacked, args.checks / "node-extracted.json", browser=False)
        if not args.provisional or args.browser:
            checks(product, args.checks / "browser-fresh.json", browser=True)
            checks(unpacked, args.checks / "browser-extracted.json", browser=True)
        shutil.copytree(product, args.output)
        with archive.open("rb") as source, args.archive.open("xb") as target:
            shutil.copyfileobj(source, target)
    print(encoded({"status": "PASS", "publication": data["publication"], "release": release}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "output", "archive", "checks", "02e-data", "02f-data"):
        parser.add_argument("--"+name, type=Path, required=True)
    parser.add_argument("--gate-report", type=Path)
    parser.add_argument("--charts", type=Path)
    parser.add_argument("--plates", type=Path)
    parser.add_argument("--provisional", action="store_true")
    parser.add_argument("--browser", action="store_true", help="run offline browser checks for a provisional build")
    args = parser.parse_args()
    args.ancestors = {"02e": vars(args)["02e_data"], "02f": vars(args)["02f_data"]}
    build(args)


if __name__ == "__main__":
    main()
