#!/usr/bin/env python3
"""Export independently reopened section rows with their scored volume comparison."""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest
from run_uru_02f2_grids import read, save


def export(planes, score, volume_csv, output):
    checked = read(score)
    registered = read(planes/"seal.json")
    if (checked["gate"] != "PASS" or checked["mismatches"]
            or len(checked["planes"]) != 36 or checked["rows"] != 34812
            or {p["file"]:p["sha256"] for p in checked["planes"]}
            != {p["file"]:p["sha256"] for p in registered["planes"]}):
        raise ValueError("section comparison is incomplete")
    output.mkdir()
    exports = []
    for volume in sorted({p["volume"] for p in checked["planes"]}):
        with (volume_csv/(volume+".csv")).open(newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames
            rows = list(reader)
        if len(rows) != int(volume.rsplit("-",1)[1])**3 or any(
                int(row["index"]) != i for i,row in enumerate(rows)):
            raise ValueError("volume CSV has missing or misordered records")
        for plane in [p for p in checked["planes"] if p["volume"] == volume]:
            direct = read(planes/plane["file"])
            if digest(direct["rows"]) != plane["sha256"] or len(direct["rows"]) != plane["rows"]:
                raise ValueError("section evidence changed")
            name = Path(plane["file"]).with_suffix(".csv").name
            with (output/name).open("x",newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("section_index","axis","plane_offset","grid_id",*headers))
                for i, point in enumerate(direct["rows"]):
                    item = rows[point["index"]]
                    status = point["status"] if point["ideal"] else "OUTSIDE_IDEAL"
                    if ([float(item[k]) for k in "xyz"] != point["p"]
                            or item["position_id"] != point["request_id"]
                            or item["profile_id"] != point["profile_id"]
                            or item["calculation_id"] != point["calculation_id"]
                            or item["proof_sha256"] != point["evidence_hash"]
                            or item["status"] != status or item["strict_status"] != point["strict_status"]):
                        raise ValueError(f"section and CSV physical receipt disagree at {name}/{i}")
                    writer.writerow((i,plane["axis"],direct["offset"],direct["grid"]["grid_id"],
                                     *(item[k] for k in headers)))
            exports.append({"file":name,"rows":plane["rows"],"plane":plane["axis"],"offset":direct["offset"]})
    save(output/"inventory.json",{"rows":sum(x["rows"] for x in exports),"sections":exports})
    print(f"Exported {len(exports)} independently verified section CSVs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("planes","score","volume-csv","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    export(args.planes,args.score,args.volume_csv,args.output)
