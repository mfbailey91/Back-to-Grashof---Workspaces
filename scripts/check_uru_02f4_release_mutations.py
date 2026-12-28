#!/usr/bin/env python3
"""Reopen authentic atlas data and challenge independently resealed copies."""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.full import verify_full
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator
from grashof_workspace.pointing_families.uru_02f4.bank import (
    CSV_FIELDS, _count, _counter, csv_row, open_dataset, read, write,
)
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice
from grashof_workspace.pointing_families.uru_02f4.history import HistoricalPositions, adopted_refinements

ROOT = Path(__file__).resolve().parents[1]
AXIAL = "w5-14-axial"
LOCAL = "w5-14-local"
VOLUME = "w5-14-27"
LEGACY = "09-edited-27"
ARCHIVED_POSITION = "W-released-27"
POINTWISE = "src/grashof_workspace/pointing_families/uru_02f3"
PROOF_MODULES = tuple(f"{POINTWISE}/{name}.py" for name in (
    "cover","circles","directions","families","full","inner_alignment","nominal","rays","signed_view",
))


def sha_bytes(raw):
    return hashlib.sha256(raw).hexdigest()


def sha_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def seal(body):
    return {**body,"sha256":digest({k:v for k,v in body.items() if k!="sha256"})}


def verify_inheritance(release,source_root=ROOT):
    publication = read(release/"manifest.json")
    source = release/"URU_02F3A_Source.zip"
    if sha_file(source)!=publication["files"][source.name]:
        raise ValueError("02F.3A source archive differs from the published release")
    with ZipFile(source) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        members = manifest["files"]
        overlay = [f"overlay/{name}" for name in members]
        actual_members = [name for name in archive.namelist() if name.startswith("overlay/")]
        if (len(overlay)!=len(actual_members) or set(overlay)!=set(actual_members)
                or manifest["schema"]!="uru.02f3a.source.v1" or manifest["base"]!=publication["base"]):
            raise ValueError("02F.3A source member inventory changed")
        for name, entry in members.items():
            if sha_bytes(archive.read(f"overlay/{name}"))!=entry["sha256"]:
                raise ValueError(f"02F.3A archive member differs from its source ledger: {name}")
    modules = {}
    for rel in PROOF_MODULES:
        expected = members[rel]["sha256"]
        if sha_file(source_root/rel)!=expected:
            raise ValueError(f"02F.4 inherited a different proof module: {rel}")
        modules[rel] = expected
    return {"release_source_sha256":sha_file(source),"overlay_members":len(members),"proof_modules":modules}


def evaluate_bank(root,name,reg,args):
    lattice = Lattice.create(reg[name])
    evaluator = Evaluator(lattice)
    if name not in {LEGACY,ARCHIVED_POSITION}:
        return open_dataset(root,name,evaluator)
    historical = HistoricalPositions(args.volume)
    try:
        corrected = adopted_refinements(args.source_02f2a,lattice) if name==LEGACY else None
        return open_dataset(root,name,evaluator,archive=historical.iter_positions(lattice.native),corrected=corrected)
    finally:
        historical.archive.close()


def replace_index(root,name,index):
    result = seal(index)
    write(root/name/"index.json",encoded(result))
    registry = read(root/"registry.json")
    row = registry["datasets"][name]
    row.update({"sha256":result["sha256"],"counts":result["counts"],"global":result["global"]})
    write(root/"registry.json",encoded(seal(registry)))
    return result


def change_center(root,name,index_,change):
    base = root/name
    index = read(base/"index.json")
    counts = _counter()
    found = False
    with io.BytesIO() as output:
        with (gzip.GzipFile(fileobj=output,mode="wb",mtime=0) as compressed,
              io.TextIOWrapper(compressed,encoding="utf-8",newline="") as texts):
            writer = csv.writer(texts,lineterminator="\n")
            writer.writerow(CSV_FIELDS)
            for piece in index["shards"]:
                path = base/piece["path"]
                packet = read(path)
                offset = index_-piece["start"]
                if 0<=offset<piece["count"]:
                    rows = packet["rows"]
                    rows[offset] = change(rows[offset],rows)
                    packet = seal(packet)
                    piece["sha256"] = packet["sha256"]
                    write(path,encoded(packet))
                    found = True
                for row in packet["rows"]:
                    _count(counts,row)
                    writer.writerow(csv_row(row))
        write(base/"centers.csv.gz",output.getvalue())
    if not found:
        raise ValueError("mutation did not locate the physical center")
    index["counts"] = counts
    return replace_index(root,name,index)["sha256"]


def rows(root,name):
    index = read(root/name/"index.json")
    for piece in index["shards"]:
        yield from read(root/name/piece["path"])["rows"]


