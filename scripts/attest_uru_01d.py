#!/usr/bin/env python3
"""Check release meaning, physical playback, provenance and offline browser receipts."""

from __future__ import annotations

import argparse
import hashlib
import math
import tempfile
import zipfile
from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
from typing import Any

import numpy as np
from run_uru_01b import encoded, sha, write
from run_uru_01d import (
    ARCHIVE,
    CANONICAL,
    CONFIG,
    ROOT,
    UI,
    case_inputs,
    exact_control,
    ledger,
    output_hashes,
    read,
    source_archive,
    source_files,
)

from grashof_workspace.pointing_families.uru_ideal_atlas.model import Query
from grashof_workspace.pointing_families.uru_ideal_atlas.study_01c import lattice
from grashof_workspace.pointing_families.uru_ideal_atlas.study_01d import (
    independent_pitch_tests,
    integer_inputs,
    observed_image,
    query_from,
    rotation_product,
    status_arrays,
    stress_cases,
)
from grashof_workspace.pointing_families.uru_ideal_atlas.yaw_turn import classify_yaw_turn


def require(question: bool, message: str) -> None:
    if not question:
        raise ValueError(message)


def verify_payload(root: Path) -> dict[str,Any]:
    manifest=read(root/"manifest.json")
    actual=output_hashes(root,{"manifest.json","VIEWER_SHA256SUMS",ARCHIVE})
    require(actual==manifest["files"],"viewer file hash or file inventory disagreement")
    require({k:actual[k] for k in CANONICAL}==manifest["canonical_data"],"canonical hashes disagree")
    candidate=ledger(output_hashes(root,{"VIEWER_SHA256SUMS",ARCHIVE}))
    require((root/"VIEWER_SHA256SUMS").read_text()==candidate,"viewer checksum ledger disagrees")
    for p in UI.iterdir():
        if p.is_file() and p.name in actual:
            require(sha(p)==actual[p.name],f"executed viewer input changed: {p.name}")
    data=read(root/"data.json")
    js=b"window.uru01d="+encoded(data).replace(b"<",b"\\u003c")+b";\nwindow.uru01c=window.uru01d;\nwindow.uru01b=window.uru01d;\n"
    require((root/"atlas-data.js").read_bytes()==js,"browser payload differs from canonical JSON")
    return manifest


def expected_category(query: Query) -> str:
    t=independent_pitch_tests(query)
    image=observed_image(query,2)
    if not query.reachable:
        return "NOT_APPLICABLE"
    if t["M"] or t["T"]:
        return "CLOSED"
    if image=="OPEN":
        return "OPEN"
    if image!="FULL":
        return "INCOMPLETE"
    if not t["Y"] or not query.z2_exact:
        return "NO_COMPONENT"
    if not t["V"] or not query.r2_exact or not query.exact_lengths[2]:
        return "OPEN"
    return "OPEN_SWEEP_ONLY" if t["contact_possible"] else "NO_COMPONENT"


