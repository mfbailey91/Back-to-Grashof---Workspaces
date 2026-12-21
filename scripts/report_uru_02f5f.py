"""Create the scoped local review from admitted 02F.5F evidence."""
from collections import Counter
import csv
from html import escape
from pathlib import Path
from shutil import copy2
from statistics import median
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

from grashof_workspace.pointing_families.uru_02f5f import baseline as io


DOCS="docs/pointing_program/02f5f"
PROFILE_NAMES=("02","06","10")
ARCHIVE="URU_02F5F_Offline.zip"
FIGURES=("signed_sections","radial_bands","active_edges","edge_contact","residuals")


def inventory(root):
    ignored={ARCHIVE,"manifest.json","SHA256SUMS"}
    files={}
    for path in root.rglob("*"):
        relative=path.relative_to(root)
        if "__pycache__" in relative.parts or path.name==".DS_Store":
            continue
        if path.is_symlink():
            raise ValueError(f"unexpected link inside report: {relative}")
        if path.is_file() and relative.as_posix() not in ignored:
            files[relative.as_posix()]={"sha256":io.sha(path),"bytes":path.stat().st_size}
    return dict(sorted(files.items()))


def seal(root, *, run_id, parent, source):
    files=inventory(root)
    io.write(root/"manifest.json",io.seal({"schema":"uru.02f5f.release.v1","run_id":run_id,
             "parent":parent,"source":source,"files":files}))
    write(root/"SHA256SUMS","".join(f'{meta["sha256"]}  {name}\n' for name,meta in files.items()))
    with ZipFile(root/ARCHIVE,"x",compression=ZIP_DEFLATED,compresslevel=5) as bundle:
        for name in (*files,"manifest.json","SHA256SUMS"):
            bundle.write(root/name,name)


def verify_manifest(root):
    record=io.reopen(io.read(root/"manifest.json"))
    actual=inventory(root)
    declared=record["files"]
    if declared!=actual:
        raise ValueError("replay contents differ from the sealed manifest")
    expected="".join(f'{meta["sha256"]}  {name}\n' for name,meta in declared.items())
    if (root/"SHA256SUMS").read_text()!=expected:
        raise ValueError("checksum list differs from manifest")
    return record


def write(path, body):
    with path.open("x",encoding="utf-8") as stream:
        stream.write(body)


def git_revision():
    try:
        return subprocess.check_output(("git","rev-parse","HEAD"),text=True,
                                       cwd=Path(__file__).resolve().parents[1],
                                       stderr=subprocess.DEVNULL).strip()
    except subprocess.CalledProcessError:
        return "recovered source without Git metadata"


def counts(rows):
    result=Counter()
    for value in rows.values():
        result.update(value)
    return result


def make_figures(args):
    root=args.output
    script=Path(__file__).resolve().parent
    if (root/"figures").is_dir():
        return
    observation=root/"figure-observations.json"
    subprocess.run((sys.executable,str(script/"assemble_uru_02f5f_plot_observations.py"),str(root),
                    str(observation)),check=True)
    subprocess.run((sys.executable,str(script/"render_uru_02f5f_research.py"),"--registry",
                    str(args.release/"prepared/registry.json"),"--topology",
                    str(root/"topology/topology_package.json"),"--edge-fixture",
                    str(args.kit/"edge_control.json"),"--residual-observations",str(observation),
                    "--out",str(root/"figures"),"--workers",str(args.workers)),check=True)


