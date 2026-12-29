#!/usr/bin/env python3
"""Export and independently audit the indexed 02H.3 analytical approximation."""

import argparse
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from fractions import Fraction as Q
from itertools import pairwise
from math import dist
from pathlib import Path
from tempfile import mkdtemp

import numpy as np

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval as I
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02g2 import records, triangles
from grashof_workspace.pointing_families.uru_02g2.sections import assets
from grashof_workspace.pointing_families.uru_02g5 import geometry
from grashof_workspace.pointing_families.uru_02h import validation
from grashof_workspace.pointing_families.uru_02h.brep import arm02, arm_support
from grashof_workspace.pointing_families.uru_02h.validation.predicates import as_point, dot, normal

STAGE = "02H.3"
SCHEMA = "uru.02h3.wires.v1"
CANDIDATE_SCHEMA = "uru.02h3.brep-mesh.v1"
REPRESENTATIONS = ("source", "JS", "OBJ")
LIMIT = 2_000_000
DIVISORS = (1000, 4000, 16000)
LIFT_TOLERANCE = 2e-12
CANDIDATE_FIELDS = {"schema", "boundary_sha256", "physical_id", "level", "target_model_unit",
                    "vertices", "triangles", "triangle_faces", "triangle_uv", "vertex_ancestry",
                    "edges", "metrics"}


@dataclass(frozen=True)
class WireScope:
    stage: str
    case: str
    physical_id: str | None = None
    models_sha256: str | None = None

    def schema(self, kind):
        return "uru." + self.stage.lower().replace(".", "") + f".{kind}.v1"

    def binding(self):
        if self.models_sha256 is None:
            return {}
        return {"case": self.case, "models_sha256": self.models_sha256}


ARM02 = WireScope(STAGE, "02-typical90")


def check_seams(graph, profile, supports, seams, xyz):
    expected = {e["id"]: e for e in graph["edges"]}
    if set(seams) != set(expected):
        raise ValueError("candidate does not carry the complete shared-edge schedule")
    vertices, interior = {}, set()
    maximum = 0.0
    for name, curve in expected.items():
        row = seams[name]
        params, ids = list(map(Q, row["parameters"])), row["vertices"]
        if (params != sorted(set(params)) or params[:1] != [0] or params[-1:] != [1]
                or list(map(str, params)) != row["parameters"] or len(params) != len(ids)
                or len(params) < 2 or len(set(ids)) != len(ids)
                or any(type(i) is not int or not 0 <= i < len(xyz) for i in ids)):
            raise ValueError(f"shared trim lacks canonical ordered parameters and indices: {name}")
        for vertex, index in zip(curve["vertices"], (ids[0], ids[-1]), strict=True):
            if vertices.setdefault(vertex, index) != index:
                raise ValueError(f"analytical edge endpoint was duplicated: {vertex}")
        if interior.intersection(ids[1:-1]):
            raise ValueError("distinct shared trims alias a numerical interior vertex")
        interior.update(ids[1:-1])
        for t, i in zip(params, ids, strict=True):
            point = arm_support.global_point(profile, curve["curve"], float(t), supports)
            maximum = max(maximum, dist(point, xyz[i]))
    if len(vertices) != len(set(vertices.values())) or interior.intersection(vertices.values()):
        raise ValueError("different analytical vertices share one numerical vertex ID")
    if maximum > LIFT_TOLERANCE:
        raise ValueError("shared trim sample has moved off its canonical curve")
    return {"edges": len(seams), "topological_vertices": len(vertices),
            "shared_edge_interior_vertices": len(interior), "max_numeric_curve_gap_model_units": maximum,
            "global_vertex_ids": vertices}


