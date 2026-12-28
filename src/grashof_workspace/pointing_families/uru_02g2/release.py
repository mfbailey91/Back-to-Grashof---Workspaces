"""D10 report, clean/resume comparison, and portable evidence archive."""
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
from shutil import copy2
import subprocess
import sys
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from ..uru_02g1.archives import entries, recover
from ..uru_02g1.handoff import open_parent as older_parent
from . import dependencies as dep, records
from .baseline import csv_bytes

BUNDLE = "URU_02G2_Reproducibility.zip"
ATLAS = "URU_02G2_Offline_Atlas.zip"
SOURCE = ("AGENTS.md", "README.md", "pyproject.toml", "configs", "docs", "scripts", "src", "tests")
PARENT_EXTRAS = ("ARCHIVE_SHA256SUMS","verification/clean-vs-resumed.json","verification/portable-replay.json")


def report_axes(upstream, *, reproduced=False):
    table = [
        ("evidence_integrity","PARTIAL","D01","Exact task and exercised substitutions checked. See mutation-family coverage."),
        ("point_closure",upstream["D02"]["science"]["status"],"D02","Two reviewed tips and the separate historical and new cohorts."),
        ("sections","PARTIAL","D03","Analytical results are scoped to independently verified cuts and models."),
        ("surface_fidelity",upstream["D08"]["science"]["status"],"D08","Finite edges and held engineering surfaces."),
        ("continuous_topology",upstream["D07"]["science"]["status"],"D07","Supported and held cases remain in the 108-profile ledger."),
        ("atlas_delivery",upstream["D09"]["science"]["status"],"D09","Actual offline archive, browser and download evidence."),
        ("reproducibility","ACCEPT" if reproduced else "PARTIAL","D10",
         "Independent clean and interrupted runs and fresh portable replay." if reproduced
         else "Independent-run comparison and portable replay are checked after this stage."),
    ]
    return [{"axis":axis,"status":status,"stage":stage,"scope":scope} for axis,status,stage,scope in table]


