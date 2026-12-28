"""Bind the frozen residual census to the exact observed candidate stream."""
from argparse import ArgumentParser
from gzip import open as inflate
from hashlib import sha256
from pathlib import Path
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f5e.registry import load

def verified(path):
    data=load(path)
    if digest({k:v for k,v in data.items() if k!="sha256"})!=data["sha256"]:
        raise ValueError(f"unsealed frozen figure input {path}")
    return data

def collect(run):
    grade=verified(run/"grading/classification.json")
    candidate=verified(run/"analytical-forward/summary.json")
    stream=sha256((run/"analytical-forward/candidate.jsonl.gz").read_bytes()).hexdigest()
    if stream!=candidate["stream"] or stream!=grade["forward"] or not grade["exact_order_parity"]:
        raise ValueError("frozen analytical stream is detached")
    with inflate(run/"grading/open.jsonl.gz","rt") as lines:
        if grade["unresolved"]!=0 or any(lines):
            raise ValueError("fixture expected empty frozen plot residual roster")
    registrations=sum(sum(row.values()) for row in grade["analytical_by_arm"].values())
    return {"name":"frozen registration replay","unique":candidate["unique"],"registrations":registrations,
            "analytical_open":0,"admission":grade["sha256"],"candidate":stream}

if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("run",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    body={"schema":"uru.02f5f.plot-residuals.v1","points":[],"cohorts":[collect(args.run)]}
    with args.output.open("xb") as out:
        out.write(encoded({**body,"sha256":digest(body)}))
