#!/usr/bin/env python3
"""Build, independently verify or package an isolated Work 02G.5 handoff."""

from argparse import ArgumentParser
from importlib import import_module, metadata
from pathlib import Path
import platform
import re
from shutil import copytree
import subprocess
from tempfile import mkdtemp
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile

from grashof_workspace.pointing_families.uru_02g2 import records

ROOT = Path(__file__).resolve().parents[1]
FAMILY = "src/grashof_workspace/pointing_families/uru_02g5"
WEB = "docs/paper/interactive/uru_joint_workspace_atlas_02g5"
BRANCH = "codex/uru-02g5-analytical-closure"
BASE = "d9852ffc2da0f59bd3b42e8a41f11ef8979004f8"
RUN_STAGE = "uru.02g5.run-stage.v1"
PACKAGE = "URU_02G5_Compact_Evidence.zip"
STAGES = ("analytical", "topology", "surface", "delivery")
FIELDS = ("previous", "integration", "kit", "brief", "baseline", "review", "plan")
ANCHORS = {
    "baseline": ("SHA256SUMS", "f1dbbd3a8428c93eecb6789234bd819a422211133260fe5fd70e4465cb7dd73c"),
    "previous": ("HANDOFF_SHA256SUMS", "9f6be316ddd19e6a4f2dbf0d7fdd73d92d89f7a6d1a2fdbb21992d5526eb0777"),
    "kit": ("SHA256SUMS", "2f5a381608f7a912de429737572f998a5c62bab1172e2c0730a10aebbeda592d"),
    "brief": ("SHA256SUMS", "d048891399fdce15006b1be989602eb49be63272ae85564ff93cd08803c17129"),
    "review": ("SHA256SUMS", "a2fa6ee041c0c2687456b5f54685fb20565be0a70d107073e2e2c8c6939b370a"),
    "plan": ("SHA256SUMS", "48b1390af3105bec28c838105e43e95d48d96273a2032c20a864d50b0e266289"),
}
ANALYTICAL = ("analytical", "boundary", "boundary_reader", "geometry", "fidelity", "isolation", "partition", "patches")
TOPOLOGY = ("topology", "topology_bounds", "topology_holds")
SURFACE = ("fidelity", "section_areas", "surface", "surface_assets", "surface_controls", "surface_figures", "surface_sections", "surface_study")
MODULES = {
    "analytical": ANALYTICAL,
    "topology": TOPOLOGY,
    "surface": (*ANALYTICAL, *SURFACE),
    "delivery": (*ANALYTICAL, *SURFACE, *TOPOLOGY),
}
REQUIRED = {"analytical": "analytical", "topology": "topology",
            "surface": "surface_study", "delivery": "boundary"}


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args], text=True).strip()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_ledger(root, leaf, pin):
    path = records.member(root, leaf)
    actual = records.sha(path)
    require(actual==pin, f"pinned input ledger changed: {leaf}")
    entries = {}
    for line in path.read_text().splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, f"invalid detached hash ledger: {leaf}")
        checksum, name = match.groups()
        item = Path(name)
        require(not item.is_absolute() and ".." not in item.parts and item.as_posix()==name
                and name not in entries, f"duplicate or noncanonical evidence path: {name}")
        entries[name] = checksum
    require(entries, f"empty evidence ledger: {leaf}")
    return entries


def check_files(root, expected):
    for name, checksum in expected.items():
        require(records.sha(records.member(root, name))==checksum, f"changed evidence bytes: {name}")


