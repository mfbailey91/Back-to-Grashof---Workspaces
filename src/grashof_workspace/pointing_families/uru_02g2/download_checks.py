"""Replay the specific offline 10-Narrow witness and transverse XY section."""
import csv
import subprocess

import numpy as np

from ..uru_02g_atlas.gallery_stage import read_js_mesh
from . import records


def point_target(exact, point, tip, axis):
    target = next(row for row in exact["inspections"]
                  if row["p"] == ["83911/100000", "0", "0"] and row["ray"] == [1, 0, 0])
    pose = point["pose"]
    witnesses = [target["pose"], *target["other_poses"]]
    index = pose["witness_index"]
    if (point["case"] != exact["case"] or point["physical"] != exact["physical"]
            or any(point[k] != target[k] for k in ("p", "direction", "ray", "full", "reach"))
            or type(index) is not int or not 0 <= index < len(witnesses)
            or pose["q_deg"] != witnesses[index]["q_deg"] or pose["legal"] is not True):
        raise ValueError("downloaded witness detached from requested task")
    direction = np.asarray(target["ray"], dtype=float)
    residuals = [np.linalg.norm(np.subtract(tip, [.83911, 0., 0.])),
                 np.linalg.norm(axis - direction/np.linalg.norm(direction))]
    if (not all(e <= 1e-7 for e in residuals)
            or not np.allclose(residuals, [pose["tip_residual"], pose["axis_residual"]], rtol=0, atol=1e-12)):
        raise ValueError("actual FK differs from requested coordinates or heading")


def transverse_cut(mesh, z):
    """Exact fixture topology. Intersect independently in double precision, preserving face order."""
    v = np.asarray(mesh.vertices, dtype=float)
    if len(mesh.points) or np.any(np.abs(v[:, 2]-z) <= 1e-9*max(1, abs(z))):
        raise ValueError("fixture now needs explicit point or tangent handling")
    levels = v[mesh.faces, 2]
    faces = v[mesh.faces[(np.min(levels, axis=1) < z) & (np.max(levels, axis=1) > z)]]
    segments = []
    for face in faces:
        ends = []
        for a, b in zip(face, (face[1], face[2], face[0])):
            if (a[2] < z) != (b[2] < z):
                p = a + (b-a)*((z-a[2])/(b[2]-a[2]))
                p[2] = z
                ends.append(p)
        if len(ends) != 2:
            raise ValueError("unresolved section incidence")
        segments.append(ends)
    return np.asarray(segments)


def section_target(wire, atlas, exact, doc):
    # Use the same number serialization as Web Crypto. Parse data, never run downloaded scripts.
    script = """const d=JSON.parse(require('fs').readFileSync(0,'utf8'));
    delete d.sha256;
    process.stdout.write(require('crypto').createHash('sha256').update(JSON.stringify(d)).digest('hex'));"""
    digest = subprocess.run(["node", "-e", script], input=(wire/"section.json").read_bytes(),
                            capture_output=True, timeout=15, check=True).stdout.decode()
    if (doc["sha256"] != digest or doc["case"] != exact["case"] or
            doc["schema"] != "uru.02g2.section.v1" or doc["axis"] != 2 or doc["offset"] != 1.4 or
            doc["basis"] != [[1, 0, 0], [0, 1, 0]] or doc["frame"] != "shoulder XYZ" or doc["units"] != "model"):
        raise ValueError("invalid section identity or digest")
    with (wire/"section.csv").open(newline="") as f:
        rows = iter(list(csv.reader(f)))
    header = "layer,availability,qualification,physical_id,task,plane,exact_offset,type,x0,y0,z0,x1,y1,z1"
    if next(rows, None) != header.split(","):
        raise ValueError("wrong CSV header")
    for tag in ("R0", "F0", "RL", "FL"):
        item, layer = doc["sections"][tag], exact["layers"][tag]
        status = "diagnostic" if layer["qualification"] == "partial" else "available"
        path = records.member(atlas, layer["mesh"])
        if (records.sha(path) != layer["mesh_sha256"] or item["availability"] != status
                or item["dimension"] != 1 or item["source"] != layer["source_stage"]
                or item["evidence"] != layer["reconstruction_evidence"]
                or any(item[k] != layer[k] for k in ("mesh_sha256", "physical_id", "qualification", "task"))):
            raise ValueError("section layer detached")
        segments = transverse_cut(read_js_mesh(path, layer["key"]), doc["offset"])
        geo = item["geometry"]
        actual = np.array(geo["segments"], dtype=float)
        if (geo["points"] or geo["axis"] != 2 or geo["offset"] != doc["offset"]
                or not len(segments) or segments.shape != actual.shape
                or not np.allclose(segments, actual, rtol=0, atol=1e-12)):
            raise ValueError("section geometry differs from triangle intersections")
        common = [tag, status, layer["qualification"], layer["physical_id"], layer["task"], "XY", doc["exact_offset"]]
        if next(rows, None) != common+["status"]+[""]*6:
            raise ValueError("CSV missing layer status")
        for a, b in geo["segments"]:
            row = next(rows, [])
            if row[:8] != common+["segment"] or list(map(float, row[8:])) != a+b:
                raise ValueError("CSV does not match section geometry")
    if next(rows, None) is not None:
        raise ValueError("extra CSV data")