def check_triangle_lifts(graph, profile, supports, candidate, xyz):
    """Check shared indexed boundaries and both incident charts on every sampled edge."""
    expected = {}
    for chart in graph["faces"]:
        perimeter = {}
        for loop in chart["loops"]:
            for visit in loop:
                item = candidate["edges"][visit["edge"]]
                order = item["vertices"][::visit["direction"]]
                for u, v in pairwise(order):
                    key = tuple(sorted((u, v)))
                    if key in perimeter:
                        raise ValueError("repeated edge in the analytical face perimeter")
                    perimeter[key] = (u, v)
        expected[chart["id"]] = perimeter
    incidents = defaultdict(dict)
    local = {}
    largest = 0.0
    for indices, uv_rows, face in zip(
            candidate["triangles"], candidate["triangle_uv"], candidate["triangle_faces"], strict=True):
        support = supports[face]
        for i, uv in zip(indices, uv_rows, strict=True):
            key = (face, *uv)
            lifted = local.get(key)
            if lifted is None:
                lifted = arm02._on_face(profile, support, uv)
                local[key] = lifted
            largest = max(largest, dist(lifted, xyz[i]))
        for u, v in zip(indices, indices[1:] + indices[:1], strict=True):
            key = tuple(sorted((u, v)))
            seen = incidents[face].get(key)
            if seen is None:
                incidents[face][key] = (u, v)
            elif seen == (v, u):
                incidents[face][key] = ()
            else:
                raise ValueError(f"nonconforming directed chart triangle edge: {face} / {key}")
    if largest > LIFT_TOLERANCE:
        raise ValueError("triangle vertex disagrees with its analytical face chart")
    for face, perimeter in expected.items():
        observed = {key: pair for key, pair in incidents[face].items() if pair}
        if observed != perimeter:
            raise ValueError(f"triangle boundary does not traverse shared vertices in coedge order: {face}")
    return {"admitted_faces": len(expected), "max_numeric_chart_lift_gap_model_units": largest,
            "unique_chart_samples": len(local), "evidence_type": "indexed incidence and finite lift observations"}


def check_ancestry(candidate, shared):
    own = candidate["vertex_ancestry"]
    expected = {vertex: {"kind": "graph-vertex", "id": event}
                for event, vertex in shared["global_vertex_ids"].items()}
    for trim, samples in candidate["edges"].items():
        for index, t in zip(samples["vertices"][1:-1], samples["parameters"][1:-1], strict=True):
            expected[index] = {"kind": "trim", "edge": trim, "parameter": t}
    if any(own[i] != record for i, record in expected.items()):
        raise ValueError("detached shared trim or graph-vertex ancestry")
    for face, indices, uv in zip(candidate["triangle_faces"], candidate["triangles"],
                                 candidate["triangle_uv"], strict=True):
        for i, coordinate in zip(indices, uv, strict=True):
            if i not in expected and own[i] != {"kind": "face", "face": face, "uv": coordinate}:
                raise ValueError("detached interior chart ancestry")


def read_inputs(candidate_path, graph_path, *, scope=ARM02):
    boundary_packet = records.unseal(records.read(graph_path))
    graph = boundary_packet["graph"]
    physical = graph["model"]["physical"]
    arm02.reopen(graph, physical)
    profile = arm_support.bind(physical)
    if scope.physical_id is None:
        if graph["model"]["kind"] != "arm02-typical90":
            raise ValueError("02H.3 wire reader requires the original Arm 02 analytical graph")
    elif profile.identity != scope.physical_id:
        raise ValueError("candidate graph differs from the selected ordered model")
    supports = {s["id"]: s for s in graph["supports"]}
    sealed = records.read(candidate_path)
    body = records.unseal(sealed)
    if body.keys() != CANDIDATE_FIELDS or body["schema"] != CANDIDATE_SCHEMA or (
            body["boundary_sha256"], body["physical_id"]) != (records.digest(graph), profile.identity):
        raise ValueError("candidate detached from the analytical graph or physical model")
    level = body["level"]
    if type(level) is not int or level not in (1, 2, 3):
        raise ValueError("unknown candidate level")
    if body["target_model_unit"] != str(sum(profile.lengths) / DIVISORS[level-1]):
        raise ValueError("candidate selector differs from its recorded model units")
    xyz = np.asarray(body["vertices"], dtype="<f8")
    faces = np.asarray(body["triangles"], dtype=np.int64)
    uv = np.asarray(body["triangle_uv"], dtype="<f8")
    if (xyz.ndim != 2 or xyz.shape[1] != 3 or not len(xyz) or not np.isfinite(xyz).all()
            or faces.ndim != 2 or faces.shape[1] != 3 or not 0 < len(faces) <= LIMIT
            or uv.shape != (len(faces), 3, 2) or not np.isfinite(uv).all()
            or set(body["triangle_faces"]) != set(supports) or len(body["triangle_faces"]) != len(faces)
            or len(body["vertex_ancestry"]) != len(xyz) or not all(isinstance(a, dict) for a in body["vertex_ancestry"])
            or min(faces.flat) < 0 or max(faces.flat) >= len(xyz)
            or any(type(v) is not int for row in body["triangles"] for v in row)):
        raise ValueError("invalid candidate coordinate, retained face or ancestry shape")
    if len(np.unique(faces)) != len(xyz):
        raise ValueError("candidate contains unused or missing source vertex IDs")
    shared = check_seams(graph, profile, supports, body["edges"], xyz)
    check_ancestry(body, shared)
    shared.update(check_triangle_lifts(graph, profile, supports, body, xyz))
    return graph, profile, supports, body, xyz, faces, shared


