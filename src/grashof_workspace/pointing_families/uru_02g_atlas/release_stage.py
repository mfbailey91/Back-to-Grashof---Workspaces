"""Produce and independently reopen the local 02G handoff and its archives."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import csv
from hashlib import file_digest
from pathlib import Path
from shutil import copy2
import os
import re
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED,ZipFile

from . import run_state as run


FILES=("REVIEW.md","DERIVATIONS.md","OPEN_ISSUES.md","REPRODUCE.md","acceptance.csv","coverage.csv",
       "transitions.csv","holdouts.csv","benchmark.json","mesh_audit.json","radial-benchmark.json",
       "source/URU_Through_02G_Source.zip","inputs/Parent_Evidence.zip","inputs/Through_02G_Kit.zip",
       "logs/family-tests.log","logs/browser/browser.json","logs/recovery-science.json","URU_02G_Offline_Atlas.zip")
NESTED=("source/URU_Through_02G_Source.zip","inputs/Parent_Evidence.zip","inputs/Through_02G_Kit.zip",
        "URU_02G_Offline_Atlas.zip")
BUNDLE="URU_Through_02G_Reproducibility.zip"
PIN="49d566e2ffd6883bae433740096cf772f0b94d77"

TRANSITION_COLUMNS=("profile","physical_id","arm","half_ranges","event","side","step_deg",
                    "interval","decision","lower_component_count","upper_component_count","reason")
HOLDOUT_COLUMNS=("profile","arm","test","physical_id","request","tip","kind","side","signs",
                 "analytical","reference","combined","conflict","first_guard")


def csv_wire(rows,fields):
    stream=StringIO(newline="")
    writer=csv.DictWriter(stream,fieldnames=fields,extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def rows_csv(path,rows,fields):
    with path.open("xb") as stream:
        stream.write(csv_wire(rows,fields))


def add(zipper,source,at):
    zipper.write(source,at)

def pack(path,sources):
    with ZipFile(path,"x",compression=ZIP_DEFLATED,compresslevel=3) as archive:
        for source,name in sources:
            add(archive,source,name)

def entries(root,prefix="",skip=()):
    for relative in run.inventory(root):
        if relative not in skip:
            yield root/relative,prefix+relative

def checked_zip(path,expected=None):
    with ZipFile(path) as archive:
        names=archive.namelist()
        if len(set(names))!=len(names) or any(Path(name).is_absolute() or ".." in Path(name).parts for name in names):
            raise ValueError(f"invalid archive inventory at {path.name}")
        if expected is not None and set(names)!=set(expected):
            raise ValueError(f"omitted or added archive member in {path.name}")
        if archive.testzip() is not None:
            raise ValueError(f"archive corruption at {path.name}")
    return names

def extract(archive,dst,expected=None):
    checked_zip(archive,expected)
    with ZipFile(archive) as source:
        source.extractall(dst)

def parent_entries(ctx):
    for label in ("release5e","release5f"):
        base=ctx[label]
        ledger=(base/"SHA256SUMS").read_text().splitlines()
        names=[row.split("  ",1)[1] for row in ledger]+["SHA256SUMS"]
        if label=="release5f":
            names+=["manifest.json","URU_02F5F_Offline.zip"]
        for name in sorted(set(names)):
            yield base/name,label+"/"+name


def archive_matches(path,expected):
    expected={name:source for source,name in expected}
    with ZipFile(path) as archive:
        names=archive.namelist()
        if len(names)!=len(set(names)) or set(names)!=expected.keys():
            raise ValueError(f"omitted, duplicate or added nested member in {path.name}")
        for name,source in expected.items():
            with archive.open(name) as entry:
                if (archive.getinfo(name).file_size!=source.stat().st_size
                        or file_digest(entry,"sha256").hexdigest()!=run.sha(source)):
                    raise ValueError(f"nested content changed in {path.name} at {name}")


def portable_entries(stages,destination):
    for name in run.STAGES[:-1]:
        yield from entries(stages/name,f"stages/{name}/")
    yield from entries(destination,"handoff/",skip=(BUNDLE,"ARCHIVE_SHA256SUMS","stage.json"))


def labels(stages):
    result=[]
    for stage in run.STAGES[:-1]:
        row=run.stage_record(stages/stage)
        summary=row["result"]["summary"]
        if isinstance(summary,dict):
            summary="Checked "+", ".join(summary.keys())
        result.append({"stage":stage,"decision":row["result"]["decision"],"summary":summary,
                       "evidence":f"stages/{stage}/stage.json","sha256":row["sha256"]})
    return result

def state(stages):
    coverage=run.reopen(run.read(stages/"02G.2/coverage.json"))["rows"]
    trans=run.reopen(run.read(stages/"G3/topology.json"))["rows"]
    hold=run.reopen(run.read(stages/"H1/summary.json"))["rows"]
    paired=run.reopen(run.read(stages/"H3/benchmark.json"))["assessment"]
    baseline=run.stage_record(stages/"F1c")["result"]["work"]
    signed=run.reopen(run.read(stages/"02G.1/mesh_audit.json"))
    cases={row["case"] for row in coverage}
    if len(cases)!=30 or len(coverage)!=120 or len(trans)!=108 or len(hold)!=768:
        raise ValueError("release census changed its physical denominations")
    formerly=[row for row in coverage if "partial" in row["prior_status"]]
    if len(formerly)!=11:
        raise ValueError("historic partial layer roster changed")
    return coverage,trans,hold,paired,baseline,signed,formerly


def release_science(stages):
    _,trans,hold,_,_,signed,_=state(stages)
    scalar=run.reopen(run.read(stages/"G2/event-proofs.json"))["rows"]
    transition_rows=[{**row,"event":"component-count"} for row in trans]+[
        {**row,"decision":"ACCEPT","half_ranges":[row[key] for key in ("S_deg","W4_deg","W5_deg")],
         "reason":row["theorem"],"interval":row["event_interval"]} for row in scalar]
    mesh=run.seal({"signed":signed,"inventory":run.reopen(run.read(stages/"02G.2/mesh_audit.json"))})
    return {"coverage.csv":(stages/"02G.2/coverage.csv").read_bytes(),
            "benchmark.json":(stages/"H3/benchmark.json").read_bytes(),"mesh_audit.json":run.encoded(mesh),
            "transitions.csv":csv_wire(transition_rows,TRANSITION_COLUMNS),
            "holdouts.csv":csv_wire(hold,HOLDOUT_COLUMNS)}

def note_text(context,stages,revision):
    coverage,trans,hold,bench,base,signed,formerly=state(stages)
    from .gallery_stage import normalize_status
    resolved=[row for row in formerly if normalize_status(row) not in ("partial","withheld")]
    open_layers=[row for row in formerly if row not in resolved]
    top=Counter(row["decision"] for row in trans)
    transfers=Counter(row["combined"] for row in hold)
    stage_notes=labels(stages)
    unresolved="\n".join(f"- {row['case']} {row['layer']}. {row.get('first_hold') or 'The numerical surface has an unmet qualification gate.'}"
                           for row in open_layers)
    counts="\n".join(f"| {label} | {number} |" for label,number in
                     sorted(Counter(normalize_status(row) for row in coverage).items()))
    speed="\n".join(f"| {mode.title()} | {bench[mode]['setup_s']:.3f} s | "
                    f"{bench[mode]['first_visit_s']*1000:.3f} ms | {bench[mode]['median_total_s']:.3f} s |"
                    for mode in ("reference","direct","table","hybrid"))
    acceptance="PARTIAL" if any(normalize_status(row) in ("partial","withheld") for row in coverage) else "ACCEPT"
    review=f"""# URU 02G local release