def reports(context, upstream):
    axes=report_axes(upstream)
    claims=[{"stage":stage,**row} for stage,packet in upstream.items() for row in packet["science"]["claims"]]
    pending=[row for row in claims if row["status"]!="ACCEPT"]
    scopes=[f"| {r['axis']} | {r['status']} | {r['stage']} | {r['scope']} |" for r in axes]
    topology=upstream["D07"]["science"]["work"]
    surface=upstream["D08"]["science"]["work"]
    edge=surface["finite_checker"]
    notes=["# URU 02G.2 review","",
           f"Reviewed starting source: `{dep.BASE}`. Output source fingerprint: `{records.digest(context.code)}`.","",
           "| Scope | Decision | Stage | Check |","| --- | --- | --- | --- |",*scopes,"",
           "The research conclusion remains scoped. Section evidence, point proofs and mesh fidelity are separate.",
           "", "[Offline atlas](../D09/atlas/index.html) · [Research state](RESEARCH_STATE.md) · [Open issues](OPEN_ISSUES.md)",""]
    open_notes=["# Open issues","",f"{len(pending)} scoped stage records remain partial, held, invalid or refuted.",""]
    for row in pending:
        exact=row["request"] or row["physical"] or row["task"]
        open_notes.append(f"- {row['stage']} {row['status']} — {exact}. {row['reason']}. "
                          +", ".join(f"../{row['stage']}/{name}" for name in row["proof"]))
    state=[
        "# 02G.2 research state","",
        "At a fixed tip, every tool direction must have a simultaneous legal pose. Different directions may use different assemblies.",
        "One legal direction establishes positional reach. A strict all-branch exclusion rules out full pointing.","",
        "## Analytical sections","",
        "The positive Narrow wedge clipped by the radial shell predicts the Arm 02, 06 and 10 horizontal sections.",
        "The three adverse tips compare the analytical interval, historical triangulation and both serialized forms of the candidate. "
        "See [signed sections](../D04/signed_sections.csv).",
        "The Typical90 extension and limited-reach features have their own [point and chart evidence](../D05/chart_scope.csv) "
        "and [reach scopes](../D06/reach_meshes.json).","",
        "## Geometry and scope","",
        f"The independent reader evaluated {surface['rows_per_format']} registered edges per format. "
        f"The finite checker returned JS={edge['JS']} and OBJ={edge['OBJ']}, where 1 means a held finite scope.",
        "The 160 rows in [coverage.csv](../D08/coverage.csv) retain the four separate workspace tasks. "
        "A held geometry is diagnostic and has no released solid.","",
        "## Shoulder and wrist limits","",
        f"Stage D07 verification counts: `{json.dumps(topology,sort_keys=True)}`.",
        "Opening a shoulder or wrist can join material components. A wrist radial threshold can move a boundary "
        "without changing the component count. The full-shoulder Arm 06 study contains both the outward control and the independent blocked heading.",
        "A falsifiable next experiment is to enclose all paired wrist/shoulder event incidences in the first held Arm 02 radial cell, "
        "including its overlap with the yaw cap, then compare that clipped boundary to strict direction certificates.","",
        "## Repeated computation","",
        "Prepared constants and event brackets are reusable only for the exact physical profile and work policy. "
        "Read the matched-coverage timing record for the direct, prepared, hybrid and independent reference routes. "
        "Direct remains the default.",""]
    replay="""# Local replay

Use the project's Python environment with assertions enabled. Set KIT to the verified extracted
02G.2 kit, PARENT to the reviewed 02G.1 run, and OUT and OTHER to separate result directories.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/uru_02g2.py --kit "$KIT" --parent "$PARENT" --output "$OUT" --run-id "$(basename "$OUT")" --workers 4 --stage all --dry-run
python scripts/uru_02g2.py --kit "$KIT" --parent "$PARENT" --output "$OUT" --run-id "$(basename "$OUT")" --workers 4 --stage all --resume
python scripts/verify_uru_02g2.py --kit "$KIT" --parent "$PARENT" --output "$OUT" --compare "$OTHER" --pack
(cd "$OUT" && shasum -a 256 -c ARCHIVE_SHA256SUMS)
python scripts/verify_uru_02g2.py --portable "$OUT/URU_02G2_Reproducibility.zip"
```

Set NODE_PATH and PA_POINTING_CHROME for local Playwright and Chrome.
For an interruption set URU02G2_INTERRUPT to D00:before-install, D01:after-install or D04:mid-patch.
Use a new output name for a deliberate clean repeat. Inspect the attempt journals before resume.
"""
    return {
        "acceptance.csv":csv_bytes(axes,["axis","status","stage","scope"]),
        "REVIEW.md":("\n".join(notes)+"\n").encode(),
        "OPEN_ISSUES.md":("\n".join(open_notes)+"\n").encode(),
        "RESEARCH_STATE.md":("\n".join(state)+"\n").encode(),
        "REPRODUCE.md":replay.encode(),
        "claims.json":records.encoded(claims),
        "canonical_manifest.json":records.encoded(records.sealed({"schema":"uru.02g2.handoff.v1",
            "inputs":context.authority,"source":records.digest(context.code),
            "stages":{key:packet["science_sha256"] for key,packet in upstream.items()}})),
    }


def suite(source):
    tests=sorted(p.relative_to(source).as_posix() for p in (source/"tests").glob("test_uru_02g2*.py"))
    if not tests:
        raise ValueError("missing successor suite")
    return [sys.executable,"-m","pytest","-p","no:cacheprovider","-o","addopts=","-q",*tests]