def write_wires(folder, level, xyz, faces, *, case=ARM02.case):
    return assets.candidate(folder, case, "FL", level, Mesh(xyz, faces, np.empty((0, 3))))


def descriptor(level, triangles_count, *, case=ARM02.case):
    key = f"{case}-FL-L{level}"
    return {"level": level, "key": key, "mesh": f"assets/{key}.js", "obj": f"assets/{key}.obj",
            "triangles": triangles_count}


def wire_hashes(folder, descriptor):
    return {fmt: records.sha(records.member(folder, descriptor[key]))
            for fmt, key in (("JS", "mesh"), ("OBJ", "obj"))}


def checked_hashes(folder, manifest):
    raw = wire_hashes(folder, manifest["wire"])
    if raw != manifest["format_sha256"]:
        raise ValueError("changed emitted JS or OBJ")
    return raw


def decoded(folder, descriptor, fmt):
    if fmt == "JS":
        mesh = triangles.wire_mesh(records.member(folder, descriptor["mesh"]), descriptor["key"])
    elif fmt == "OBJ":
        mesh = triangles.obj_mesh(records.member(folder, descriptor["obj"]), "FL")
    else:
        raise ValueError(f"unsupported wire representation: {fmt}")
    if mesh is None or len(mesh.points):
        raise ValueError("changed emitted geometry group or added point primitive")
    coords = mesh.exact_tokens if fmt == "OBJ" else mesh.xyz
    return mesh.xyz, mesh.faces, coords


def check_legacy_mapping(fmt, xyz, faces, realized, reread, coords):
    rounded = xyz.astype("<f4")
    if not np.array_equal(reread, faces) or not np.array_equal(realized, rounded):
        raise ValueError(f"changed {fmt} vertex ordering or decoding relative to legacy mapping")
    if fmt == "OBJ" and any(
            Q(token) != Q(format(value, ".17g"))
            for exact, row in zip(coords, rounded, strict=True)
            for token, value in zip(exact, row, strict=True)):
        raise ValueError("literal OBJ coordinate differs from its contracted legacy encoding")


def manifest_body(folder, item, candidate_path, candidate, shared, *, scope=ARM02):
    material = str(Path(item["obj"]).with_suffix(".mtl"))
    return {
        "schema": scope.schema("wires"), "stage": scope.stage, "wire": item, **scope.binding(),
        "physical_id": candidate["physical_id"], "boundary_sha256": candidate["boundary_sha256"],
        "candidate_file_sha256": records.sha(candidate_path), "format_sha256": wire_hashes(folder, item),
        "obj_material": {"path": material, "sha256": records.sha(records.member(folder, material))},
        "shared_incidence": shared, "frame": "shoulder-xyz", "unit": "model",
        "coordinate_transform": {"scale": ["1", "1", "1"], "offset": ["0", "0", "0"]},
        "formats": {"source": "binary64", "JS": "legacy binary32",
                    "OBJ": "legacy literal decimal tokens from binary32 export"},
    }


