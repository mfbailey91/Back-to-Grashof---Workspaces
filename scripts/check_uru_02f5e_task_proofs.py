#!/usr/bin/env python3
"""Regenerate the exact 02F.5E contact and signed-reflection red/green controls."""
from argparse import ArgumentParser
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f5c import boundary
from grashof_workspace.pointing_families.uru_02f5d import contact, dispatch, symmetry, verify_contact, verify_transport
from uru_02f5c_disk import sealed,store_json


def tasks(out):
    tip=(-Q(89,100),0,Q(1,25))
    q=boundary.profile(tip)
    solver=dispatch.Dispatcher("analytical")
    result=[]
    for ray in (None,(-1,0,0),(1,0,0)):
        candidate=q if ray is None else Request.create(boundary.LENGTHS,tip,stops=boundary.STOPS,heading=ray)
        record=solver.run(candidate)
        if not dispatch.verify(candidate,record) or record.receipt["grade"]!=("NO" if ray is None else "YES"):
            raise ValueError("same physical tip did not reopen each distinct pointing task")
        result.append(record.receipt)
    if len({r["physical_id"] for r in result})!=1 or len({r["query_id"] for r in result})!=3:
        raise ValueError("physical and query keys are conflated")
    store_json(out/"tasks.json",sealed({"gate":"PASS","physical":q.as_dict(),"proofs":result}))

    primary=contact.classify(q)
    changes={}
    for field,value in (
        ("schema","unknown"),("task","reach"),("query_id",result[1]["query_id"]),
        ("limit_height",["-1","99"]),("wrist_radius",["50","100"]),
        ("unsquared_residual",["9","9"]),("unsquared_sign","negative-root"),
        ("wrist_dot_contact",["1","1","1"]),("closed_equality",False),
    ):
        fake=deepcopy(primary)
        (fake if field in ("schema","task","query_id") else fake["proof"])[field]=value
        fake["sha256"]=digest({k:v for k,v in fake.items() if k!="sha256"})
        if verify_contact.verify(q,fake):
            raise ValueError(f"resealed contact field {field} remains accepted")
        changes[field]={"replacement":value,"result":"REJECTED"}
    store_json(out/"contact.json",sealed({"gate":"PASS","physical":q.as_dict(),"genuine":primary,
                                          "changed_fields":changes}))


def transport(out):
    q=boundary.profile((Q(89,100),0,Q(1,25)))
    target=boundary.profile((Q(89,100),0,-Q(1,25)))
    base=dispatch.Dispatcher("direct").run(q).receipt
    candidate=symmetry.transport(q,target,base)
    cache=verify_transport.SourceAdmission()
    if not verify_transport.verify(q,target,candidate,base,source_cache=cache):
        raise ValueError("valid signed-reflection control did not reopen")
    changes={}
    standing={
        "source-request":{**base,"physical_id":"foreign"},
        "tree-only":{**base,"proof":{"tree":base["proof"]["tree"]}},
        "source-method":{**base,"method":"changed after producing proof"},
    }
    for label,altered in standing.items():
        fake={**candidate,"source_proof":digest(altered["proof"]),"source_receipt":digest(altered)}
        if verify_transport.verify(q,target,fake,altered,source_cache=cache):
            raise ValueError(f"resealed transport substitution {label} was accepted")
        changes[label]="REJECTED"
    for label,edited in (("wrong-sign",{**candidate,"reflections":[-1,1]}),
                         ("foreign-method",{**candidate,"method":"permissive carryover"})):
        if verify_transport.verify(q,target,edited,base,source_cache=cache):
            raise ValueError(f"wrong destination transport field {label} was accepted")
        changes[label]="REJECTED"
    store_json(out/"transport.json",sealed({"gate":"PASS","source":q.as_dict(),"target":target.as_dict(),
                                            "source_proof":base,"target_proof":candidate,"controls":changes}))


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    out=parser.parse_args().out
    out.mkdir()
    tasks(out)
    transport(out)


if __name__=="__main__":
    main()
