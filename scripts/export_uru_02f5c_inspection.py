#!/usr/bin/env python3
"""Post-score inspection export. Reviewed rays never enter the automatic solver."""
import argparse
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import verify_full
from grashof_workspace.pointing_families.uru_02f5b.dispatch import Pointwise
from grashof_workspace.pointing_families.uru_02f5c import disk, verify_disk
from uru_02f5b_spatial import checked_seal, file_hash, indexed_point, physical, read_json, seal, write
from uru_02f5c_disk import paths, read_rows, roster


def export_packets(args,jobs):
    result={}
    evidence={}
    args.replay.mkdir(exist_ok=True)
    disk_policy = read_json(args.disk/"policy.json")
    missing_policy = read_json(args.missing/"policy.json")
    size=disk_policy["shard_size"]
    if size!=missing_policy["size"]:
        raise ValueError("disk and missing packet chunk sizes differ")
    for index,start in enumerate(range(0,len(jobs),size)):
        left,lmark=paths(args.disk,index)
        right,rmark=paths(args.missing,index)
        if any(file_hash(path)!=read_json(marker)["bytes"] for path,marker in ((left,lmark),(right,rmark))):
            raise ValueError("unsealed inspection proof packet")
        packets={}
        for candidate,blocked,job in zip(read_rows(left),read_rows(right),jobs[start:start+size],strict=True):
            identity=job["physical_id"]
            first,second=candidate["packet"],blocked["packet"]
            if (not candidate["physical_id"]==blocked["physical_id"]==identity
                    or not checked_seal(first) or not checked_seal(second) or first["sha256"]!=second["disk"]):
                raise ValueError("viewer packet does not bind the physical request")
            show={"disk":first,"blocker":None if first["strict_status"]=="YES" else second}
            packets[identity]=show
            if identity in args.selected:
                evidence[identity]=show
        target=args.replay/f"{index:05d}.json"
        if target.exists():
            if read_json(target)!=packets:
                raise ValueError("preserved inspection shard differs from admitted raw packets")
        else:
            write(target,packets)
        result[target.name]=file_hash(target)
    manifest=args.replay/"manifest.json"
    inventory=seal({"schema":"uru.02f5c.point-inspection-bank.v1","count":len(jobs),
                    "shards":result,"inputs":file_hash(args.matched)})
    if manifest.exists():
        if read_json(manifest)!=inventory:
            raise ValueError("stored inspection manifest differs")
    else:
        write(manifest,inventory)
    return evidence


def record_direction(q,ray,label,expected=None):
    packet=heading(q,ray)
    if not verify_heading(q,ray,packet) or expected is not None and packet["strict_status"]!=expected:
        raise ValueError(f"directed inspection did not reopen: {q.identity} {ray}")
    return {"id":digest(packet),"ray":ray,"grade":packet["strict_status"],"source":label,
            "proof_packet":packet}


def case(job, observed, authored_rays):
    q=physical(job["request"])
    block=observed["blocker"]
    sources=[]
    if block is not None and block["ray"] is not None:
        sources.append(record_direction(q,block["ray"],"blind geometry discovery","NO"))
    for ray,expect in authored_rays:
        if ray not in [row["ray"] for row in sources]:
            sources.append(record_direction(q,ray,"post-score authored control",expect))
    return {"input":job["request"],"physical_id":q.identity,"destinations":job["destinations"],
            "disk":observed["disk"],"blocker":block,"directions":sources}


def erratum(args,joined):
    profiles={row["id"]:row for row in read_json(args.spatial_controls)}
    observations=[]
    for key in ("V17","V18","V19","V20"):
        row=profiles[key]
        for reflection in (1,-1):
            raw={name:row[name] for name in ("abc","p","stops")}
            if reflection<0:
                from fractions import Fraction
                raw["p"]=[str(-Fraction(raw["p"][0])),*raw["p"][1:]]
            q=physical(raw)
            baseline=Pointwise().calculate_full(q)
            covered=disk.produce(q)
            side="negative X" if raw["p"][0].startswith("-") else "positive X"
            want="NO" if key in ("V19","V20") and side=="negative X" else "YES"
            if (not verify_full(q,baseline) or baseline["strict_status"]!=want
                    or not verify_disk.verify(q,covered)
                    or want=="YES" and covered["strict_status"]!="YES"):
                raise ValueError(f"P047/P155 signed counterexample control failed at {raw}")
            directions=[]
            if baseline["missing_ray"] is not None:
                directions.append(record_direction(q,baseline["missing_ray"],"independent P155 erratum reference","NO"))
            for ray in ([1,0,0],[0,0,1]):
                directions.append(record_direction(q,ray,"independent P155 erratum control","YES"))
            result={"id":key,"side":side,"input":raw,"physical_id":q.identity,"grade":want,
                    "baseline":baseline,"disk":covered,"directions":directions}
            observations.append(result)
            if q.identity not in joined:
                joined[q.identity]=result
    write(args.erratum,seal({"schema":"uru.02f5c.p155-erratum.v1","controls":observations}))