def test_data(directory,context):
    doc=ET.parse(records.member(directory,"tests.xml"))
    rows=list(doc.iter("testcase"))
    ids=sorted((r.get("classname"),r.get("name")) for r in rows)
    environment={**os.environ,"PYTHONPATH":str(context.source/"src")+os.pathsep+str(context.source/"scripts"),
                 "PYTHONDONTWRITEBYTECODE":"1"}
    collected=subprocess.check_output([*suite(context.source),"--collect-only"],cwd=context.source,
                                      env=environment,text=True)
    expected=[]
    for row in collected.splitlines():
        if row.startswith("tests/") and "::" in row:
            name,*qual=row.split("::")
            expected.append((".".join([name[:-3].replace("/","."),*qual[:-1]]),qual[-1]))
    if ids!=sorted(expected) or len(ids)!=len(set(ids)):
        raise ValueError("successor test identity inventory mismatch")
    incidents={tag:sum(r.find(tag) is not None for r in rows) for tag in ("failure","error","skipped")}
    return {"collected":len(rows),"passed":len(rows)-sum(incidents.values()),**incidents,
            "roster_sha256":records.digest(ids)}


MUTATION_TESTS={
    1:("changed_parent_file_even_with_old_grade",), 3:("stale_targets_rejected_in_both_orders",),
    4:("stale_targets_rejected_in_both_orders",), 5:("all_six_stops_and_purpose",),
    6:("numerical_chart_mutation",), 7:("duplicate_disk_rejected",),
    8:("archived_asymmetric_zero_work_open",), 9:("m09_semantic_rejection",),
    10:("disk_exhaustion_and_work_are_replayed",), 11:("same_packet_agreement",),
    12:("m12_timing_cannot_drop_preparation",), 13:("m13_omitting_a_verified_shoulder_attempt",),
    14:("zero_width_contact_and_coincident_plane", "tangent_vertex_has_zero_volume"),
    15:("reversal_and_off_midpoint_thin_intervals",), 16:("narrow_adaptive_enclosure_keeps_unproved_inclusions",),
    17:("arm06_correction_is_required",), 18:("positive_signed_intervals_exist",),
    19:("typical_scope_rejects_a_changed_shoulder",), 23:("m23_reversing_an_oriented_shell",),
    24:("exact_crossings_in_thin_off_midpoint_interval",), 25:("m25_two_disks_do_not_prove_topology",),
    26:("m26_shoulders_must_cover",), 27:("m27_outward_ray_is_insufficient",), 28:("m28_local_guards",),
    29:("m29_missing_registered_edge",), 30:("m30_equal_volume_shift",), 32:("m32_watertight_surfaces",),
    34:("browser_receipt_fails_each_resealed_delivery_substitution[M34]",),
    35:("browser_receipt_fails_each_resealed_delivery_substitution[M35",),
    37:("m37_reach_is_aggregated",), 41:("m41_resealed_outer_archive",),
    42:("new_policy_invalidates_checked_record","two_install_faults_keep_checked_identity"),
    43:("m43_reusing_one_output",),44:("m44_scientific_report_keeps_exact_held_profile",),
}
BROWSER_MUTATIONS={36:("missing layer export status",),38:("exact coordinate reentry","negative elbow export"),
                   39:("centered material cut","tangent point"),40:("analytical comparison","unknown tip")}


def mutation_data(directory,context,upstream):
    xml=ET.parse(records.member(directory,"tests.xml"))
    ran={row.get("name"):not any(row.find(tag) is not None for tag in ("failure","error","skipped"))
         for row in xml.iter("testcase")}
    with (context.kit/"contracts/mutations.csv").open(newline="") as stream:
        grid=list(csv.DictReader(stream))
    browser=records.read(context.output/"stages/D09/browser.json")
    checks=set(browser.get("checked",[]))
    outcomes=[]
    for item in grid:
        number=int(item["id"][1:])
        selected=[name for name in ran if any(part in name for part in MUTATION_TESTS.get(number,()))]
        browser_names=BROWSER_MUTATIONS.get(number,())
        if selected:
            outcome="EXERCISED" if all(ran[name] for name in selected) else "UNAVAILABLE_OR_FAILED"
            evidence=" ".join(sorted(selected))
        elif browser_names:
            outcome="EXERCISED" if set(browser_names)<=checks else "UNAVAILABLE_OR_FAILED"
            evidence="D09 " + " / ".join(browser_names)
        else:
            outcome="UNEXECUTED_VARIANT"
            evidence=""
        outcomes.append({**item,"status":outcome,"evidence":evidence})
    if [row["id"] for row in outcomes]!=[f"M{i:02d}" for i in range(1,45)]:
        raise ValueError("mutation family roster differs")
    return csv_bytes(outcomes,list(outcomes[0])),dict(Counter(row["status"] for row in outcomes))


