#!/usr/bin/env python3
"""Reopen sampled Atlas exports against their published registrations and point receipts."""
from __future__ import annotations

import argparse
import csv
import json
from fractions import Fraction
from pathlib import Path

from PIL import Image, PngImagePlugin
from build_uru_02f5a_lab import import_atlas_replay
from grashof_workspace.pointing_families.uru_02f1.request import physical_input


AXES = ("x", "y", "z")
LAYERS = ("ideal", "free", "finite", "position")
GRADES = dict(zip("YNOUCX", ("YES", "NO", "OPEN", "UNCOMPUTED", "CONFLICT", "CONFLICT"), strict=True))


def read(path):
    return json.loads(path.read_bytes())


def point(grid, index):
    x, y, z = (len(grid["axes"][k]) for k in AXES)
    if type(index) is not int or not 0 <= index < x * y * z:
        raise ValueError("Invalid registered center")
    digits = (index % x, (index // x) % y, index // (x * y))
    return tuple(Fraction(grid["axes"][k][i], grid["denominator"]) for k, i in zip(AXES, digits, strict=True))


def physical(request):
    return physical_input({k: v for k, v in request.items() if k not in {"heading", "units"}}).identity


def stage_delta(before, after):
    if before == "O" and after in {"Y", "N"}:
        return "OPEN → " + GRADES[after]
    if before in {"Y", "N"} and before != after:
        return "CONFLICT"
    return {"O": "OPEN", "U": "UNCOMPUTED", "C": "CONFLICT", "X": "CONFLICT"}.get(after, "UNCHANGED")


class Verifier:
    def __init__(self, atlas):
        self.atlas = atlas
        self.profiles = {
            row["id"]: row for row in read(atlas / "manifest.json")["profiles"]
        }
        packets = import_atlas_replay(atlas / "atlas-replay.json")
        self.receipts = {(row["record"]["request_id"], row["record"]["effective_full"]["sha256"]): row
                         for row in packets}
        self.grids = {}

    def grid(self, name):
        if name not in self.grids:
            owner = next((row for row in self.profiles.values()
                          if any(e["id"] == name for e in row.get("grids", {}).values())), None)
            if owner is None:
                raise ValueError("Section has no registered mechanism")
            file = next(e["json"] for e in owner["grids"].values() if e["id"] == name)
            self.grids[name] = read(self.atlas / file)
        return self.grids[name]

    def inspect(self, path):
        obj = read(path)
        raw, selected, name = (obj[k] for k in ("input", "current", "grid"))
        if raw.get("units", "model") != "model":
            raise ValueError("Point units changed")
        identity = physical(raw)
        if obj["physical_id"] != identity or physical(selected["input"]) != identity:
            raise ValueError("Inspection changed physical mechanism or exact target")
        if (identity, selected["proof"]) not in self.receipts:
            raise ValueError("Unknown exact point proof")
        if name is None:
            if any(obj[k] is not None for k in ("grid_id", "index", "plane", "slice", "layer_proofs", "stages")):
                raise ValueError("Point-only inspection borrowed grid fields")
        else:
            grid = self.grid(name)
            raw_from_grid = {k: grid[k] for k in ("abc", "stops", "angles") if k in grid}
            if physical({**raw_from_grid, "p": raw["p"]}) != identity or obj["grid_id"] != grid["grid_id"]:
                raise ValueError("Exact point attached to a different mechanism or grid")
            index = obj["index"]
            if index is None:
                if obj["layer_proofs"] is not None or obj["stages"] is not None:
                    raise ValueError("Off-grid point borrowed a layer proof")
            else:
                expected = point(grid, index)
                if tuple(map(Fraction, raw["p"])) != expected:
                    raise ValueError("Inspected center coordinates changed")
                axis = self.section_axis(obj["plane"])
                if Fraction(obj["slice"]) != expected[AXES.index(axis)]:
                    raise ValueError("Inspected slice changed")
                ids = {layer: f"{grid['proof']}/{index}/{layer}" for layer in LAYERS}
                if ids != obj["layer_proofs"] or grid.get("proof_refs", {}).get(str(index)) != obj["stages"]:
                    raise ValueError("Inspected layer or phase proof changed")
        return obj

    @staticmethod
    def section_axis(plane):
        if plane not in {"xy", "xz", "yz"}:
            raise ValueError("Unexpected Cartesian section")
        return next(a for a in AXES if a not in plane)

    def csv(self, path, name, plane, coordinate):
        grid = self.grid(name)
        axis = self.section_axis(plane)
        at = AXES.index(axis)
        x, y, z = (len(grid["axes"][k]) for k in AXES)
        expected = (i for i in range(x * y * z) if point(grid, i)[at] == coordinate)
        with path.open(newline="") as stream:
            rows = list(csv.DictReader(stream))
        fields = grid["fields"]
        for row, index in zip(rows, expected, strict=True):
            if (int(row["index"]) != index or row["grid"] != name or row["plane"] != plane or
                row["policy"] != grid["policy"] or row["grid_registration"] != grid["grid_id"] or
                Fraction(row["slice"]) != coordinate or tuple(Fraction(row[k]) for k in AXES) != point(grid, index)):
                raise ValueError("CSV order, coordinate or section identity changed")
            if any(row[k] != GRADES[fields[k][index]] or row[k+"_proof"] != f"{grid['proof']}/{index}/{k}" for k in LAYERS):
                raise ValueError("CSV layer grade or proof changed")
            finite_before, finite_b4, finite = (fields[k][index] for k in ("finite_5a", "finite_b4", "finite"))
            if row["delta_b4"] != stage_delta(finite_before, finite_b4) or row["delta_b5"] != stage_delta(finite_b4, finite):
                raise ValueError("CSV stage delta changed")
            labeled = ("PROVED_LOSS" if fields["free"][index] == "Y" and finite == "N" else
                       "UNRESOLVED" if fields["free"][index] == "Y" and finite == "O" else "")
            if row["comparison"] != labeled:
                raise ValueError("CSV loss is not supported by a verified NO")
        return len(rows)

    def image(self, path, inspection):
        with Image.open(path) as picture:
            metadata = json.loads(picture.info["Pointing Lab section"])
            if picture.format != "PNG" or picture.width < 100 or picture.height < 100:
                raise ValueError("Invalid section PNG")
            picture.verify()
        grid = self.grid(inspection["grid"])
        if any(metadata[key] != inspection[key] for key in ("grid", "grid_id", "plane", "slice", "index", "physical_id")):
            raise ValueError("Section PNG differs from its exact inspection view")
        if metadata["profile"] != grid["profile"] or metadata["proof"] != grid["proof"] or metadata["policy"] != grid["policy"]:
            raise ValueError("Section PNG proof or mechanism changed")
        if tuple(map(Fraction, metadata["point"])) != tuple(map(Fraction, inspection["input"]["p"])):
            raise ValueError("Section PNG has a different exact selected point")
        return metadata


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("atlas", type=Path)
    p.add_argument("export", type=Path)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    verify = Verifier(args.atlas)
    sources = sorted(d for d in args.export.iterdir() if d.is_dir() and d.name in {"live", "offline"})
    if not sources:
        p.error("No test browser exports")
    results = []
    for folder in sources:
        source = verify.inspect(folder / "P154-43444.json")
        rows = {plane: verify.csv(folder / f"P154-{plane}.csv", source["grid"], plane, value)
                for plane, value in (("xy", Fraction(0)), ("xz", Fraction(0)), ("yz", Fraction(-18, 25)))}
        image = verify.image(folder / "P154-xy.png", source)
        off = verify.inspect(folder / "W5-offgrid.json")
        point_only = verify.inspect(folder / "boundary-0.364.json")
        changes = {}
        negative = args.output.parent
        for name, mutate in {
            "slice": lambda data: {**data, "slice": "1/100"},
            "units": lambda data: {**data, "input": {**data["input"], "units": "mm"}},
        }.items():
            target = negative / f"invalid-{folder.name}-{name}.json"
            target.write_text(json.dumps(mutate(source)))
            try:
                verify.inspect(target)
            except ValueError as error:
                changes[name] = str(error)
            else:
                raise ValueError("M13 altered inspection accepted")
        target = negative / f"invalid-{folder.name}-panel.png"
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Pointing Lab section", json.dumps({**image, "plane": "xz"}))
        with Image.open(folder / "P154-xy.png") as original:
            original.save(target, pnginfo=metadata)
        try:
            verify.image(target, source)
        except ValueError as error:
            changes["panel"] = str(error)
        else:
            raise ValueError("Image for another section was accepted")
        results.append({"mode": folder.name, "status": "PASS", "registered_rows": rows, "png": image,
                        "off_grid": off["input"]["p"], "point_only": point_only["input"]["p"], "negative": changes})
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("PASS browser export readback", len(results), "modes")


if __name__ == "__main__":
    main()