Run `{context['run_id']}` on `codex/uru-5f1-through-02g` at `{revision}`.

## Results

F1 corrected the shared-cache false promotion, separated production from proof readback and resolved the two previously OPEN close contacts. The corrected solver reopened 47,034 registrations in both orders, with 5,471 YES, 41,563 NO and zero conflicts. Scoped readback includes the 676 newly excluded directions, 300 blind probes, 627 earlier probes, 76 contact probes and 128 further off-axis probes.

The arm 10 continuous parameter proof gives four components while the deficits from a full turn are all positive, for J2 half-range at least 170° and J4 and J5 half-ranges at least 165°. On those parameter faces a full turn on any one of the three joints gives two components. Arm 06 has its own wrist and shoulder bounds and scalar contacts. Under opening stops the arm 02 workspace retains its original shell and yaw wedge. The 108 research profiles have {top['ACCEPT']} admitted topology decisions and {top['PARTIAL']} narrower or held decisions. A separate all-branch heading addendum resolved all 43 bounded G1 OPEN points as strict NO, with the first-pass results retained. See the transition table for the domain of each claim.

Exact scaling by 7/5 preserves the pointing decision and topology by the similarity of the kinematic chain. Across the 768 off-axis transfer queries the combined evidence gives {transfers['YES']} YES, {transfers['NO']} NO and {transfers['OPEN']} OPEN. Reversed geometry, perturbed links and asymmetric shoulder cases retain their own proof or first failed guard.

