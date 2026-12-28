#!/usr/bin/env python3
"""Freeze a contact investigation for exact physical requests without headings."""
import argparse
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest,encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy,full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5a.contact import find,proposals,verify


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--physical",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    rows=json.loads(args.physical.read_bytes())
    fields={"id","abc","p","stops","angles"}
    if any(not isinstance(r,dict) or r.keys()-fields for r in rows):
        raise ValueError("only exact physical request fields are allowed")
    if len({row["id"] for row in rows})!=len(rows):
        raise ValueError("duplicate requested control")
    args.out.parent.mkdir(parents=True,exist_ok=True)
    results=[]
    policy=FullPolicy(cells=384,depth=5,use_family=False,use_obstructions=False,
                      use_probes=False,auto_refine=False)
    for row in rows:
        q=physical_input(row)
        packet=find(q)
        if packet is not None and not verify(q,packet):
            raise ValueError("generated contact proof failed independent heading replay")
        fallback=full_pointing(q,policy)
        if not verify_full(q,fallback):
            raise ValueError("preserved no-probes fallback proof failed replay")
        if packet and fallback["status"]=="YES":
            raise ValueError(f"verified proof contradiction at {q.identity}")
        results.append({"id":row["id"],"physical_id":q.identity,
                        "automatic":"NO" if packet else "ABSTAIN","proof":packet,
                        "event_trace":proposals(q) if packet is None else None,"384_5_no_probes":fallback})
    body={"schema":"uru.02f5a.meridian-controls.v1","inputs_sha256":digest(rows),"results":results}
    with args.out.open("xb") as stream:
        stream.write(encoded({**body,"sha256":digest(body)}))


if __name__=="__main__":
    main()