def verify_path_claim(query: Query,path: dict[str,Any]) -> None:
    if path["status"]!="VERIFIED":
        return
    samples=path["samples"]
    q=np.asarray([sample["angles"] for sample in samples],dtype=float)
    require(q.ndim==2 and q.shape==(path["count"],5) and len(q)>1 and bool(np.isfinite(q).all()),
            "missing physical samples")
    j=path["joint"]-1
    delta=q[-1]-q[0]
    diffs=np.diff(q,axis=0)
    require(bool(np.max(np.abs(diffs))<=.3500000001 and np.min(diffs[:,j])>=-1e-10),
            "verified path violates continuity sampling or monotonicity")
    require(abs(delta[j]-math.tau)<=1e-9,"one-turn driven displacement")
    points,diagonal=rotation_product(query.lengths,q)
    require(float(np.linalg.norm(points-query.target,axis=1).max()/query.scale)<=1e-10
            and 0<=path["max_scaled_position_error"]<=1e-10,
            "independent physical replay disagrees")
    mismatch=np.asarray([math.remainder(x,math.tau) for x in delta])
    require(np.max(np.abs(np.asarray(path["displacement_rad"])-delta))<=1e-9
            and np.max(np.abs(np.asarray(path["endpoint_mismatch_rad"])-mismatch))<=1e-9,
            "endpoint metadata disagrees")
    if path["closed"]:
        winding=path["winding"]
        require(len(winding)==5 and all(type(v) is int for v in winding)
                and winding[j]==1 and 0<=path["closure_rad"]<=1e-9
                and float(np.max(np.abs(delta-math.tau*np.asarray(winding))))<=1e-9,
                "false physical closure or winding")
    else:
        require(path["proof"]=="S-open-pitch" and path["closure_rad"] is None
                and path["winding"] is None and abs(abs(delta[0])-math.pi)<=1e-9
                and abs(abs(mismatch[0])-math.pi)<=1e-9,"wrong open endpoint or fabricated closing segment")
    if j==0 and path.get("route")=="general":
        expected=classify_yaw_turn(query).diagonal
        require(expected is not None and float(np.max(np.abs(diagonal/query.scale-expected)))<=1e-10,
                "substituted axial diagonal")
    events=[e for e in path["events"] if e["end"] is not None and e["dwell"]]
    require(bool(events)==path["dwell"],"missing path dwell")
    segment_end=0
    for segment in path["segments"]:
        start,end=segment["sample_indices"]
        require(segment_end==start and start<end<len(q),"path segments missing or reordered")
        segment_end=end
        require(np.max(np.abs(q[start]-segment["angles_start"]))<=1e-10
                and np.max(np.abs(q[end]-segment["angles_end"]))<=1e-10,
                "segment frames contain stale assembly")
        expected_dwell=any(e["sample_indices"][0]<=start and end<=e["sample_indices"][1] for e in events)
        require(segment["dwell"]==expected_dwell,"lost segment dwell")
    require(segment_end==len(q)-1,"path ends before claimed endpoint")
    for e in events:
        start,end=e["sample_indices"]
        travel=np.max(np.abs(q[start:end+1]-q[start]),axis=0)
        require(travel[j]<=1e-10 and any(travel[i-1]>1e-10 for i in e["free"]),
                "dwell moves a driven joint or fails to move a free joint")


def verify_replay_receipt(claim: dict[str,Any], joint: int, *, opened: bool) -> None:
    """Validate the measured receipt independently of its enclosing decision."""
    require(claim["joint"]==joint and claim["status"] in {"OPEN","VERIFIED"},
            "missing joint replay or invalid receipt status")
    if claim["status"]=="OPEN":
        require(bool(claim.get("reason") or claim.get("unresolved_segments")),
                "open receipt has no reason")
        return
    require(claim["closed"] is not opened and claim["monotone"] is True,
            "replay endpoint type or monotonicity disagrees")
    require(claim["count"]>=361 and 0<=claim["independent_rotation_error"]<=1e-10
            and 0<=claim["max_scaled_position_error"]<=1e-10
            and 0<=claim["driven_error_rad"]<=1e-10 and 0<=claim["max_increment_rad"]<=.35
            and claim["minimum_driven_increment_rad"]>=-1e-10
            and claim["replay_scope"]=="Independent rotations and ordered source FK at every retained parameter.",
            "physical receipt tolerances or proof scope")
    delta=claim["displacement_rad"]
    mismatch=claim["endpoint_mismatch_rad"]
    require(len(delta)==5 and len(mismatch)==5
            and all(abs(math.remainder(d,math.tau)-m)<=1e-9 for d,m in zip(delta,mismatch,strict=True))
            and abs(delta[joint-1]-math.tau)<=1e-9
            and abs(claim["driven_displacement_rad"]-delta[joint-1])<=1e-9,
            "invalid measured displacement or wrapped endpoint")
    if opened:
        require(claim["proof"]=="S-open-pitch" and claim["winding"] is None
                and claim["closure_rad"] is None and abs(abs(delta[0])-math.pi)<=1e-9,
                "invalid open-sweep proof or closure")
    else:
        winding=claim["winding"]
        require(len(winding)==5 and winding[joint-1]==1 and all(type(k) is int for k in winding)
                and all(abs(d-k*math.tau)<=1e-9 for d,k in zip(delta,winding,strict=True))
                and 0<=claim["closure_rad"]<=1e-9,
                "invalid reported closed winding")
    if claim.get("diagonal_error") is not None:
        require(0<=claim["diagonal_error"]<=1e-10,"substituted axial diagonal")