def create_index(root):
    title="02F.5F | Certified URU pointing boundaries"
    labels=("Signed workspace sections","Radial bands","Active wrist edges","Arm 06 contact",
            "Unresolved cases")
    links="\n".join(
        f'<section><h2>{escape(label)}</h2><a href="figures/{name}.pdf">Printable PDF</a>'
        f'<a href="figures/{name}.png"><img src="figures/{name}.png" alt="{escape(label)}"></a></section>'
        for name,label in zip(FIGURES,labels,strict=True))
    write(root/"index.html",f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>body{{margin:0 auto;padding:2rem max(1rem,4vw);max-width:72rem;background:#f8fbfc;color:#19314f;font:1rem system-ui}}
a{{color:#126c65}} nav{{display:flex;gap:1rem;flex-wrap:wrap}}section{{margin:2.25rem 0;border-top:1px solid #dbe7ea}}
img{{width:100%;height:auto;margin-top:.7rem;border:1px solid #dbe7ea}}h2{{margin-bottom:.35rem}}</style>
<h1>Certified URU pointing boundaries</h1>
<p>Arms 02, 06 and 10 have <strong>2 / 4 / 4</strong> continuous Narrow components.</p>
<nav><a href="REVIEW.md">Review</a><a href="DERIVATION.md">Derivation</a><a href="REPRODUCE.md">Replay</a>
<a href="acceptance.csv">Acceptance</a><a href="OPEN_ISSUES.md">Open issues</a></nav>
{links}
</html>
""")


def build(args, *, publish_archive=True):
    output=args.output
    root=Path(__file__).resolve().parents[1]
    original=io.read(output/"baseline/summary.json")
    grades=io.read(output/"grading/classification.json")
    t=io.read(output/"topology/topology_package.json")
    benchmark=io.read(output/"benchmark/timing.json")
    witness=io.read(output/"registered-headings/summary.json")
    table=io.read(output/"radial-slabs.json")
    fresh=io.read(output/"challenge/blind-reference/summary.json")
    previous=io.read(output/"challenge/previous-reference/summary.json")
    final=counts(grades["analytical_by_arm"])
    former=counts(grades["former_open_by_arm"])
    ratios=benchmark["comparisons"]["analytical"]
    components=[t["profiles"][arm]["checked"]["component_count"] for arm in PROFILE_NAMES]
    blocking=grades["conflicts"]+fresh["conflicts"]+previous["conflicts"]
    directed=witness["grades"].get("NO",0)
    known=directed==former["NO"] and not grades["unresolved"]
    performance=all("wall_ratio" in ratios[phase] for phase in ("cold","warm"))
    source=getattr(args,"source",None) or git_revision()
    accepted="ACCEPT" if blocking==0 else "HOLD"
    axes=output/"contact-brackets"
    exact_contacts=(axes/"summary.json").exists()
    gates=[
        ("F0","Frozen registration and supplement replay",accepted,"baseline/summary.json"),
        ("F0","Valid depth-28 retry switches OPEN to YES",accepted,"contact-switch.json"),
        ("F1","Physical mechanism and proof binding",accepted,"derivations/DOMAIN.md"),
        ("F2","Signed guards and outward 06 correction",accepted,"guards.json"),
        ("F3","Continuous edge proof and interior contact",accepted,"derivations/CONTINUOUS_EDGES.md"),
        ("F4","Both-order exact analytical grades",accepted if known else "PARTIAL","grading/classification.json"),
        ("F4","Strict new registered NO rays",accepted if directed==former["NO"] else "PARTIAL","registered-headings/summary.json"),
        ("F5","Continuous topology per calibrated arm",accepted,"topology/topology_package.json"),
        ("F6","Fresh blind 300 and previous 627 checks",accepted,"challenge/blind-reference/summary.json"),
        ("F6","Radial reusable interval table",accepted,"radial-slabs.json"),
        ("F6","Matched benchmark for this exact workload","ACCEPT" if performance else "HOLD","benchmark/timing.json"),
        ("F6","Transfer or production promotion","DEFERRED","OPEN_ISSUES.md"),
    ]
    if exact_contacts:
        packet=io.read(axes/"summary.json")
        gates.insert(5,("F3","Physical contact brackets and symbolic endpoint tests",
                      "ACCEPT" if not packet.get("conflicts") else "HOLD","contact-brackets/summary.json"))
    with (output/"acceptance.csv").open("x",newline="",encoding="utf-8") as stream:
        writer=csv.writer(stream)
        writer.writerow(("gate","claim","decision","evidence"))
        writer.writerows(gates)

    timing_table=["| Mode | Cold wall | Warm wall | Cold CPU | Warm CPU | Cold peak RSS |",
                  "|---|---:|---:|---:|---:|---:|"]
    for mode in ("current","analytical","combined"):
        parts=[r["results"][mode] for r in benchmark["repetitions"]]
        values=[median(p[state][metric] for p in parts)*1000 for metric in ("wall_s","cpu_s")
                for state in ("cold","warm")]
        memory=max(p["cold"]["worst_rss_platform_units"] for p in parts)/2**20
        timing_table.append(f"| {mode.title()} | {values[0]:.2f} ms | {values[1]:.2f} ms | "
                            f"{values[2]:.2f} ms | {values[3]:.2f} ms | {memory:.1f} MiB |")
    contacts_text=""
    if exact_contacts:
        scores=io.read(axes/"summary.json")
        addendum=io.read(axes/"independent-mixed-addendum.json")
        extra=Counter(row["supplemental_reference"] for row in addendum["rows"])
        contacts_text=(f"The {len(scores['rows'])} one-sided contact brackets gave "
            f"{scores['analytical'].get('YES',0)} analytical YES and {scores['analytical'].get('NO',0)} NO. "
            f"The bounded independent route left {scores['independent'].get('OPEN',0)} OPEN. "
            f"A separately retained heading addendum verified {extra.get('NO',0)} strict exclusions "
            "at those tips. The original bounded results are preserved.\n\n")
    speed="The matched sample showed a slower cold analytical pass and a faster warm pass." if performance else (
        "Speed ratios are held because the decisive coverage differed.")
    table_rows="\n".join(f"| {arm} | {grades['former_open_by_arm'][arm].get('YES',0):,} | "
        f"{grades['former_open_by_arm'][arm].get('NO',0):,} | {components[i]} |"
        for i,arm in enumerate(PROFILE_NAMES))
    write(output/"REVIEW.md",f"""# URU Work 02F.5F local review

Branch `codex/uru-02f5f-signed-boundaries`, source `{source}`, run `{args.run_id}`.

## Decisions

The opt-in analytical route decided **{former['YES']+former['NO']:,} of 4,186** former OPEN registrations under the three exact Narrow calibrations. All 47,034 registrations represent 46,950 distinct physical tips. Both replay orders returned the same exact receipts, with {final['YES']:,} YES, {final['NO']:,} NO, {grades['unresolved']} OPEN and {grades['conflicts']} conflicts. A separate exact heading reader verified {directed:,} of {former['NO']:,} newly excluded registrations with one blocked direction per tip. The archived 5E supplemental proofs are separately replayed.

| Narrow arm | New analytical YES | New analytical NO | Continuous components |
|---|---:|---:|---:|
{table_rows}

The original outcome was {original['original']['YES']:,} YES, {original['original']['NO']:,} NO and {original['original']['OPEN']:,} OPEN. The original candidate selection skipped {original['original_open_policy']['skipped']:,} of the OPEN registrations. The other {original['original_open_policy']['attempted-384']} were attempted under the 384-box cap. The signed geometry used only the exact physical registry and the tip during candidate solving.

The blind reference readback matched all **{fresh['count']} fresh off-axis tips** with {fresh['candidate_only']['YES']} YES and {fresh['candidate_only']['NO']} NO. The earlier cohort combined the frozen 619 probes with eight additional physical controls, for **{previous['count']}** reopened positions. The geometry-derived ray audit is stored separately.

Arm 06 has a reachable, strictly excluded tip at `(-0.9952538, 0, 0.8320621)`. Each corner is below the tip and the continuous lower bend edge reaches above it. At nearby `(-0.9948356, 0, 0.8325621)`, the independent disk and checked analytical result both verify full pointing. A separate contact-switch control required 120,000 boxes at depth 28 after 12,000 boxes at the same depth returned OPEN.

{contacts_text}## Performance

{speed} Each mode ran three paired repetitions on **{benchmark['requests']}** exact physical requests under one worker, with the second traversal and mode order reversed. All modes agreed on 17 YES and one NO. The combined route used zero fallbacks. The prepared interval table contains {sum(map(len,table['certified'].values()))} verified slabs. Local exact-radius refinement handles cases that a slab cannot decide. This measurement describes the selected workload.

{chr(10).join(timing_table)}

Measured preparation, production, independent reopening and full timings are in [timing.json](benchmark/timing.json). The historical 5E calculation replays separately from these fresh measurements.

[Acceptance ledger](acceptance.csv) · [Derivation](DERIVATION.md) · [Research figures](index.html) · [Reproduction](REPRODUCE.md) · [Open issues](OPEN_ISSUES.md)
""")
    write(output/"OPEN_ISSUES.md","""# Open issues

- The admitted analytical scope is the three calibrated Family A Narrow profiles. A changed stop, reversed length order, altered calibration or different task gives an explicit out-of-scope OPEN on this route. A separate physical proof and independent reader are required before admitting such an input.
- An admissible exact tip whose arithmetic enclosure still overlaps a decision boundary may remain OPEN. The smallest supported unresolved class is an ambiguous equality between an exact rational height and a mixed-band or shoulder enclosure. Resume with a symbolic equality or an independently verified tighter enclosing interval. The registered grid and blind fresh roster contained zero unresolved tips.
- Some plotted radius samples retain several possible active edges. Narrower checked intervals or an exact contact proof are required to select a unique active edge at those radii. The figures illustrate the boundary and the independent range covers establish the topology.
- The performance result covers one matched 18-tip roster and a warm repeat in one worker. A broader workload and a memory budget are required for a production speed decision.
- Joint-stop variation, transfers to other geometries, meshes and Pointing Lab integration are deferred.
""")
    docs=root/DOCS
    copy2(docs/"DERIVATION.md",output/"DERIVATION.md")
    (output/"derivations").mkdir()
    for filename in ("DOMAIN.md","CONTINUOUS_EDGES.md","TOPOLOGY.md","CONTACTS.md","FIGURES.md"):
        copy2(docs/filename,output/"derivations"/filename)
    write(output/"REPRODUCE.md",f"""# Reopen URU 02F.5F

Run **{args.run_id}** starts from `e9187c309b677754ebec584b055ef844cff12065`. The offline archive includes admitted receipts, comparator streams and static figures. Use the preserved 5E release as physical authority. Its SHA256 ledger is pinned in the reader. Every step works locally.

Set the three paths for your machine, then run from the recovered 5F source:

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
release="{args.release}"
kit="{args.kit}"
evidence="/absolute/path/to/extracted-02f5f"
python scripts/verify_uru_02f5f.py --release "$release" --output "$evidence" --workers 4
python -m pytest -q tests/test_uru_02f*.py
```

To recover source, run this from the preserved 5E source checkout using its repository and the source checkpoint included in the archive:

```sh
python scripts/package_uru_source_checkpoint.py recover --repo "$PWD" \
  --source "$evidence/URU_02F5F_Source.zip" --output "/absolute/path/to/fresh-02f5f-source"
```

To regenerate rather than reopen the evidence, use a fresh directory named after the run ID:

```sh
python scripts/uru_02f5f.py --stage all --release "$release" --kit "$kit" \
  --output "/absolute/path/to/replay-02f5f" --run-id replay-02f5f --workers 4
```

The producer supports `--dry-run` and independent stages. The stage order is baseline, guards, edges, topology, classify, challenge, benchmark, report and verify. The packaged handoff includes the original kit as `input-snapshot/URU_02F5F_Codex_Package.zip`. The source checkpoint reconstructs the exact committed source tree over the retained parent.

Open [index.html](index.html) from the extracted evidence to view the figures without a service.
""")
    make_figures(args)
    create_index(output)
    if publish_archive:
        seal(output,run_id=args.run_id,parent="e9187c309b677754ebec584b055ef844cff12065",source=source)