def produce(directory,context,upstream):
    for name,data in reports(context,upstream).items():
        (directory/name).write_bytes(data)
    environment={**os.environ,"PYTHONPATH":str(context.source/"src")+os.pathsep+str(context.source/"scripts"),
                 "PYTHONDONTWRITEBYTECODE":"1","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1",
                 "URU02G2_TEST_RUN":str(context.output),"URU02G2_TEST_KIT":str(context.kit)}
    run=subprocess.run([*suite(context.source),"--junitxml",str(directory/"tests.xml")],
                 cwd=context.source,env=environment,capture_output=True,text=True)
    (directory/"tests.log").write_text(run.stdout+run.stderr)
    records.write(directory/"tests.json",test_data(directory,context))
    table,_=mutation_data(directory,context,upstream)
    (directory/"mutations.csv").write_bytes(table)


def read_stage(directory,context,upstream):
    for name,data in reports(context,upstream).items():
        if records.member(directory,name).read_bytes()!=data:
            raise ValueError("published report loses an upstream claim or roster")
    stats=test_data(directory,context)
    if records.read(directory/"tests.json")!=stats:
        raise ValueError("detached regression counts")
    mutation_wire,mutation_counts=mutation_data(directory,context,upstream)
    if records.member(directory,"mutations.csv").read_bytes()!=mutation_wire:
        raise ValueError("mutation coverage differs from observed test and browser evidence")
    passes=stats["collected"]==stats["passed"]
    return records.result("D10",[
        records.claim("release-report","ACCEPT","all upstream claims and seven axes projected",
            proof=("acceptance.csv","claims.json","canonical_manifest.json")),
        records.claim("successor-test-roster","ACCEPT" if passes else "PARTIAL","collected and executed test identity",
            proof=("tests.json","tests.xml")),
        records.claim("mutation-coverage","PARTIAL","exercised and outstanding mutation variants retained",
            proof=("mutations.csv",),detail=mutation_counts),
        records.claim("research-release","PARTIAL","holds preserved across point, mesh and topology scopes",
            proof=("OPEN_ISSUES.md","RESEARCH_STATE.md")),
    ],{"tests":stats,"mutation_coverage":mutation_counts,"upstream_stages":len(upstream)})


def compare(clean, resumed, clean_result, resumed_result):
    if (clean.resolve()==resumed.resolve() or clean.samefile(resumed)):
        raise ValueError("a clean run cannot also be the interrupted replay")
    if set(clean_result)!=set(dep.DAG) or set(resumed_result)!=set(dep.DAG):
        raise ValueError("stage roster incomplete for independent comparison")
    if any(records.encoded(packet.get("provenance",{}))==records.encoded(resumed_result[key].get("provenance",{}))
           for key,packet in clean_result.items()):
        raise ValueError("reused stage provenance cannot establish independent generation")
    missing=[]
    stages={}
    for key in dep.DAG:
        a,b=clean_result[key],resumed_result[key]
        equal=a["science_sha256"]==b["science_sha256"]
        if not equal:
            missing.append(key)
        stages[key]={"equal":equal,"clean":a["science_sha256"],"resumed":b["science_sha256"]}
    journals={}
    for p in (resumed/"attempts").rglob("*"):
        if p.name in {"failure.json","interruption.json"}:
            item=records.read(p)
            journals[p.relative_to(resumed).as_posix()]=item
    return {"status":"ACCEPT" if not missing and journals else "PARTIAL",
            "stages":stages,"unequal":missing,"journals":journals,
            "excluded":["run paths","elapsed measurements","ZIP metadata","screenshot pixels"]}


