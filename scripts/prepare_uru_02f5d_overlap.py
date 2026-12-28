#!/usr/bin/env python3
"""Export only physical earlier inputs for the independent 02F.5D overlap audit."""
import argparse
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input


def read(path):
    return json.loads(path.read_bytes())


def visit(value):
    if isinstance(value,list):
        for child in value:
            yield from visit(child)
    elif isinstance(value,dict):
        if {"p","abc","stops"}<=value.keys():
            stripped={k:value[k] for k in ("abc","p","stops","angles") if k in value}
            yield stripped
        for child in value.values():
            if isinstance(child,(list,dict)):
                yield from visit(child)


def export(args):
    parent=args.parent
    technical={
        "p155_scope":{"abc":["4/3","2/3","1/5"],"stops":[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]}
    }
    ledger={}
    sources={}
    def collect(label,rows):
        count=0
        for request in rows:
            physical=physical_input(request)
            ledger.setdefault(physical.identity,request)
            count+=1
        sources[label]=count

    fixture=parent/"inputs/physical"
    for name in ("prior_holdouts","spatial_controls","tangent_controls","transformed","inherited/challenges","inherited/pin_queries"):
        collect(name,visit(read(fixture/f"{name}.json")))
    collect("parent fresh 96",visit(read(parent/"evidence/challenges/fresh/physical.json")))
    scope=technical["p155_scope"]
    sections=parent/"evidence/boundary/sections"
    collect("parent boundary 18",({**scope,"p":row["p"]} for row in read(sections/"controls.json")["controls"]))
    collect("parent five section pair witnesses",({**scope,"p":candidate["tip"]}
             for p in sorted(sections.glob("r-*.json")) for key in ("inside","outside")
             if (candidate:=read(p).get(key)) is not None))
    collect("parent erratum",visit(read(parent/"evidence/integrity/erratum.json")))
    collect("parent standalone Lab inspected poses",visit(read(parent/"evidence/spatial/inspections.json")))
    collect("parent post-freeze exact reach proofs",visit(read(parent/"evidence/reach/post-freeze-residuals/forward.json")))
    collect("D5 six-arm controls",visit(read(args.kit/"comparisons/control_points.json")))
    collect("D4 published proposal controls",
            ({**scope,"p":row["tip"]} for row in read(args.kit/"review/p155.json")["new_tips"]["rows"]))
    args.out.mkdir(exist_ok=True)
    with (args.out/"external-known-physical.json").open("xb") as f:
        f.write(encoded(list(ledger.values())))
    with (args.out/"external-known-sources.json").open("xb") as f:
        f.write(encoded({"distinct":len(ledger),"sources":sources,
                         "scope":"external overlap auditor only; exact physical bytes"}))
    print(f"Prepared {len(ledger)} distinct earlier physical requests for external overlap only.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for field in ("parent","kit","out"):
        p.add_argument("--"+field,type=Path,required=True)
    export(p.parse_args())