def verify_grid_row(row: dict[str,Any], previous: dict[str,Any], elevation: int) -> None:
    weights=row["weights"]
    require(weights==previous["weights"],"ordered geometry changed")
    a,b,c,r=(Fraction(i,16) for i in weights)
    query=Query.from_elevation((a,b,c),r,elevation)
    require(row["query_id"]==query.identity,"exact query identity changed")
    expected=status_arrays(query)
    for key in ("labels","component","winding","motion","monotone","pitch","routes"):
        require(row[key]==expected[key],f"{row['id']} unsupported or false {key}")
    want=expected["sweep"]
    if expected_category(query)=="OPEN_SWEEP_ONLY":
        want[2]="YES"
    require(row["sweep"]==want,"unsupported or false sweep decision")
    require(row["pitch"]==expected_category(query),"independent component criterion disagreement")
    needed = {f"q{j}":(j,False) for j in range(1,6) if previous["winding"][j]=="YES"}
    if row["pitch"]=="OPEN_SWEEP_ONLY":
        needed["q2_open"]=(2,True)
    require(set(needed)==set(row["replays"]),f"{row['id']} has missing or extra grid replay receipts")
    for key,(joint,opened) in needed.items():
        verify_replay_receipt(row["replays"][key],joint,opened=opened)


def verify_data(data: dict[str,Any]) -> dict[str,Any]:
    prior=read(CONFIG/"01c_reference.json")
    require(len(data["design"]["sections"])==len(prior["sections"]),"missing entire design section")
    totals=Counter()
    for section,reference in zip(data["design"]["sections"],prior["sections"],strict=True):
        require(section["elevation"]==reference["elevation"],"section order changed")
        require(len(section["points"])==len(lattice()),"missing or duplicate design row")
        for row,previous in zip(section["points"],reference["points"],strict=True):
            verify_grid_row(row,previous,section["elevation"])
            totals[row["pitch"]]+=1
    by_id={case["id"]:case for case in data["cases"]}
    expected=case_inputs()
    require(len(data["cases"])==len(by_id) and set(by_id)=={case["id"] for case in expected},
            "missing or duplicate named case")
    traces=Counter()
    for authored in expected:
        case=by_id[authored["id"]]
        query=query_from(authored)
        require(case["query_id"]==query.identity and query_from(case).identity==query.identity,
                f"{case['id']} exact input changed")
        require(case["connectivity"]["category"]==expected_category(query),"false named component decision")
        require([p["kind"] for p in case["images"]]==[observed_image(query,j) for j in range(1,6)],
                "false image kind")
        paths=[path for path in case["paths"] if path["status"]=="VERIFIED"]
        ids=[path["id"] for path in paths]
        require(len(ids)==len(set(ids)),f"{case['id']} contains duplicate path IDs")
        for image in case["images"]:
            if image["motion"]["replay"]=="VERIFIED":
                matching=[path for path in paths if path["joint"]==image["joint"]
                          and path["id"]==image["motion"]["branch_id"]]
                require(len(matching)==1,f"{case['id']} has a missing or duplicate named replay")
        for path in case["paths"]:
            verify_path_claim(query,path)
            traces[path["status"]]+=1
    return {"categories":dict(totals),"named_paths":dict(traces)}


