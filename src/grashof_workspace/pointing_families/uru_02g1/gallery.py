"""Assemble and independently reopen the 02G.1 research atlas."""
from base64 import b64decode
from collections import Counter
import csv
from html import escape
from fractions import Fraction
from math import degrees
from gzip import decompress
import json
from pathlib import Path
from shutil import copy2
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import numpy as np

from ..uru_02f5d.reconstruct.mesh_manifest import reopen_obj, write_obj
from ..uru_02f5d.reconstruct.topology import audit as inspect_mesh
from ..uru_02f5e.gallery_build import gzip64, script
from ..uru_02f.request import Profile, Request
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5e.model import pose_receipt, solve_chain
from ..uru_02f5e.registry import legal, physical_id
from ..uru_02g_atlas.gallery_stage import LABEL, TAGS, read_js_mesh
from .archives import recover
from .dependencies import REVIEWED
from .records import claim, digest, encoded, inventory, member, read, result, sealed, sha, unseal, write

WEB = "docs/paper/interactive/uru_joint_workspace_atlas_02g"
REPLACEMENTS = ("C04", "C05", "C06")
SIGNED = {"02-narrow": 2, "06-narrow": 4, "10-narrow": 4}
MESH_LAYER = {"analytic", "qualified-sampled", "lower-dimensional"}
CASE_FIELDS = ("arm", "case", "cohort", "existence", "model",
               "physical", "physical_id", "poses", "profile", "reduced_key", "sections")
COPY_LAYER = ("region_status", "geometry", "dimensions", "intervals", "key", "mesh",
              "proof_scope", "reconstruction_evidence", "unknown_mask", "unattempted")


def js_args(path, function):
    prefix = (function + "(").encode()
    data = path.read_bytes().strip()
    if not data.startswith(prefix) or not data.endswith(b");"):
        raise ValueError(f"wrong {function} wrapper {path.name}")
    return json.loads(b"[" + data[len(prefix):-2] + b"]")


def parent_atlas(context):
    root = context.parent / "stages/02G.3/atlas"
    manifest_body = unseal(read(root / "manifest.json"))
    doc = read(root / "atlas.json")
    if (manifest_body["atlas"] != sha(root / "atlas.json") or
        js_args(root / "atlas-data.js", "UruAtlas") != [doc]):
        raise ValueError("parent atlas JSON and JS differ")
    old_stage = unseal(read(root.parent / "stage.json"))
    for name, checksum in manifest_body["files"].items():
        if old_stage["files"].get("atlas/" + name) != checksum:
            raise ValueError(f"atlas asset not tied to the frozen parent {name}")
    return root, doc, {name: value["sha256"] for name, value in manifest_body["files"].items()}


def checked_copy(source, root, name, checksum):
    path = member(source, name)
    if sha(path) != checksum:
        raise ValueError(f"atlas dependency changed: {name}")
    target = root / name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        copy2(path, target)
    return target


def candidates(context):
    updates = {}
    for stage in REPLACEMENTS:
        root = context.output / "stages" / stage
        if not (root / "gallery-assets.json").is_file():
            continue
        record = unseal(read(root / "stage.json"))
        if record["files"].get("gallery-assets.json") != sha(root / "gallery-assets.json"):
            raise ValueError(f"{stage}: atlas attachment roster detached from checked stage")
        for candidate in read(root / "gallery-assets.json"):
            key = candidate["case"], candidate["layer"]
            grade = candidate["qualification"]
            if grade not in {"partial", "qualified-sampled", "withheld"}:
                raise ValueError(f"{stage}: unsupported atlas attachment grade")
            attachments = [candidate[key] for key in ("mesh", "evidence") if candidate.get(key)]
            if any(record["files"].get(name) != sha(member(root, name)) for name in attachments):
                raise ValueError(f"{stage}: detached atlas attachment")
            if grade == "qualified-sampled" and not (
                candidate.get("mesh") and candidate.get("evidence") and
                any(row["physical"] == candidate.get("physical_id") and row["status"] == "ACCEPT"
                    and candidate["evidence"] in row["proof"] for row in record["science"]["claims"])
            ):
                raise ValueError(f"{stage}: atlas promotion lacks an independent layer claim")
            updates[key] = stage, candidate, record["science_sha256"]
    return updates


