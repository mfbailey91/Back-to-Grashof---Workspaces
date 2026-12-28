#!/usr/bin/env python3
"""Run the opt-in URU signed-boundary study against explicit, pinned inputs."""
from argparse import ArgumentParser
from importlib.metadata import version
from pathlib import Path
from platform import platform, python_version
import re
from shutil import copy2
import subprocess
import sys

from grashof_workspace.pointing_families.uru_02f5f import baseline as io
from grashof_workspace.pointing_families.uru_02f5f import benchmark, campaign, references, shoulder_audit, slabs
from uru_02f5f_topology import collect


STAGES=("baseline","guards","edges","topology","classify","challenge","benchmark","report","verify")
SOURCE=Path(__file__).resolve().parent
PARENT="e9187c309b677754ebec584b055ef844cff12065"


def run(*args, cwd=None):
    subprocess.run(args,check=True,cwd=cwd)


def kit_record(kit):
    records={}
    for subtree in ("","research"):
        root=(kit/subtree).resolve()
        paths={}
        for line in (root/"SHA256SUMS").read_text().splitlines():
            checksum,name=line.split("  ",1)
            target=(root/name).resolve()
            if not target.is_relative_to(root) or name in paths or io.sha(target)!=checksum:
                raise ValueError(f"kit checksum mismatch for {name}")
            paths[name]=checksum
        records[subtree or "package"]={"files":len(paths),"ledger":io.sha(root/"SHA256SUMS")}
    return records


def baseline(args):
    root=args.output/"baseline"
    packet_path=args.kit/"research/evidence/grid_packets.jsonl.gz"
    io.freeze(args.release,packet_path,root,args.workers)
    snapshot=args.output/"input-snapshot"
    snapshot.mkdir()
    copy2(packet_path,snapshot/"grid_packets.jsonl.gz")
    copy2(args.kit/"research/crosscheck.json",snapshot/"crosscheck.json")
    copy2(args.kit/"edge_control.json",snapshot/"edge_control.json")
    io.write(root/"environment.json",io.seal({"parent":PARENT,"run_id":args.run_id,
        "interpreter":sys.executable,"platform":platform(),"python":python_version(),
        "libraries":{name:version(name) for name in ("numpy","scipy","matplotlib","pytest")},
        "workers":args.workers,"kit":kit_record(args.kit),
        "registry":io.sha(args.release/"prepared/registry.json")}))


def guards(args):
    from grashof_workspace.pointing_families.uru_02f5f import domain, verify_domain
    context=campaign.physical_context(args.release)
    controls=campaign.axis_controls()[:4]
    results=[]
    for row in controls:
        q=campaign.request_for(row,context)
        result=domain.produce(q)
        if not verify_domain.verify(q,result):
            raise ValueError("signed domain control did not reopen")
        results.append({**row,"receipt":result})
    io.write(args.output/"guards.json",io.seal({"rows":results}))


def edges(args):
    references.switch(args.release,args.output/"contact-switch.json")
    shoulder_audit.run(args.output/"shoulder-controls.json")


def top_path(args):
    return args.output/"topology/topology_package.json"


def topology(args):
    path=top_path(args)
    path.parent.mkdir()
    io.write(path,collect(args.release/"prepared/registry.json"))


def classify(args):
    root=args.output
    jobs=campaign.physical_jobs(io.read_stream(root/"baseline/registrations.jsonl.gz"))
    for name,roster in (("forward",jobs),("reverse",list(reversed(jobs)))):
        campaign.candidate_run(roster,args.release,top_path(args),root/f"analytical-{name}",args.workers)
    grade=root/"grading"
    grade.mkdir()
    campaign.post_grade(root/"analytical-forward",root/"analytical-reverse",
                        root/"baseline/reference-labels.jsonl.gz",grade)
    former={campaign.key(row) for row in io.read_stream(root/"baseline/former-open.jsonl.gz")}
    witnessed=[]
    unresolved=[]
    for row in io.read_stream(root/"analytical-forward/candidate.jsonl.gz"):
        answer=row["receipt"]["grade"]
        if answer=="NO" and campaign.key(row) in former:
            witnessed.append(row)
        if answer=="OPEN":
            unresolved.append(row)
    references.verify_registered_witnesses(witnessed,args.release,root/"registered-headings",args.workers)
    references.score(unresolved,args.release,root/"fallback",args.workers)


