#!/usr/bin/env python3
"""Read-only regressions on authentic archived 02F.5B proof streams."""
from argparse import ArgumentParser
from copy import deepcopy
import gzip
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from grashof_workspace.pointing_families.uru_02f.request import encoded
from uru_02f5b_spatial import file_hash, read_chunk, read_json, seal, shard_paths, stage_read, write
from verify_uru_02f5c_integrity import ordered, verify_legacy


def reject(operation, text):
    try:
        operation()
    except (ValueError,FileNotFoundError) as failure:
        if text not in str(failure):
            raise
        return str(failure)
    raise ValueError(f"negative control passed: expected {text}")


def stripped(item):
    return {k:v for k,v in item.items() if k!="sha256"}


def relink(source, target):
    target.mkdir()
    for path in source.iterdir():
        os.link(path,target/path.name)
    return target


def store_replacement(path, data):
    path.unlink()
    write(path,data)


def modify_packet_bytes(directory, rows):
    raw, marker = shard_paths(directory,0)
    # Unlink the copy before replacing it. The frozen file is never opened for writing.
    raw.unlink()
    with raw.open("xb") as output, gzip.GzipFile(filename="",fileobj=output,mode="wb",mtime=0) as zipped:
        for row in rows:
            zipped.write(encoded(row))
    before=stripped(read_json(marker))
    before["compressed_sha256"]=file_hash(raw)
    store_replacement(marker,seal(before))


def mutate_archive(spatial, work):
    stage,_,jobs=stage_read(spatial/"stage")
    phase="b4"
    queue=[job for job in jobs if job["baseline"]=="O"]
    data=spatial/"packets-b4"
    summary=spatial/"readback-b4/readback.json"
    reverse_summary=spatial/"readback-b4-reverse/readback.json"
    good_run, good_rows=ordered(phase,False,queue,stage,data,summary)
    reverse_run, reverse_rows=ordered(phase,True,queue,stage,spatial/"packets-b4-reverse",reverse_summary)
    assert good_run!=reverse_run and good_rows==reverse_rows
    result={}
    foreign=relink(data,work/"foreign-proof")
    first=read_chunk(shard_paths(foreign,0)[0])
    actual_owner=first[0]["physical_id"]
    genuine_foreign=first[1]["packet"]
    assert genuine_foreign["physical_id"]!=actual_owner
    first[0]["packet"]=genuine_foreign
    modify_packet_bytes(foreign,first)
    result["M02"]={"expectation":"actual same-shard valid proof under a foreign exact request",
                   "request":actual_owner,"foreign":genuine_foreign["physical_id"],
                   "rejection":reject(lambda:ordered(phase,False,queue,stage,foreign,summary),"bound to another physical ID")}
    renamed=relink(data,work/"renamed-reverse")
    result["M03"]={
        "forward_twice":reject(lambda:ordered(phase,True,queue,stage,data,summary),"actual run order changed"),
        "forward_renamed_reverse":reject(lambda:ordered(phase,True,queue,stage,renamed,reverse_summary),"actual run order changed"),
        "genuine_distinct_orders":[good_run,reverse_run]}
    changed=stripped(read_json(summary))
    entry=changed["rows"][0]
    entry["method"]="cube-cover" if entry["method"]!="cube-cover" else "nominal-obstruction"
    replacement=work/"resealed-method.json"
    write(replacement,seal(changed))
    policy_run=relink(data,work/"changed-policy")
    policy=stripped(read_json(policy_run/"policy.json"))
    policy["fallback"]["depth"]+=1
    store_replacement(policy_run/"policy.json",seal(policy))
    changed_bytes=relink(data,work/"changed-bytes")
    packet,_=shard_paths(changed_bytes,0)
    immutable=packet.read_bytes()
    packet.unlink()
    packet.write_bytes(immutable[:-1]+bytes((immutable[-1]^1,)))
    result["M04"]={
        "changed_summary_method":reject(lambda:ordered(phase,False,queue,stage,data,replacement),"differs from raw ordered"),
        "changed_policy":reject(lambda:ordered(phase,False,queue,stage,policy_run,summary),"actual run order changed"),
        "changed_packet_bytes":reject(lambda:ordered(phase,False,queue,stage,changed_bytes,summary),"proof bytes")}
    omitted=relink(data,work/"missing-shard")
    shard_paths(omitted,0)[0].unlink()
    duplicate=relink(data,work/"repeated-physical")
    first=read_chunk(shard_paths(duplicate,0)[0])
    first[1]=deepcopy(first[0])
    modify_packet_bytes(duplicate,first)
    result["M05"]={
        "missing_raw_shard":reject(lambda:ordered(phase,False,queue,stage,omitted,summary),"00000.jsonl.gz"),
        "duplicate_id_with_updated_content_hash":reject(
            lambda:ordered(phase,False,queue,stage,duplicate,summary),"duplicate, missing or misordered request")}
    return result


def mutate_headings(archive, work):
    reference=read_json(archive/"reference.json")
    original=reference["cases"]
    if len(original)!=48 or sum(len(row["directions"]) for row in original)!=192:
        raise ValueError("legacy baseline did not retain 192 signed controls")
    result={}

    def altered(name, change, error):
        body=stripped(deepcopy(reference))
        change(body["cases"])
        path=work/f"{name}.json"
        write(path,seal(body))
        run=lambda:verify_legacy(archive,archive/"automatic.json",path,work/f"{name}-checked.json")
        if error:
            return reject(run,error)
        run()
        return file_hash(work/f"{name}-checked.json")

    valid=work/"original-checked.json"
    verify_legacy(archive,archive/"automatic.json",archive/"reference.json",valid)
    assert valid.read_bytes()==(archive/"verified.json").read_bytes()
    result["M06"]={"removed":192,"rejection":altered(
        "removed-every-heading",lambda rows:[row.update({"directions":[]}) for row in rows],
        "exactly four signed direction controls are required")}

    def repeated(rows):
        control=rows[0]["directions"]
        assert control[2]["ray"]==[0,0,1] and control[3]["ray"]==[0,0,-1]
        control[3]=deepcopy(control[2])

    def crossed(rows):
        rows[0]["directions"][0]["proof"]=deepcopy(rows[1]["directions"][0]["proof"])

    result["M07"]={"duplicate-north":altered("duplicate-signed-direction",repeated,"signed direction roster changed"),
                   "foreign-tip":altered("crossed-physical-tips",crossed,"does not match the requested tip")}
    restored=altered("reordered-cardinals",lambda rows:[row["directions"].reverse() for row in rows],None)
    assert restored==file_hash(valid)
    result["M08"]={"reordered":192,"readback_sha256":restored,"byte_identical_to_original":True}
    return result


def main():
    py=ArgumentParser(description=__doc__)
    py.add_argument("--parent-release",type=Path,required=True)
    py.add_argument("--out",type=Path,required=True)
    args=py.parse_args()
    parent=args.parent_release/"evidence"
    with TemporaryDirectory(prefix="uru02f5c-integrity-") as staging:
        location=Path(staging)
        result=mutate_archive(parent/"spatial",location)
        result.update(mutate_headings(parent/"holdouts",location))
    write(args.out,seal({"gate":"PASS","scope":"authentic parent archived evidence","mutations":result}))
    print("PASS",", ".join(result))


if __name__=="__main__":
    main()
