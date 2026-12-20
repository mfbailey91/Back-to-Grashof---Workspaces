#!/usr/bin/env python3
"""Bind a sealed 02F viewer payload to a new offline copy of the Pointing Lab."""
import argparse
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / "docs/paper/interactive/pointing_lab"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build(path, output, archive, charted):
    raw = path.read_bytes()
    data = json.loads(raw)
    if data.get("schema") != "uru.02f.viewer.v1" or set(data.get("arms", {})) != {"09", "10", "W"}:
        raise ValueError("expected a sealed 02F viewer payload")
    chart_hash = None
    if charted:
        chart_hashes = {}
        for arm in data["arms"].values():
            for pin in arm["probes"]:
                original = charted / (pin["id"]+".json")
                if not original.is_file():
                    continue
                report = json.loads(original.read_bytes())
                bound = pin.get("arrangement", {})
                for key in ("query_id", "hard_cut_values", "basis"):
                    if report.get(key) != bound.get(key):
                        raise ValueError(f"chart {key} differs for {pin['id']}")
                chart_hashes[pin["id"]] = sha(original)
                pin["chart_samples"] = {
                    "source_sha256": chart_hashes[pin["id"]],
                    "basis": report["basis"],
                    "strata": [[r["x"], r["s"], r["dimension"], len(r["admitted"])]
                               for r in report["strata"]],
                }
        chart_hash = hashlib.sha256(json.dumps(chart_hashes,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    data.setdefault("release", hashlib.sha256(raw+(chart_hash or "").encode()).hexdigest())
    output.mkdir(parents=True, exist_ok=False)
    lab = output / "lab"
    shutil.copytree(LAB, lab, ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    html = lab / "index.html"
    new, hits = re.subn(r'(src="uru_02f_route\.js" data-entry=")[^"]+',
                        r'\g<1>uru_02f/index.html', html.read_text())
    if hits != 1:
        raise ValueError("missing or duplicated 02F route")
    html.write_text(new, encoding="utf-8")
    packed = json.dumps(data, allow_nan=False, sort_keys=True, separators=(",", ":")).replace("<", "\\u003c")
    (lab / "uru_02f/data.js").write_text("window.uru02f="+packed+";\n", encoding="utf-8")
    (output / "index.html").write_text(
        '<!doctype html><html lang="en"><meta charset="utf-8"><title>Work 02F · URU</title>'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<main><h1>URU joint limits</h1><p>Arm 09, Arm 10 and W center decisions with the articulated mechanism.</p>'
        '<p><a href="lab/index.html?lab=v2&amp;family=A&amp;workspace=limited&amp;experiment=02f">'
        'Open the articulated Pointing Lab</a></p></main></html>\n', encoding="utf-8")
    files={p.relative_to(output).as_posix():sha(p) for p in sorted(output.rglob("*")) if p.is_file()}
    manifest=output / "offline-manifest.json"
    manifest.write_text(json.dumps({"schema":"uru.02f.offline.v1","input_sha256":hashlib.sha256(raw).hexdigest(),
                                    "chart_sha256":chart_hash,"files":files},sort_keys=True,indent=2)+"\n", encoding="utf-8")
    files[manifest.name]=sha(manifest)
    (output / "SHA256SUMS").write_text("".join(f"{h}  {n}\n" for n,h in sorted(files.items())), encoding="utf-8")
    if archive:
        with zipfile.ZipFile(archive,"x",zipfile.ZIP_DEFLATED) as z:
            for name in sorted((*files, "SHA256SUMS")):
                z.write(output / name,name)
    print(output / "index.html")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--archive",type=Path)
    parser.add_argument("--charted",type=Path)
    args=parser.parse_args()
    build(args.data,args.output,args.archive,args.charted)
