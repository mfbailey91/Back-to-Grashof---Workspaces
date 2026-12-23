"""D08 serialized mesh observations and independent physical comparisons."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import csv
from fractions import Fraction as Q
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

from ..uru_02f3.inner_alignment import BoundaryEngine
from ..uru_02f5d.reconstruct.mesh_manifest import write_obj
from ..uru_02f5d.reconstruct.topology import Mesh
from ..uru_02f5e.registry import physical_id
from ..uru_02f5e.typical_verify import read_point
from ..uru_02g1.geometry_audit_stage import analytical_ideal, extrema
from . import records, triangles
from .baseline import csv_bytes


TAGS = ("R0", "F0", "RL", "FL")
RELATIONS = (("FL", "RL"), ("FL", "F0"), ("F0", "R0"), ("RL", "R0"))
GEOMETRY_STAGES = ("D04", "D05", "D06")


def wire_jsonl(rows):
    return b"".join(records.encoded(row) for row in rows)


def stage_assets(context, upstream):
    assets = {}
    for stage in GEOMETRY_STAGES:
        record = upstream[stage]
        root = context.output / "stages" / stage
        ledger = root / "geometry_assets.json"
        if not ledger.exists():
            continue
        if record["files"].get(ledger.name) != records.sha(ledger):
            raise ValueError(f"{stage}: detached geometry inventory")
        for item in records.read(ledger):
            row = dict(item)
            key = row["case"], row["layer"]
            if key in assets:
                raise ValueError("duplicate candidate physical layer")
            if any(row.get(field) and record["files"].get(row[field]) != records.sha(records.member(root, row[field]))
                   for field in ("mesh", "obj", "evidence")):
                raise ValueError("detached candidate geometry asset")
            assets[key] = (stage, row)
    return assets


def model_and_assets(context, upstream):
    atlas = context.parent / "stages/C08/atlas"
    cases = {row["case"]: row for row in records.read(atlas / "atlas.json")["cases"]}
    if len(cases) != 40 or any(physical_id(row["physical"]) != row["physical_id"] for row in cases.values()):
        raise ValueError("invalid atlas physical registry")
    return atlas, cases, stage_assets(context, upstream)


def edge_rows(kit):
    rows = [json.loads(line) for line in (kit / "edge/edges.jsonl").read_text().splitlines()]
    with (kit / "contracts/legacy_edges.csv").open(newline="") as source:
        for old in csv.DictReader(source):
            if old["accounting"] == "additional-72":
                probes = [{"t": t, "tip":[old[s+suffix] for s in "xyz"], "grade": grade}
                          for t, suffix, grade in zip(("0", "1/2", "1"), ("0", "m", "1"),
                                                      old["grades"].split(), strict=True)]
                rows.append({"case":old["case"], "layer":old["layer"], "edge_id":old["edge"],
                             "physical_id":old["physical_id"], "probes":probes, "accounting":old["accounting"]})
    keys = [row["edge_id"] for row in rows]
    if len(keys)!=618 or len(set(keys))!=len(keys):
        raise ValueError("expected 618 distinct registered edge requests")
    return rows


def slice_names(case, tag):
    return f"diagnostic/{case}-{tag}.obj"


def sources(context, output, atlas, case, tag, candidates, *, create):
    label = case["case"], tag
    original = case["layers"][tag]
    if label in candidates and candidates[label][1].get("mesh"):
        stage, row = candidates[label]
        if row["physical_id"] != case["physical_id"] or row.get("task", original["task"]) != original["task"]:
            raise ValueError("candidate swaps task or physical binding")
        src = context.output / "stages" / stage
        js = records.member(src, row["mesh"])
        obj = records.member(src, row["obj"]) if row.get("obj") else None
        key = row.get("key", case["case"]+"-"+tag)
        descriptor = {"source":stage, "mesh":row["mesh"], "obj":row.get("obj"), "key":key,
                      "evidence":row.get("evidence"), "candidate":True}
    elif original.get("mesh"):
        name = original["mesh"]
        js = records.member(atlas, name)
        if records.sha(js) != original["mesh_sha256"]:
            raise ValueError("parent display asset differs from its registry")
        obj = records.member(atlas, case["geometry"]) if case.get("geometry") and original["solid_export"] else None
        key = original["key"]
        descriptor = {"source":"C08", "mesh":name, "obj":case["geometry"] if obj else None, "key":key,
                      "evidence":original.get("reconstruction_evidence"), "candidate":False}
    else:
        return {"source":"C08", "mesh":None, "obj":None, "key":None,
                "evidence":original.get("reconstruction_evidence"), "candidate":False,
                "js_sha256":None, "obj_sha256":None, "obj_owner":None}
    owner = descriptor["source"]
    if obj is None:
        obj = output / slice_names(*label)
        if create:
            obj.parent.mkdir(exist_ok=True)
            mesh = triangles.wire_mesh(js, key)
            write_obj(obj, {tag:Mesh(mesh.xyz, mesh.faces, mesh.points)})
        descriptor["obj"] = slice_names(*label)
        owner = "D08"
    descriptor.update(js_sha256=records.sha(js), obj_sha256=records.sha(obj), obj_owner=owner)
    return descriptor


def path_for(context, directory, descriptor, rep):
    if rep == "JS":
        owner, name = descriptor["source"], descriptor["mesh"]
    else:
        owner, name = descriptor["obj_owner"], descriptor["obj"]
    if name is None:
        return None
    if owner == "D08":
        return records.member(directory, name)
    if owner == "C08":
        return records.member(context.parent / "stages/C08/atlas", name)
    return records.member(context.output / "stages" / owner, name)


def canonical_tip(point):
    return tuple(str(Q(q)) for q in point)


def physical_reach(model, tip, engine):
    from .reach_stage import narrow_grade
    return narrow_grade(model, triangles.vector(tip), engine)["grade"]


def observe_layer(item):
    rows, model, paths, key = item
    tag = rows[0]["layer"]
    engine = BoundaryEngine()
    meshes = {"JS":triangles.wire_mesh(paths["JS"], key) if paths["JS"] else None,
              "OBJ":triangles.obj_mesh(paths["OBJ"], tag) if paths["OBJ"] else None}
    hashes = {fmt:records.sha(path) if path else None for fmt,path in paths.items()}
    if paths["OBJ"] and meshes["OBJ"] is None:
        raise ValueError("OBJ is missing its registered physical group")

    @lru_cache(maxsize=16384)
    def physical(p):
        if rows[0]["case"].endswith("-typical90"):
            reach, full, *_ = read_point(model, p)
            return full if tag == "FL" else reach
        if tag != "RL":
            raise ValueError("unexpected narrow edge task")
        return physical_reach(model, p, engine)

    observations = {"JS":[], "OBJ":[]}
    detail = []
    for row in rows:
        probes = [(Q(entry["t"]),canonical_tip(entry["tip"]),entry["grade"]) for entry in row["probes"]]
        start, end = triangles.vector(probes[0][1]), triangles.vector(probes[-1][1])
        if any(triangles.segment_point(start,end,t) != triangles.vector(p) for t,p,_ in probes):
            raise ValueError("detached exact probe coordinates")
        grades = [[str(t),physical(p),frozen] for t,p,frozen in probes]
        observed = {}
        for fmt, mesh in meshes.items():
            core = {"case":row["case"], "layer":tag, "physical_id":row["physical_id"],
                    "edge_id":row["edge_id"], "format":fmt, "mesh_sha256":hashes[fmt]}
            if mesh is None or not mesh.faces.size:
                measured = {"samples":[[str(t),"OPEN"] for t,_,_ in probes], "crossings":[], "status":"OPEN",
                            "contacts":[], "coplanar_candidates":0, "endpoint_hits":[]}
            else:
                measured = mesh.edge(start,end,[t for t,_,_ in probes])
            observations[fmt].append({**core,**{k:measured[k] for k in ("samples","crossings","status")}})
            observed[fmt] = {k:measured[k] for k in ("contacts","endpoint_hits","coplanar_candidates")}
        detail.append({"case":row["case"], "layer":tag, "edge_id":row["edge_id"],
                       "grades":grades, "observations":observed})
    return observations, detail


def pair_relations(cases, inventory_map, opened):
    relations = []
    for name, case in cases.items():
        ideal = analytical_ideal(case["physical"])
        for subset, superset in RELATIONS:
            check = {"case":name, "physical_id":case["physical_id"], "subset":subset, "superset":superset}
            inner = inventory_map[name,subset]
            outer = inventory_map[name,superset]
            if inner["prior"] == "exact-empty":
                relations.append({**check,"status":"ACCEPT","method":"empty-set-proof","scope":"exact"})
                continue
            if subset == "F0" and superset == "R0":
                passes = all(any(a<=lo<=hi<=b for a,b in ideal["R0"]) for lo,hi in ideal["F0"])
                relations.append({**check,"status":"ACCEPT" if passes else "REFUTED","method":"exact-radial-inclusion","scope":"exact"})
                continue
            mesh = opened.get((name,subset))
            if not mesh:
                relations.append({**check,"status":"PARTIAL","method":"unavailable inner surface","scope":"geometry"})
                continue
            count = len(mesh.faces)
            centers = mesh.xyz[mesh.faces[::max(1,count//192)]].mean(axis=1) if count else np.empty((0,3))
            if superset in ideal:
                samples = np.concatenate([mesh.xyz,mesh.points,centers])
                observed = extrema(samples, ideal[superset])
                relations.append({**check,"status":"PARTIAL","method":"vertex, primitive and sampled triangle radii",
                                  "scope":"measured mesh approximation", "measured":observed})
                continue
            other = opened.get((name,superset))
            if not other:
                relations.append({**check,"status":"PARTIAL","method":"unavailable outer surface","scope":"geometry"})
                continue
            points = np.concatenate([mesh.xyz[::max(1,len(mesh.xyz)//48)],centers[::4]])
            compared = Counter(other.membership(triangles.vector(map(float, xyz))) for xyz in points)
            relations.append({**check, "status":"PARTIAL", "method":"sampled serialized containment",
                              "scope":"measured mesh approximation", "counts":dict(compared),
                              "outer_grade":outer["qualification"]})
    if len(relations) != 160:
        raise ValueError("layer relation roster differs")
    return relations


def fresh_checks(directory, context, cases, layers):
    from .surface_checks import audit_layer

    historical={}
    signed_path=context.output/"stages/D04/signed_sections.csv"
    if signed_path.is_file():
        with signed_path.open(newline="") as stream:
            for row in csv.DictReader(stream):
                historical.setdefault(row["case"],set()).add(row["z"])
    typical_path=context.output/"stages/D05/typical_section_details.json"
    if typical_path.is_file():
        for name,item in records.read(typical_path).items():
            historical.setdefault(name,set()).add(item["plane"]["offset"])
    output={}
    for (name,tag), item in layers.items():
        if tag!="FL" or not item["candidate"]:
            continue
        seen=[{"normal":[0,0,1],"offset":z} for z in sorted(historical.get(name,[]))]
        output[name]=audit_layer(name,tag,cases[name]["physical"],
            path_for(context,directory,item,"JS"),path_for(context,directory,item,"OBJ"),
            item["key"],excluded_planes=seen)
    return output


def study(directory, context, upstream, *, create):
    old_root, cases, candidates = model_and_assets(context, upstream)
    with (context.kit / "contracts/atlas_ledger.csv").open(newline="") as stream:
        prior = {(r["case"],r["layer"]):r for r in csv.DictReader(stream)}
    edges = edge_rows(context.kit)
    roster = {}
    for edge in edges:
        key = edge["case"], edge["layer"]
        if edge["physical_id"] != cases[key[0]]["physical_id"]:
            raise ValueError("edge registered to different physical model")
        roster.setdefault(key,[]).append(edge)
    layers, opened = {}, {}
    for name, case in cases.items():
        for tag in TAGS:
            key = name,tag
            layer = case["layers"][tag]
            previous = prior[key]
            selected = sources(context,directory,old_root,case,tag,candidates,create=create)
            # The stricter geometry gate requires its own three-level and cut evidence.
            # No sampled surface is promoted by success on finite edge probes alone.
            qualified = layer["qualification"] in {"analytic","exact-empty","lower-dimensional"}
            export = bool(qualified and layer["solid_export"] and selected["mesh"] and not selected["candidate"])
            layers[key] = {**previous,**selected,"solid_export":export,
                           "qualification":layer["qualification"] if qualified else "partial",
                           "first_hold":None if qualified else (
                               "known physical counterexample or previously withheld surface"
                               if previous["entry_export"]=="withheld" else "full 02G.2 section and convergence gate pending")}
            if selected["mesh"]:
                js_path = path_for(context,directory,selected,"JS")
                opened[key] = triangles.wire_mesh(js_path,selected["key"])
    jobs = []
    for key, rows in roster.items():
        d = layers[key]
        jobs.append((rows,cases[key[0]]["physical"],{fmt:path_for(context,directory,d,fmt) for fmt in ("JS","OBJ")},d["key"]))
    observations = {"JS":[], "OBJ":[]}
    detail=[]
    with ProcessPoolExecutor(max_workers=context.workers) as pool:
        for row, audits in pool.map(observe_layer,jobs):
            for fmt in observations:
                observations[fmt].extend(row[fmt])
            detail.extend(audits)
    for fmt, rows in observations.items():
        if len(rows)!=618 or len({r["edge_id"] for r in rows})!=618:
            raise ValueError(f"detached {fmt} edge production")
    relations = pair_relations(cases,layers,opened)
    independent_cuts=fresh_checks(directory,context,cases,layers)
    coverage = [{k:row[k] for k in ("case","cohort","physical_id","layer","task","prior",
                                   "source","qualification","solid_export","first_hold")}
                for row in layers.values()]
    consistency = {fmt: {r["edge_id"]:r for r in rows} for fmt,rows in observations.items()}
    legacy=[]
    for d in detail:
        d["sections_agree"] = all(consistency["JS"][d["edge_id"]][k]==consistency["OBJ"][d["edge_id"]][k]
                                     for k in ("samples","status"))
        if d["edge_id"].startswith("RL-"):
            legacy.append({"edge":d["edge_id"],"physical":json.dumps(d["grades"]),
                           **{fmt:json.dumps(consistency[fmt][d["edge_id"]]["samples"]) for fmt in ("JS","OBJ")}})
    if len(legacy)!=72:
        raise ValueError("legacy reach edge count differs")
    relation_fields=("case","physical_id","subset","superset","status","method","scope")
    serialized_relations=[{**{key:row[key] for key in relation_fields},
                          "details":json.dumps({key:value for key,value in row.items() if key not in relation_fields})}
                          for row in relations]
    outputs={
        "coverage.csv":csv_bytes(coverage,list(coverage[0])),
        "edges_js.jsonl":wire_jsonl(observations["JS"]), "edges_obj.jsonl":wire_jsonl(observations["OBJ"]),
        "legacy72.csv":csv_bytes(legacy,["edge","physical","JS","OBJ"]),
        "containment.csv":csv_bytes(serialized_relations, [*relation_fields,"details"]),
        "section_errors.csv":csv_bytes([{"case":v["case"],"layer":v["layer"],"edge":v["edge_id"],
                                     "physical_json":json.dumps(v["grades"]),"samples_agree":v["sections_agree"]}
                                    for v in detail],["case","layer","edge","physical_json","samples_agree"]),
        "export_policy.json":records.encoded(list(layers.values())),
        "edge_events.jsonl":wire_jsonl(detail),
        "fresh_sections.json":records.encoded(independent_cuts),
    }
    metrics={"rows_per_format":618,"legacy_reach_edges":72,"pairs":160,
             "fresh_layers":len(independent_cuts),
             "fresh_planes_per_format":sum(row["planes_per_format"] for row in independent_cuts.values()),
             "physical_reference_mismatches":sum(g!=f and g!="OPEN" for row in detail for t,g,f in row["grades"]),
             "physical_reference_open":sum(g=="OPEN" for row in detail for t,g,f in row["grades"]),
             "primary":dict(Counter(row["qualification"] for row in layers.values() if row["cohort"]=="primary"))}
    return outputs, metrics


def finite_check(directory, context):
    clips = {}
    for fmt in ("JS","OBJ"):
        name=f"edges_{fmt.lower()}.jsonl"
        command=[sys.executable,str(context.kit/"edge/check_edges.py"),"--include-legacy",
                 "--format",fmt,"--candidate",str(directory/name)]
        result=subprocess.run(command,capture_output=True,text=True)
        if result.returncode not in (0,1):
            raise ValueError(f"invalid {fmt} edge observations: {result.stdout} {result.stderr}")
        clips[fmt]={"exit_code":result.returncode,"report":result.stdout}
    return clips


def produce(directory,context,upstream):
    outputs, _ = study(directory,context,upstream,create=True)
    for name, data in outputs.items():
        (directory/name).write_bytes(data)
    records.write(directory/"edge_check.json",finite_check(directory,context))


def read_stage(directory,context,upstream):
    outputs, metrics = study(directory,context,upstream,create=False)
    for name, data in outputs.items():
        if records.member(directory,name).read_bytes()!=data:
            raise ValueError(f"geometry readback differs: {name}")
    screens=finite_check(directory,context)
    if records.read(directory/"edge_check.json")!=screens:
        raise ValueError("finite checker result detached from actual triangles")
    metrics["finite_checker"]={k:v["exit_code"] for k,v in screens.items()}
    return records.result("D08",[
        records.claim("ordered-edge-readback","PARTIAL" if any(v["exit_code"] for v in screens.values()) else "ACCEPT",
            "both serialized formats independently queried across 618 directed registrations",
            proof=("edges_js.jsonl","edges_obj.jsonl","edge_check.json","legacy72.csv","edge_events.jsonl")),
        records.claim("cross-layer-geometry","PARTIAL","exact ideal inclusions and explicitly sampled limited pairs",
            proof=("containment.csv","coverage.csv")),
        records.claim("export-qualification","PARTIAL","sampled solids withheld pending complete stricter gate",
            proof=("export_policy.json","section_errors.csv","fresh_sections.json")),
    ],metrics)
