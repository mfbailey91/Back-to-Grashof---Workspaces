"""Export model-unit meshes and independently audit their wire representation."""
from hashlib import sha256
from pathlib import Path

import numpy as np

from ...uru_02f.request import encoded
from .topology import Mesh

PALETTE = {"R0": (0.34,0.47,0.60), "F0": (0.13,0.57,0.51),
           "RL": (0.26,0.38,0.53), "FL": (0.04,0.45,0.38)}


def write_json(path, row):
    path.write_bytes(encoded(row))


def digest_file(path):
    return sha256(path.read_bytes()).hexdigest()


def write_obj(path, layers):
    path = Path(path)
    material = path.with_suffix(".mtl")
    with material.open("w") as out:
        for tag, color in PALETTE.items():
            out.write(f"newmtl {tag}\nKd {' '.join(str(c) for c in color)}\n\n")
    index = 1
    with path.open("w") as out:
        out.write("# URU shoulder coordinates, model units\n")
        out.write(f"mtllib {material.name}\n")
        for tag, mesh in layers.items():
            out.write(f"g {tag}\nusemtl {tag}\n")
            for point in np.concatenate((mesh.vertices, mesh.points)):
                out.write("v " + " ".join(format(x, ".17g") for x in point) + "\n")
            for face in mesh.faces:
                out.write("f " + " ".join(str(x + index) for x in face) + "\n")
            for n in range(len(mesh.points)):
                out.write(f"p {index+len(mesh.vertices)+n}\n")
            index += len(mesh.vertices)+len(mesh.points)


def reopen_obj(path, expected):
    groups = {}
    vertices = []
    active = None
    material = False
    for raw in Path(path).read_text().splitlines():
        parts = raw.split()
        if not parts:
            continue
        verb, *args = parts
        if verb == "g":
            if len(args) != 1 or args[0] in groups:
                raise ValueError("invalid grouped OBJ inventory")
            active = args[0]
            groups[active] = {"f": [], "p": []}
        elif verb == "v":
            vertices.append(tuple(map(float,args)))
        elif verb in {"f","p"}:
            groups[active][verb].append(tuple(int(x) - 1 for x in args))
        elif verb == "mtllib":
            material = len(args) == 1 and (Path(path).parent / args[0]).is_file()
    if not material or set(groups) != set(expected):
        raise ValueError("mesh export omitted groups or material")
    points = np.asarray(vertices).reshape(-1,3)
    order = 0
    for name, mesh in expected.items():
        read = groups[name]
        n = len(mesh.vertices)
        k = len(mesh.points)
        group_points = points[order:order+n+k]
        if not (np.array_equal(group_points, np.concatenate((mesh.vertices, mesh.points)))
                and np.array_equal(np.asarray(read["f"]).reshape(-1,3),mesh.faces + order)
                and np.array_equal(np.asarray(read["p"]).reshape(-1), np.arange(order+n, order+n+k))):
            raise ValueError("OBJ values changed model coordinates, surface or points")
        order += n+k
    if order != len(points):
        raise ValueError("OBJ contains orphan vertices")
    return {"groups": list(expected), "global_vertices": order,
            "material": material, "exact_roundtrip": True}
