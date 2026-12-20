#!/usr/bin/env python3
"""Join independently reopened reach, disk and exclusion packets to exact destinations."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import digest
from uru_02f5b_spatial import checked_seal, file_hash, physical_windows, read_json, seal, write
from uru_02f5c_disk import paths, read_rows, roster


def admit(summary, message):
    if not checked_seal(summary):
        raise ValueError(message)
    return summary


def phase(root, jobs, case, input_file):
    forward, reverse = [root/f"verified-{order}" for order in ("forward","reverse")]
    streams = []
    for order, verified, ordered in (("forward", forward, jobs), ("reverse", reverse, jobs[::-1])):
        data = verified/"grades.jsonl.gz"
        readback = admit(read_json(verified/"manifest.json"), f"{case}: wrong readback ledger")
        policy=admit(read_json(root/order/"policy.json"),f"{case}: wrong ordered policy")
        raw=admit(read_json(root/order/"manifest.json"),f"{case}: wrong ordered run")
        if (readback["order"]!=order or readback["run"]!=raw["sha256"] or
                readback["readback"]!=file_hash(data) or readback["count"]!=len(ordered) or
                policy["order"]!=order or policy["inputs"]!=file_hash(input_file)
                or raw["policy"]!=policy["sha256"] or raw["count"]!=len(ordered)):
            raise ValueError(f"{case}: detached readback, policy or actual order")
        rows = read_rows(data)
        if [r["physical_id"] for r in rows] != [r["physical_id"] for r in ordered]:
            raise ValueError(f"{case}: absent, duplicate or reordered request in verified stream")
        size=policy.get("shard_size",policy.get("size"))
        if len(raw["shards"])!=(len(ordered)+size-1)//size:
            raise ValueError(f"{case}: short raw shard roster")
        for index,start in enumerate(range(0,len(ordered),size)):
            packet_path,marker=paths(root/order,index)
            chunk = admit(read_json(marker),f"{case}: unsealed raw shard")
            expected=rows[start:start+size]
            actual=read_rows(packet_path)
            if (chunk["sha256"]!=raw["shards"][index] or file_hash(packet_path)!=chunk["bytes"] or
                    [r["physical_id"] for r in actual]!=[r["physical_id"] for r in expected]):
                raise ValueError(f"{case}: raw proof bytes or request order changed")
            for source, given in zip(actual,expected,strict=True):
                packet=admit(source["packet"],f"{case}: invalid raw proof packet")
                if (packet["physical_id"]!=given["physical_id"] or packet["sha256"]!=given["proof"]
                        or packet["strict_status"]!=given["grade"]):
                    raise ValueError(f"{case}: raw proof fails exact identity/grade at {given['physical_id']}")
                if case=="disk":
                    facts={field:packet[field] for field in ("outcome","visited","maximum_depth")}
                else:
                    facts={field:packet[field] for field in ("source","ray","attempts")}
                if any(given[k]!=v for k,v in facts.items()):
                    raise ValueError(f"{case}: detached method facts at {given['physical_id']}")
        streams.append((readback["run"],{r["physical_id"]:r for r in rows}))
    if streams[0][0]==streams[1][0] or streams[0][1]!=streams[1][1]:
        raise ValueError(f"{case}: cold opposite ordered proof disagreement")
    return streams[0][1], [item[0] for item in streams]


def read_reach(root, windows, receipt):
    """Require a separate fresh raw verifier's exact per-view authority."""
    if receipt is None:
        raise ValueError("independent raw reach admission is required")
    authority=admit(read_json(receipt),"independent raw reach admission unsealed")
    if (authority.get("schema")!="uru.02f5d.raw-reach-admission.v1"
            or authority.get("gate")!="PASS"
            or authority.get("fresh_raw_replay") is not True
            or authority.get("physical")!=file_hash(windows)
            or set(authority.get("orders",{}))!={"forward","reverse"}):
        raise ValueError("independent raw reach admission has wrong scope or physical input")
    reports=[]
    registrations={reg["id"]:digest(reg) for reg in physical_windows(windows)}
    for side in ("full","reverse-verified"):
        path=root/side
        raw=root/("forward-raw" if side=="full" else "reverse-raw")
        manifest=admit(read_json(path/"manifest.json"),"reach report unsealed")
        policy=admit(read_json(raw/"policy.json"),"reach raw policy unsealed")
        run=admit(read_json(raw/"manifest.json"),"reach raw solve unsealed")
        if (manifest["complete"] is not True or manifest["physical"]!=file_hash(windows)
                or manifest["run"]!=run["sha256"] or policy["reverse"]!=(side!="full")
                or run["policy"]!=policy["sha256"]):
            raise ValueError("reach did not independently reopen each cold ordered point")
        order="forward" if side=="full" else "reverse"
        orders=authority["orders"][order]
        if (manifest["sha256"]!=orders["readback"]
                or run["sha256"]!=orders["run_manifest"]
                or file_hash(raw/"manifest.json")!=orders["run_manifest_bytes"]
                or policy["sha256"]!=orders["policy"]
                or file_hash(raw/"policy.json")!=orders["policy_bytes"]
                or policy["source"]!=orders["policy_source"]
                or manifest["views"]!=authority["views"]
                or manifest["scientific_sha256"]!=authority["scientific"]
                or set(orders["views"])!=set(registrations)):
            raise ValueError(f"{order}: decoded report differs from independent raw reach admission")
        for name,registration in registrations.items():
            file=path/"data"/f"{name}.json"
            view=orders["views"][name]
            if (view["registration"]!=registration or view["view"]!=manifest["views"][name]["sha256"]
                    or view["bytes"]!=file_hash(file)):
                raise ValueError(f"{order}: {name} differs from independent raw reach admission")
        reports.append((manifest,path))
    forward,reverse=reports
    if (forward[0]["run"]==reverse[0]["run"]
            or forward[0]["scientific_sha256"]!=reverse[0]["scientific_sha256"]
            or forward[0]["views"]!=reverse[0]["views"]):
        raise ValueError("reach opposite cold solve order disagrees")
    return forward