def choose(root):
    adopted = next(row for row in rows(root,LEGACY) if row["limited_position"]["source"]=="checked-position")
    archived = next(row for row in rows(root,ARCHIVED_POSITION)
                    if row["limited_position"]["source"]=="frozen-02F2-position"
                    and row["limited_position"]["status"]=="YES" and row["ideal"]["full"]=="FULL")
    return adopted,archived


def transpose(row,adjacent):
    return {**adjacent[121],"index":row["index"]}


def swap_layers(row,adjacent):
    del adjacent
    ideal, limited = row["ideal"],row["full"]
    return {**row,"ideal":{**ideal,"full":limited["status"]},
            "full":{**limited,"status":ideal["full"]}}


def stale_ref(row,adjacent):
    proof = adjacent[1]["proof_ref"]
    return {**row,"proof_ref":proof,"full":{**row["full"],"evidence_id":proof}}


def legacy_as_full(row,adjacent):
    del adjacent
    position = row["limited_position"]
    return {**row,"proof_ref":position["evidence_id"],"full":{**row["full"],"status":"FULL",
            "method":position["source"],"evidence_id":position["evidence_id"],
            "reason":"Frozen position coverage claimed as full pointing."}}


def missing_sidecar(root,reference):
    sidecar = root/"proofs"/f"{reference}.json"
    sidecar.unlink()
    return reference



def substituted_sidecar(root, reference, different=None):
    store = root/"proofs"
    target = store/f"{reference}.json"
    if different is None:
        payload = read(target)
        payload["proof"]["request_id"] = "0"*64
        write(target,encoded(payload))
    else:
        write(target,(store/f"{different}.json").read_bytes())
    return reference


def declare_empty(root):
    index = read(root/VOLUME/"index.json")
    if index["counts"]["full"]["FULL"]!=0 or index["global"]["status"]!="PROVED_NONEMPTY":
        raise ValueError("premature-empty control requires the actual 14° missed region")
    index["global"]["status"] = "PROVED_EMPTY"
    return replace_index(root,VOLUME,index)["sha256"]


def copy_test_bank(source,out,name):
    out.mkdir()
    # Mutation writes use atomic replacement and absence uses unlink on the
    # copy, keeping the original inode contents untouched.
    shutil.copytree(source/name,out/name,copy_function=link_or_copy)
    shutil.copytree(source/"proofs",out/"proofs",copy_function=link_or_copy)
    shutil.copyfile(source/"registry.json",out/"registry.json")


def link_or_copy(source,target):
    try:
        os.link(source,target)
    except OSError:
        shutil.copyfile(source,target)
    return target


def atlas_bytes(root,names):
    files = [root/"inputs.json",root/"registry.json",*sorted((root/"proofs").glob("*.json"))]
    for name in names:
        dataset = root/name
        files.extend((dataset/"index.json",dataset/"centers.csv.gz"))
        files.extend(sorted((dataset/"chunks").glob("*.json")))
    return digest([(str(path.relative_to(root)),sha_file(path)) for path in files])


def challenge_inheritance(args):
    results = []
    with TemporaryDirectory(dir=args.output.parent,prefix="02f4-source-corruption-") as temp:
        root = Path(temp)
        for module in PROOF_MODULES:
            file = root/module
            file.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(args.inherited_source/module,file)
        cover = root/f"{POINTWISE}/cover.py"
        write(cover,cover.read_bytes()+b"\n# local damaged source\n")
        evidence = [("inherited-proof-source",
                     lambda:verify_inheritance(args.parent_release,root),
                     "inherited a different proof module")]
        for name in ("URU_02F3A_Source.zip","manifest.json"):
            shutil.copyfile(args.parent_release/name,root/name)
        source = root/"URU_02F3A_Source.zip"
        data = source.read_bytes()
        write(source,bytes([data[0]^1])+data[1:])
        evidence.append(("source-overlay-digest",lambda:verify_inheritance(root),"differs from the published release"))
        for label,action,expected in evidence:
            try:
                action()
            except ValueError as error:
                actual = str(error)
            else:
                actual = None
            results.append({"mutation":label,"expected":expected,"observed":actual,
                            "passed":actual is not None and expected in actual})
    return results


