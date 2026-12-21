#!/usr/bin/env python3
"""Build and reopen continuous 02F.5F topology evidence from a sealed registry."""
from argparse import ArgumentParser
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f5e.registry import load, read_registry
from grashof_workspace.pointing_families.uru_02f5f import scope, verify_domain, verify_topology


SCHEMA="uru.02f5f.topology-study.v1"


def profiles(registry):
    result={}
    for row in registry["members"]:
        try:
            arm,_=verify_topology.scope(row["physical"])
        except (IndexError,KeyError,TypeError,ValueError):
            continue
        if arm in result:
            raise ValueError("calibrated Narrow mechanism duplicated in physical registry")
        result[arm]=row["physical"]
    if set(result)!={"02","06","10"}:
        raise ValueError("missing intended sealed Narrow scope")
    return result


def admitted_profile(physical, cover, points, common, catalog):
    proof=verify_topology.reopen(physical,cover)
    expected={"positive","negative-central"}
    if proof["arm"]!="02":
        expected.update(("negative-upper","negative-lower"))
    observed=set()
    for row in points:
        verify_topology.verify_witness(physical,row)
        if row["band"] in observed:
            raise ValueError("repeated component witness")
        observed.add(row["band"])
    if observed!=expected:
        raise ValueError("component nonemptiness evidence is incomplete")
    positive=next(item for item in points if item["band"]=="positive")
    query=scope.request(physical,positive["tip"],registry=catalog)
    if common["grade"]!="YES" or not verify_domain.verify(query,common):
        raise ValueError("global yaw, radial, positive shoulder or simultaneous-wrist premise did not reopen")
    return {**proof,"verified_witnesses":len(observed),"component_count":len(expected),
            "common_guard_proof":common["sha256"],
            "gate":"PASS","scope":"fixed-tip full-pointing component count under six calibrated Narrow stops"}


def collect(registry_path):
    from grashof_workspace.pointing_families.uru_02f5f import domain, topology
    registry=read_registry(registry_path)
    output={}
    catalog=scope.load_registry(registry_path)
    for arm,physical in profiles(registry).items():
        cover=topology.produce(physical)
        samples=topology.witnesses(physical)
        positive=next(item for item in samples["witnesses"] if item["band"]=="positive")
        common=domain.produce(scope.request(physical,positive["tip"],registry=catalog))
        output[arm]={"cover":cover,**samples,"common_guard":common,
                     "checked":admitted_profile(physical,cover,samples["witnesses"],common,catalog)}
    body={"schema":SCHEMA,"registry":registry["sha256"],"profiles":output}
    return {**body,"sha256":digest(body)}


def verify_package(registry_path,packet):
    registry=read_registry(registry_path)
    selected=profiles(registry)
    if (packet["schema"]!=SCHEMA or packet["registry"]!=registry["sha256"]
            or set(packet["profiles"])!=set(selected)
            or packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})):
        raise ValueError("topology evidence detached from exact physical roster")
    admissions={}
    catalog=scope.load_registry(registry_path)
    for arm,physical in selected.items():
        fact=packet["profiles"][arm]
        found=admitted_profile(physical,fact["cover"],fact["witnesses"],fact["common_guard"],catalog)
        if found!=fact["checked"]:
            raise ValueError("topology report differs from independent reduction")
        admissions[arm]=found
    return admissions


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=("produce","verify"))
    parser.add_argument("--registry",type=Path,required=True)
    parser.add_argument("--packet",type=Path,required=True)
    args=parser.parse_args()
    if args.stage=="produce":
        packet=collect(args.registry)
        with args.packet.open("xb") as stream:
            stream.write(encoded(packet))
    else:
        packet=load(args.packet)
    checked=verify_package(args.registry,packet)
    print({arm:row["component_count"] for arm,row in checked.items()})


if __name__=="__main__":
    main()