def read_discovery(directory, matched=None, disk=None, missing=None, count=None):
    """Bind automatic method claims to separate ordered search replays."""
    if directory is None:
        raise ValueError("independent discovery admission is required")
    output={}
    run_identities=set()
    for order in ("forward","reverse"):
        path=directory/f"discovery-{order}.json"
        receipt=admit(read_json(path),"independent discovery admission unsealed")
        if (receipt.get("schema")!="uru.02f5d.discovery-replay.v1" or receipt.get("gate")!="PASS"
                or receipt["order"]!=order or receipt["missing_run"] in run_identities
                or sum(receipt["checked"].values())!=receipt["count"]):
            raise ValueError(f"{order}: detached discovery replay authority")
        run_identities.add(receipt["missing_run"])
        if matched is not None:
            if (receipt["inputs"]!=file_hash(matched) or receipt["count"]!=count
                    or receipt["disk_run"]!=read_json(disk/order/"manifest.json")["sha256"]
                    or receipt["missing_run"]!=read_json(missing/order/"manifest.json")["sha256"]
                    or receipt["policy"]!=read_json(missing/order/"policy.json")["sha256"]):
                raise ValueError(f"{order}: discovery receipts do not bind the ordered policy and raw manifest")
        output[order]=file_hash(path)
    return output


def coherent_reach(r, full):
    if r=="N" and full=="Y":
        raise ValueError("same request has pointing YES and independently verified position NO")
    return ("Y" if full=="Y" else "U", "Y" if full=="Y" else r,
            "N" if r=="N" else full)