def authenticate(args):
    ledgers = {}
    for kind, (leaf, pin) in ANCHORS.items():
        root = getattr(args,kind)
        ledgers[kind] = read_ledger(root,leaf,pin)
        check_files(root,ledgers[kind])

    # The earlier integration has extra local evidence. Bind the overlapping
    # endpoint, mesh and topology payloads that the reviewed kit names.
    required = [name for name in ledgers["brief"] if name.startswith(("endpoints/", "family/",
              "points/", "reach/", "reach_v2/", "signed/"))]
    onboard = {name: ledgers["brief"][name] for name in required if (args.integration/name).is_file()}
    require({"family/topology.csv", "endpoints/endpoints.json", "endpoints/regressions.json"} <= onboard.keys(),
            "02G.3 integrated endpoint or topology input missing")
    check_files(args.integration,onboard)

    # The exact 02G.2 detached receipt pins the scientific stage digests.
    # Check each stage's actual canonical record, inventory and scientific result.
    prior = records.read(records.member(args.previous,"verification/portable-replay.json"))
    require(prior["verification"]=="PASS", "02G.2 prior replay is unverified")
    old = {}
    for stage, scientific in prior["scientific_digests"].items():
        root = args.previous/"stages"/stage
        seal = records.unseal(records.read(root/"stage.json"))
        actual = records.inventory(root,exclude=("stage.json",))
        require(seal["stage"]==stage and seal["science_sha256"]==scientific
                and records.digest(seal["science"])==scientific and actual==seal["files"],
                f"02G.2 prior stage changed: {stage}")
        old[stage] = records.digest(actual)
    return {**{kind: pin for kind,(_,pin) in ANCHORS.items()},
            "integration": records.digest(onboard), "previous_stage_files": old}


def source_binding(stage):
    require(git("branch","--show-current")==BRANCH, f"run from branch {BRANCH}")
    subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",BASE,"HEAD"],check=True)
    historical = git("diff","--name-only",BASE,"--","src","scripts","docs/paper/interactive")
    foreign = [name for name in historical.splitlines() if not name.startswith((FAMILY+"/",WEB+"/"))
               and "uru_02g5" not in name]
    require(not foreign, "historical computational source differs: "+", ".join(foreign))
    rels = [f"{FAMILY}/{name}.py" for name in MODULES[stage] if (ROOT/FAMILY/(name+".py")).is_file()]
    require(f"{FAMILY}/{REQUIRED[stage]}.py" in rels, f"successor {stage} source unavailable")
    common = ROOT/FAMILY/"__init__.py"
    if common.is_file():
        rels.append(common.relative_to(ROOT).as_posix())
    if stage=="delivery":
        rels.extend(["scripts/uru_02g5_atlas.py","scripts/check_uru_02g5_atlas.cjs"])
        rels.extend(path.relative_to(ROOT).as_posix() for path in (ROOT/WEB).rglob("*") if path.is_file())
    rels.append("scripts/uru_02g5.py")
    return {"baseline_commit": BASE, "branch": BRANCH,
            "files": {name: records.sha(records.member(ROOT,name)) for name in sorted(set(rels))}}