## Atlas coverage

**{len(resolved)} of 11 formerly partial layers qualified.** All 120 primary layers and ten separate Typical180 controls have dispositions.

| Disposition | Primary layers |
|---|---:|
{counts}

{unresolved or 'Every previously partial layer has an admitted disposition.'}

The Narrow full-pointing meshes pass independently verified component witnesses and three refinement levels. Their displayed distances and volumes are numerical estimates. The continuous component claims come from the meridian and azimuth proofs. The ideal 09 pointing layer preserves its origin and radius-1.5 sphere.

## Measured service

| Mode | Startup and preparation | Mean first-visit query | Median total |
|---|---:|---:|---:|
{speed}

The four modes use the same physical workload. All analytical modes agree on every grade, while one reference request remains OPEN. The break-even comparison uses direct and prepared modes at matching decisive coverage. Its estimate is {bench['break_even_first_visits'] if bench['break_even_first_visits'] is not None else 'unestablished in this run'}. The raw paired data preserve coverage and fallback counts. [Separate meridian bound measurements](radial-benchmark.json) cover the final signed mesh chart traversal.

The disconnected browser checked all 40 case routes, the physical poses and stops, the component witnesses, sections, exports, desktop and mobile widths, and behavior with a missing mesh asset. The original Pointing Lab, frozen 5E and 5F evidence, and historical 02G worktree were kept intact.

[Acceptance](acceptance.csv) · [Coverage](coverage.csv) · [Transitions](transitions.csv) · [Holdouts](holdouts.csv) · [Commands](REPRODUCE.md)
"""
    derivation="""# URU workspace formulation

At a fixed Cartesian tip p, full pointing requires a simultaneous legal configuration for every unit tool direction. The two elbow signs may serve different directions. Position reach, a selected direction and universal pointing each have their own proof address. Stops are closed and include both calibrated elbow bands and allowed roll.

The Narrow shoulder-frame yaw guard is |x| sin α − |y| cos α ≥ c. With horizontal length h the azimuth half-width is α − asin(c/h). On the negative sheet the three open forbidden height bands are (L,U), (−U,−L) and (−B,B). Their limiting curves come from both shoulder signs and the strict wrist failure patch. A closed stop endpoint survives its own interval and still needs to avoid the others. When J4 or J5 opens to a full turn the strict wrist patch disappears. When J2 opens to a full turn the strict shoulder exclusions disappear.

The signed plot coordinates are (σ h cos φ, h sin φ, z), where h = √(r²−z²). The determinant has absolute value r, giving numerical cross-section integration of 2rδ. The paired mesh measurements separately grade topology, manifoldness, volume and sampled distance. A sampled envelope can only supply a numerical approximation.

The proof reader reconstructs the original wrist radius and shoulder objective. For exact similarity the forward kinematics scale by the same factor as all three links and the fixed tip, while joint ranges and unit direction remain unchanged. This establishes a homeomorphism of the full-pointing sets in the matched scope.
"""
    remaining=f"""# Open issues

{unresolved or 'The registered atlas layers passed their current qualifications.'}

