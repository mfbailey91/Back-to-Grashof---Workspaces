#!/usr/bin/env python3
"""Join authenticated cold and fresh evidence for the numerical residual plot."""
from argparse import ArgumentParser
from gzip import open as inflate
from hashlib import sha256
from pathlib import Path
import json

from frozen_uru_02f5f_plot_input import collect, verified
from grashof_workspace.pointing_families.uru_02f.request import digest, encoded


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def comparison(work,label,candidate_dir,reference_dir):
    candidate=verified(work/candidate_dir/"summary.json")
    independent=verified(work/reference_dir/"summary.json")
    candidates=work/candidate_dir/"candidate.jsonl.gz"
    references=work/reference_dir/"independent.jsonl.gz"
    if file_hash(candidates)!=candidate["stream"] or file_hash(references)!=independent["proofs"]:
        raise ValueError("detached off-grid plot inputs")
    residuals=[]
    rows=0
    with inflate(candidates,"rt") as a, inflate(references,"rt") as b:
        for left,right in zip(a,b,strict=True):
            proposed,review=map(json.loads,(left,right))
            if (proposed["arm"],proposed["tip"])!=(review["arm"],review["tip"]):
                raise ValueError("off-grid plot points lost physical correspondence")
            rows+=1
            analytical=proposed["receipt"]["grade"]
            if analytical=="OPEN":
                residuals.append({"arm":proposed["arm"],"tip":proposed["tip"],
                                  "analytical":analytical,"combined":review["reference"]["grade"]})
    if rows!=independent["count"] or rows!=candidate["unique"] or independent["conflicts"]:
        raise ValueError("off-grid plot cohort has unaccounted records or contradictions")
    return {"name":label,"unique":rows,"analytical_open":len(residuals),
            "admission":independent["sha256"],"candidate":candidate["stream"]},residuals


if __name__=="__main__":
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("run",type=Path)
    cli.add_argument("output",type=Path)
    args=cli.parse_args()
    work=args.run/"challenge"
    fresh,added=comparison(work,"fresh off-axis challenge","analytical","blind-reference")
    previous,historical=comparison(work,"earlier independent challenge roster",
                                  "previous-analytical","previous-reference")
    body={"schema":"uru.02f5f.plot-residuals.v1",
          "cohorts":[collect(args.run),fresh,previous],"points":added+historical}
    with args.output.open("xb") as out:
        out.write(encoded({**body,"sha256":digest(body)}))
