#!/usr/bin/env python3
"""Run and reopen the isolated six-arm and ten-arm 02F.5D comparisons."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from math import acos, atan2, cos, hypot, pi, radians, sin
from pathlib import Path
from time import perf_counter,process_time

import numpy as np

from grashof_workspace.pointing_families.source import fk
from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded, scalar
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f3.full import full_pointing, verify_full
from grashof_workspace.pointing_families.uru_02f5d.balanced import (
    describe, five_axis, margin_fields, radial_sets,
)
from grashof_workspace.pointing_families.uru_02f5d.balanced_verify import read_lattice, read_point


Q=Fraction


def read(path):
    return json.loads(path.read_bytes(), parse_constant=lambda s: (_ for _ in ()).throw(ValueError(s)))


def write(path, body):
    with path.open("xb") as file:
        file.write(encoded(body))


def sealed(body):
    return {**body,"sha256":digest(body)}


def checked(body):
    return body==sealed({k:v for k,v in body.items() if k!="sha256"})


def balanced_inventory(physical):
    profiles,grids=(read(physical/name) for name in ("profiles.json","windows.json"))
    if len(profiles)!=6 or len(grids)!=6:
        raise ValueError("incomplete six-mechanism comparison inventory")
    maps={}
    for prof in profiles:
        key=prof["id"]
        if key in maps:
            raise ValueError("duplicate comparison profile")
        reduced=five_axis({k:v for k,v in prof.items() if k not in {"id","matched_pair"}})
        scope=describe(reduced["stops"],reduced["abc"])
        if scope is None or scope["a"]!=1 or scope["b"]!=1 or scope["elbow"]!=135:
            raise ValueError("unauthorized comparison mechanism")
        maps[key]=(prof,reduced,scope)
    expected_arms={(Q(c),shoulder) for c in ("1/25","1/10","1/5") for shoulder in (90,180)}
    if {(scope["c"],90 if scope["kind"]=="rear-polar" else 180) for _,_,scope in maps.values()}!=expected_arms:
        raise ValueError("incomplete matched shoulder and tool roster")
    labels=set()
    for window in grids:
        key=window["profile"]
        if (key in labels or key not in maps or window["id"]!=key+"-comparison"
                or set(window)!={"id","profile","window","abc","stops","units","denominator","axes","order"}
                or window["denominator"]!=20 or window["units"]!="model" or window["window"]!="comparison"
                or window["order"]!=list("xyz") or window["axes"]!={a:list(range(-44,45)) for a in "xyz"}
                or {k:window[k] for k in ("abc","stops")}!=maps[key][1]):
            raise ValueError("altered ordered physical comparison registration")
        labels.add(key)
    return grids,maps


def composed_physical_ledger(window):
    """Hash all constituent physical IDs, in x-fastest order."""
    q=physical_input({"abc":window["abc"],"stops":window["stops"],"p":[0,0,0]})
    payload=q.payload()
    payload["geometry"]["target"]="EXACT_XYZ"
    prefix,suffix=encoded(payload).split(b'"EXACT_XYZ"')
    n=window["denominator"]
    coords={a:[encoded(scalar(Q(k,n))).rstrip() for k in window["axes"][a]] for a in "xyz"}
    digestor=sha256()
    for zv in coords["z"]:
        for yv in coords["y"]:
            tail=b","+yv+b","+zv+b"]"+suffix
            for xv in coords["x"]:
                digestor.update(sha256(prefix+b"["+xv+tail).digest())
    return digestor.hexdigest()


def radial_fields(x,y,z,n,c):
    radius2=x*x+y*y+z*z
    return (np.where(radius2<=(((2+c)*n)**2).__floor__(),ord("Y"),ord("N")).astype(np.uint8),
            np.where(radius2<=(((2-c)*n)**2).__floor__(),ord("Y"),ord("N")).astype(np.uint8))


def classify_windows(grids, profiles, output, reverse):
    start,cpu=perf_counter(),process_time()
    output.mkdir()
    summary={}
    for view in (grids[::-1] if reverse else grids):
        raw,_,scope=profiles[view["profile"]]
        xyz=[np.array(view["axes"][a],dtype=np.int64) for a in "zyx"]
        if reverse:
            xyz=[a[::-1] for a in xyz]
        z,y,x=np.meshgrid(*xyz,indexing="ij",sparse=True)
        n=view["denominator"]
        c=scope["c"]
        shoulder=90 if scope["kind"]=="rear-polar" else 180
        reach,pointing=read_lattice(x,y,z,n,c,shoulder)
        r_unlimited,f_unlimited=radial_fields(x,y,z,n,c)
        numeric_r,numeric_f=margin_fields(x/n,y/n,z/n,c,shoulder)
        masks={"R0":r_unlimited,"F0":f_unlimited,"RL":reach,"FL":pointing}
        if any(np.any((masks[a]==ord("Y"))&(masks[b]==ord("N")))
               for a,b in (("FL","RL"),("FL","F0"),("RL","R0"),("F0","R0"))):
            raise ValueError("physical comparison inclusion failed")
        if reverse:
            masks={k:v[::-1,::-1,::-1] for k,v in masks.items()}
        fields={k:v.tobytes(order="C").decode("ascii") for k,v in masks.items()}
        test_numeric={"RL":int(np.sum(numeric_r>=0)), "FL":int(np.sum(numeric_f>=0)),
                      "scope":"unrounded float proposal; exact contact may differ"}
        document=sealed({"schema":"uru.02f5d.balanced-grid.v1","registration":view,
                        "physical_order_digest":composed_physical_ledger(view),
                        "fields":fields,"counts":{k:Counter(v) for k,v in fields.items()},
                        "profile":raw["id"],"authority":{"reader":"outward-interval+wrist-meridian",
                        "wrist_scope":scope["kind"],"closed_contacts":"exact rational tests and directed enclosures"},
                        "numeric_diagnostic":test_numeric})
        write(output/(view["id"]+".json"),document)
        summary[view["profile"]]={**document["counts"],"digest":document["sha256"]}
        print(view["profile"],document["counts"],flush=True)
    return {"cold_order":"reverse" if reverse else "forward","summaries":summary,
            "elapsed_seconds":perf_counter()-start,"cpu_seconds":process_time()-cpu}


def balance_pair_check(grids,maps,left,right):
    rows=[]
    for view in grids:
        first,second=[read(base/(view["id"]+".json")) for base in (left,right)]
        if first!=second or not checked(first):
            raise ValueError(f"cold opposite-order comparison differs for {view['id']}")
        raw,_,scope=maps[view["profile"]]
        a,b,c=scope["a"],scope["b"],scope["c"]
        r0,f0=radial_sets(a,b,c)
        rl,fl=(None,None) if scope["kind"]=="rear-polar" else radial_sets(a,b,c,scope["elbow"])
        rows.append({"id":view["profile"],"abc":view["abc"],"stops":view["stops"],
                     "physical":raw,"shoulder_deg":90 if rl is None else 180,
                     "radial":{"R0":r0,"F0":f0,"RL":rl,"FL":fl},
                     "field_scope":"verified analytic center decisions",
                     "grid":view["id"],"grid_sha256":first["sha256"],
                     "counts":first["counts"],"numeric_diagnostic":first["numeric_diagnostic"]})
    pairing={}
    for i, narrow in enumerate(rows):
        if narrow["shoulder_deg"]!=90:
            continue
        wide=next(row for row in rows if row["abc"]==narrow["abc"] and row["shoulder_deg"]==180)
        ns=read(left/(narrow["grid"]+".json"))["fields"]
        ws=read(left/(wide["grid"]+".json"))["fields"]
        gains={}
        for layer in ("RL","FL"):
            pairs=Counter(zip(ns[layer],ws[layer],strict=True))
            if pairs[("Y","N")] or pairs[("Y","O")]:
                raise ValueError("enlarging the shoulder lost a proved member")
            gains[layer]=pairs[("N","Y")]
        pairing[narrow["id"]]=gains
    return rows,pairing


def check_coaxial(raw, witness):
    a=tuple(map(lambda x:float(Q(x)),raw["abc"]))
    pos=np.array(tuple(map(lambda x:float(Q(x)),raw["p"])))
    joints=witness["physical"]
    pose=fk("A",a,joints)
    if np.linalg.norm(pose.position-pos)>1e-10 or np.linalg.norm(pose.direction-np.array([-1.,0,0]))>1e-10:
        raise ValueError("independent source FK failed")
    records=[]
    for roll in (-360,-171,-90,0,90,217,360):
        co,si=cos(radians(roll)),sin(radians(roll))
        flange=pose.rotation@np.array(((1.,0,0),(0,co,-si),(0,si,co)))
        d=flange[:,0]
        p=pose.centers[-2]+a[2]*d
        residual=max(np.linalg.norm(p-pos),np.linalg.norm(d-pose.direction))
        if residual>1e-10 or roll==90 and np.linalg.norm(flange[:,1]-pose.rotation[:,1])<1:
            raise ValueError("coaxial spin changed the five-axis task")
        records.append({"spin_deg":roll,"tip_and_direction_residual":float(residual)})
    return records


def control_replay(physical):
    controls=read(physical/"control_points.json")
    seen=set()
    rows=[]
    for raw in controls:
        if set(raw)!={"abc","stops","p"}:
            raise ValueError("control physics cannot contain earlier verdicts or ray hints")
        q=physical_input(raw)
        if q.identity in seen:
            raise ValueError("repeated exact physical control")
        seen.add(q.identity)
        direct=read_point(raw["abc"],raw["stops"],raw["p"])
        full=full_pointing(q)
        if direct[0]!="Y" or full["strict_status"][0]!=direct[1] or not verify_full(q,full):
            raise ValueError("the independent full-pointing control disagreed")
        headings=[]
        for ray in ((-1,0,0),(1,0,0),(0,1,0)):
            direction=heading(q,ray)
            if not verify_heading(q,ray,direction):
                raise ValueError("the original independent directed inverse did not replay")
            headings.append(direction)
        if headings[0]["strict_status"]!="YES" or headings[2]["strict_status"][0]!=direct[1]:
            raise ValueError("expected independent legal reach and selected +Y check")
        rows.append({"physical":raw,"physical_id":q.identity,"direct":direct,"independent":full,
                     "headings":headings,"coaxial":check_coaxial(raw,headings[0]["witness"])})
    if len(rows)!=24:
        raise ValueError("incomplete physical line roster")
    return {"rows":rows,"counts":Counter(row["independent"]["strict_status"] for row in rows),
            "signed_headings":sum(len(r["headings"]) for r in rows),
            "coaxial_spins":sum(len(r["coaxial"]) for r in rows)}


def wide_fixture(a,b,c,elbow):
    """Construct both endpoint radii on both sheets using the original FK."""
    results=[]
    for q3 in (0,radians(float(elbow))):
        for sign in (-1,1):
            angle=0 if sign>0 else pi
            shoulder=(-atan2(b*sin(q3),a+b*cos(q3))+angle+pi)%(2*pi)-pi
            total=shoulder+q3
            fx,fz=sign*cos(total),sign*sin(total)
            wrist_yaw=atan2(0,fx)
            wrist_pitch=-atan2(fz,abs(fx))
            joints=[0,shoulder,q3,wrist_yaw,wrist_pitch]
            pose=fk("A",(a,b,c),joints)
            s=hypot(a+b*cos(q3),b*sin(q3))
            expected=np.array([sign*(s+c),0,0])
            desired=np.array([sign,0,0])
            residual=max(np.linalg.norm(pose.position-expected),np.linalg.norm(pose.direction-desired))
            if residual>1e-10:
                raise ValueError("independent original FK failed the wrist radial endpoint control")
            results.append({"q_deg":list(map(np.degrees,joints)),"xyz":expected.tolist(),
                            "desired":desired.tolist(),"source_fk_residual":float(residual)})
    return results


def sweep(physical):
    arms=read(physical)
    if len(arms)!=10 or {r["id"] for r in arms}!={f"{i:02}" for i in range(1,11)}:
        raise ValueError("missing physical original-arm roster")
    rows,controls=[],[]
    for arm in arms:
        if set(arm)!={"id","abc"}:
            raise ValueError("previous interval or answer leaked into sweep production")
        a,b,c=map(Q,arm["abc"])
        r0,f0=radial_sets(a,b,c)
        for elbow in (100,135,170, Q(137,1)):
            limits=[[-170,170],[-180,180],[-elbow,elbow],[-180,180],[-120,120]]
            mode=describe(limits,(a,b,c))
            if mode is None or mode["kind"]!="radial":
                raise ValueError("wide shoulder sweep failed its proven physical scope")
            reach,full=radial_sets(a,b,c,Q(elbow))
            endpoint_fk=wide_fixture(float(a),float(b),float(c),elbow)
            controls.append({"arm":arm["id"],"elbow_deg":int(elbow),"source_fk":endpoint_fk})
            if elbow==137:
                continue
            rows.append({"id":f"{arm['id']}-J3-{elbow}","arm":arm["id"],"elbow_deg":elbow,"abc":arm["abc"],
                         "stops":limits,"radial":{"R0":r0,"F0":f0,"RL":reach,"FL":full},
                         "field_scope":"analytic wrist-center shell, closed intervals"})
    return {"schema":"uru.02f5d.sweep.v1","rows":rows},controls


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--physical",type=Path,required=True)
    p.add_argument("--arms",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    args.out.mkdir()
    grids,maps=balanced_inventory(args.physical)
    forward=classify_windows(grids,maps,args.out/"balanced_masks",False)
    reverse=classify_windows(grids,maps,args.out/"reverse_masks",True)
    rows,pairs=balance_pair_check(grids,maps,args.out/"balanced_masks",args.out/"reverse_masks")
    write(args.out/"balanced.json",sealed({"schema":"uru.02f5d.balanced.v1","rows":rows,"pairs":pairs,
                                            "requests":6*89**3,"orders":[forward,reverse]}))
    controls=control_replay(args.physical)
    write(args.out/"controls.json",sealed(controls))
    wide,fk_samples=sweep(args.arms)
    write(args.out/"sweep.json",sealed(wide))
    write(args.out/"sweep-fk.json",sealed({"controls":fk_samples}))
    print("Verified",6*89**3,"physical comparison requests in both orders and",len(wide["rows"]),"radial sweep settings.")


if __name__ == "__main__":
    main()
