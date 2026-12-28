#!/usr/bin/env python3
"""Build the standalone URU mesh atlas from admitted physical records."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction
from gzip import compress
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f5b.fixed_tip import domain as domain5b
from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify_domain
from grashof_workspace.pointing_families.uru_02f5d.atlas_model import (
    closed_wedges, original_profiles, paired_tiers, radial, read_json, rebuild_reach,
    registered_fl, replay_windows,
)
from grashof_workspace.pointing_families.uru_02f5e.radial_admission import check_radial
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.isosurface import section
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.mesh_manifest import (
    digest_file, reopen_obj, write_json, write_obj,
)
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.sampling import Cartesian, Evidence
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh, audit


COLS = ("R0", "F0", "RL", "FL")
SOURCE = Path(__file__).resolve().parents[1] / "docs/paper/interactive/uru_joint_workspace_atlas"


def pack(data):
    return base64.b64encode(compress(data,compresslevel=5,mtime=0)).decode("ascii")


def javascript(path, name, argument):
    payload=encoded(argument).rstrip().replace(b"<",b"\\u003c")
    path.write_bytes(name.encode() + payload + b";\n")


def normalize_radial(row):
    return check_radial(row)


def controls(path):
    if path is None:
        return None
    source = read_json(path)
    if source.get("sha256") != digest({k:v for k,v in source.items() if k != "sha256"}):
        raise ValueError("mechanical rule admission is unsealed")
    for item in source["rules"]:
        if item["status"] != "VERIFIED" or not item["authority"]:
            raise ValueError("unverified mechanical domain cannot drive continuous geometry")
    return source


def rule_for(row, authority):
    if authority is None:
        return None
    q = Request.create(row["abc"],(0,0,0),stops=row["stops"],units="degrees")
    items = [item for item in authority["rules"] if item["physical_id"] == q.identity]
    if len(items)>1:
        raise ValueError("simultaneously proposed incompatible domain rules")
    if not items:
        return None
    admitted=items[0]
    cert=admitted["certificate"]
    if cert.get("sha256")!=admitted["proof"] or digest({k:v for k,v in cert.items() if k!="sha256"})!=admitted["proof"]:
        raise ValueError("analytical scope proof bytes changed")
    from grashof_workspace.pointing_families.uru_02f5d import contact, families, verify_contact
    kind=admitted["kind"]
    if kind=="empty" and cert.get("family")=="long-forearm":
        if not families.verify(q,cert) or cert["grade"]!="NO":
            raise ValueError("global long-forearm obstruction did not reopen")
    elif kind in ("empty","wedge"):
        yaw=q.physical_profile.source_degrees[0][0][1]
        if families.geometry(q) is None or q.query.exact_lengths!=tuple(map(Fraction,("1","1","1/4"))):
            raise ValueError("foreign W5 profile assigned a wedge")
        exact=families.w5_domain(yaw)
        if any(cert[k]!=v for k,v in exact.items()) or cert["status"]!=("EMPTY" if kind=="empty" else "NONEMPTY"):
            raise ValueError("unsupported W5 classification")
    elif kind=="p155":
        from grashof_workspace.pointing_families.uru_02f5c.boundary import recognized
        if not recognized(q):
            raise ValueError("domain authority does not match actual P155 physical scope")
        constants=contact.constants()[-1]
        if not verify_contact.admitted_profile() or cert["profile"]!=q.identity or cert["bounds"]!={k:v.json() for k,v in constants.items()}:
            raise ValueError("P155 domain did not reopen")
    else:
        raise ValueError("unknown continuum admission type")
    return admitted


def mathematical_layer(row, admitted):
    q=Request.create(row["abc"],(0,0,0),stops=row["stops"],units="degrees")
    proof=domain5b(q)
    if proof is not None and verify_domain(q,proof):
        mesh,info=closed_wedges(row,"Independently reopened canonical closed ball and yaw wedge")
        info["rule"]={"kind":"wedge","proof":proof["sha256"]}
        return mesh,info
    kind=admitted["kind"] if admitted is not None else None
    if kind=="empty":
        mesh,info=radial([],admitted["authority"])
        info["rule"]={"kind":"empty","proof":admitted["proof"]}
        return mesh,info
    if kind in ("wedge","p155"):
        mesh,info=closed_wedges(row,admitted["authority"],negative_threshold=kind=="p155")
        info["rule"]={"kind":kind,"proof":admitted["proof"]}
        return mesh,info
    return None


def verified_reach_layer(row, levels):
    return paired_tiers(lambda counts:rebuild_reach(row,counts),
                        ((levels[0],)*3,(levels[1],)*3),
                        "Independently replayed source witnesses and strict exclusion at mesh grid vertices",
                        Evidence.VERIFIED.value,binary=True)


def balanced_layer(row, key, levels):
    from grashof_workspace.pointing_families.uru_02f5d.balanced import describe, margin_fields
    scope=describe(row["stops"][:5],row["abc"])
    if scope is None or scope["kind"]!="rear-polar":
        raise ValueError("balanced continuous source model outside independently checked scope")

    c=float(Fraction(row["abc"][2]))
    h=2+c+0.04

    def sample(n):
        grid=Cartesian.enclosed([(-h,h)]*3,(n,)*3)
        x,y,z=grid.matrices()
        result=margin_fields(x,y,z,c,90)
        field=result[0 if key=="RL" else 1]
        return grid,np.broadcast_to(field,tuple(len(a) for a in grid.ticks)),None

    # Layer authority concerns only the continuous rule. Scalar arithmetic
    # and resulting triangulation are visualization descendants.
    return paired_tiers(sample,levels,"Balanced shoulder comparison formula in admitted physical scope",
                        Evidence.ANALYTIC.value)


def layer_blob(path, mesh):
    arrays=[np.asarray(item,dtype=kind).tobytes() for item,kind in
            zip((mesh.vertices,mesh.faces,mesh.points),("<f4","<u4","<f4"))]
    wire = {"vertices":pack(arrays[0]),"faces":pack(arrays[1]),"points":pack(arrays[2]),
            "layout":"xyz flat, little endian, gzip"}
    path.write_bytes(b'UruAsset(' + encoded(path.stem).strip() + b',' + encoded(wire).strip() + b');\n')


def registered_lookup(path, grids):
    data=[]
    for grid in grids:
        info={k:grid[k] for k in ("id","ticks","denominator","proof")}
        info["codes"]={k:pack(v.encode("ascii")) for k,v in grid["fields"].items()}
        data.append(info)
    path.write_bytes(b'UruLookup('+encoded(path.stem).strip()+b','+encoded(data).strip()+b');\n')


def process(task):
    row,settings=task
    root=Path(settings["output"])
    identifier = row["id"]
    if not identifier.replace("-","").isalnum():
        raise ValueError("invalid profile asset name")
    radial_layers=normalize_radial(row)
    results={}
    shapes={}
    windows=[]
    if row["cohort"]=="original":
        windows=replay_windows(Path(settings["parent"]),row)
        admitted=settings["parent_grids"]
        if admitted and any(admitted[g["id"]]!=g["proof"] for g in windows):
            raise ValueError("registered window does not match independently admitted fingerprint")
    elif row["cohort"]=="balanced" and settings["balanced_masks"]:
        path=Path(settings["balanced_masks"])/(row["id"]+"-comparison.json")
        source=read_json(path)
        if (source["sha256"]!=digest({k:v for k,v in source.items() if k!="sha256"})
                or source["sha256"]!=row["grid_sha256"]
                or source["registration"]["abc"]!=row["abc"]
                or source["registration"]["stops"]!=row["stops"][:5]):
            raise ValueError("balanced exact center authority does not match ordered profile")
        reg=source["registration"]
        windows=[{"id":reg["id"],"ticks":[reg["axes"][k] for k in "xyz"],"denominator":reg["denominator"],
                  "proof":source["sha256"],"fields":{"finite":source["fields"]["FL"],
                  "position_direct":source["fields"]["RL"]},"count":len(source["fields"]["RL"])}]
    for tag in COLS:
        key=identifier+"-"+tag
        element=None
        if tag in radial_layers and radial_layers[tag] is not None:
            label="Unrestricted wrist-center shell with free tool direction" if tag in ("R0","F0") else (
                row.get("field_scope") or "Verified wide-shoulder wrist-center shell")
            element=radial(radial_layers[tag],label)
        elif row["cohort"]=="original" and tag=="FL":
            element=mathematical_layer(row,rule_for(row,settings["authority"])) or registered_fl(row,windows)
        elif row["cohort"]=="original" and tag=="RL":
            if settings["sparse_replay"]:
                from grashof_workspace.pointing_families.uru_02f5e.reach_replay import reconstruct
                element=reconstruct(row,settings["levels"],settings["sparse_replay"])
            else:
                element=verified_reach_layer(row,settings["levels"])
        elif row["cohort"]=="balanced" and row.get("continuous_status","VERIFIED")=="VERIFIED":
            element=balanced_layer(row,tag,settings["levels"])
        if element is None:
            element=(Mesh.empty(),{"geometry":"unknown","evidence":[Evidence.UNKNOWN.value],
                                   "authority":"No admitted continuous shape or complete sampled contour"})
        mesh,meta=element
        if meta.get("topology") is None:
            meta["topology"]=audit(mesh)
            if meta["geometry"]=="unknown":
                meta["topology"]["signed_volume_estimate"]=None
        meta["asset"]=f"mesh/{key}.js"
        layer_blob(root/meta["asset"],mesh)
        results[tag]=meta
        shapes[tag]=mesh
    file=root/"geometry"/f"{identifier}.obj"
    write_obj(file,shapes)
    reread=reopen_obj(file,shapes)
    spec=root/"geometry"/f"{identifier}-sections.json"
    write_json(spec,{"profile":identifier,"units":"shoulder-frame model length","sections":{
        tag:{label:section(mesh,axis,0) for axis,label in enumerate(("YZ","XZ","XY"))}
        for tag,mesh in shapes.items()}})
    asset={"id":identifier,"abc":row["abc"],"stops":row["stops"],"cohort":row["cohort"],
           "arm":row.get("arm"),"elbow_deg":row.get("elbow_deg"),"layers":results,
           "geometry":f"geometry/{identifier}.obj","sections":f"geometry/{identifier}-sections.json",
           "reimport":reread,"calibration":row.get("calibration","Physical order, zero offsets and positive signs")}
    if windows:
        asset["lookup"]=f"lookup/{identifier}.js"
        registered_lookup(root/asset["lookup"],windows)
        asset["registered_windows"]=[{"id":g["id"],"centers":g["count"],"proof":g["proof"]} for g in windows]
    print(identifier, {k:(v["geometry"],v["topology"]["triangles"]) for k,v in results.items()},flush=True)
    return asset


def admit_balanced(args):
    """Recompute physical balanced grids and compare both sealed cold orders."""
    from uru_02f5d_comparisons import balanced_inventory, balance_pair_check, classify_windows

    independent=read_json(args.independent)
    if (independent.get("schema")!="uru.02f5d.comparisons-independent.v1" or independent.get("gate")!="PASS"
            or independent.get("numerical_preview_has_authority") is not False
            or independent["sha256"]!=digest({k:v for k,v in independent.items() if k!="sha256"})):
        raise ValueError("balanced independent protocol did not reopen")
    grids, profiles=balanced_inventory(args.physical)
    rows, gains=balance_pair_check(grids,profiles,args.forward,args.reverse)
    published=read_json(args.balanced)
    if (published["sha256"]!=digest({k:v for k,v in published.items() if k!="sha256"})
            or rows!=published["rows"] or gains!=published["pairs"]):
        raise ValueError("balanced index disagrees with its exact opposite-order grades")
    with TemporaryDirectory(prefix="uru-balanced-readback-") as folder:
        rebuilt=Path(folder)/"physical"
        classify_windows(grids,profiles,rebuilt,False)
        for grid in grids:
            name=grid["id"]+".json"
            if (rebuilt/name).read_bytes()!=(args.forward/name).read_bytes():
                raise ValueError(f"{grid['id']}: cold results differ from independent physical regeneration")
    body={"schema":"uru.02f5d.balanced-atlas-admission.v1","gate":"PASS",
          "balanced":digest_file(args.balanced),"independent":digest_file(args.independent),
          "physical_order_records":{g["id"]:read_json(args.forward/(g["id"]+".json"))["physical_order_digest"] for g in grids},
          "view_bytes":{g["id"]:digest_file(args.forward/(g["id"]+".json")) for g in grids},
          "reverse_bytes":{g["id"]:digest_file(args.reverse/(g["id"]+".json")) for g in grids},
          "gains":gains}
    write_json(args.output,{**body,"sha256":digest(body)})
    print("Reopened every exact balanced destination and paired gain in both orders.",flush=True)


def balanced_admission(index, masks, path):
    if path is None or masks is None:
        raise ValueError("balanced production requires the independently regenerated comparison admission")
    source=read_json(index)
    admission=read_json(path)
    if (admission.get("schema")!="uru.02f5d.balanced-atlas-admission.v1" or admission.get("gate")!="PASS"
            or admission["balanced"]!=digest_file(index) or admission["gains"]!=source["pairs"]
            or admission["sha256"]!=digest({k:v for k,v in admission.items() if k!="sha256"})
            or not admission.get("independent")):
        raise ValueError("balanced claims do not match independent evidence")
    raw_grids={}
    for row in source["rows"]:
        file=masks/(row["grid"]+".json")
        raw=read_json(file)
        raw_grids[row["id"]]=raw
        expected=admission["view_bytes"][row["grid"]]
        if (digest_file(file)!=expected or admission["reverse_bytes"][row["grid"]]!=expected
                or admission["physical_order_records"][row["grid"]]!=raw["physical_order_digest"]
                or raw["sha256"]!=row["grid_sha256"]):
            raise ValueError("wrong exact balanced view or opposite-order receipt")
    result={}
    for narrow in (row for row in source["rows"] if row["shoulder_deg"]==90):
        candidates=[row for row in source["rows"] if row["shoulder_deg"]==180 and row["abc"]==narrow["abc"]]
        if len(candidates)!=1:
            raise ValueError("ambiguous exact shoulder comparison")
        before,after=(raw_grids[r["id"]] for r in (narrow,candidates[0]))
        if any(before["registration"][k]!=after["registration"][k]
               for k in ("axes","order","denominator","abc","units")):
            raise ValueError("paired gain requires identical physical tip registrations")
        gains={}
        for layer in ("RL","FL"):
            prior=np.frombuffer(before["fields"][layer].encode("ascii"),dtype=np.uint8)
            next_grade=np.frombuffer(after["fields"][layer].encode("ascii"),dtype=np.uint8)
            if np.any((prior==ord("Y"))&(next_grade!=ord("Y"))):
                raise ValueError("wider shoulder lost an independently admitted center")
            gains[layer]=int(np.sum((prior==ord("N"))&(next_grade==ord("Y"))))
        result[narrow["id"]]=gains
    if result!=admission["gains"]:
        raise ValueError("paired gains differ from exact independently admitted masks")
    return result


def build(args):
    rows=[]
    balanced_gains={}
    if args.balanced and not args.fixture:
        balanced_gains=balanced_admission(args.balanced,args.balanced_masks,args.balanced_admission)
    if args.original is not None:
        rows.extend(original_profiles(args.original))
    for cohort in ("balanced","sweep"):
        path=getattr(args,cohort)
        if path is not None:
            source=read_json(path)
            if source["sha256"]!=digest({k:v for k,v in source.items() if k!="sha256"}):
                raise ValueError("detached comparison index")
            rows.extend({**row,"cohort":cohort} for row in source["rows"])
    if not rows or len({row["id"] for row in rows}) != len(rows):
        raise ValueError("empty or duplicate physical row inventory")
    if args.original and not args.parent:
        raise ValueError("original atlas needs its independently admitted point ledger")
    parent_grids=None
    if args.original and not args.fixture:
        if args.parent_admission is None:
            raise ValueError("production requires the descendant raw-reach admission")
        auth=read_json(args.parent_admission)
        projection=read_json(args.parent.parent/"manifest.json")
        if (auth["gate"]!="PASS" or auth["sha256"]!=digest({k:v for k,v in auth.items() if k!="sha256"})
                or auth["projection"]!=projection["sha256"] or not auth.get("reach_admission")
                or not auth.get("discovery_admission")):
            raise ValueError("projection has no exact replay admission")
        parent_grids=auth["grids"]
    settings={"parent_grids":parent_grids,"output":str(args.output),"parent":str(args.parent),"levels":args.levels,"authority":controls(args.rules),
              "balanced_masks":str(args.balanced_masks) if args.balanced_masks else None,
              "sparse_replay":getattr(args,"sparse_replay",None)}
    for row in rows:
        normalize_radial(row)
        if row["cohort"] == "original":
            rule_for(row, settings["authority"])
    args.output.mkdir()
    for directory in ("geometry","mesh","lookup"):
        (args.output/directory).mkdir()
    for file in SOURCE.iterdir():
        if file.is_file() and file.suffix in {".html",".js",".css"}:
            shutil.copyfile(file,args.output/file.name)
    with ProcessPoolExecutor(args.workers) as workers:
        mapped=list(workers.map(process,((row,settings) for row in rows)))
    provenance={name:digest_file(path) for name in ("original","parent_admission","balanced","balanced_admission","sweep","rules","sparse_replay")
                if (path:=getattr(args,name,None)) is not None}
    metadata={"schema":"uru.02f5d.workspace-atlas.v1","run_id":args.run_id,
              "fixture":args.fixture,"input_digests":provenance,"rows":mapped,
              "cohorts":dict(Counter(row["cohort"] for row in mapped)),"balanced_gains":balanced_gains,
              "units":"model length in shoulder XYZ","levels":args.levels}
    write_json(args.output/"atlas.json",metadata)
    javascript(args.output/"atlas-data.js","window.URU_ATLAS=",metadata)
    write_json(args.output/"manifest.json",{"schema":"uru.02f5d.workspace-atlas-file-ledger.v1",
               "files":{p.relative_to(args.output).as_posix():digest_file(p) for p in sorted(args.output.rglob("*")) if p.is_file()},
               "atlas":digest(metadata)})


def verify(root):
    manifest=read_json(root/"manifest.json")
    actual={p.relative_to(root).as_posix():digest_file(p) for p in sorted(root.rglob("*"))
            if p.is_file() and p!=root/"manifest.json"}
    if actual!=manifest["files"] or digest(read_json(root/"atlas.json"))!=manifest["atlas"]:
        raise ValueError("atlas assets do not match the sealed byte inventory")
    for path in ("index.html","style.css","atlas.js"):
        if "http://" in (root/path).read_text() or "https://" in (root/path).read_text():
            raise ValueError("atlas contains a remote dependency")
    print(f"Reopened {len(actual)} offline assets.",flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    construction=sub.add_parser("build")
    for name in ("original","parent","parent-admission","balanced","balanced-masks","balanced-admission","sweep","rules","sparse-replay","output"):
        construction.add_argument("--"+name,type=Path,required=name=="output")
    construction.add_argument("--run-id",required=True)
    construction.add_argument("--fixture",action="store_true")
    construction.add_argument("--levels",type=int,nargs=2,default=(32,52))
    construction.add_argument("--workers",type=int,default=5)
    sub.add_parser("verify").add_argument("root",type=Path)
    admission=sub.add_parser("admit-balanced")
    for name in ("physical","forward","reverse","balanced","independent","output"):
        admission.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    if args.command=="verify":
        verify(args.root)
    elif args.command=="admit-balanced":
        admit_balanced(args)
    else:
        if not 12 <= args.levels[0] < args.levels[1] <= 180:
            p.error("require two increasing contour resolutions")
        build(args)
        verify(args.output)


if __name__=="__main__":
    main()