def project(args, out):
    windows=physical_windows(args.windows)
    registry=admit(read_json(args.registry/"manifest.json"),"physical grid registry unsealed")
    if registry["physical"]!=file_hash(args.windows):
        raise ValueError("wrong physical Cartesian input")
    jobs=roster(args.matched,"forward")
    disk, disk_runs = phase(args.disk,jobs,"disk",args.matched)
    blocked, missing_runs = phase(args.missing,jobs,"missing",args.matched)
    discovery=read_discovery(args.discovery_admission,args.matched,args.disk,args.missing,len(jobs))
    reach, reach_dir = read_reach(args.reach,args.windows,args.reach_admission)
    old_summary=admit(read_json(args.baseline/"manifest.json"),"inherited projection unsealed")
    chain=admit(read_json(args.chain),"inherited projection has no independently replayed packet chain")
    if chain["stage"]!=old_summary["stage"]:
        raise ValueError("mixed immutable parent stages")
    ordering={}
    for row in jobs:
        k=row["physical_id"]
        early,late=disk[k],blocked[k]
        if early["grade"]=="YES" and late["grade"]!="OPEN":
            raise ValueError("already-covered disk unexpectedly entered one-direction proof")
        for dest in row["destinations"]:
            key=tuple(dest)
            if key in ordering:
                raise ValueError("duplicate physical raster destination")
            ordering[key]=(row,early,late)
    out.mkdir()
    (out/"data").mkdir()
    grades,all_counts,unique_matches,residual={},Counter(),Counter(),[]
    groups={grid:record for record in registry["groups"].values() for grid in record["grids"]}
    for reg in windows:
        name=reg["id"]
        old=read_json(args.baseline/"data"/f"{name}.json")
        old_hash=digest({k:v for k,v in old.items() if k!="proof"})
        if (old["proof"]!=old_hash or old_hash!=old_summary["grids"][name]["proof"]
                or any(old[k]!=v for k,v in reg.items())):
            raise ValueError(f"{name}: changed prior grade, evidence or registration")
        path=reach_dir/"data"/f"{name}.json"
        direct=admit(read_json(path),"direct reach view unsealed")
        if (direct["registration"]!=digest(reg) or direct["sha256"]!=reach["views"][name]["sha256"]
                or direct!=read_json(args.reach/"reverse-verified"/"data"/path.name)):
            raise ValueError(f"{name}: reach evidence for the wrong physical window")
        keyspace=groups[name]
        identifiers_file=args.registry/keyspace["archive"]
        if keyspace["grids"][name]!=digest(reg) or file_hash(identifiers_file)!=keyspace["sha256"]:
            raise ValueError(f"{name}: exact Cartesian identity map was substituted")
        with np.load(identifiers_file,allow_pickle=False) as registered:
            ids=registered["physical_ids"][registered[name]]
        fields={**old["fields"],"finite_5b":old["fields"]["finite"],"position_5b":old["fields"]["position"],
                "position_direct":direct["position_direct"],"position":direct["position_direct"]}
        finite,derived,effective,disk_codes,ray_codes,proof_refs=[],[],[],[],[],{}
        summary=Counter()
        transitions=Counter()
        for i,(free,old_grade,r) in enumerate(zip(fields["free"],fields["finite_5b"],fields["position_direct"],strict=True)):
            d=m="U"
            grade=old_grade
            if r not in "YNO":
                raise ValueError(f"{name}/{i}: scheduled position was never attempted")
            if free=="Y":
                row,early,late=ordering.pop((name,i))
                k=row["physical_id"]
                if ids[i].tobytes().hex()!=k:
                    raise ValueError(f"{name}/{i}: physical proof was attached to the wrong center")
                d=early["grade"][0]
                m="U" if d=="Y" else late["grade"][0]
                accepted=d if d=="Y" else m
                if accepted!="O" and old_grade!="O" and accepted!=old_grade:
                    raise ValueError(f"{k}: independently verified claims disagree on {name}/{i}")
                grade=old_grade if accepted=="O" else accepted
                if row["destinations"][0]==[name,i]:
                    unique_matches[old_grade+grade]+=1
                proof_refs[str(i)]={"physical_id":k,
                     "disk":{**{key:early[key] for key in ("proof","grade","visited","outcome")},
                             "method":"simultaneous-direction-disk"},
                     "blocker":None if m=="U" else {**{key:late[key] for key in ("proof","grade","source","ray")},
                                                  "method":"direction-disk-autonomous"}}
                if str(i) in old["proof_refs"]:
                    proof_refs[str(i)]["inherited"]=old["proof_refs"][str(i)]
            elif old_grade!="N":
                raise ValueError(f"{name}/{i}: inconsistent inherited reference exclusion")
            implied, reach_grade, grade=coherent_reach(r,grade)
            if grade=="O" and free=="Y":
                residual.append({"physical_id":k,"registration":name,"index":i,"request":row["request"],
                                 "disk":early,"blocker":late,"reach":reach_grade})
            finite.append(grade)
            derived.append(implied)
            effective.append(reach_grade)
            disk_codes.append(d)
            ray_codes.append(m)
            summary[reach_grade+grade]+=1
            transitions[old_grade+grade]+=1
        fields.update(finite="".join(finite),position_implied="".join(derived),position_effective="".join(effective),
                      finite_disk="".join(disk_codes),finite_autonomous="".join(ray_codes))
        for ref in ("ideal","free"):
            fields[ref+"_loss"]="".join({"Y":"K","N":"L","O":"?"}[g] if h=="Y" else "-"
                                        for h,g in zip(fields[ref],finite,strict=True))
        new={**{k:v for k,v in old.items() if k not in {"proof","inspections","stats","policy","proof_refs"}},
             "policy":"02F.5C independently admitted registered centers",
             "fields":fields, "proof_refs":proof_refs,"inspections":{},
             "reach_proof_namespace":direct["proof_namespace"],"reach_proof_view":direct["sha256"],
             "stats":{"centers":len(finite),"cross_R_F":summary,"count":{k:Counter(v) for k,v in fields.items()}}}
        new["proof"]=digest(new)
        write(out/"data"/f"{name}.json",new)
        grades[name]={"proof":new["proof"],"counts":new["stats"]["count"],"cross_R_F":summary,
                      "registered_transitions":transitions}
        all_counts.update(summary)
    if ordering:
        raise ValueError("at least one proved physical destination was dropped")
    if sum(all_counts.values())!=registry["registrations"]:
        raise ValueError("projection does not cover the exact registered set")
    result=seal({"schema":"uru.02f5c.projection.v1","registry":registry["sha256"],"inherited":old_summary["sha256"],
                 "inherited_chain":chain["sha256"],"reach":reach["sha256"],"reach_admission":file_hash(args.reach_admission),
                 "discovery_admission":discovery,"disk_cold_runs":disk_runs,
                 "ray_cold_runs":missing_runs,"grids":grades,"finite_unique_matched_transitions":unique_matches,
                 "position_distinct":reach["totals_distinct"],"registered_R_F":all_counts,"full_pointing_open":len(residual)})
    write(out/"manifest.json",result)
    write(out/"residuals.json",residual)
    return result