def layer_entry(row, tag, updated):
    source = row["layers"][tag]
    entry = {key: source[key] for key in COPY_LAYER if key in source}
    task = "reach" if tag.startswith("R") else "full-pointing"
    grade = source["qualification"]
    mesh = source.get("mesh")
    evidence = source.get("reconstruction_evidence") or row["proofs"]
    stage = "02G"
    lineage = REVIEWED
    hold = source.get("proof_scope") if grade in {"partial", "withheld"} else None
    volume = source.get("analytic_volume") if grade == "analytic" else None
    material = None
    if tag == "FL" and row["case"] in SIGNED:
        material = SIGNED[row["case"]]
        volume = source["reconstruction"]["numerical_volume"]
    if updated is not None:
        stage, item, lineage = updated
        if item.get("physical_id") not in {None, row["physical_id"]}:
            raise ValueError("successor mesh changes physical mechanism")
        grade, hold = item["qualification"], item.get("first_hold")
        if item.get("mesh"):
            mesh = f"current/{stage}/{item['mesh']}"
            entry["key"] = item["key"]
            if grade == "qualified-sampled":
                entry.pop("unknown_mask", None)
                entry.pop("unattempted", None)
        if item.get("evidence"):
            evidence = f"current/{stage}/{item['evidence']}"
        volume, material = item.get("numerical_volume"), item.get("material_components")
    if grade not in MESH_LAYER:
        volume, material = None, None
    entry.update({
        "schema": "uru.02g1.atlas.layer.v1", "task": task, "frame": "shoulder XYZ", "units": "model",
        "physical_id": row["physical_id"], "source_revision": lineage, "source_stage": stage,
        "mesh": mesh, "qualification": grade, "mesh_status": LABEL[grade],
        "proof_scope": hold or f"Evidence from {stage}", "reconstruction_evidence": evidence,
        "volume_status": "analytic" if grade == "analytic" and volume is not None else
                         "numerical" if volume is not None else "withheld",
        "numerical_volume": volume, "material_components": material,
        "solid_export": grade in MESH_LAYER and mesh is not None,
        "historical_evidence": source.get("reconstruction_evidence") or row["proofs"],
    })
    return entry


def mesh_metadata(layer, mesh):
    summary = inspect_mesh(mesh)
    shells = summary["components"]
    material = layer["material_components"]
    if material is not None and sum((item["signed_volume"] or 0) > 0 for item in shells) != material:
        raise ValueError(f"material component inventory differs for {layer['key']}")
    return {"bounds": summary["bounds"], "shells": [
        {"euler": item["euler"], "signed_volume": item["signed_volume"],
         "boundary_edges": item["boundary_edges"], "faces": item["faces"]}
        for item in shells
    ]}



def research_points(context, row):
    """Project authenticated evidence into exact-tip inspections."""
    stages = context.output / "stages"
    case = row["case"]
    if case == "01-typical90" and (stages / "C05/edges.json").is_file():
        edges = read(stages / "C05/edges.json")
        p = ["-51/40", "-69/80", "-9/10"]
        edge = next(item for item in edges if item["points"][1] == p)
        if edge["grade"] != ["NO", "YES", "NO"]:
            raise ValueError("Arm 01 saved section differs from the independently checked point")
        physical = row["physical"]
        profile = Profile.create(physical["stops_deg"][:5], units="degrees")
        request = Request.from_profile(tuple(map(Fraction, physical["abc"])), tuple(map(Fraction, p)), profile)
        ray = [1, 0, 0]
        proof = heading(request, ray)
        if not verify_heading(request, ray, proof):
            raise ValueError("Arm 01 inspection direction failed independent readback")
        pose = None
        if proof["strict_status"] == "YES":
            angles = [degrees(float(v)) for v in proof["witness"]["source"]] + [0]
            if legal(row["physical"]["stops_deg"], angles):
                pose = pose_receipt(row["physical"], angles)
                if not np.allclose(pose["tip"], [float(Fraction(v)) for v in p], atol=1e-8, rtol=0):
                    raise ValueError("Arm 01 inspection FK differs from exact tip")
        return [{
            "p": p, "ray": ray, "direction": proof["strict_status"], "reach": "YES", "full": "YES",
            "pose": pose, "proof": proof, "full_proof": edge, "label": "Two crossings at z = −0.9",
            "section_view": "current/C05/section-overlay.png", "section": {"plane": "XY", "offset": "-0.9"},
        }], [("C05", "section-overlay.png")]
    if case == "02-typical90" and (stages / "C06/reach02-edges.json").is_file():
        p = ["-27/20", "-33/1000", "-159/80"]
        evidence = read(stages / "C06/reach02-edges.json")
        edge = next(item for item in evidence["examples"] if item["tips"][1] == p)
        if edge["grades"][1] != "NO":
            raise ValueError("Arm 02 saved midpoint differs from the independently checked reach")
        return [{
            "p": p, "ray": None, "direction": "OPEN", "reach": "NO", "full": "NO", "pose": None,
            "proof": edge, "label": "Rear opening missed by the historical mesh",
            "section_view": "current/C06/reach02-local-overlay.png", "section": {"plane": "YZ", "offset": "-1.35"},
        }], [("C06", "reach02-local-overlay.png"), ("C06", "reach02-local-section.json")]
    if case == "08-narrow" and (stages / "C04/batches/L80-00000.json.gz").is_file():
        from .recover08 import decode

        name = "batches/L80-00000.json.gz"
        batch = decode(stages / "C04" / name)
        candidate = batch["rows"][0]["receipt"]
        if batch["model"] != row["physical_id"] or candidate["grade"] != "N":
            raise ValueError("Arm 08 saved reach exclusion differs from the checked batch")
        return [{
            "p": candidate["tip"], "ray": None, "direction": "OPEN", "reach": "NO", "full": "NO",
            "pose": None, "proof": candidate,
            "label": "Recovered reach exclusion and cavity section",
            "section_view": "current/C04/mesh.json", "section": {"plane": "XY", "offset": "0"},
        }], []
    return [], []