def challenge(args, *, blind_only=False):
    output=args.output/"challenge"
    if not blind_only:
        output.mkdir()
        prior=io.read(args.kit/"research/crosscheck.json")["cases"]
        historical_physical={campaign.key(row) for row in io.read_stream(args.output/"baseline/registrations.jsonl.gz")}
        historical_physical.update(campaign.key(row) for row in prior+campaign.axis_controls())
        _,physical=campaign.physical_context(args.release)
        sources=Path(campaign.__file__).parent
        files={f.name:io.sha(f) for f in sorted(sources.glob("*.py"))}
        io.write(output/"method.json",io.seal({"source":files,
                   "registry":io.sha(args.release/"prepared/registry.json")}))
        roster=campaign.draw(physical,historical_physical)
        io.write(output/"physical.json",roster)
        jobs=campaign.physical_jobs(roster["rows"])
        campaign.candidate_run(jobs,args.release,top_path(args),output/"analytical",args.workers)
        jobs=campaign.physical_jobs(prior+campaign.axis_controls())
        campaign.candidate_run(jobs,args.release,top_path(args),output/"previous-analytical",args.workers)
        official={campaign.key(row):row["ray"] for row in prior}
        sealed=[{**row,"reference_ray":official.get(campaign.key(row))}
                for row in io.read_stream(output/"previous-analytical/candidate.jsonl.gz")]
        references.score(sealed,args.release,output/"previous-reference",args.workers)
        sealed=list(io.read_stream(output/"analytical/candidate.jsonl.gz"))
        references.score(sealed,args.release,output/"fresh-reference",args.workers)
    sealed=[{**row,"blind":True} for row in io.read_stream(output/"analytical/candidate.jsonl.gz")]
    references.score(sealed,args.release,output/"blind-reference",args.workers)
    if not blind_only:
        contact_brackets(args)


def contact_brackets(args):
    registry=args.release/"prepared/registry.json"
    script=str(SOURCE/"check_uru_02f5f_contacts.py")
    roster=args.output/"contact-roster.json"
    result=args.output/"contact-brackets"
    option=("--registry",str(registry),"--roster",str(roster))
    run(sys.executable,script,"freeze",*option)
    run(sys.executable,script,"replay",*option,"--out",str(result),"--workers",str(min(8,args.workers)))
    run(sys.executable,script,"supplement",*option,"--prior",str(result/"receipts.json"),
        "--out",str(result/"independent-mixed-addendum.json"))


def timing(args):
    root=args.output
    table=slabs.table_for(io.read(top_path(args)))
    io.write(root/"radial-slabs.json",table)
    benchmark.run(io.read_stream(root/"baseline/former-open.jsonl.gz"),args.release,top_path(args),
                  root/"benchmark",table["certified"])


def report(args):
    from report_uru_02f5f import build
    build(args)


def verify(args):
    run(sys.executable,str(SOURCE/"verify_uru_02f5f.py"),"--output",str(args.output),
        "--release",str(args.release),"--workers",str(args.workers))


EXECUTE={"baseline":baseline,"guards":guards,"edges":edges,"classify":classify,"topology":topology,
         "challenge":challenge,"benchmark":timing,"report":report,"verify":verify}


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("operation",nargs="?",choices=(*STAGES,"all"))
    parser.add_argument("--stage",choices=(*STAGES,"all"))
    parser.add_argument("--release",type=Path,required=True,help="read-only inspected 02F.5E release")
    parser.add_argument("--kit",type=Path,required=True,help="verified extracted 02F.5F package")
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--run-id",required=True)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    if args.operation and args.stage and args.operation!=args.stage:
        parser.error("positional stage and --stage disagree")
    args.stage=args.stage or args.operation
    if args.stage is None:
        parser.error("supply --stage")
    args.output=args.output.resolve()
    args.release=args.release.resolve(strict=True)
    args.kit=args.kit.resolve(strict=True)
    if not re.fullmatch("[A-Za-z0-9][A-Za-z0-9._-]*",args.run_id) or args.output.name!=args.run_id:
        parser.error("output basename must equal a valid run ID")
    if not 1<=args.workers<=32:
        parser.error("workers must be between 1 and 32")
    for root in (args.release,args.kit):
        if args.output.is_relative_to(root) or root.is_relative_to(args.output):
            parser.error("output and input directories must be separate")
    registry=args.release/"prepared/registry.json"
    ledger=args.release/"SHA256SUMS"
    if io.sha(ledger)!="46de9bed37d74e7cf7bf047f9e67de447b24f4c72cd62461cc38f48be2d3b5a8":
        parser.error("the pinned 5E release ledger is required")
    records=dict(line.split("  ",1)[::-1] for line in ledger.read_text().splitlines())
    if io.sha(registry)!=records["prepared/registry.json"]:
        parser.error("registry differs from pinned 5E scope")
    campaign.physical_context(args.release)
    kit_record(args.kit)
    if args.dry_run:
        print(f"{args.stage}: {registry}\nkit: {args.kit}\noutput: {args.output}\nworkers: {args.workers}")
        return
    if args.stage in ("all","baseline"):
        args.output.mkdir(parents=True)
    elif not args.output.is_dir():
        parser.error("begin with baseline in the fresh output directory")
    for stage in STAGES if args.stage=="all" else (args.stage,):
        print(f"02F.5F {stage}",flush=True)
        EXECUTE[stage](args)


if __name__=="__main__":
    main()
