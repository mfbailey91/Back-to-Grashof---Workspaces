"""Export the analytical and Cartesian workspace meshes for the Pointing Laboratory.

Coordinates are Cartesian [x,y,z] about the shoulder O. The physical ordered
lengths are [a,b,c] and rho=||p|| is the virtual length. The control uses the
unrestricted z,y,y,z,y serial chain pointing +x at home. OBJ files have common
arbitrary length units and complete surfaces. Cutaways are a display setting.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import subprocess
from fractions import Fraction
from pathlib import Path
from time import perf_counter

import numpy as np
import skimage
import trimesh
from skimage.measure import marching_cubes

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "workspace_cli.cjs"
CONTROLS = HERE.parent / "workspace_cases.json"
LAYERS = ("reachable", "full_pointing")
MATERIALS = """newmtl reachable
Kd 0.45 0.53 0.62
d 0.35
newmtl full_pointing
Kd 0.06 0.54 0.50
d 0.9
"""
TOL = 64 * np.finfo(np.float64).eps
ICOSPHERE_SUBDIVISIONS = 4
EXPECTED_EXACT_VOLUME_ERROR = 0.005


def js_call(node, mode, lengths, *options):
    """Keep normalized membership, interval clipping and poses in PointingMath."""
    return subprocess.check_output(
        [node, str(CLI), mode, *lengths, *(str(option) for option in options)]
    )


def shell_reference(lengths):
    """Independent shoulder-centered wrist-shell arithmetic in rational units."""
    a, b, c = map(Fraction, lengths)
    extent = a + b + c
    gap = abs(a - b)
    outer = a + b - c
    lower = min(c - gap, outer)
    upper = c + gap
    full = []
    if lower >= 0:
        full.append((Fraction(0), lower))
    if upper <= outer:
        if full and upper == lower:
            full = [(Fraction(0), outer)]
        else:
            full.append((upper, outer))
    reachable = [(max(Fraction(0), 2 * max(a, b, c) - extent), extent)]
    return {
        layer: [list(map(float, pair)) for pair in intervals]
        for layer, intervals in zip(LAYERS, (reachable, full), strict=True)
    }


def compare_intervals(actual, expected, scale):
    for layer in LAYERS:
        measured = actual[layer]
        reference = expected[layer]
        assert len(measured) == len(reference), (layer, measured, reference)
        for pair, baseline in zip(measured, reference, strict=True):
            assert (pair[0] == pair[1]) == (baseline[0] == baseline[1]), (layer, pair, baseline)
            assert np.allclose(pair, baseline, rtol=0, atol=TOL * scale), (layer, pair, baseline)


def analytical_volume(intervals):
    return sum(4 * math.pi / 3 * (hi**3 - lo**3) for lo, hi in intervals)


def radial_parts(intervals):
    """Return boundary and lower-dimensional records of the represented set."""
    parts = []
    for index, (lo, hi) in enumerate(intervals, 1):
        if lo == hi:
            parts.append(
                {
                    "index": index,
                    "radius": lo,
                    "kind": "point" if lo == 0 else "isolated_sphere",
                    "dimension": 0 if lo == 0 else 2,
                }
            )
        else:
            parts.append({"index": index, "radius": hi, "kind": "outer", "dimension": 2})
            if lo > 0:
                parts.append({"index": index, "radius": lo, "kind": "cavity", "dimension": 2})
    return parts


def exact_meshes(parts, unit):
    records = []
    for part in parts:
        kind = part["kind"]
        label = f"component_{part['index']}_{kind}"
        if kind == "point":
            records.append((label, None))
            continue
        faces = unit.faces[:, ::-1] if kind == "cavity" else unit.faces
        records.append(
            (
                label,
                trimesh.Trimesh(
                    unit.vertices * part["radius"],
                    faces,
                    process=False,
                ),
            )
        )
    return records


def write_obj(path, groups, description):
    with path.open("w", encoding="utf-8") as obj:
        obj.write(f"# {description}\n# Common arbitrary length units. Complete surfaces.\n")
        obj.write("mtllib workspace.mtl\n")
        offset = 1
        for layer, items in groups:
            if not items:
                obj.write(f"# {layer}: no surface\n")
            for label, mesh in items:
                obj.write(f"g {layer}_{label}\nusemtl {layer}\n")
                if mesh is None:
                    obj.write(f"v 0 0 0\np {offset}\n")
                    offset += 1
                    continue
                np.savetxt(obj, mesh.vertices, fmt="v %.12g %.12g %.12g")
                np.savetxt(obj, mesh.faces + offset, fmt="f %d %d %d")
                offset += len(mesh.vertices)


def signed_volume(vertices, faces):
    triangles = vertices[faces]
    triple_products = np.einsum(
        "ij,ij->i",
        triangles[:, 0],
        np.cross(triangles[:, 1], triangles[:, 2]),
    )
    return float(triple_products.sum() / 6)


def inspect_mesh(mesh, step, expected_radii):
    """Audit topology and geometry on the actual exported triangle soup."""
    assert mesh.is_watertight and mesh.is_winding_consistent
    graph = trimesh.graph.connected_components(
        mesh.face_adjacency,
        min_len=1,
        nodes=np.arange(len(mesh.faces)),
        engine="scipy",
    )
    components = []
    for indices in graph:
        faces = mesh.faces[indices]
        vertex_ids = np.unique(faces)
        radii = np.linalg.norm(mesh.vertices[vertex_ids], axis=1)
        distance = np.abs(radii[:, None] - np.asarray(expected_radii)[None, :])
        largest_error = float(np.max(np.min(distance, axis=1)))
        assert largest_error <= math.sqrt(3) * step + TOL * max(expected_radii)
        volume = signed_volume(mesh.vertices, faces)
        components.append(
            {
                "vertices": len(vertex_ids),
                "triangles": len(faces),
                "median_radius": float(np.median(radii)),
                "max_distance_to_expected_radius": largest_error,
                "orientation": "outward" if volume > 0 else "inward",
                "signed_triangle_volume": volume,
            }
        )
    return {
        "watertight": True,
        "consistent_winding": True,
        "bounds": mesh.bounds.tolist(),
        "components": sorted(components, key=lambda item: item["median_radius"]),
    }


def analytical_diagnostics(records, parts, expected_volume):
    solids = []
    surfaces = []
    geometry = (mesh for _, mesh in records if mesh is not None)
    for part in parts:
        if part["kind"] == "point":
            continue
        mesh = next(geometry)
        view = inspect_mesh(mesh, 0, [part["radius"]])
        (component,) = view["components"]
        orientation = "inward" if part["kind"] == "cavity" else "outward"
        assert component["orientation"] == orientation
        surfaces.append({"kind": part["kind"], **view})
        if part["kind"] != "isolated_sphere":
            solids.append(component["signed_triangle_volume"])
    volume = sum(solids)
    relative_error = volume / expected_volume - 1 if expected_volume else None
    if relative_error is not None:
        assert abs(relative_error) < EXPECTED_EXACT_VOLUME_ERROR
    return {
        "positive_volume_mesh_volume": volume,
        "relative_volume_error": relative_error,
        "surfaces": surfaces,
    }


def reference_masks(lengths, radius):
    a, b, c = map(float, lengths)
    extent = a + b + c
    tol = TOL * np.maximum(extent, radius)
    reachable = np.logical_and(
        radius >= max(0, 2 * max(a, b, c) - extent) - tol, radius <= extent + tol
    )
    full = np.logical_and(np.abs(radius - c) >= abs(a - b) - tol, radius + c <= a + b + tol)
    return reachable, full


def volume_mask(mask, radius, intervals):
    # Exclude every isolated closed component from solid occupancy.
    result = np.zeros(mask.shape, dtype=bool)
    for lo, hi in intervals:
        if lo < hi:
            scale = np.maximum(radius, hi)
            result |= mask & (radius >= lo - TOL * scale) & (radius <= hi + TOL * scale)
    return result


def sample_mesh(mask, step, extent):
    if not mask.any():
        return None
    assert not any(np.take(mask, [0, -1], axis=axis).any() for axis in range(3))
    vertices, faces, _, _ = marching_cubes(
        mask,
        level=0.5,
        spacing=(step,) * 3,
        gradient_direction="ascent",
        method="lewiner",
        allow_degenerate=False,
    )
    return trimesh.Trimesh(vertices.astype(np.float64) - extent, faces, process=False)


def sampled_diagnostics(mesh, intervals, step, expected_volume):
    parts = [part for part in radial_parts(intervals) if part["kind"] in ("outer", "cavity")]
    parts.sort(key=lambda part: part["radius"])
    expected = ["inward" if part["kind"] == "cavity" else "outward" for part in parts]
    if mesh is None:
        view = {"watertight": None, "consistent_winding": None, "bounds": None, "components": []}
    else:
        view = inspect_mesh(mesh, step, [part["radius"] for part in parts])
    volume = sum(part["signed_triangle_volume"] for part in view["components"])
    signs = [part["orientation"] for part in view["components"]]
    view.update(
        positive_volume_mesh_volume=volume,
        relative_volume_error=volume / expected_volume - 1 if expected_volume else None,
        expected_surface_orientations=expected,
        resolved_surface_topology=signs == expected,
    )
    assert volume >= 0
    return view


def sample_case(node, case, intervals, n, extent, out=None):
    """Use one grid at a time and retain the closed membership separately."""
    step = 2 * extent / (n - 1)
    axis = (np.arange(n, dtype=np.float64) - (n - 1) / 2) * step
    squared = axis**2
    radius = np.sqrt(squared[:, None, None] + squared[None, :, None] + squared[None, None, :])
    start = perf_counter()
    data = js_call(node, "grid", case["lengths_decimal"], n, extent)
    runtime = {"normalized_membership_including_node_startup": perf_counter() - start}
    membership = np.frombuffer(data, dtype=np.uint8).reshape((n,) * 3)
    assert membership.max() <= 3 and not (membership == 2).any()
    start = perf_counter()
    references = reference_masks(case["lengths_decimal"], radius)
    record = {
        "axis_samples": n,
        "extent": extent,
        "step": step,
        "grid_points": radius.size,
        "layers": {},
        "seconds": runtime,
    }
    for bit, layer, oracle in zip((1, 2), LAYERS, references, strict=True):
        closed = membership & bit != 0
        mismatch = int(np.count_nonzero(closed != oracle))
        assert mismatch == 0, (case["id"], n, layer, mismatch)
        solids = volume_mask(closed, radius, intervals[layer])
        sample_start = perf_counter()
        mesh = sample_mesh(solids, step, extent)
        runtime[f"{layer}_mesh_extraction"] = perf_counter() - sample_start
        record["layers"][layer] = {
            "closed_samples": int(closed.sum()),
            "solid_samples": int(solids.sum()),
            "shell_oracle_disagreements": mismatch,
            **sampled_diagnostics(
                mesh, intervals[layer], step, analytical_volume(intervals[layer])
            ),
        }
        if out is not None:
            export_start = perf_counter()
            groups = [] if mesh is None else [(layer, [("sampled_solid", mesh)])]
            write_obj(
                out / "meshes" / "sampled_cartesian" / f"arm_{case['id']}_{layer}.obj",
                groups,
                "Approximate marching-cubes surface of positive-volume occupancy.",
            )
            runtime[f"{layer}_obj_write"] = perf_counter() - export_start
    runtime["total_after_normalized_membership"] = perf_counter() - start
    if out is not None:
        masks = out / "closed_membership"
        masks.mkdir(exist_ok=True)
        np.savez_compressed(masks / f"arm_{case['id']}.npz", membership=membership)
    return record


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate(node, out, edited_lengths=None, step=0.08):
    begin = perf_counter()
    frozen = json.loads(CONTROLS.read_text(encoding="utf-8"))
    cases = frozen["cases"]
    if edited_lengths is not None:
        cases = [{"id": "custom", "name": "Edited geometry", "lengths_decimal": edited_lengths}]
    metadata = {
        "architecture": frozen["scope"],
        "units": "Common arbitrary length units; Cartesian coordinates at shoulder origin",
        "axes": "z,y,y,z,y in the zero configuration; terminal pointing +x at home",
        "query": "Production FK at joint angles [132,-36,64,-22,-18] degrees",
        "interval_method": "Production PointingMath atlas-line/plane intersection in eta",
        "mesh_method": f"Icosphere subdivided {ICOSPHERE_SUBDIVISIONS} times at each boundary",
        "closed_membership": "NPZ uint8, C-order x/y/z, bit 0 reachable, bit 1 full pointing",
        "sampled_method": "Lewiner marching cubes at 0.5 on positive-volume membership",
        "cases": [],
    }
    validation = {
        "versions": {
            "platform": platform.platform(),
            "cpu": platform.processor(),
            "python": platform.python_version(),
            "node": subprocess.check_output([node, "--version"], text=True).strip(),
            "numpy": np.__version__,
            "scikit_image": skimage.__version__,
            "trimesh": trimesh.__version__,
        },
        "hashes": {
            path.name: sha256(path)
            for path in (Path(__file__), CLI, CLI.with_name("pointing_math.js"), CONTROLS)
        },
        "comparison_tolerance": "64 double eps times characteristic physical scale",
        "analytical_volume_relative_tolerance": EXPECTED_EXACT_VOLUME_ERROR,
        "resolution": {},
        "cases": [],
        "new_research_jobs": 0,
    }
    exact_dir = out / "meshes" / "atlas_boundary"
    sampled_dir = out / "meshes" / "sampled_cartesian"
    for directory in (exact_dir, sampled_dir):
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "workspace.mtl").write_text(MATERIALS, encoding="utf-8")
    unit = trimesh.creation.icosphere(subdivisions=ICOSPHERE_SUBDIVISIONS)
    for case in cases:
        case_start = perf_counter()
        ident = case["id"]
        lengths = case["lengths_decimal"]
        interval_result = json.loads(js_call(node, "intervals", lengths))
        intervals = {
            "reachable": interval_result["reachable"],
            "full_pointing": interval_result["full"],
        }
        total_length = sum(map(float, lengths))
        compare_intervals(intervals, shell_reference(lengths), total_length)
        if edited_lengths is None:
            compare_intervals(
                intervals, {layer: case[f"{layer}_intervals"] for layer in LAYERS}, total_length
            )
        pose = json.loads(js_call(node, "pose", lengths))
        volumes = {layer: analytical_volume(intervals[layer]) for layer in LAYERS}
        fraction = volumes["full_pointing"] / volumes["reachable"]
        assert 0 <= fraction <= 1
        if edited_lengths is None:
            for layer, volume in volumes.items():
                assert math.isclose(volume, case[f"{layer}_volume"], rel_tol=TOL, abs_tol=TOL)
            assert math.isclose(fraction, case["full_pointing_fraction"], rel_tol=TOL, abs_tol=TOL)
        parts = {layer: radial_parts(intervals[layer]) for layer in LAYERS}
        records = {layer: exact_meshes(parts[layer], unit) for layer in LAYERS}
        diagnostics = {
            layer: analytical_diagnostics(records[layer], parts[layer], volumes[layer])
            for layer in LAYERS
        }
        exact_seconds = perf_counter() - case_start
        export_start = perf_counter()
        for layer in LAYERS:
            write_obj(
                exact_dir / f"arm_{ident}_{layer}.obj",
                [(layer, records[layer])],
                "Analytical interval boundaries tessellated at their analytical radii.",
            )
        write_obj(
            exact_dir / f"arm_{ident}_combined.obj",
            list(records.items()),
            "Overlay of separate reachable and full-pointing boundary groups.",
        )
        obj_seconds = perf_counter() - export_start
        if edited_lengths is None:
            n, extent = 81, 3.2
        else:
            half_count = math.ceil(total_length / step) + 1
            n, extent = 2 * half_count + 1, half_count * step
            if n > 161:
                raise ValueError("The chosen step exceeds the 161 samples per axis cap")
        baseline = sample_case(node, case, intervals, n, extent, out)
        record = {
            "id": ident,
            "name": case["name"],
            "lengths": list(map(float, lengths)),
            "lengths_decimal": lengths,
            **intervals,
            "components": parts,
            "reachable_volume": volumes["reachable"],
            "full_pointing_volume": volumes["full_pointing"],
            "full_pointing_fraction": fraction,
            "pose": pose,
        }
        metadata["cases"].append(record)
        validation["cases"].append(
            {
                "id": ident,
                "analytical_diagnostics": diagnostics,
                "analytical_and_oracle_seconds": exact_seconds,
                "analytical_obj_write_seconds": obj_seconds,
                "cartesian": baseline,
            }
        )
        if edited_lengths is None and ident in ("03", "08", "09"):
            validation["resolution"][ident] = [
                sample_case(node, case, intervals, 41, extent),
                baseline,
                sample_case(node, case, intervals, 161, extent),
            ]
        print(f"{ident}  {intervals['reachable']}  {intervals['full_pointing']}", flush=True)

    metadata["grid"] = {
        key: validation["cases"][0]["cartesian"][key]
        for key in ("axis_samples", "extent", "step", "grid_points")
    }
    metadata["grid"]["origin_xyz"] = [-metadata["grid"]["extent"]] * 3
    validation["total_seconds"] = perf_counter() - begin
    write_json(out / "atlas_data.json", metadata)
    write_json(out / "validation.json", validation)
    paths = sorted(path for path in out.rglob("*") if path.is_file() and path.name != "SHA256SUMS")
    (out / "SHA256SUMS").write_text(
        "".join(f"{sha256(path)}  {path.relative_to(out).as_posix()}\n" for path in paths),
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New export directory")
    parser.add_argument("--node", default="node")
    parser.add_argument(
        "--lengths", nargs=3, metavar=("A", "B", "C"), help="Export a single edited geometry"
    )
    parser.add_argument("--step", type=float, default=0.08, help="Physical grid step for --lengths")
    args = parser.parse_args()
    if not math.isfinite(args.step) or args.step <= 0:
        parser.error("--step must be finite and positive")
    if args.lengths is not None:
        lengths = list(map(float, args.lengths))
        if (
            not all(math.isfinite(value) and value >= 0 for value in lengths)
            or min(lengths[:2]) <= 0
        ):
            parser.error("A and B must be finite and positive and C finite and nonnegative")
    if args.output.exists() and any(args.output.iterdir()):
        parser.error("--output must be an empty or new directory")
    generate(args.node, args.output, args.lengths, args.step)


if __name__ == "__main__":
    main()