def study_assets(context):
    source = context.output / "stages/C07"
    raw_topology = member(source, "topology.csv").read_bytes()
    raw_events = member(source, "scalar_events.csv").read_bytes()
    topology = list(csv.DictReader(raw_topology.decode().splitlines()))
    events = list(csv.DictReader(raw_events.decode().splitlines()))
    counts = Counter(row["decision"] for row in topology)

    def cell(value):
        return "<td>" + escape(str(value)) + "</td>"

    rows = [
        "<tr>" + "".join(cell(row[key]) for key in
                         ("arm", "half_ranges", "decision", "proven_count", "reason")) + "</tr>"
        for row in topology
    ]
    brackets = [
        "<tr>" + "".join(cell(row[key]) for key in
                         ("arm", "event", "side", "step_deg", "S_deg", "W4_deg", "W5_deg")) + "</tr>"
        for row in events
    ]
    page = (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>URU 02G.1 parameter study</title><link rel="stylesheet" href="style.css">'
        '<style>table{border-collapse:collapse;width:100%}td,th{padding:.45rem;text-align:left;'
        'border-bottom:1px solid #d4dfdf;vertical-align:top}.table-wrap{overflow-x:auto}</style>'
        '<main class="wrap"><p><a href="index.html">Back to workspace atlas</a></p>'
        '<h1>Joint-limit parameter study</h1>'
        f'<p>{counts["ACCEPT"]} of {len(topology)} topology profiles verified. '
        f'{counts["PARTIAL"]} profiles remain open.</p>'
        '<p>The three half-ranges are for J2, J4 and J5, in degrees. '
        'A component count describes connected regions of fixed tips with full pointing.</p>'
        '<p><a href="parameters/topology.csv" download>Topology CSV</a> · '
        '<a href="parameters/scalar_events.csv" download>Scalar events CSV</a></p>'
        '<div class="table-wrap"><table id="topology"><thead><tr><th>Arm</th><th>J2 / J4 / J5</th>'
        '<th>Decision</th><th>Components</th><th>Evidence scope</th></tr></thead><tbody>'
        + "".join(rows) + '</tbody></table></div><h2>Scalar brackets</h2>'
        '<div class="table-wrap"><table id="events"><thead><tr><th>Arm</th><th>Event</th><th>Side</th>'
        '<th>Step</th><th>J2</th><th>J4</th><th>J5</th></tr></thead><tbody>'
        + "".join(brackets) + '</tbody></table></div></main></html>'
    )
    return {"study.html": page.encode(), "parameters/topology.csv": raw_topology,
            "parameters/scalar_events.csv": raw_events}