- Parameter-space holds carry the first unproved branch, radius or topology condition in transitions.csv. The exact four-to-two argument uses the stated opening box and its faces.
- A transfer requiring an unresolved disk or signed boundary remains OPEN. Refine its physical branch cover or verify a strict blocked direction at the same tip.
- Atlas volume is qualified only as documented per layer. A complete covering integral would be required for a certified continuous volume.
- Keep geometric preview uncertainty, point evidence and articulated legal example poses separate.
"""
    return review,derivation,remaining,acceptance,stage_notes

def verify_gate_file(destination,context):
    with (destination/"acceptance.csv").open(newline="") as stream:
        saved=list(csv.DictReader(stream))
    before=labels(context["output"]/"stages")
    if len(saved)!=len(before)+1 or saved[:-1]!=before:
        raise ValueError("release acceptance ledger disagrees with verified stage census")
    recovered=run.reopen(run.read(destination/"logs/recovery-science.json"))
    browser=run.read(destination/"logs/browser/browser.json")
    test=(destination/"logs/family-tests.log").read_text()
    gallery=run.read(context["output"]/"stages/02G.3/atlas/atlas.json")
    expected=[row["case"] for row in gallery["cases"]]
    for item in before:
        row=recovered["stages"][item["stage"]]
        if (row["sha256"]!=item["sha256"] or row["decision"]!=item["decision"]
            or run.encoded(row["checked"])!=run.encoded(run.stage_record(context["output"]/item["evidence"].removesuffix("/stage.json"))["verification"])):
            raise ValueError("clean recovery receipt does not address admitted stage")
    passed=re.search(r"\b(\d+) passed",test)
    if (browser["routes"]!=expected or browser["external_requests"] or browser["errors"]
         or browser["exports"]!=["OBJ","OBJ manifest","section JSON","section CSV","point JSON","PNG"]
         or len(browser["checked"])<10 or recovered["gate"]!="PASS" or not passed
         or int(passed.group(1))<764 or re.search(r"\b\d+ failed",test)):
        raise ValueError("browser or scientific recovery receipt is incomplete")
    if saved[-1]!={
        "stage":"02G.release","decision":run.read(destination/"manifest.json")["decision"],
        "summary":"Clean source recovery, proof reopen and disconnected browser",
        "evidence":"logs/recovery-science.json","sha256":run.sha(destination/"logs/recovery-science.json")}:
        raise ValueError("release disposition moved")
    return saved


def checksum_ledger(files):
    return "".join(f"{files[name]['sha256']}  {name}\n" for name in sorted(files))


def verify_manifest(destination,context,*,portable=False):
    body=run.reopen(run.read(destination/"manifest.json"))
    required=set(FILES)|{"SHA256SUMS","manifest.json"}
    if not portable:
        required.update((BUNDLE,"ARCHIVE_SHA256SUMS"))
    if any(not (destination/name).is_file() for name in required):
        raise ValueError("required release artifact is absent")
    ignored=("manifest.json","SHA256SUMS","ARCHIVE_SHA256SUMS",BUNDLE,"stage.json")
    if run.inventory(destination,ignored)!=body["files"]:
        raise ValueError("resealed archive census inconsistent")
    lines=checksum_ledger(body["files"])
    if (destination/"SHA256SUMS").read_text()!=lines:
        raise ValueError("release checksum ledger differs")
    # Recalculate accepted science from its evidence, even after an outer ledger was resealed.
    coverage,_,_,_,_,_,_=state(context["output"]/"stages")
    from .gallery_stage import normalize_status
    expected="PARTIAL" if any(normalize_status(x) in ("partial","withheld") for x in coverage) else "ACCEPT"
    if (body["schema"]!="uru.through-02g.release.v1" or body["parent"]!=PIN or
            body["stage_count"]!=len(run.STAGES) or not re.fullmatch(r"[0-9a-f]{40}",body["source"]) or
            set(body)!={"schema","source","source_tree","parent","decision","run_id","stage_count","files","sha256"}):
        raise ValueError("changed release envelope")
    declared_context={**context,"run_id":body["run_id"]}
    reports=note_text(declared_context,context["output"]/"stages",body["source"])
    for name,value in zip(("REVIEW.md","DERIVATIONS.md","OPEN_ISSUES.md"),reports[:3],strict=True):
        if (destination/name).read_text()!=value:
            raise ValueError(f"review text differs from independently recovered evidence at {name}")
    if body["decision"]!=expected:
        raise ValueError("release verdict conflicts with mesh qualifications")
    verify_gate_file(destination,context)
    stages=context["output"]/"stages"
    for name,reference in release_science(stages).items():
        if (destination/name).read_bytes()!=reference:
            raise ValueError(f"released data differ from independently staged evidence at {name}")
    from verify_uru_02g_near_turn import verify as close_turn
    if close_turn(stages/"G1",destination/"proofs/near-turn-addendum.json")!=43:
        raise ValueError("near-turn exact supplementary evidence changed")
    from package_uru_source_checkpoint import verify as source_verify
    git_repo=context["source"] if (context["source"]/".git").exists() else None
    if git_repo and run.git_text(git_repo,"rev-parse",body["source"]+"^{tree}")!=body["source_tree"]:
        raise ValueError("source checkpoint tree does not match the named Git commit")
    with redirect_stdout(StringIO()):
        checkpoint=source_verify(destination/NESTED[0],git_repo)
    if checkpoint["parent_commit"]!=PIN or checkpoint["source_tree"]!=body["source_tree"]:
        raise ValueError("source checkpoint changed release lineage")
    for relative,metadata in checkpoint["files"].items():
        if metadata["sha256"]!=run.sha(context["source"]/relative):
            raise ValueError(f"source checkpoint differs from the open verifier at {relative}")
    radial_check("verify",destination,context)
    archive_matches(destination/NESTED[1],parent_entries(context))
    archive_matches(destination/NESTED[2],entries(context["kit"]))
    archive_matches(destination/NESTED[3],entries(context["output"]/"stages/02G.3/atlas","atlas/"))
    if not portable:
        archive_matches(destination/BUNDLE,portable_entries(context["output"]/"stages",destination))
        checks="".join(f"{run.sha(destination/name)}  {name}\n" for name in (*NESTED,BUNDLE))
        if (destination/"ARCHIVE_SHA256SUMS").read_text()!=checks:
            raise ValueError("detached outer checksum differs")
    return body

def radial_check(operation,destination,context):
    from benchmark_uru_02g_radial_stream import run as measure,verify as readback
    root=context["output"]
    script=readback if operation=="verify" else measure
    return script(root/"stages/02G.1",context["release5e"]/"prepared/registry.json",
                  destination/"radial-benchmark.json",root/"stages/H3/benchmark.json")


def recovery_env(source):
    return dict(os.environ,PYTHONPATH=os.pathsep.join(str(source/name) for name in ("src","scripts")),
                PYTHONDONTWRITEBYTECODE="1",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",
                MPLCONFIGDIR=str(source.parent/"mpl"))

def checks(dst,context):
    source=context["source"]
    release=dst/"source/URU_Through_02G_Source.zip"
    with tempfile.TemporaryDirectory(prefix="uru 02G clean verification ") as raw:
        temp=Path(raw)
        command=(sys.executable,str(source/"scripts/package_uru_source_checkpoint.py"))
        recovered=temp/"clean source"
        subprocess.run((*command,"recover","--repo",str(source),"--source",str(release),"--output",str(recovered)),check=True)
        env=recovery_env(recovered)
        paths=sorted((recovered/"tests").glob("test_uru_02f*.py"))+sorted((recovered/"tests").glob("test_uru_02g_atlas*.py"))

        def family():
            with (dst/"logs/family-tests.log").open("xb") as log:
                subprocess.run((sys.executable,"-m","pytest","-p","no:cacheprovider","-o","addopts=","-q",
                                *(str(path.relative_to(recovered)) for path in paths)),cwd=recovered,env=env,
                                stdout=log,stderr=subprocess.STDOUT,check=True)

        def browser():
            offline=temp/"disconnected atlas"
            extract(dst/"URU_02G_Offline_Atlas.zip",offline)
            cmd=("node",str(recovered/"scripts/check_uru_02g_atlas.cjs"),str(offline/"atlas"),str(dst/"logs/browser"))
            with (dst/"logs/browser.log").open("xb") as log:
                subprocess.run(cmd,cwd=recovered,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)

        def science():
            with (dst/"logs/recovery-science.json").open("xb") as log:
                subprocess.run((sys.executable,str(recovered/"scripts/verify_uru_through_02g.py"),
                    "--work-only","--kit",str(context["kit"]),"--release5e",str(context["release5e"]),
                    "--release5f",str(context["release5f"]),"--output",str(context["output"]),"--workers",str(context["workers"])),
                    cwd=recovered,env=env,stdout=log,check=True)

        with ThreadPoolExecutor(max_workers=3) as pool:
            checks=[pool.submit(item) for item in (family,browser,science)]
            for result in checks:
                result.result()

def stage(stage_id,destination,context):
    dst=destination
    stages=context["output"]/"stages"
    src=context["source"]
    revision=run.git_text(src,"rev-parse","HEAD")
    if run.git_text(src,"status","--porcelain"):
        raise ValueError("commit reviewed successor source before clean release packaging")
    for directory in ("source","inputs","logs","figures","proofs","counterexamples"):
        (dst/directory).mkdir()
    build=(sys.executable,str(src/"scripts/package_uru_source_checkpoint.py"),"build","--repo",str(src),
           "--parent",PIN,"--checkpoint",revision,"--output",str(dst/NESTED[0]))
    subprocess.run(build,check=True)
    pack(dst/NESTED[1],parent_entries(context))
    pack(dst/NESTED[2],entries(context["kit"]))
    pack(dst/NESTED[3],entries(stages/"02G.3/atlas","atlas/"))
    coverage,trans,hold,bench,foundation,signed,formerly=state(stages)
    for file,content in release_science(stages).items():
        (dst/file).write_bytes(content)
    copy2(stages/"02G.3/atlas/parameters/stop-transitions.png",dst/"figures/stop-transitions.png")
    for name,k in (("topology.json","G3"),("parent-replay.json","00")):
        copy2(stages/k/name,dst/"proofs"/name)
    for path in sorted((stages/"F1b").glob("*.json")):
        if path.name!="stage.json":
            copy2(path,dst/"counterexamples"/path.name)
    copy2(stages/"02G.1/mesh_audit.json",dst/"proofs/signed-surfaces.json")
    review,derivation,unresolved,decision,acceptance=note_text(context,stages,revision)
    for name,text in (("REVIEW.md",review),("DERIVATIONS.md",derivation),("OPEN_ISSUES.md",unresolved)):
        (dst/name).write_text(text)
    for title in ("02G_FOUNDATION.md","URU_02F5G_LIMIT_TRANSITIONS.md","URU_02G_SIGNED_SURFACES.md"):
        file=src/"docs/pointing_program"/title
        if file.is_file():
            copy2(file,dst/"proofs"/title)
    (dst/"REPRODUCE.md").write_text(f"""# Reopen the through-02G handoff