def verify_browser(receipt_dir: Path, root: Path) -> dict[str,Any]:
    receipt_file=receipt_dir/"01d-browser.json"
    require(receipt_file.is_file(),"missing browser receipt")
    receipt=read(receipt_file)
    require(receipt["schema"]=="uru01d.browser.v1" and receipt["status"]=="PASS"
            and receipt["offline"] is True and bool(receipt["browser"])
            and not receipt["errors"] and bool(receipt["actions"]),
            "browser did not demonstrate a clean offline run")
    hashes=receipt["executed_files"]
    require({"index.html","atlas-data.js","atlas.js","atlas_views.js","exact_marginals.js"} <= set(hashes),
            "incomplete executed viewer hashes")
    required={"comparison","authoritative_path","pitch_comparison","open_sweep","separated_sheets",
              "pitch_mechanisms","yaw_mechanism","exact_tilts","authored_boundary",
              "authored_wrist_equality","orbit_and_export"}
    require(required <= set(receipt["actions"]),"missing offline browser actions")
    require(not receipt["network"],"browser made a network request")
    for name,digest in hashes.items():
        p=root/name
        require(p.is_file() and sha(p)==digest,f"browser receipt does not bind {name}")
    require(all((receipt_dir/p).is_file() for p in receipt["captures"] if isinstance(p,str)),
            "missing browser screenshots")
    return receipt


def verify_challenges(path: Path, seed: int) -> dict[str,Any]:
    challenges=read(path)
    expected={
        "controls":[exact_control(row) for row in read(CONFIG/"external_controls.json")["cases"]],
        "integer":integer_inputs(),"rational":stress_cases(seed),
        "historical":[{"id":f"C-{row['id']:03}","abc":row["lengths"],"target":row["target"]}
                      for row in read(ROOT/"configs/uru_01c/challenge.json")["cases"]],
    }
    require(set(expected)==set(challenges),"missing challenge group")
    result={}
    for name,rows in challenges.items():
        count=Counter()
        keys=set()
        require(len(rows)==len(expected[name]),"missing challenge row")
        for row, authored in zip(rows,expected[name],strict=True):
            require(row["id"]==authored["id"] and row["query_id"]==query_from(authored).identity,
                    "reordered or substituted challenge geometry")
            require(row["id"] not in keys,"duplicate challenge ID")
            keys.add(row["id"])
            query=query_from(row["input"])
            evidence=row["evidence"]
            require(row["query_id"]==query.identity,"challenge query changed")
            require(evidence["category"]==expected_category(query),"independent challenge contradicts classifier")
            for field,value in independent_pitch_tests(query).items():
                if field!="quadratic":
                    require(evidence["independent_tests"][field]==value,"challenge arithmetic changed")
            if evidence["separator"]=="pitch-sheet":
                witnesses=evidence.get("separator_witnesses",[])
                require(len(witnesses)==2,"missing separator witnesses")
                if all(w.get("status")=="VERIFIED" for w in witnesses):
                    require({w["sheet_sign"] for w in witnesses}=={-1,1},"invalid pitch-sheet separator")
                    positions,_=rotation_product(query.lengths,np.asarray([w["angles"] for w in witnesses]))
                    require(float(np.linalg.norm(positions-query.target,axis=1).max()/query.scale)<=1e-10,
                            "separator witness fails physical FK")
            if evidence["category"]=="OPEN_SWEEP_ONLY":
                require(isinstance(row["replay"],dict),"missing challenge sweep receipt")
                verify_replay_receipt(row["replay"],2,opened=True)
                count[row["replay"]["status"]]+=1
            else:
                require(row["replay"] is None,"unexpected replay attached to a challenge")
            count[evidence["category"]]+=1
        result[name]=dict(count)
    return result