def core_document(frozen, cases, context):
    settings = {key: frozen[key] for key in ("arms", "classes", "order", "aliases", "levels") if key in frozen}
    return {**settings, "schema": "uru.02g1.atlas.v1", "cases": cases, "references": [],
            "source": digest(context.code), "parameter_study": "study.html",
            "scope": "Four calibrated workspace tasks. Diagnostic surfaces have no solid export."}


def assemble(destination, context):
    old_root, frozen, files = parent_atlas(context)
    updates = candidates(context)
    root = destination / "atlas"
    root.mkdir()
    for name in ("index.html", "style.css", "atlas.js", "render.js"):
        template = "docs/paper/interactive/uru_joint_workspace_atlas_02g1" if name in {"atlas.js", "index.html"} else WEB
        copy2(context.source / template / name, root / name)
    for name, data in study_assets(context).items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    for name in files:
        if name.startswith(("arms/", "thumbs/", "evidence/", "mesh/")):
            checked_copy(old_root, root, name, files[name])
    cases = []
    for original in frozen["cases"]:
        row = {key: original[key] for key in CASE_FIELDS}
        row["lookup"] = None
        picks, proof_files = research_points(context, original)
        row["inspections"] = picks + original["inspections"]
        for stage, name in proof_files:
            target = root / "current" / stage / name
            target.parent.mkdir(parents=True, exist_ok=True)
            copy2(member(context.output / "stages" / stage, name), target)
        if row["sections"] in files:
            checked_copy(old_root, root, row["sections"], files[row["sections"]])
        else:
            row["sections"] = None
        row["layers"] = {}
        groups = {}
        folder = root / "cases" / row["case"]
        folder.mkdir(parents=True, exist_ok=True)
        for tag in TAGS:
            updated = updates.get((row["case"], tag))
            layer = layer_entry(original, tag, updated)
            for name in ("mesh", "reconstruction_evidence", "historical_evidence", "unknown_mask"):
                asset = layer.get(name)
                if asset is None:
                    continue
                if asset.startswith("current/"):
                    _, stage, relative = asset.split("/", 2)
                    target = root / asset
                    target.parent.mkdir(parents=True, exist_ok=True)
                    copy2(member(context.output / "stages" / stage, relative), target)
                else:
                    checked_copy(old_root, root, asset, files[asset])
            if layer["mesh"]:
                mesh_path = member(root, layer["mesh"])
                mesh = read_js_mesh(mesh_path, layer["key"])
                layer["mesh_sha256"] = sha(mesh_path)
                layer.update(mesh_metadata(layer, mesh))
                if layer["solid_export"]:
                    groups[tag] = mesh
            else:
                layer.update(bounds=None, shells=[], mesh_sha256=None)
            row["layers"][tag] = layer
        row["geometry"] = row["obj_manifest"] = row["export_payload"] = None
        if groups:
            geometry = folder / "workspace.obj"
            sidecar = folder / "workspace.json"
            payload = folder / "downloads.js"
            write_obj(geometry, groups)
            material = geometry.with_suffix(".mtl")
            row["geometry"], row["obj_manifest"], row["export_payload"] = (
                item.relative_to(root).as_posix() for item in (geometry, sidecar, payload))
            spec = export_spec(row, geometry, groups)
            write(sidecar, spec)
            script(payload, "UruDownloads", row["case"], {
                key: gzip64(path.read_bytes()) for key, path in
                (("obj", geometry), ("mtl", material), ("obj-spec", sidecar))
            })
        evidence = folder / "evidence.json"
        row["proofs"] = evidence.relative_to(root).as_posix()
        write(evidence, evidence_spec(row))
        cases.append(row)
    document = core_document(frozen, cases, context)
    write(root / "atlas.json", document)
    script(root / "atlas-data.js", "UruAtlas", document)
    write(root / "manifest.json", sealed({"schema": "uru.02g1.atlas.assets.v1",
                                         "atlas": sha(root / "atlas.json"), "files": inventory(root)}))


def export_spec(row, geometry, groups):
    return sealed({
        "schema": "uru.02g1.atlas.obj.v1", "case": row["case"], "physical_id": row["physical_id"],
        "coordinates": "shoulder XYZ", "units": "model",
        "layers": {tag: {key: row["layers"][tag][key] for key in
                         ("task", "qualification", "mesh_sha256", "shells", "source_stage")}
                   for tag in groups},
        "obj": sha(geometry), "material": sha(geometry.with_suffix(".mtl")),
        "reimport": reopen_obj(geometry, groups),
    })


