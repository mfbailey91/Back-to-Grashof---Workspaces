#!/usr/bin/env python3
"""Restartable local arm study builder and disconnected release verifier."""
from argparse import ArgumentParser
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build_uru_02f5d_mesh_atlas import build as build_reference, verify as verify_reference
from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.mesh_manifest import digest_file
from grashof_workspace.pointing_families.uru_02f5e.gallery_build import build_atlas, read_sealed
from grashof_workspace.pointing_families.uru_02f5e.regenerate import prepare
from grashof_workspace.pointing_families.uru_02f5e.registry import load, read_registry, write

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/"docs/paper/interactive/uru_joint_workspace_atlas_02f5e"


def verify_atlas(root):
    doc=load(root/"manifest.json")
    entries={p.relative_to(root).as_posix():digest_file(p) for p in root.rglob("*")
             if p.is_file() and p!=root/"manifest.json"}
    atlas=load(root/"atlas.json")
    if doc["schema"]!="uru.02f5e.atlas-ledger.v1" or entries!=doc["files"] or doc["atlas"]!=digest(atlas):
        raise ValueError("offline file ledger differs")
    expected=16 if atlas["pilot"] else 40
    if len(atlas["cases"])!=expected or sum(row["cohort"]=="primary" for row in atlas["cases"])!=expected*3//4:
        raise ValueError("unexpected primary and control inventory")
    if any("http://" in (root/name).read_text() or "https://" in (root/name).read_text()
           for name in ("index.html","atlas.js","render.js","style.css")):
        raise ValueError("remote dependency in disconnected atlas")
    print(f"Reopened {len(entries)} offline files and {expected} physical rows",flush=True)


def run_reference(args,out):
    parent=args.parent
    historical=parent/"evidence"
    comparison=historical/"comparison/results"
    corrected=historical/"integrity"
    build_reference(SimpleNamespace(output=out, original=parent/"inputs/original-windows.json",
        parent=corrected/"corrected-projection-sealed/data",
        parent_admission=corrected/"corrected-projection-admission-sealed.json", balanced=comparison/"balanced.json",
        balanced_masks=comparison/"balanced_masks",balanced_admission=historical/"mesh/balanced-admission.json",
        sweep=comparison/"sweep.json",rules=historical/"rules/pointwise/rules.json",
        sparse_replay=args.sparse,run_id="02F.5E-replayed-references",levels=(32,52),workers=args.workers,fixture=False))
    verify_reference(out)


def archive(out, atlas):
    with ZipFile(out,"x",compression=ZIP_DEFLATED,compresslevel=6) as stream:
        for path in sorted(atlas.rglob("*")):
            if path.is_file():
                item=ZipInfo(path.relative_to(atlas).as_posix(),date_time=(2026,12,20,0,0,0))
                item.compress_type=ZIP_DEFLATED
                stream.writestr(item,path.read_bytes())
    with TemporaryDirectory(prefix="uru-5e-offline-") as folder:
        with ZipFile(out) as stream:
            stream.extractall(folder)
        verify_atlas(Path(folder))


def publish_stage(target, build):
    with TemporaryDirectory(prefix=target.name+"-",dir=target.parent) as directory:
        temporary=Path(directory)/target.name
        build(temporary)
        temporary.rename(target)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--parent",type=Path)
    parser.add_argument("--kit",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--sparse",type=Path)
    parser.add_argument("--stage",choices=("registry","reference","atlas","archive","all","verify"),required=True)
    parser.add_argument("--levels",type=int,nargs=3,default=(32,52,72))
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--pilot",action="store_true")
    parser.add_argument("--run-id",default="2026-12-20_work02f5e_review")
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    if args.dry_run:
        arms=4 if args.pilot else 10
        print(json.dumps({"stage":args.stage,"primary":3*arms,"aliases":arms,"layer_references":12*arms,
                          "separate_references":45 if args.sparse else 0,"levels":args.levels,"workers":args.workers}))
        return
    if args.stage=="verify":
        verify_atlas(args.output/"atlas" if (args.output/"atlas").is_dir() else args.output)
        return
    if args.kit is None or args.parent is None:
        parser.error("protect the explicit kit and 5D evidence roots")
    if not (0<args.workers<=12 and 10<=args.levels[0]<args.levels[1]<args.levels[2]<=140):
        parser.error("invalid workers or pitch order")
    out=args.output
    out.mkdir(exist_ok=True)
    state=out/"study-inputs.json"
    input_paths={"matrix":args.kit/"inputs/physical_matrix.json","parent":args.parent/"manifest.json",
                 "models":args.kit/"arms/verification.json",
                 "parent_arms":args.parent/"inputs/original-arms-physical.json"}
    manifest={key:digest_file(value) for key,value in input_paths.items()}
    manifest.update(run_id=args.run_id,pilot=args.pilot,levels=args.levels,
                    sparse=digest_file(args.sparse) if args.sparse else None)
    if state.exists():
        if load(state)!=manifest:
            raise ValueError("refuse resume for different physical input or resolution policy")
    else:
        if any(out.iterdir()):
            raise ValueError("resume requires a verified run identity")
        write(state,manifest)
    if args.stage in {"registry","all"} and not (out/"prepared").exists():
        publish_stage(out/"prepared",lambda prepared:prepare(input_paths["parent_arms"],input_paths["matrix"],
            args.kit/"arms",args.parent/"evidence/comparison/results/sweep.json",prepared))
    if args.stage in {"registry","atlas","all"}:
        prepared=out/"prepared"
        registry=read_registry(prepared/"registry.json")
        read_sealed(prepared/"radial.json","uru.02f5e.radial-admission.v1")
        read_sealed(prepared/"models.json","uru.02f5e.model-readback.v1")
    if args.stage=="reference" and not args.sparse:
        parser.error("reference rebuild requires independently replayed sparse reach")
    if args.stage in {"reference","all"} and args.sparse:
        if not (out/"references").exists():
            publish_stage(out/"references",lambda temporary:run_reference(args,temporary))
        else:
            verify_reference(out/"references")
    if args.stage in {"atlas","all"}:
        reference=out/"references"
        if not args.pilot and not reference.is_dir():
            parser.error("the full comparison requires the rebuilt historical reference cohort")
        if not (out/"atlas").exists():
            publish_stage(out/"atlas",lambda temporary:build_atlas(prepared,args.kit/"arms",args.kit/"design",WEB,temporary,
                args.workers,args.levels,args.pilot,reference if reference.is_dir() else None,run_id=args.run_id))
        verify_atlas(out/"atlas")
        current=load(out/"atlas/atlas.json")
        if current["registry"]!=registry["sha256"] or current["run_id"]!=args.run_id:
            raise ValueError("existing atlas does not bind the resumed physical registry")
    if args.stage in {"archive","all"}:
        path=out/"URU_02F5E_Offline.zip"
        if not path.exists():
            publish_stage(path,lambda temporary:archive(temporary,out/"atlas"))
        else:
            with TemporaryDirectory(prefix="uru-5e-resume-") as folder:
                with ZipFile(path) as stream:
                    stream.extractall(folder)
                verify_atlas(Path(folder))
                if (Path(folder)/"manifest.json").read_bytes()!=(out/"atlas/manifest.json").read_bytes():
                    raise ValueError("existing archive disagrees with the resumed atlas")


if __name__=="__main__":
    main()