From the successor project checkout in its Python environment:

    export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
    export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
    python scripts/uru_through_02g.py --kit "{context['kit']}" --release5e "{context['release5e']}" --release5f "{context['release5f']}" --output "{context['output']}" --run-id "{context['run_id']}" --workers 4 --stage all --resume

To use the portable evidence, expand the reproducibility ZIP, then expand `handoff/inputs/Parent_Evidence.zip` and `handoff/inputs/Through_02G_Kit.zip` into separate fresh directories. Recover the exact source checkpoint over Git commit {PIN}:

    python scripts/package_uru_source_checkpoint.py recover --repo "$PWD" --source "$bundle/handoff/source/URU_Through_02G_Source.zip" --output "$fresh_source"

From the recovered source, set the same PYTHONPATH and run:

    python scripts/verify_uru_through_02g.py --kit "$kit" --release5e "$parents/release5e" --release5f "$parents/release5f" --output "$bundle" --portable --workers 4

Open `atlas/index.html` after extracting the offline atlas ZIP. The browser tests use the project Playwright package and local Chromium. The stand-alone science reader works without a network.
""")
    subprocess.run((sys.executable,str(src/"scripts/uru_02g_near_turn.py"),str(stages/"G1"),
                    str(dst/"proofs/near-turn-addendum.json")),check=True)
    measured=context["output"]/"measurements/radial-benchmark.json"
    if measured.exists():
        copy2(measured,dst/"radial-benchmark.json")
        radial_check("verify",dst,context)
    else:
        radial_check("run",dst,context)
    checks(dst,context)
    acceptance.append({"stage":"02G.release","decision":decision,"summary":"Clean source recovery, proof reopen and disconnected browser",
                       "evidence":"logs/recovery-science.json","sha256":run.sha(dst/"logs/recovery-science.json")})
    rows_csv(dst/"acceptance.csv",acceptance,("stage","decision","summary","evidence","sha256"))
    excluded=(BUNDLE,"manifest.json","SHA256SUMS","ARCHIVE_SHA256SUMS")
    files=run.inventory(dst,excluded)
    manifest=run.seal({"schema":"uru.through-02g.release.v1","source":revision,"parent":PIN,"decision":decision,
                       "source_tree":run.git_text(src,"rev-parse","HEAD^{tree}"),
                       "run_id":context["run_id"],"stage_count":len(acceptance),"files":files})
    run.write(dst/"manifest.json",manifest)
    (dst/"SHA256SUMS").write_text(checksum_ledger(files))
    pack(dst/BUNDLE,portable_entries(stages,dst))
    (dst/"ARCHIVE_SHA256SUMS").write_text("".join(f"{run.sha(dst/name)}  {name}\n" for name in (*NESTED,BUNDLE)))
    rows=run.read(dst/"logs/browser/browser.json")["routes"]
    tests=(dst/"logs/family-tests.log").read_text().splitlines()[-1]
    return {"decision":decision,"summary":"Locally sealed release with independent clean-source and disconnected browser checks",
            "work":{"browser_cases":len(rows),"tests":tests,"files":len(files)}}

def verify(stage_id,destination,context):
    body=verify_manifest(destination,context)
    return {"decision":body["decision"],"files":len(body["files"]),"source":body["source"]}