def evidence_spec(row):
    return sealed({"schema": "uru.02g1.atlas.inspection.v1", "case": row["case"],
                   "physical": row["physical"], "physical_id": row["physical_id"],
                   "layers": row["layers"], "inspections": row["inspections"]})


def check_atlas(root, context):
    _, frozen, source_files = parent_atlas(context)
    updates = candidates(context)
    inventory_record = unseal(read(root / "manifest.json"))
    if (inventory_record["files"] != inventory(root, exclude=("manifest.json",)) or
        inventory_record["atlas"] != sha(root / "atlas.json")):
        raise ValueError("atlas membership differs from sealed assets")
    document = read(root / "atlas.json")
    if js_args(root / "atlas-data.js", "UruAtlas") != [document]:
        raise ValueError("actual atlas JS and JSON payload differ")
    if len(document["cases"]) != len(frozen["cases"]):
        raise ValueError("atlas cohort missing")
    for name in ("index.html", "style.css", "atlas.js", "render.js"):
        template = "docs/paper/interactive/uru_joint_workspace_atlas_02g1" if name in {"atlas.js", "index.html"} else WEB
        if sha(member(root, name)) != sha(context.source / template / name):
            raise ValueError(f"atlas program differs from current source: {name}")
    for name, data in study_assets(context).items():
        if member(root, name).read_bytes() != data:
            raise ValueError("parameter study differs from the checked C07 rows")
    counts = Counter()
    controls = 0
    bindings = []
    for original, row in zip(frozen["cases"], document["cases"], strict=True):
        if any(row[key] != original[key] for key in CASE_FIELDS if key != "sections"):
            raise ValueError("atlas case or physical cohort differs from parent registry")
        picks, proof_files = research_points(context, original)
        if encoded(row["inspections"]) != encoded(picks + original["inspections"]):
            raise ValueError("saved inspection is detached from its exact physical tip")
        for stage, name in proof_files:
            if sha(member(root, f"current/{stage}/{name}")) != sha(member(context.output / "stages" / stage, name)):
                raise ValueError("saved inspection section differs from the verified stage")
        if physical_id(row["physical"]) != row["physical_id"] or row["lookup"] is not None:
            raise ValueError("changed mechanism or historical lookup presented as current")
        if sha(member(root, row["model"])) != source_files[row["model"]]:
            raise ValueError("articulated model binary differs from the calibrated source")
        if row["sections"] in source_files:
            member(root, row["sections"])
        for restored in row["poses"]:
            q = restored["q_deg"]
            pivots, axis = solve_chain(row["physical"]["abc"], q)
            if (not legal(row["physical"]["stops_deg"], q) or
                not np.allclose(pivots, restored["pivots"], atol=1e-8, rtol=0) or
                not np.allclose(axis, restored["tool_axis"], atol=1e-8, rtol=0)):
                raise ValueError("articulated state differs from legal independent FK")
        groups = {}
        if set(row["layers"]) != set(TAGS):
            raise ValueError("atlas four-layer roster differs")
        for tag in TAGS:
            layer = row["layers"][tag]
            update = updates.get((row["case"], tag))
            expected = layer_entry(original, tag, update)
            if expected["mesh"]:
                asset = member(root, expected["mesh"])
                if expected["mesh"].startswith("current/"):
                    _, stage, relative = expected["mesh"].split("/", 2)
                    pin = sha(member(context.output / "stages" / stage, relative))
                else:
                    pin = source_files[expected["mesh"]]
                if sha(asset) != pin:
                    raise ValueError("browser mesh differs from its verified input")
                mesh = read_js_mesh(asset, expected["key"])
                expected["mesh_sha256"] = pin
                expected.update(mesh_metadata(expected, mesh))
                if expected["solid_export"]:
                    groups[tag] = mesh
            else:
                expected.update(bounds=None, shells=[], mesh_sha256=None)
            if layer != expected:
                raise ValueError(f"atlas evidence or shell inventory mismatch: {row['case']} {tag}")
            member(root, expected["reconstruction_evidence"])
            bindings.append((row["case"], row["cohort"], tag, expected["physical_id"],
                             expected["qualification"], expected["mesh_sha256"]))
            if row["cohort"] == "primary":
                counts[layer["qualification"]] += 1
            else:
                controls += 1
        if row["geometry"]:
            geometry = member(root, row["geometry"])
            sidecar = member(root, row["obj_manifest"])
            payload = member(root, row["export_payload"])
            if read(sidecar) != export_spec(row, geometry, groups):
                raise ValueError("export mesh, layers or physical sidecar mismatch")
            case_id, data = js_args(payload, "UruDownloads")
            if case_id != row["case"] or set(data) != {"obj", "mtl", "obj-spec"}:
                raise ValueError("offline export roster mismatch")
            for key, outline in (("obj", geometry), ("mtl", geometry.with_suffix(".mtl")), ("obj-spec", sidecar)):
                if decompress(b64decode(data[key], validate=True)) != outline.read_bytes():
                    raise ValueError("offline download content differs from verified files")
        elif groups:
            raise ValueError("qualified solid export absent")
        if read(member(root, row["proofs"])) != evidence_spec(row):
            raise ValueError("inspection evidence is detached from browser state")
    if document != core_document(frozen, document["cases"], context):
        raise ValueError("atlas source and document metadata differ")
    return {"routes": len(document["cases"]), "primary_layers": dict(counts),
            "control_layers": controls, "layers_sha256": digest(bindings),
            "atlas_sha256": digest(inventory_record)}