def challenge_closed_seam(evidence):
    records = read(evidence/"candidates"/"candidates.json")
    physical = read(evidence/"registry"/"physical.json")
    authored = next(row["request"] for row in physical if row["id"]=="axial-100")
    q = physical_input(authored)
    full = next(row["cover"] for row in records if row["id"]=="axial-100")
    if not verify_full(q,full):
        raise ValueError("authentic independent B5 cover rejected before the seam mutation")
    cover = full["certificate"]
    lost = next(r for r in cover["leaves"] if r["face"]==0 and set(r["path"])<={"0","1"})
    cover["leaves"].remove(lost)
    cover["checked"].remove(lost)
    cover["visited"] -= 1
    cover["newly_evaluated"] -= 1
    forged = seal({**full,"certificate":seal(cover)})
    accepted = verify_full(q,forged)
    return {"mutation":"omit-closed-cube-seam","expected":"rejected","passed":not accepted,
            "observed":"accepted" if accepted else "rejected","removed":{"face":lost["face"],"path":lost["path"]},
            "altered_digest":forged["sha256"]}


def run(args):
    inheritance = verify_inheritance(args.parent_release,args.inherited_source)
    reg = read(args.grids/"inputs.json")
    adopted,archived = choose(args.grids)
    other_adopted = next(row for row in rows(args.grids,LEGACY)
                         if row["limited_position"]["source"] == "checked-position"
                         and row["index"] != adopted["index"])
    reference = adopted["limited_position"]["evidence_id"]
    neighbor = other_adopted["limited_position"]["evidence_id"]
    authentic = {}
    names = AXIAL,LOCAL,VOLUME,LEGACY,ARCHIVED_POSITION
    original_sha = atlas_bytes(args.grids,names)
    for name in names:
        index = evaluate_bank(args.grids,name,reg,args)
        authentic[name] = {"sha256":index["sha256"],"rows":index["grid"]["total"],
                           "full":index["counts"]["full"],"global":index["global"]["status"]}
    cases = [
        ("transpose-local-index",LOCAL,lambda root:change_center(root,LOCAL,1,transpose),
         "misplaced or changed full-pointing evidence at a center",1),
        ("swap-ideal-and-limited",AXIAL,lambda root:change_center(root,AXIAL,0,swap_layers),
         "misplaced or changed full-pointing evidence at a center",0),
        ("neighbor-proof-reference",AXIAL,lambda root:change_center(root,AXIAL,0,stale_ref),
         "misplaced or changed full-pointing evidence at a center",0),
        ("premature-global-empty",VOLUME,declare_empty,"different physical lattice, theorem scope, or policy",None),
        ("archived-position-as-full",ARCHIVED_POSITION,
         lambda root:change_center(root,ARCHIVED_POSITION,archived["index"],legacy_as_full),
         "misplaced or changed full-pointing evidence at a center",archived["index"]),
        ("missing-adopted-proof",LEGACY,lambda root:missing_sidecar(root,reference),
         "missing proof sidecar",adopted["index"]),
        ("wrong-adopted-proof",LEGACY,lambda root:substituted_sidecar(root,reference),
         "missing or changed proof sidecar",adopted["index"]),
        ("adopted-proof-from-a-different-center",LEGACY,lambda root:substituted_sidecar(root,reference,neighbor),
         "missing or changed proof sidecar",adopted["index"]),
    ]
    results = []
    for label,name,mutate,expected,center in cases:
        with TemporaryDirectory(dir=args.output.parent,prefix="02f4-corruption-") as temp:
            path = Path(temp)/"bank"
            copy_test_bank(args.grids,path,name)
            altered = mutate(path)
            try:
                evaluate_bank(path,name,reg,args)
            except FileNotFoundError as error:
                actual = ("missing proof sidecar" if error.filename==str(path/"proofs"/f"{altered}.json")
                          else str(error))
            except ValueError as error:
                actual = str(error)
            else:
                actual = None
        results.append({"mutation":label,"dataset":name,"center":center,"altered_digest":altered,
                        "expected":expected,"observed":actual,"passed":actual==expected})
    results.extend(challenge_inheritance(args))
    results.append(challenge_closed_seam(args.spatial))
    final_sha = atlas_bytes(args.grids,names)
    unchanged = original_sha==final_sha
    okay = unchanged and all(row["passed"] for row in results)
    packet = {"gate":"PASS" if okay else "HELD","original_files_unchanged":unchanged,
              "authentic_bytes_before":original_sha,"authentic_bytes_after":final_sha,
              "inheritance":inheritance,"authentic":authentic,"mutations":results}
    with args.output.open("xb") as stream:
        stream.write(encoded(packet))
    print(packet["gate"],len(results),"mutations")
    return int(not okay)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("grids","volume","source-02f2a","parent-release","spatial","output"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--inherited-source",type=Path,default=ROOT,
                        help="verified parent recovery for inherited module comparisons")
    args = parser.parse_args()
    for name,value in vars(args).items():
        setattr(args,name,value.resolve())
    raise SystemExit(run(args))


if __name__=="__main__":
    main()