def run(args):
    jobs=roster(args.matched,"forward")
    by_id={row["physical_id"]:row for row in jobs}
    addressed={tuple(dest):row for row in jobs for dest in row["destinations"]}
    # This file is explicitly post-score. It cannot influence any grade or queue.
    choices=[row for row in read_json(args.review_rays) if row["physical_id"] in by_id]
    grades=read_json(args.projection/"manifest.json")
    if not checked_seal(grades) or len(choices)!=12:
        raise ValueError("missing formal stage or 12-case retrospective proof roster")
    caches={}
    def grid(name):
        if name not in caches:
            caches[name]=read_json(args.projection/"data"/f"{name}.json")
        return caches[name]
    focus=[("P047-detail",11870),("P047-detail",76793),("P155-detail",76793),("P046-detail",43444),
           ("P154-detail",43444),("P047-detail",69953),("W5-14-lens",1774)]
    p046=grid("P046-detail")
    upgrade=next(i for i,(a,c) in enumerate(zip(p046["fields"]["finite_5b"],p046["fields"]["finite"],strict=True))
                 if a=="O" and c=="Y")
    focus.append(("P046-detail",upgrade))
    additional=[addressed[dest] for dest in focus if dest in addressed]
    args.selected={r["physical_id"] for r in choices+additional}
    packets=export_packets(args,jobs)
    inspections={}
    for review in choices:
        identity=review["physical_id"]
        row=by_id[identity]
        if row["destinations"]!=review["destinations"] or any(
                grid(name)["fields"]["position_direct"][i]!="Y" or grid(name)["fields"]["finite"][i]!="N"
                for name,i in row["destinations"]):
            raise ValueError("paired exact reach and exclusion mismatches the projected center")
        observed=packets[identity]
        if observed["blocker"]["strict_status"]!="NO" or observed["blocker"]["source"]!="disk-geometry":
            raise ValueError("review pair cannot receive automatic credit")
        inspections[identity]=case(row,observed,[(review["ray"],"NO"),([1,0,0],"YES")])
    write(args.paired,seal({"schema":"uru.02f5c.assisted-spatial-replay.v1","scope":"12 examples after automatic seal",
                            "rows":list(inspections.values())}))
    for row in additional:
        identity=row["physical_id"]
        if identity not in inspections:
            inspections[identity]=case(row,packets[identity],[([1,0,0],None),([0,0,1],None)])
    erratum(args,inspections)
    any_reach_only=False
    for name in ("P155-detail","P047-detail"):
        g=grid(name)
        candidates=[]
        for i,(f,r) in enumerate(zip(g["fields"]["free"],g["fields"]["position_direct"],strict=True)):
            if f=="N" and r=="Y" and (i%37)==0:
                candidates.append(i)
                if len(candidates)>=20:
                    break
        for i in candidates:
            raw={"abc":g["abc"],"p":indexed_point(g,i),"stops":g["stops"]}
            q=physical(raw)
            rays=[record_direction(q,ray,"reach-only exact inspection") for ray in [[0,0,1],[0,0,-1],[1,0,0],[-1,0,0]]]
            if any(row["grade"]=="YES" for row in rays):
                inspections[q.identity]={"input":raw,"physical_id":q.identity,"destinations":[[name,i]],
                                        "source":"independently verified direct reach outside all-direction reference",
                                        "directions":rays}
                any_reach_only=True
                break
    if not any_reach_only:
        raise ValueError("no independently checked reach-only inspection example found")
    write(args.output,seal({"schema":"uru.02f5c.selected-inspections.v1","rows":list(inspections.values())}))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for item in ("matched","disk","missing","projection","review_rays","spatial_controls","output","replay","paired","erratum"):
        p.add_argument("--"+item.replace("_","-"),type=Path,required=True)
    run(p.parse_args())


if __name__=="__main__":
    main()