def mutation_checks(data: dict[str,Any], review: Path, manifest: dict[str,Any],
                    evidence: Path) -> dict[str,str]:
    result={}
    prior=read(CONFIG/"01c_reference.json")
    section=data["design"]["sections"][0]
    baseline=prior["sections"][0]
    row=deepcopy(section["points"][0])
    full=next(r for r in section["points"] if r["winding"][3]=="YES")
    tilted=data["design"]["sections"][1]
    open_row=next(r for r in tilted["points"] if r["pitch"]=="OPEN_SWEEP_ONLY")
    incomplete=next(r for r in section["points"] if r["component"][2]=="NO")

    def reject(name: str, value: dict[str,Any], check: Any) -> None:
        # Give the changed payload a valid local digest before exercising the semantic check.
        candidate=evidence/"mutation-candidate.json"
        write(candidate,value)
        digest=sha(candidate)
        require(sha(candidate)==digest,"mutation test fixture hash")
        try:
            check(read(candidate))
        except (ValueError,KeyError,IndexError,TypeError) as error:
            result[name]=f"REJECTED: {error}"
        else:
            result[name]="ACCEPTED_BAD_DATA"
        candidate.unlink()

    reject("missing row",{"sections":[{"elevation":-90,"points":section["points"][:-1]},*data["design"]["sections"][1:]]},
           lambda item:verify_data({**data,"design":{**data["design"],**item}}))
    copy=deepcopy(row)
    copy["weights"]=list(reversed(copy["weights"]))
    reject("reordered geometry",copy,lambda r:verify_grid_row(r,baseline["points"][0],-90))
    copy=deepcopy(row)
    j=copy["labels"].index("FINITE")
    copy["labels"][j]="ARCS"
    reject("FINITE to ARCS",copy,lambda r:verify_grid_row(r,baseline["points"][0],-90))
    for name,original,key,value,index,base in (
        ("false elbow winding",full,"winding","NO",3,baseline),
        ("unsupported component",incomplete,"component","YES",2,baseline),
        ("lost monotonicity",row,"monotone","NO",1,baseline),
        ("lost open sweep",open_row,"sweep","NO",2,prior["sections"][1]),
    ):
        copy=deepcopy(original)
        copy[key][index]=value
        previous=next(r for r in base["points"] if r["weights"]==original["weights"])
        reject(name,copy,lambda r, p=previous, e=base["elevation"]:verify_grid_row(r,p,e))

    cases={case["id"]:case for case in data["cases"]}
    closed=next(p for p in cases["T2"]["paths"] if p["status"]=="VERIFIED" and p["joint"]==2)
    open_path=next((p for p in cases["P-BLOCK"]["paths"] if p["status"]=="VERIFIED" and not p["closed"]),None)
    dwell=next((p for p in cases["A07"]["paths"] if p["status"]=="VERIFIED" and p["dwell"]),None)
    for name,case,path in (("valid alternative","T2",closed),("wrong open endpoint","P-BLOCK",open_path),
                           ("invented close","P-BLOCK",open_path),("missing dwell","A07",dwell),
                           ("stale assembly","T2",closed),("sign-swapped elbow","T2",closed)):
        if path is None:
            result[name]="OPEN: witness unavailable"
            continue
        copy=deepcopy(path)
        if name=="valid alternative":
            for sample in copy["samples"]:
                sample["angles"][0]+=math.tau
            for segment in copy["segments"]:
                segment["angles_start"][0]+=math.tau
                segment["angles_end"][0]+=math.tau
            verify_path_claim(query_from(cases[case]),copy)
            result[name]="ACCEPTED_VALID_WITNESS"
            continue
        if name=="wrong open endpoint":
            copy["endpoint_mismatch_rad"][0]=0.
        elif name=="invented close":
            copy.update(closed=True,winding=[0,1,0,0,0])
        elif name=="missing dwell":
            next(s for s in copy["segments"] if s["dwell"])["dwell"]=False
        elif name=="stale assembly":
            copy["segments"][0]["angles_start"][2]+=1
        else:
            k=len(copy["samples"])//3
            copy["samples"][k]["angles"][2]=-copy["samples"][k]["angles"][2]
        query=query_from(cases[case])
        reject(name,copy,lambda p,q=query:verify_path_claim(q,p))
    copy=deepcopy(row)
    copy["replays"]["q1"]["diagonal_error"]=0.1
    reject("substituted axial diagonal",copy,lambda r:verify_grid_row(r,baseline["points"][0],-90))
    # Rehash a changed viewer, canonical tables intact. The trusted source code still binds the executable.
    with tempfile.TemporaryDirectory(dir=evidence) as tmp:
        directory=Path(tmp)
        for name in manifest["files"]:
            p=directory/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.hardlink_to(review/name)
        old=(directory/"index.html").read_bytes()
        (directory/"index.html").unlink()
        (directory/"index.html").write_bytes(old+b"\n<!-- changed viewer -->\n")
        modified={**manifest,"files":output_hashes(directory)}
        write(directory/"manifest.json",modified)
        (directory/"VIEWER_SHA256SUMS").write_text(ledger(output_hashes(directory)))
        try:
            verify_payload(directory)
        except ValueError as error:
            result["changed viewer code"]=f"REJECTED: {error}"
        else:
            result["changed viewer code"]="ACCEPTED_BAD_DATA"
        try:
            verify_browser(directory,review)
        except ValueError as error:
            result["missing browser receipt"]=f"REJECTED: {error}"
        else:
            result["missing browser receipt"]="ACCEPTED_BAD_DATA"
    return result