def browser_check(root, destination, context):
    from os import environ

    command = ["node", str(context.source / "scripts/check_uru_02g1_atlas.cjs"),
               str(root), str(destination)]
    with TemporaryDirectory(prefix="URU 02G1 Offline ") as tmp:
        scratch = Path(tmp) / "Atlas with spaces"
        with ZipFile(root.parent / "URU_02G1_Offline_Atlas.zip") as archive:
            recover(archive, scratch)
        command[2] = str(scratch)
        try:
            checked = subprocess.run(command, env=environ, text=True, capture_output=True, timeout=300)
        except (FileNotFoundError, subprocess.TimeoutExpired) as error:
            return {"status": "BLOCKED", "reason": type(error).__name__}
    if checked.returncode:
        (root.parent / "browser-failure.log").write_text(checked.stdout + checked.stderr)
        return {"status": "BLOCKED", "reason": "offline-browser-failed"}
    return {"status": "ACCEPT", "reason": "fresh-disconnected-extraction"}


def produce(directory, context, upstream):
    from zipfile import ZIP_DEFLATED
    assemble(directory, context)
    root = directory / "atlas"
    with ZipFile(directory / "URU_02G1_Offline_Atlas.zip", "w", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for name in inventory(root):
            archive.write(root / name, name)
    browser = browser_check(root, directory / "browser", context)
    write(directory / "delivery.json", {**browser, "atlas_sha256": digest(unseal(read(root / "manifest.json")))})


def read_stage(directory, context, upstream):
    from .archives import entries
    import hashlib

    root = directory / "atlas"
    counts = check_atlas(root, context)
    archive_path = directory / "URU_02G1_Offline_Atlas.zip"
    with ZipFile(archive_path) as archive:
        if set(entries(archive)) != set(inventory(root)):
            raise ValueError("offline atlas archive differs from delivered assets")
        for name in sorted(archive.namelist()):
            with archive.open(name) as payload:
                if hashlib.file_digest(payload, "sha256").hexdigest() != sha(root / name):
                    raise ValueError("offline archive member differs from delivered asset")
    delivery = read(directory / "delivery.json")
    browser_proof = ("delivery.json",)
    if delivery["atlas_sha256"] != counts["atlas_sha256"]:
        raise ValueError("browser receipt is for a different atlas")
    if delivery["status"] == "ACCEPT":
        browser = read(member(directory, "browser/browser.json"))
        doc = read(root / "atlas.json")
        if browser.get("atlas_sha256") != counts["atlas_sha256"]:
            raise ValueError("browser receipt is for a different atlas")
        if browser["routes"] != [row["case"] for row in doc["cases"]]:
            raise ValueError("offline routes differ from delivered roster")
        browser_proof += ("browser/browser.json",)
    else:
        browser = None
    return result("C08", [
        claim("atlas-artifacts", "ACCEPT", "JSON-JS-GLB-OBJ-binding-and-archive",
              proof=("atlas/manifest.json", "URU_02G1_Offline_Atlas.zip"), detail=counts),
        claim("disconnected-browser", delivery["status"], delivery["reason"],
              proof=browser_proof),
    ], counts)