def runtime():
    packages = {}
    for name in ("numpy","scipy","scikit-image","matplotlib","pytest","mpmath"):
        try:
            packages[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            packages[name] = None
    return {"python": platform.python_version(), "platform": platform.platform(), "packages": packages}


def family_module(name):
    return import_module("grashof_workspace.pointing_families.uru_02g5."+name)


def seal_path(args, stage):
    return args.output/"verification/stages"/(stage+".json")


def surface_input(args):
    if args.surface_preview:
        return args.surface_preview
    candidate = args.output/"surface"
    return candidate if candidate.is_dir() else None


def build_lane(stage, args, directory):
    if stage=="topology":
        return family_module(stage).produce(args.previous,args.integration,args.baseline,directory)
    if stage=="analytical":
        return family_module(stage).produce(args.previous,args.integration,args.kit,args.brief,
                                            args.baseline,args.plan,directory)
    if stage=="surface":
        return family_module("surface_study").produce(args.previous,args.integration,args.kit,args.plan,
                                                      args.baseline,args.review,directory)
    atlas = import_module("uru_02g5_atlas")
    topology = args.output/"topology"
    atlas.assemble(args.previous,args.integration,args.brief,args.baseline,directory,
                   topology=topology if topology.is_dir() else None,figures=args.figures,surface=surface_input(args))
    receipt = atlas.offline(directory,args.baseline,surface=surface_input(args))
    browser = {"status": "UNVERIFIED", "reason": "browser replay was not requested"}
    if args.browser:
        try:
            receipt = atlas.offline(directory,args.baseline,browser=True,surface=surface_input(args))
            browser = {"status": "PASS"}
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            log = directory/"browser.log"
            if log.is_file():
                message = log.read_text(errors="replace")
            else:
                message = str(exc)
            unavailable = any(term in message.lower() for term in (
                "browsertype.launch", "cannot find module", "executable doesn't exist", "no such file",
                "has been closed", "operation not permitted",
            ))
            browser = {"status": "BLOCKED" if unavailable else "FAILED",
                       "reason": type(exc).__name__, "log_sha256": records.sha(log) if log.is_file() else None}
    records.write(directory/"atlas-verification.json",receipt)
    records.write(directory/"browser-status.json",browser)
    return receipt


def read_lane(stage,args,directory):
    if stage=="topology":
        return family_module(stage).verify(args.previous,args.integration,args.baseline,directory)
    if stage=="analytical":
        return family_module(stage).verify(directory,source=(args.previous,args.integration,args.kit,args.brief,args.baseline,args.plan))
    if stage=="surface":
        return family_module("surface_study").verify(args.previous,args.integration,args.kit,args.plan,
                                                     args.baseline,args.review,directory)
    atlas = import_module("uru_02g5_atlas")
    saved = records.read(directory/"atlas-verification.json")
    browser = records.read(directory/"browser-status.json")
    checked = atlas.offline(directory,args.baseline,replay=browser["status"]=="PASS",surface=surface_input(args))
    require(saved==checked and (checked["browser"] is not None)==(browser["status"]=="PASS"),
            "delivery receipt differs from the installed offline atlas")
    return {"files": checked["inventory_files"],"cuts": checked["physical_cut_packets"],
            "zip_reopened": checked["zip_reopened"],"browser": browser}


def lane_identity(stage,args,authority):
    related = {}
    if stage=="delivery":
        for dependency in ("topology","surface"):
            destination = args.output/dependency
            if not destination.is_dir() or (dependency=="surface" and args.surface_preview):
                continue
            prior = records.unseal(records.read(seal_path(args,dependency)))
            require(prior["identity"]==lane_identity(dependency,args,authority)
                    and prior["stage"]==dependency and prior["files"]==records.inventory(destination),
                    f"stale {dependency} receipt for atlas delivery")
            related[dependency] = records.digest(prior["files"])
        if args.surface_preview:
            seal = records.member(args.surface_preview,"wire-seal.json")
            rows = records.unseal(records.read(seal))
            require(len(rows)==36,"preview surface lacks the 36 requested wire identities")
            related["preview_wire_seal"] = records.sha(seal)
    if stage=="delivery" and args.figures:
        related["figures"] = records.inventory(args.figures)
    return {"source": source_binding(stage), "authority": authority,
            "dependencies": related, "runtime": runtime()}


def stage_record(stage,args,authority):
    directory = args.output/stage
    envelope = records.unseal(records.read(seal_path(args,stage)))
    identity = lane_identity(stage,args,authority)
    require(envelope["schema"]==RUN_STAGE and envelope["stage"]==stage
            and envelope["identity"]==identity, f"{stage} source or inputs differ from verified stage")
    work = records.inventory(directory)
    require(envelope["files"]==work, f"{stage} installed file inventory changed")
    return envelope


def checked_stage(stage,args,authority):
    envelope = stage_record(stage,args,authority)
    directory = args.output/stage
    decision = read_lane(stage,args,directory)
    require(envelope["semantic_receipt"]==records.digest(decision)
            and records.inventory(directory)==envelope["files"],
            f"{stage} independent semantic readback differs")
    if args.browser and stage=="delivery":
        live = import_module("uru_02g5_atlas").offline(directory,args.baseline,browser=True,replay=True,surface=surface_input(args))
        require(live["browser"] is not None, "fresh browser replay was incomplete")
    return envelope


def install(stage,args,authority):
    identity = lane_identity(stage,args,authority)
    head = git("rev-parse","HEAD")
    begin = perf_counter()
    directory = Path(mkdtemp(prefix=stage+"-",dir=args.output/".attempts"))
    target = directory/stage
    try:
        if args.prepared_stage:
            copytree(args.prepared_stage,target,symlinks=True)
            require(records.inventory(args.prepared_stage)==records.inventory(target), "prepared lane copy differs")
        else:
            build_lane(stage,args,target)
        decision = read_lane(stage,args,target)
        require(lane_identity(stage,args,authority)==identity, f"{stage} source changed during computation")
        stamp = {"schema": RUN_STAGE, "stage": stage, "identity": identity,
                 "files": records.inventory(target), "semantic_receipt": records.digest(decision),
                 "source_head_at_start": head, "elapsed_seconds": perf_counter()-begin,
                 "prepared_payload": args.prepared_stage is not None,
                 "scope": decision.get("decision",decision.get("status",decision.get("qualification","in-lane-evidence")))
                           if isinstance(decision,dict) else "in-lane-evidence"}
        if isinstance(decision,dict) and "browser" in decision:
            stamp["browser"] = decision["browser"]
        seal = seal_path(args,stage)
        seal.parent.mkdir(parents=True,exist_ok=True)
        require(not seal.exists(),"verified attempt seal already exists")
        saved = directory/"verified-stage.json"
        records.write(saved,records.sealed(stamp))
        saved.rename(seal)
        target.rename(args.output/stage)
        return stamp
    except Exception as error:
        records.write(directory/"failure.json",{"stage":stage,"type":type(error).__name__,"message":str(error)})
        raise


def compact_files(output):
    """Keep receipts, controls and plots. The offline atlas and raw wires stay separate."""
    allow = {".csv",".json",".jsonl",".log",".md",".png",".txt",".xml",".yml"}
    keep, retained_local = {}, {}
    for path in sorted(output.rglob("*")):
        name = path.relative_to(output).as_posix()
        if any(part.startswith(".") for part in Path(name).parts) or name in {PACKAGE,"SHA256SUMS"}:
            continue
        require(not path.is_symlink(), f"symlink in handoff: {name}")
        if not path.is_file():
            continue
        checksum = records.sha(path)
        size = path.stat().st_size
        data = {"sha256":checksum,"bytes":size}
        bounded_type = path.suffix.lower() in allow or name.endswith("SHA256SUMS")
        geometry = any(part in {"assets","diagnostic","geometry","atlas"} for part in Path(name).parts[:-1])
        if bounded_type and not geometry and size<=12_000_000:
            keep[name] = data
        else:
            retained_local[name] = data
    return keep,retained_local


def archive_manifest(args, stages):
    keep, retained_local = compact_files(args.output)
    return records.sealed({"schema":"uru.02g5.compact-evidence.v1","source_commit":git("rev-parse","HEAD"),
                           "stages":{name:{key:s[key] for key in ("semantic_receipt","scope","source_head_at_start")}
                                     for name,s in stages.items()},
                           "included":keep,"retained_local":retained_local})


def archive_members(path, expected):
    import hashlib
    seen = {}
    with ZipFile(path) as archive:
        for member in archive.infolist():
            name = member.filename
            require(name not in seen and not member.is_dir(), f"unexpected compact archive member: {name}")
            if name=="manifest.json":
                require(archive.read(member)==records.encoded(expected),"changed archive manifest")
                seen[name] = None
            else:
                require(name in expected["included"], f"unlisted compact archive member: {name}")
                with archive.open(member) as stream:
                    seen[name] = {"sha256":hashlib.file_digest(stream,"sha256").hexdigest(),"bytes":member.file_size}
    require(seen.pop("manifest.json","absent") is None and seen==expected["included"],
            "compact archive content differs from its checkpoint")


def package(args, authority):
    available = {stage: stage_record(stage,args,authority) for stage in STAGES if (args.output/stage).is_dir()}
    require(available,"no verified lanes to package")
    path = args.output/PACKAGE
    ledger = args.output/"SHA256SUMS"
    manifest = archive_manifest(args,available)
    if not args.verify and not (args.resume and path.exists()):
        require(not path.exists() and not ledger.exists(),"existing package or hash ledger needs a fresh output")
        require((args.output/"REPORT.md").is_file() and (args.output/"LOCAL_REPLAY.md").is_file(),
                "local report and replay instructions are required before packaging")
        temporary = args.output/("."+PACKAGE+".building")
        with ZipFile(temporary,"x",compression=ZIP_DEFLATED,compresslevel=3) as archive:
            for name in manifest["included"]:
                archive.write(records.member(args.output,name),name)
            archive.writestr("manifest.json",records.encoded(manifest))
        archive_members(temporary,manifest)
        temporary.rename(path)
        entries = {**manifest["included"],**manifest["retained_local"],PACKAGE:{"sha256":records.sha(path)}}
        ledger.write_text("".join(f"{item['sha256']}  {name}\n" for name,item in sorted(entries.items())))
    archive_members(path,manifest)
    sums = read_ledger(args.output,ledger.name,records.sha(ledger))
    expected = {name:row["sha256"] for name,row in (manifest["included"]|manifest["retained_local"]).items()}
    expected[PACKAGE] = records.sha(path)
    require(sums==expected,"detached hash ledger differs")
    return {"stage": "package","verified_stages": list(available),
            "included_files": len(manifest["included"]),"external_local_files": len(manifest["retained_local"]),
            "compact_zip_sha256": expected[PACKAGE]}


def main():
    parser = ArgumentParser(description=__doc__)
    for name in (*FIELDS,"output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--stage", choices=(*STAGES,"package"), required=True)
    parser.add_argument("--figures",type=Path)
    parser.add_argument("--surface-preview",type=Path)
    parser.add_argument("--prepared-stage",type=Path)
    parser.add_argument("--browser",action="store_true")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--verify",action="store_true")
    actions.add_argument("--resume",action="store_true")
    args = parser.parse_args()

    for name in (*FIELDS,"output","figures","surface_preview","prepared_stage"):
        item = getattr(args,name)
        if item is not None:
            setattr(args,name,item.resolve(strict=name!="output"))
    for source in (ROOT,*(getattr(args,name) for name in FIELDS)):
        require(not args.output.is_relative_to(source) and not source.is_relative_to(args.output),
                "output overlaps a frozen input or source worktree")
    if args.prepared_stage:
        require(not args.verify and args.stage in STAGES and args.prepared_stage.is_dir()
                and not args.prepared_stage.is_relative_to(args.output)
                and not args.output.is_relative_to(args.prepared_stage),
                "prepared lane must be a separate completed artifact directory")
    if args.surface_preview:
        require(args.surface_preview.is_dir() and not args.output.is_relative_to(args.surface_preview),
                "invalid prepared surface input")
    if args.figures:
        require(args.figures.is_dir() and not args.output.is_relative_to(args.figures),"invalid figure root")
    if args.verify:
        require(args.output.is_dir(),"run to verify does not exist")
    else:
        args.output.mkdir(parents=True,exist_ok=True)
    authority = authenticate(args)
    if args.stage=="package":
        result = package(args,authority)
    elif args.verify:
        result = checked_stage(args.stage,args,authority)
    else:
        lock = args.output/".locks"/args.stage
        lock.mkdir(parents=True,exist_ok=True)
        (args.output/".attempts").mkdir(exist_ok=True)
        with records.exclusive_run(lock):
            present = (args.output/args.stage).is_dir()
            require(not present or args.resume,"stage already exists, use --resume or a fresh output")
            result = checked_stage(args.stage,args,authority) if present else install(args.stage,args,authority)
    selected = {key:value for key,value in result.items() if key not in {"files","identity"}}
    print(records.encoded(selected).decode(),end="")


if __name__=="__main__":
    main()