def verify_against(args):
    with TemporaryDirectory(prefix="uru5c-project-") as temp:
        root=Path(temp)/"recomputed"
        manifest=project(args,root)
        names={p.name for p in (root/"data").iterdir()}
        if (names!={p.name for p in (args.out/"data").iterdir()} or
                any((root/"data"/name).read_bytes()!=(args.out/"data"/name).read_bytes() for name in names)
                or manifest!=read_json(args.out/"manifest.json")
                or (root/"residuals.json").read_bytes()!=(args.out/"residuals.json").read_bytes()):
            raise ValueError("projection differs from independently admitted exact scientific sources")
        return seal({"gate":"PASS","projection":manifest["sha256"],
                     "reach_admission":file_hash(args.reach_admission),
                     "discovery_admission":manifest["discovery_admission"],
                     "grids":{k:v["proof"] for k,v in manifest["grids"].items()}})


def main():
    cli=ArgumentParser(description=__doc__)
    for item in ("windows","registry","matched","disk","missing","reach","baseline","chain","out"):
        cli.add_argument("--"+item,type=Path,required=True)
    cli.add_argument("--reach-admission",type=Path,required=True)
    cli.add_argument("--discovery-admission",type=Path,required=True)
    cli.add_argument("--verify",type=Path)
    args=cli.parse_args()
    if args.verify:
        write(args.verify,verify_against(args))
    else:
        print(project(args,args.out)["registered_R_F"],flush=True)


if __name__=="__main__":
    main()