def attest(args: argparse.Namespace) -> None:
    args.evidence.mkdir(parents=True,exist_ok=True)
    manifest=verify_payload(args.review)
    repeat=verify_payload(args.repeat)
    require(manifest["canonical_data"]==repeat["canonical_data"],"worker-count canonical mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        extracted=Path(tmp)
        with zipfile.ZipFile(args.review/ARCHIVE) as z:
            require(z.testzip() is None,"offline archive corrupt")
            z.extractall(extracted)
        require(verify_payload(extracted)==manifest,"extracted release differs")
        browser={}
        for name, receipt, payload in (
            ("live",args.live,args.review),("unpacked",args.unpacked,extracted),
        ):
            try:
                checked=verify_browser(receipt,payload)
                browser[name]={"status":"PASS","browser":checked["browser"]}
            except (ValueError,KeyError,FileNotFoundError) as error:
                browser[name]={"status":"OPEN","reason":str(error)}
    data=read(args.review/"data.json")
    semantics=verify_data(data)
    semantics["challenge"]=verify_challenges(args.review/"challenge-ledger.json",manifest["seed"])
    mutation=mutation_checks(data,args.review,manifest,args.evidence)
    require(not any(s=="ACCEPTED_BAD_DATA" for s in mutation.values()),"semantic verifier escaped a mutation")
    source=source_files()
    require(source==manifest["source_files"],"source differs from built release")
    source_zip=args.evidence/"URU_01D_Source.zip"
    if source_zip.exists():
        with zipfile.ZipFile(source_zip) as z:
            require(set(z.namelist())==set(source)|{"01D_SOURCE_SHA256SUMS"},
                    "preserved source inventory changed")
            require(z.read("01D_SOURCE_SHA256SUMS").decode()==ledger(source),"preserved source ledger changed")
            for name,digest in source.items():
                require(hashlib.sha256(z.read(name)).hexdigest()==digest,f"preserved source bytes changed: {name}")
    else:
        source_archive(source_zip,source)
    clean_manifest=verify_payload(args.clean) if args.clean else None
    clean=bool(clean_manifest and clean_manifest["canonical_data"]==manifest["canonical_data"])
    status={"schema":"uru.01d.attestation.v1","browser":browser,"semantics":semantics,
            "mutations":mutation,"worker_parity":True,"clean_source_rebuild":clean,
            "source_archive_sha256":sha(source_zip),"verified_base":manifest["base"],
            "review_manifest_sha256":sha(args.review/"manifest.json")}
    write(args.evidence/"attestation.json",status)
    print(args.evidence/"attestation.json")


def main() -> None:
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("review","repeat","live","unpacked","evidence"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--clean",type=Path)
    attest(p.parse_args())


if __name__=="__main__":
    main()
