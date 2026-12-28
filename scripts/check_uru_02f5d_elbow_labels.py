#!/usr/bin/env python3
"""Verify the published geometric epsilon labels on the two exact yaw sheets."""
import json
from fractions import Fraction as Q
from grashof_workspace.pointing_families.uru_02f5c import disk,verify_disk,missing
from grashof_workspace.pointing_families.uru_02f3.directions import heading,verify_heading
from uru_02f5c_disk import physical

def leaves(tree):
    iterator=iter(tree)
    def visit(a,b,c,d):
        char=next(iterator)
        if char=="/":
            m,n=(a+b)/2,(c+d)/2
            for bounds in ((a,m,c,n),(m,b,c,n),(a,m,n,d),(m,b,n,d)):
                yield from visit(*bounds)
        elif char in "abcdefghijkl":
            yield char,(a+b)/2,(c+d)/2
    yield from visit(-1.,1.,-1.,1.)

def both():
    out=[]
    for side in (1,-1):
        raw={"abc":["2/3","4/3","1/25"],"p":[str(side*Q(9,25)),"-1/25","-24/25"],
              "stops":[[-13,13],[-170,170],[[-175,-120],[120,175]],[-165,165],[-165,165]]}
        q=physical(raw); d=disk.produce(q)
        assert verify_disk.verify(q,d)
        for eps in (1,-1):
            physical_sign=-side*eps
            for token,A,B in leaves(d["tree"]):
                if (1 if token in "abcdef" else -1)!=eps:
                    continue
                vec=disk.disk_coordinates(q,A,B,1)
                if vec is None:
                    continue
                ray=list(missing.primitive(vec,10**8))
                p=heading(q,ray)
                if p["strict_status"]!="YES" or not verify_heading(q,ray,p):
                    continue
                specimens=[v for v in [p["witness"],*p["alternatives"]] if v and physical_sign*v["physical"][2]>0]
                if not specimens:
                    continue
                v=specimens[0]
                out.append({"side":side,"geometric_epsilon":eps,"physical_J3_sign":physical_sign,
                            "stop_verified":True,"disk_leaf_token":token,"ray":ray,
                            "heading_physical_id":p["physical_id"],"source_joint3":v["physical"][2],
                            "independent_fk_tip_error":v["independent_error"]})
                break
            else:
                raise ValueError(f"no directed FK control for {side}, {eps}")
    return out
if __name__ == "__main__":
    print(json.dumps(both(), indent=2))