def pack(context, checked, comparison):
    destination=context.output/BUNDLE
    if destination.exists() or set(checked)!=set(dep.DAG):
        raise ValueError("archive exists or complete run custody is missing")
    if dep.git(context.source,"status","--porcelain","--",*SOURCE):
        raise ValueError("commit successor source before packing")
    source_id=dep.git(context.source,"rev-parse","HEAD")
    tracked=dep.git(context.source,"ls-files","--",*SOURCE).splitlines()
    if not set(context.code)<=set(tracked):
        raise ValueError("computational source snapshot includes untracked files")
    files={f"source/{name}":records.member(context.source,name) for name in tracked}
    files.update({f"kit/{name}":context.kit/name for name in records.inventory(context.kit)})
    for stage in dep.DAG:
        root=context.output/"stages"/stage
        files.update({f"run/stages/{stage}/{name}":root/name for name in records.inventory(root)})
    files["parent/"+dep.ARCHIVE]=context.parent/dep.ARCHIVE
    files.update({f"parent-supplement/{name}":context.parent/name for name in PARENT_EXTRAS})
    verification=context.output/"verification"
    if verification.is_dir():
        files.update({f"verification/{name}":verification/name for name in records.inventory(verification)
                      if name not in {"portable-replay.json"}})
    manifest=records.sealed({"schema":"uru.02g2.portable.v1","source":{
        "baseline":dep.BASE,"commit":source_id,"files":context.code},
        "stages":{key:r["science_sha256"] for key,r in checked.items()},
        "nested":sorted(name for name in files if name.endswith(".zip")),
        "files":{name:records.sha(p) for name,p in files.items()},"comparison":comparison})
    path=destination.with_suffix(".building.zip")
    with ZipFile(path,"x",compression=ZIP_DEFLATED,compresslevel=1) as z:
        for name,p in sorted(files.items()):
            z.write(p,name,compress_type=ZIP_STORED if name.endswith(".zip") else None)
        z.writestr("manifest.json",records.encoded(manifest))
    path.rename(destination)
    (context.output/"ARCHIVE_SHA256SUMS").write_text(
        f"{records.sha(destination)}  {destination.name}\n{records.sha(context.output/'stages/D09'/ATLAS)}  stages/D09/{ATLAS}\n")
    return destination


def verify_archive(path,destination):
    with ZipFile(path) as z:
        names=set(entries(z))
        manifest=records.unseal(json.loads(z.read("manifest.json")))
        if manifest["schema"]!="uru.02g2.portable.v1" or names!=set(manifest["files"])|{"manifest.json"}:
            raise ValueError("portable member inventory differs")
        mandatory={"parent/"+dep.ARCHIVE, "run/stages/D09/"+ATLAS}
        nested={name for name in names if name.endswith(".zip")}
        if nested!=set(manifest["nested"]) or not mandatory<=nested:
            raise ValueError("portable nested dependency missing")
        for name,value in manifest["files"].items():
            with z.open(name) as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=value:
                    raise ValueError(f"portable member checksum differs: {name}")
        recover(z,destination)
    return manifest


def restore_parent(root):
    from ..uru_02g1.handoff import verify_archive as open_old_archive

    old=root/"parent"/dep.ARCHIVE
    pin=records.read(root/"kit/contracts/baseline.json")
    if records.sha(old)!=pin["archive_sha256"]:
        raise ValueError("wrong nested parent archive")
    old_root=root/"previous"
    open_old_archive(old,old_root)
    older=older_parent(old_root)
    parent=old_root/"run"
    # The old package contains the original stage evidence. Its detached
    # checksum and replay receipt were produced after that package was built.
    for name in PARENT_EXTRAS:
        path=parent/name
        path.parent.mkdir(parents=True,exist_ok=True)
        artifact=records.member(root/"parent-supplement",name)
        if path.exists() and records.sha(path)!=records.sha(artifact):
            raise ValueError("conflicting historical supplement")
        if not path.exists():
            copy2(artifact,path)
    os.link(old,parent/dep.ARCHIVE)
    return parent, older
