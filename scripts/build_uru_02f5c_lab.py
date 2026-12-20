#!/usr/bin/env python3
"""Build and check the dedicated offline Kinematics Lab from verified 02F.5C data."""
from __future__ import annotations

import argparse
from collections import Counter
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import zipfile

from grashof_workspace.pointing_families.uru_02f.request import Profile, digest, encoded

SOURCE = Path(__file__).resolve().parents[1] / "docs/paper/interactive/uru_kinematics_lab"
ASSETS = ("index.html", "sheet.css", "model.js", "draw.js", "sheet.js")
AXES = ("x", "y", "z")
FIELDS = ("finite_5a", "finite_b4", "finite_5b", "finite_disk", "finite_autonomous", "finite", "free",
          "position_direct", "position_implied", "position_effective")
REGISTERED = ("P001", "P046", "P047", "P154", "P155", "P163", "W5-13", "W5-14", "W5-15")
WINDOWS = {f"{arm}-{window}" for arm in REGISTERED for window in ("detail", "overview")} | {"W5-14-lens"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_json(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"duplicate input metadata key {name}")
        result[name] = value
    return result


def json_read(path):
    def invalid(value):
        raise ValueError(f"nonfinite value {value} in {path}")
    return json.loads(path.read_bytes(), object_pairs_hook=unique_json, parse_constant=invalid)


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def script(path, name, assignment):
    path.write_bytes(name.encode() + encoded(assignment).rstrip(b"\n").replace(b"<", b"\\u003c") + b";\n")


def known_profile(row, units="model"):
    signs = row.get("signs", [1] * 5)
    offsets = row.get("offsets", [0] * 5)
    authored = row.get("angle_units", "degrees")
    profile = Profile.create(row["stops"], units=authored, signs=signs, offsets=offsets)
    return {"abc": [str(Fraction(a)) for a in row["abc"]], "stops": row["stops"], "units": units,
            "signs": list(signs), "offsets": list(offsets), "profile_wire": profile.record}


def raw_digest(raw):
    for field in ("sha256", "hash", "proof"):
        if isinstance(raw.get(field), str):
            require(raw[field] == digest({k: v for k, v in raw.items() if k != field}),
                    f"{raw.get('id', raw.get('schema'))}: detached data seal")
            return raw[field]
    raise ValueError("missing semantic data seal")


def seal_for(entry):
    if isinstance(entry, str):
        return {entry}
    require(isinstance(entry, dict), "invalid grid readback entry")
    return {entry.get(k) for k in ("proof", "sha256", "hash", "file_sha256", "digest") if entry.get(k)}


def adapt(source, raw, fixture):
    require(raw["id"] == source.stem and raw["id"] == raw["profile"] + "-" + raw["window"],
            "window identification changed")
    require(raw["order"] == list(AXES) and type(raw["denominator"]) is int and raw["denominator"] > 0,
            f"{source.stem}: invalid coordinates")
    coords = raw["axes"]
    require(set(coords) == set(AXES) and all(
        bool(seq) and all(type(x) is int for x in seq) and sorted(set(seq)) == seq for seq in coords.values()),
        f"{source.stem}: invalid exact axes")
    size = math.prod(map(len, coords.values()))
    f = raw["fields"]
    if fixture:
        fields = {**f, "finite_5b": f["finite"], "position_direct": f["position"],
                  "position_effective": f["position_implied"], "finite_disk": "U"*size, "finite_autonomous": "U"*size}
    else:
        fields = f
    require(all(key in fields and len(fields[key]) == size and set(fields[key]) <= set("YNOU") for key in FIELDS),
            f"{source.stem}: projection must contain complete grade fields")
    require(fields.get("position", fields["position_direct"]) == fields["position_direct"],
            "historical position field is direct only")
    cases = Counter(zip(fields["position_direct"], fields["position_implied"], fields["position_effective"],
                        fields["finite"], fields["free"], strict=True))
    for direct, implied, reach, full, free in cases:
        expected = "Y" if direct == "Y" or implied == "Y" else direct
        require(implied == ("Y" if full == "Y" else "U"), f"{source.stem}: unsupported implication")
        require(not (reach == "N" and full != "N") and reach == expected and not (direct=="N" and implied=="Y"),
                f"{source.stem}: inconsistent position and pointing evidence")
        require(free != "N" or full == "N", f"{source.stem}: reference exclusion lost")
    packet = {"id": raw["id"], "profile": raw["profile"], "window": raw["window"], "units": raw["units"],
              "abc": raw["abc"], "stops": raw["stops"], "order": raw["order"], "axes": coords,
              "denominator": raw["denominator"], "registration": raw.get("grid_id", raw.get("registration")),
              "fields": {key: fields[key] for key in FIELDS}, "proof_refs": raw.get("proof_refs", {}),
              "inspections": raw.get("inspections", {}), "reach_proof_namespace":raw.get("reach_proof_namespace"),
              "reach_proof_view":raw.get("reach_proof_view")}
    require(packet["registration"], f"{source.stem}: missing stable registration ID")
    packet["summary"] = {key: Counter(fields[key]) for key in FIELDS}
    packet["compare"] = Counter(a + b for a, b in zip(fields["position_effective"], fields["finite"], strict=True))
    require(all(str(int(i)) == i and 0 <= int(i) < size for i in packet["proof_refs"]),
            f"{source.stem}: invalid proof reference destination")
    return packet, size


def attributed_inspections(rows, profiles):
    grouped = {name: [] for name in profiles}
    for item in rows:
        actual = item.get("input", item.get("request"))
        if not isinstance(actual, dict) or not {"abc", "p", "stops"} <= actual.keys():
            raise ValueError("exact inspection requires physical inputs")
        calibrated = known_profile(actual)
        for name, profile in profiles.items():
            if calibrated == profile:
                grouped[name].append({**item, "input": {**actual, "units": profile["units"]}})
    return {name: vals for name, vals in grouped.items() if vals}


def load_replay(directory, output):
    """Bind each offline packet to one exact physical identity and source hash."""
    if directory is None:
        return {}, {}
    root=directory.resolve()
    manifest=json_read(root/"manifest.json")
    raw_digest(manifest)
    lookup, assets = {}, {}
    (output/"proofs").mkdir()
    for filename,record in sorted(manifest["shards"].items()):
        require(filename==Path(filename).name and filename.endswith(".json"),"unsupported point replay asset path")
        source=root/filename
        content=json_read(source)
        require(file_hash(source) in seal_for(record),f"{filename}: point replay file hash differs")
        if isinstance(content,list):
            rows=[(row["physical_id"],row) for row in content]
        elif "rows" in content:
            rows=[(row["physical_id"],row) for row in content["rows"]]
        else:
            rows=content.items()
        stem=f"proofs/{source.stem}.js"
        admitted={}
        for ident,row in rows:
            require(ident not in lookup and len(ident)==64,f"{filename}: duplicate or invalid replay identity")
            proof={}
            for method in ("disk","blocker"):
                packet=row.get(method)
                if packet is not None:
                    require(packet["physical_id"]==ident,f"{filename}: proof belongs to a different tip")
                    proof[method]=raw_digest(packet)
            require(proof.get("disk"),f"{filename}: missing disk replay")
            lookup[ident]=(stem,proof)
            admitted[ident]=row
        raw=b"uru5cRegisterProof("+encoded(stem).strip()+b","+encoded(admitted).strip()+b");\n"
        (output/stem).write_bytes(raw.replace(b"<",b"\\u003c"))
        assets[stem]=file_hash(output/stem)
    return lookup, assets


def admit_boundaries(path):
    """Allow continuous labels only for source-reopened scopes and section receipts."""
    from grashof_workspace.pointing_families.uru_02f.request import Request
    from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify_domain as verify_p047
    from grashof_workspace.pointing_families.uru_02f5c import boundary, independent_p155
    from grashof_workspace.pointing_families.uru_02f5d.boundary_checks import certify_section

    data=json_read(path)
    raw_digest(data)
    p047=Request.create((Fraction(2,3),Fraction(4,3),Fraction(1,5)),(0,0,0),
                        stops=boundary.STOPS,units="degrees")
    q=boundary.profile()
    require(data["P047"]["status"]=="VERIFIED" and verify_p047(p047,data["P047"]["proof"]),
            "P047 continuous overlay is missing the matching independent proof")
    for key,scope in (("P155_positive","positive-X"),("P155_strip","negative-X-strip"),
                      ("P155_threshold","negative-X-infimum")):
        require(boundary.verify_domain(q,data[key],scope) and independent_p155.replay_scope(q,scope),
                f"{key}: unsupported or altered continuous scope")
    require(data["radial_extension"]["status"]=="OPEN",
            "continuous numerical fill between proved radii has no matching proof")
    radii={"89/100","9/10","91/100","93/100","19/20"}
    require(len(data["sections"])==len(radii) and {row["radius"] for row in data["sections"]}==radii,
            "incomplete fixed-radius section roster")
    summaries=[]
    for summary in data["sections"]:
        r=Fraction(summary["radius"])
        proof=json_read(path.parent/f"r-{float(r):.2f}.json")
        raw_digest(proof)
        require(summary=={key:value for key,value in proof.items()
                         if key not in {"sha256","inside","outside","partition"}},
                "published fixed-radius row differs from its certificate")
        repaired=certify_section(proof)
        summaries.append({key:value for key,value in repaired.items()
                          if key not in {"sha256","inside","outside","partition"}})
    result={**{k:v for k,v in data.items() if k!="sha256"},"sections":summaries,"source_sections":data["sha256"]}
    return {**result,"sha256":digest(result)}


def build(args):
    projection=args.projection
    manifest=json_read(projection/"manifest.json")
    seal=raw_digest(manifest)
    authority=seal
    sources={p.stem:p for p in (projection/"data").glob("*.json")}
    require(set(sources)==WINDOWS and set(manifest["grids"])==WINDOWS,"incomplete primary window roster")
    if not args.fixture:
        require(args.admission is not None, "production requires an independent grid readback")
        admission=json_read(args.admission)
        raw_digest(admission)
        require(admission.get("gate") in ("PASS","VERIFIED") and admission.get("projection") in (authority, file_hash(projection/"manifest.json")),
                "independent readback did not admit this projection")
        require(set(admission["grids"])==WINDOWS, "independent readback omitted grids")
        require(all((args.reach,args.windows,args.reach_admission)), "independent raw reach admission is required")
        from project_uru_02f5c import read_discovery, read_reach
        reach, reach_dir=read_reach(args.reach,args.windows,args.reach_admission)
        reach_authority=file_hash(args.reach_admission)
        require(manifest.get("reach_admission")==admission.get("reach_admission")==reach_authority
                and manifest.get("reach")==reach["sha256"], "publication differs from independent raw reach admission")
        discovery=read_discovery(args.discovery_admission)
        require(manifest.get("discovery_admission")==admission.get("discovery_admission")==discovery,
                "publication differs from deterministic discovery admission")
    if args.catalogue:
        inherited=json_read(args.catalogue)
        raw_digest(inherited)
    else:
        inherited={}
    profiles={row["id"]:known_profile(row) for row in inherited.get("profiles", [])}
    records={}
    output=args.output
    output.mkdir()
    (output/"data").mkdir()
    lookup, proof_assets=load_replay(args.point_replay,output)
    covered=set()
    for name, source in sorted(sources.items()):
        raw=json_read(source)
        fingerprint=raw_digest(raw)
        require(fingerprint in seal_for(manifest["grids"][name]), f"{name}: grid mismatch from projection")
        if not args.fixture:
            require({fingerprint, file_hash(source)} & seal_for(admission["grids"][name]),
                    f"{name}: grid mismatch from independent admission")
            direct=json_read(reach_dir/"data"/f"{name}.json")
            require(raw["fields"]["position_direct"]==direct["position_direct"]
                    and raw["reach_proof_view"]==direct["sha256"],
                    f"{name}: reach layer differs from independent raw reach admission")
        packet, size=adapt(source,raw,args.fixture)
        for ref in packet["proof_refs"].values():
            ident=ref.get("physical_id")
            if ident not in lookup:
                continue
            asset, proof=lookup[ident]
            require(proof["disk"]==ref["disk"]["proof"], f"{name}: browser disk packet differs from admitted grade")
            blocker=ref.get("blocker")
            if blocker:
                require(proof.get("blocker")==blocker["proof"], f"{name}: browser blocker differs from admitted grade")
            ref["replay"]=asset
            covered.add(ident)
        mechanism=known_profile(packet)
        require(profiles.setdefault(packet["profile"],mechanism)==mechanism, f"{name}: physical identity differs")
        filename=f"data/{name}.js"
        script(output/filename, f'uru5cRegister("{name}",', packet)
        # Close the function call used for disconnected file loads.
        bytes_out=(output/filename).read_bytes()
        (output/filename).write_bytes(bytes_out[:-2]+b");\n")
        records[name]={key:packet[key] for key in ("id","profile","window","axes","order",
                       "denominator","registration","abc","stops","units")}
        records[name].update({"asset":filename,"centers":size,"projection_packet":fingerprint})
    require(covered==lookup.keys(), "point replay includes physical requests outside admitted grids")
    if args.point_replay:
        require(all(ref.get("replay") or not ref.get("disk") for name in sources
                    for ref in json_read(sources[name])["proof_refs"].values()
                    if ref.get("physical_id") not in covered), "missing disk point replay for an admitted grid identity")
    if args.inspections:
        value=json_read(args.inspections)
        incoming=value if isinstance(value,list) else value["rows"]
    else:
        incoming=[]
    previous=inherited.get("stories",[]) if args.inherit_stories or args.fixture else []
    inspections=attributed_inspections([*incoming,*previous],profiles)
    boundary=(json_read(args.boundary) if args.fixture else admit_boundaries(args.boundary)) if args.boundary else {}
    census=inherited.get("boundary",{})
    summary={"traced":census.get("traced"),"cuts":census.get("cuts"),
             "untraced":sum(row["status"]=="MIXED" and not row["cuts"] for row in census.get("cells",[])),
             "registered":manifest.get("registered_R_F",{}), "distinct":manifest.get("position_distinct",{}),
             "pointing_delta":manifest.get("finite_unique_matched_transitions",{})}
    if args.retrospective:
        summary["retrospective"]=json_read(args.retrospective)
    registry={"schema":"uru.02f5c.kinematics-lab.v1","authority":authority,"run":args.run,"fixture":args.fixture,
              "profiles":profiles,"grids":records,"inspections":inspections,"boundary":boundary,"summary":summary,"point_replay":proof_assets}
    script(output/"atlas-data.js","globalThis.uru5cAtlas=",registry)
    for name in ASSETS:
        shutil.copyfile(SOURCE/name,output/name)
    files={path.relative_to(output).as_posix():file_hash(path) for path in sorted(output.rglob("*")) if path.is_file()}
    (output/"manifest.json").write_bytes(encoded({"schema":registry["schema"],"projection":authority,"run":args.run,
                                                "grids":records,"fixture":args.fixture,"point_replay":proof_assets,"files":files}))
    verify(output)
    if args.archive:
        pack(output,args.archive)
    print(f"PASS {len(records)} windows, {sum(v['centers'] for v in records.values())} centers, {len(files)} offline assets")


def verify(root):
    manifest=json_read(root/"manifest.json")
    files=manifest["files"]
    proof_assets=manifest.get("point_replay",{})
    require(all(n.startswith("proofs/") and n.endswith(".js") and files.get(n)==h for n,h in proof_assets.items()),
            "offline point proof asset roster differs")
    required=set(ASSETS)|{"atlas-data.js"}|{f"data/{name}.js" for name in WINDOWS}|proof_assets.keys()
    require(set(files)==required, "offline asset inventory differs")
    require({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}==required|{"manifest.json"},
            "offline assets missing or unexpected")
    for relative,sha in files.items():
        require(file_hash(root/relative)==sha, f"offline asset mismatch: {relative}")
    for relative in ASSETS:
        if relative.endswith((".html",".css")):
            text=(root/relative).read_text()
            require("https://" not in text and "http://" not in text, f"remote dependence in {relative}")
    return manifest


def pack(root, archive):
    with zipfile.ZipFile(archive,"x") as out:
        for f in sorted(root.rglob("*")):
            if f.is_file():
                name=f.relative_to(root).as_posix()
                out.writestr(name,f.read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=5)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    subs=p.add_subparsers(dest="action",required=True)
    for operation in ("build","compare"):
        cmd=subs.add_parser(operation)
        for k in ("projection","output"):
            cmd.add_argument("--"+k,type=Path,required=True)
        for k in ("admission","catalogue","boundary","inspections","archive","retrospective","point-replay","reach","windows","reach-admission","discovery-admission"):
            cmd.add_argument("--"+k,type=Path)
        cmd.add_argument("--run",required=True)
        cmd.add_argument("--fixture",action="store_true")
        cmd.add_argument("--inherit-stories",action="store_true")
    inspect=subs.add_parser("verify")
    inspect.add_argument("output",type=Path)
    args=p.parse_args()
    if args.action=="build":
        build(args)
    elif args.action=="compare":
        original=args.output
        saved=verify(original)
        with TemporaryDirectory(prefix="uru5c-sheet-") as temporary:
            args.output=Path(temporary)/"reconstructed"
            args.archive=None
            build(args)
            rebuilt=verify(args.output)
            require(rebuilt==saved and all(file_hash(original/item)==sha for item,sha in rebuilt["files"].items()),
                    "offline display differs from independently admitted projection")
        print("PASS offline bundle exactly matches the rebuilt admitted projection")
    else:
        manifest=verify(args.output)
        print(f"PASS {len(manifest['files'])} verified offline assets for {manifest['run']}")


if __name__=="__main__":
    main()
