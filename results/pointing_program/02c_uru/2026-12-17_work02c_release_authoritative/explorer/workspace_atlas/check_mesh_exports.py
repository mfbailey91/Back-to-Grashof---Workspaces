"""Check the mesh archive's stored bytes, indices, groups, and set semantics."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from build_meshes import LAYERS, sha256, signed_volume


def read_obj(path):
    vertices, groups = [], {}
    group_start = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        kind, *values = line.split()
        if kind == "g":
            (group_name,) = values
            assert group_name not in groups
            group = {"faces": [], "points": []}
            groups[group_name] = group
            group_start = len(vertices)
        elif kind == "usemtl":
            (group["material"],) = values
        elif kind == "v":
            vertices.append([float(value) for value in values])
        elif kind in ("f", "p"):
            indices = [int(value) - 1 for value in values]
            assert len(indices) == (3 if kind == "f" else 1)
            assert all(group_start <= index < len(vertices) for index in indices)
            group["faces" if kind == "f" else "points"].append(indices)
    return np.asarray(vertices, dtype=np.float64).reshape(-1, 3), groups


def check_mesh(vertices, groups, parts, layer, expected_volume):
    expected_names = [f"{layer}_component_{part['index']}_{part['kind']}" for part in parts]
    assert list(groups) == expected_names
    solid_volume = 0.0
    for part, group in zip(parts, groups.values(), strict=True):
        assert group["material"] == layer
        if part["kind"] == "point":
            [[point]] = group["points"]
            assert list(vertices[point]) == [0, 0, 0] and not group["faces"]
            continue
        assert not group["points"] and group["faces"]
        faces = np.asarray(group["faces"])
        radii = np.linalg.norm(vertices[faces], axis=-1)
        assert np.allclose(radii, part["radius"], atol=0, rtol=2e-11)
        volume = signed_volume(vertices, faces)
        assert (volume < 0) == (part["kind"] == "cavity")
        if part["kind"] != "isolated_sphere":
            solid_volume += volume
    assert math.isclose(solid_volume, expected_volume, rel_tol=2e-11, abs_tol=0)


def check(root):
    for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, path = line.split(maxsplit=1)
        assert sha256(root / path) == digest
    library = json.loads((root / "atlas_data.json").read_text(encoding="utf-8"))
    validation = json.loads((root / "validation.json").read_text(encoding="utf-8"))
    exact = root / "meshes" / "atlas_boundary"
    sampled = root / "meshes" / "sampled_cartesian"
    checked = set()
    for case, record in zip(library["cases"], validation["cases"], strict=True):
        ident = case["id"]
        assert ident == record["id"]
        masks = np.load(root / "closed_membership" / f"arm_{ident}.npz")
        for bit, layer in zip((1, 2), LAYERS, strict=True):
            diagnostic = record["analytical_diagnostics"][layer]
            name = f"arm_{ident}_{layer}.obj"
            vertices, groups = read_obj(exact / name)
            check_mesh(
                vertices,
                groups,
                case["components"][layer],
                layer,
                diagnostic["positive_volume_mesh_volume"],
            )
            checked.add(exact / name)
            vertices, groups = read_obj(sampled / name)
            mesh = record["cartesian"]["layers"][layer]
            assert np.count_nonzero(masks["membership"] & bit) == mesh["closed_samples"]
            if mesh["solid_samples"]:
                (group,) = groups.values()
                assert group["material"] == layer and not group["points"]
                assert len(group["faces"]) == sum(c["triangles"] for c in mesh["components"])
                assert math.isclose(
                    signed_volume(vertices, np.asarray(group["faces"])),
                    mesh["positive_volume_mesh_volume"],
                    rel_tol=2e-11,
                    abs_tol=0,
                )
            else:
                assert len(vertices) == len(groups) == 0
            checked.add(sampled / name)
        combined = exact / f"arm_{ident}_combined.obj"
        vertices, groups = read_obj(combined)
        assert all(group["material"] in LAYERS for group in groups.values())
        for layer in LAYERS:
            diagnostic = record["analytical_diagnostics"][layer]
            filtered = {key: value for key, value in groups.items() if value["material"] == layer}
            check_mesh(
                vertices,
                filtered,
                case["components"][layer],
                layer,
                diagnostic["positive_volume_mesh_volume"],
            )
        checked.add(combined)
        masks.close()
    assert checked == set((root / "meshes").rglob("*.obj"))
    print(f"Checked {len(checked)} OBJ records, {len(library['cases'])} masks and SHA-256 manifest")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    check(parser.parse_args().root)