def residual(profile, support, p, angles):
    """Independent legal residual and gradient on the physical support equations."""
    a, b, c = profile.lengths
    x, y, z = p
    r2 = dot(p, p)
    kind = support["kind"]
    if kind == "radial-sphere":
        orientation = support["orientation"]
        radius = arm_support.radius_box(profile, support["radius"])
        return (radius.square() - I.point(r2)).scale(orientation), [I.point(orientation*v) for v in p]
    sz = support["z_sign"]
    if kind == "rear-sphere":
        centered = (x, y, z-sz*a)
        return I.point((b-c)**2-dot(centered, centered)), [I.point(v) for v in centered]
    C, S = angles
    sy = support["y_sign"]
    d = S.scale(x) + C.scale(sy*y)
    if kind == "low-plane":
        return d-I.point(c), [-S, C.scale(-sy), I.point(0)]
    u = (2*a*sz*z-r2-a*a+b*b+c*c)/(2*b)
    return (d.square()+I.point(u*u-c*c),
            [-d*S+I.point(u*x/b), -d*C.scale(sy)+I.point(u*y/b), I.point(u*(z-a*sz)/b)])


def orientation(profile, supports, coords, faces, owners):
    """Outward area normal dotted into the support gradient at each triangle centroid."""
    exact = [as_point(v) for v in coords]
    angles = geometry.independent_angles()
    for face, owner in zip(faces, owners, strict=True):
        triangle = tuple(exact[i] for i in face)
        centroid = tuple(sum(w)/3 for w in zip(*triangle, strict=True))
        _, outward = residual(profile, supports[owner], centroid, angles)
        yield sum((r.scale(v) for r, v in zip(outward, normal(triangle), strict=True)), I.point(0))


def snapshot(profile, supports, body, coords, report, focus):
    selected = sorted({i for issue in report["issues"] for i in issue["faces"]} | set(focus))
    angles = geometry.independent_angles()
    snapshots = []
    for i in selected[:12]:
        refs, face = body["triangles"][i], body["triangle_faces"][i]
        pts = [as_point(coords[index]) for index in refs]
        centroid = tuple(sum(col)/3 for col in zip(*pts, strict=True))
        snapshots.append({
            "triangle": i, "brep_face": face, "source_chart_uv": body["triangle_uv"][i],
            "vertex_ids": refs, "vertex_ancestry": [body["vertex_ancestry"][j] for j in refs],
            "exact_world_xyz": [list(map(str, p)) for p in pts],
            "legal_residual_centroid": residual(profile, supports[face], centroid, angles)[0].json(),
            "legal_residual_vertices": [residual(profile, supports[face], p, angles)[0].json() for p in pts],
            "shared_trims": {key: [[v, t] for v, t in zip(edge["vertices"], edge["parameters"], strict=True)
                                   if v in refs] for key, edge in body["edges"].items()
                             if any(v in refs for v in edge["vertices"])},
        })
    return snapshots


def audit_wire(profile, supports, body, coords, fmt, budget, *, scope=ARM02):
    owners, faces = body["triangle_faces"], body["triangles"]
    audit = validation.audit(coords, faces, expected_shells=1, face_ancestry=owners, max_candidate_pairs=budget,
                             stage=f"{scope.stage} {fmt}")
    topology = asdict(audit)
    topology["issue_counts"] = dict(Counter(issue.kind for issue in audit.issues))
    topology["issues"] = topology["issues"][:12]
    signs = list(orientation(profile, supports, coords, faces, owners))
    negative = [i for i, sign in enumerate(signs) if sign.hi < 0]
    uncertain = [i for i, sign in enumerate(signs) if sign.lo <= 0 <= sign.hi]
    status = ("REJECT" if audit.verdict == "REJECT" or negative
              else "PARTIAL" if audit.verdict == "PARTIAL" or uncertain else "ACCEPT")
    focus = (negative + uncertain)[:8]
    return {
        "status": status, "exact_geometry": topology, "pair_budget": budget,
        "orientation": {"scope": "orientation against the independently derived outward support normal at "
                                 "each emitted triangle centroid",
                        "wrong": len(negative), "undecided": len(uncertain), "checked": len(signs),
                        "first_nonpositive": [{"triangle": i, "outward_dot_enclosure": signs[i].json()}
                                              for i in focus]},
        "snapshots": snapshot(profile, supports, body, coords, topology, focus),
    }


