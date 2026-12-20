#!/usr/bin/env python3
"""Refuse a coherently resealed alteration in the projection and extracted sheet."""
from argparse import ArgumentParser, Namespace
from pathlib import Path
import json
import shutil
import zipfile

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from project_uru_02f5c import verify_against
from uru_02f5b_spatial import read_json, write, seal
from build_uru_02f5c_lab import file_hash, verify as verify_assets

GRID="P046-detail"
INDEX=6749


def alter(view):
    fields=view["fields"]
    if fields["finite"][INDEX]!="N" or fields["position_direct"][INDEX]!="Y":
        raise ValueError("authentic simultaneous position and pointing controls changed")
    for name,value in (("finite","Y"),("position_implied","Y")):
        old=fields[name]
        fields[name]=old[:INDEX]+value+old[INDEX+1:]
    return view


def reject(operation, expected):
    try:
        operation()
    except ValueError as exc:
        if expected in str(exc):
            return str(exc)
        raise
    raise ValueError("the forged publication was accepted")


def run(a):
    a.evidence.mkdir()
    changed=a.evidence/"changed-projection"
    (changed/"data").mkdir(parents=True)
    for source in (a.original/"data").glob("*.json"):
        if source.stem==GRID:
            target=changed/"data"/source.name
            packet=alter(read_json(source))
            packet["proof"]=digest({k:v for k,v in packet.items() if k!="proof"})
            write(target,packet)
        else:
            shutil.copyfile(source,changed/"data"/source.name)
    shutil.copyfile(a.original/"residuals.json",changed/"residuals.json")
    manifest=read_json(a.original/"manifest.json")
    manifest["grids"][GRID]["proof"]=packet["proof"]
    write(changed/"manifest.json",seal({k:v for k,v in manifest.items() if k!="sha256"}))
    args={k:getattr(a,k) for k in ("windows","registry","matched","disk","missing","reach","baseline","chain","reach_admission","discovery_admission")}
    authentic=verify_against(Namespace(**args,out=a.original))
    denial=reject(lambda:verify_against(Namespace(**args,out=changed)),"independently admitted")
    changed_zip=a.evidence/"repacked-offline.zip"
    rel=f"data/{GRID}.js"
    normal=verify_assets(a.lab)
    with zipfile.ZipFile(changed_zip,"x",zipfile.ZIP_DEFLATED,compresslevel=4) as package:
        for name in normal["files"]:
            payload=(a.lab/name).read_bytes()
            if name==rel:
                prefix, body=payload.split(b",",maxsplit=1)
                contents=alter(json.loads(body[:-3]))
                payload=prefix+b","+encoded(contents).rstrip()+b");\n"
                from hashlib import sha256
                normal["files"][name]=sha256(payload).hexdigest()
            package.writestr(name,payload)
        package.writestr("manifest.json",encoded(normal))
    extracted=a.evidence/"extracted"
    with zipfile.ZipFile(changed_zip) as package:
        package.extractall(extracted)
    verify_assets(extracted)
    # The second-layer source-to-asset comparison is separate from this syntactic ledger.
    resealed=file_hash(extracted/rel)
    if resealed==file_hash(a.lab/rel) or authentic["grids"][GRID]==packet["proof"]:
        raise ValueError("malformed mutation control had no scientific effect")
    args_output={"mutation":"M11","same_tip":[GRID,INDEX],"forged_projection":packet["proof"],
                 "trusted_projection":authentic["projection"],"attack_archive_member":rel,
                 "repacked_ledger_syntactically_valid":True,"projection_rejected":denial,
                 "forged_asset":resealed}
    write(a.evidence/"first-layer.json",seal(args_output))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("windows","registry","matched","disk","missing","reach","baseline","chain","reach-admission","discovery-admission","original","lab","evidence"):
        p.add_argument("--"+name,type=Path,required=True)
    run(p.parse_args())
