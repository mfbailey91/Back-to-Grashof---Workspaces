"""Serialize the diagnostic comparison and bind chart owners to both wires."""
from hashlib import sha256
from time import perf_counter

import numpy as np

from ..uru_02f5e.registry import physical_id
from ..uru_02g2 import records
from ..uru_02g2.sections import assets
from ..uru_02g3 import endpoints, rear_seam
from ..uru_02g4.fidelity import wire_paths
from . import surface


def array_digest(array, dtype):
    return sha256(np.ascontiguousarray(array, dtype=dtype)).hexdigest()


def owners(output, key, layer):
    labels, codes = np.unique(layer.labels, return_inverse=True)
    if len(labels) > 64:
        raise ValueError("too many incident chart labels")
    codes = codes.astype(np.uint8)
    incidence = np.zeros(len(layer.vertices), dtype=np.uint64)
    bits = np.left_shift(np.uint64(1), codes.astype(np.uint64))
    for col in layer.faces.T:
        np.bitwise_or.at(incidence, col, bits)
    filename = f"owners/{key}.npz"
    path = output/filename
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, labels=labels, codes=codes, ids=layer.ids, parents=layer.parents,
                        seed=layer.seed, vertex_charts=incidence, lineage=np.concatenate(layer.lineage))
    return filename


def build(units, baseline, output):
    packets, timings = {}, {}
    for _, case, physical, group in units:
        start = perf_counter()
        segments = [endpoints.endpoints(row) for row in group]
        for chart, level, control in surface.levels(physical, segments):
            inherited_seconds = perf_counter()-start
            for name in surface.TREATMENTS:
                begin = perf_counter()
                layer, result = surface.treat(chart, control, name, level)
                duration = inherited_seconds+perf_counter()-begin
                root = output/"variants"/name
                root.mkdir(parents=True, exist_ok=True)
                descriptor = assets.candidate(root, case, "FL", level, layer.mesh())
                key, paths = wire_paths(root, case, level)
                hashes = {fmt: records.sha(path) for fmt, path in paths.items()}
                if name == "R":
                    previous = wire_paths(baseline/"surface", case, level)[1]
                    if hashes != {fmt: records.sha(path) for fmt, path in previous.items()}:
                        raise ValueError(f"the inherited control changed: {key}")
                ownership = owners(root, key, layer)
                packets[f"{name}/{key}"] = {**result, "physical_id": physical_id(physical), "format_sha256": hashes,
                    "ownership": ownership, "ownership_sha256": records.sha(root/ownership),
                    "faces_sha256": array_digest(layer.faces, "<i8"), "triangles": len(layer.faces),
                    "vertices": len(layer.vertices), "wire": descriptor}
                timings[f"{name}/{key}"] = {"construction_s": duration,
                    "core_array_bytes": sum(v.nbytes for v in (layer.vertices, layer.faces, layer.labels, layer.ids,
                                                                layer.parents, layer.seed, *layer.lineage))}
                print("surface", name, key, len(layer.faces), result["status"], flush=True)
            start = perf_counter()
    return packets, timings


def read(output, case, level, name, packet):
    root = output/"variants"/name
    key, paths = wire_paths(root, case, level)
    if packet["format_sha256"] != {fmt: records.sha(path) for fmt, path in paths.items()}:
        raise ValueError(f"wire hash mismatch: {name}/{key}")
    wires = rear_seam.open_wires(paths["JS"], paths["OBJ"], key)
    path = root/packet["ownership"]
    if records.sha(path) != packet["ownership_sha256"]:
        raise ValueError("face owner manifest mismatch")
    with np.load(path, allow_pickle=False) as data:
        owner = {key: data[key] for key in data.files}
    labels, codes = owner["labels"], owner["codes"]
    if not all(surface.region_kind(label) for label in labels) or np.max(codes) >= len(labels):
        raise ValueError("invalid Typical90 owner chart")
    ids, parent, lineage = owner["ids"], owner["parents"], owner["lineage"]
    if np.any(lineage[:, 0] <= lineage[:, 1]) or np.any(lineage[:-1, 0]+1 != lineage[1:, 0]):
        raise ValueError("invalid face ancestry ordering")
    base = int(lineage[0, 0])
    created = ids >= base
    if (len(np.unique(ids)) != len(ids) or np.any(parent[~created] != -1)
            or not np.array_equal(parent[created], lineage[ids[created]-base, 1])):
        raise ValueError("face parent is detached from refinement order")
    incidence = np.zeros(packet["vertices"], dtype=np.uint64)
    bits = np.left_shift(np.uint64(1), codes.astype(np.uint64))
    for mesh in wires.values():
        if (len(mesh.xyz) != packet["vertices"] or len(mesh.faces) != packet["triangles"]
                or len(codes) != len(mesh.faces) or array_digest(mesh.faces, "<i8") != packet["faces_sha256"]):
            raise ValueError("owner indices are detached from decoded triangles")
        incidence.fill(0)
        for col in mesh.faces.T:
            np.bitwise_or.at(incidence, col, bits)
        if not np.array_equal(incidence, owner["vertex_charts"]):
            raise ValueError("vertex chart incidence changed during serialization")
    return wires, owner