def build(args, *, scope=ARM02):
    _, _, _, data, xyz, faces, shared = read_inputs(args.candidate, args.graph, scope=scope)
    attempt = Path(mkdtemp(prefix=f"{args.output.name}-attempt-", dir=args.output.parent))
    item = write_wires(attempt, data["level"], xyz, faces, case=scope.case)
    receipt = records.sealed(manifest_body(attempt, item, args.candidate, data, shared, scope=scope))
    records.write(attempt / "wire.json", receipt)
    if args.output.exists():
        raise FileExistsError(args.output)
    attempt.rename(args.output)
    return {"wire": item, "geometry": "PENDING_INDEPENDENT_AUDIT", "receipt_sha256": receipt["sha256"]}


def verify(args, *, scope=ARM02):
    _, profile, supports, data, xyz, faces, shared = read_inputs(args.candidate, args.graph, scope=scope)
    saved = records.unseal(records.read(records.member(args.output, "wire.json")))
    checked_hashes(args.output, saved)
    item = descriptor(data["level"], len(faces), case=scope.case)
    expected = manifest_body(args.output, item, args.candidate, data, shared, scope=scope)
    if records.encoded(saved) != records.encoded(expected):
        raise ValueError("changed wire identity, transform, source or analytical trim receipt")
    receipts = {}
    formats = args.formats or REPRESENTATIONS
    if len(set(formats)) != len(formats):
        raise ValueError("duplicate representation request")
    for fmt in formats:
        if fmt == "source":
            realized, coords = xyz, xyz
        else:
            realized, reread, coords = decoded(args.output, item, fmt)
            check_legacy_mapping(fmt, xyz, faces, realized, reread, coords)
        receipt = audit_wire(profile, supports, data, coords, fmt, args.max_candidate_pairs, scope=scope)
        receipt["source_delta_linf_model_units_estimate"] = float(np.max(np.abs(realized - xyz)))
        receipts[fmt] = receipt
    return {
        "stage": scope.stage, "schema": scope.schema("wire-audit"), "physical_id": data["physical_id"],
        **scope.binding(),
        "level": data["level"], "candidate_file_sha256": saved["candidate_file_sha256"],
        "boundary_sha256": data["boundary_sha256"], "format_sha256": saved["format_sha256"],
        "records": receipts, "shared_incidence": shared,
    }


def command_parser(stage, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("action", choices=("build", "verify", "resume"))
    parser.add_argument("--stage", choices=(stage,), required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--graph", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--format", action="append", choices=REPRESENTATIONS, dest="formats")
    parser.add_argument("--max-candidate-pairs", type=int)
    parser.add_argument("--receipt", type=Path)
    return parser


def execute(parser, args, *, scope=ARM02):
    should_build = args.action == "build" or (args.action == "resume" and not args.output.exists())
    if args.max_candidate_pairs is not None and args.max_candidate_pairs < 0:
        parser.error("pair budget must be nonnegative")
    if args.receipt and args.receipt.exists():
        raise FileExistsError(args.receipt)
    if should_build and args.output.exists():
        raise FileExistsError(args.output)
    result = build(args, scope=scope) if should_build else verify(args, scope=scope)
    if args.receipt:
        with args.receipt.open("xb") as stream:
            stream.write(records.encoded(records.sealed(result)))
    if not should_build:
        result = {fmt: {"status": row["status"], "pairs": row["exact_geometry"]["candidate_pairs"],
                        "orientation": row["orientation"]}
                  for fmt, row in result["records"].items()}
    print(records.encoded(result).decode().strip())


def main():
    parser = command_parser(STAGE, __doc__)
    execute(parser, parser.parse_args())


if __name__ == "__main__":
    main()
