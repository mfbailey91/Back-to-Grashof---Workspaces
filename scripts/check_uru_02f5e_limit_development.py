#!/usr/bin/env python3
"""External development comparison after the 5E physical evidence is sealed."""
from argparse import ArgumentParser
from fractions import Fraction as Q
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f3.full import full_pointing,verify_full
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02f5e import narrow,typical_verify
from uru_02f5c_disk import file_hash,read,sealed,store_json
from uru_02f5e_limit_evidence import BOUND_POLICY,request


def reopen(path):
    item=read(path)
    if item!=sealed({k:v for k,v in item.items() if k!="sha256"}):
        raise ValueError(f"wrong evidence seal for {path}")
    return item


def compare_typical(expected, profile):
    original=expected["S90"].get("probe")
    if original is None:
        return []
    raw=original["tip"]
    q=request(profile,raw)
    independently=full_pointing(q,BOUND_POLICY)
    if not verify_full(q,independently):
        raise ValueError("independent old Typical worksheet control did not reopen")
    proved=typical_verify.receipt(profile,raw)
    return [{"point":raw,"reported":original["full"],"new":proved["full"],
             "independent":independently["strict_status"],"physical_id":q.identity,
             "proof":proved,"source_fallback":independently}]


def compare_narrow(expected, profile):
    if "tip" not in expected:
        return []
    output=[]
    for sheet in (1,-1):
        raw=list(map(Q,expected["tip"]))
        raw[0]*=sheet
        point=narrow.point(profile,raw,reach_fallback=True,blocked_search=True)
        output.append({"point":list(map(str,raw)),"reported":("YES" if sheet==1 else "UNSCORED"),
                       "new":point["full"]["grade"],"proof":point})
    return output


def main():
    p=ArgumentParser(description=__doc__)
    for flag in ("registry","evidence","external","out"):
        p.add_argument("--"+flag,type=Path,required=True)
    a=p.parse_args()
    summary=reopen(a.evidence/"summary.json")
    first=reopen(a.evidence/"forward.json")
    last=reopen(a.evidence/"reverse.json")
    if file_hash(a.registry)!=summary["registry_sha256"] or first["rows"]!=last["rows"][::-1]:
        raise ValueError("replayed development requires two compatible sealed physical traversals")
    names={s["case"]:s for s in summary["rows"]}
    if any(names[row["case"]]["proof_id"]!=digest(row) for row in first["rows"]):
        raise ValueError("wrong prior scientific summary payload")
    profiles={r["case"]:r for r in read(a.registry)["members"] if r["cohort"]=="primary"}
    old=[(name,read(a.external/(name+".json"))) for name in ("typical","narrow")]
    for label,reference in old:
        group="typical90" if label=="typical" else "narrow"
        expected_stops=reference["stops_deg"]["S90"] if label=="typical" else reference["stops_deg"]
        report=[]
        for row in reference["rows"]:
            key=row["id"]+"-"+group
            physical=profiles[key]["physical"]
            reduced=five_axis(physical)
            if reduced["stops"]!=expected_stops or tuple(map(Q,reduced["abc"]))!=tuple(map(Q,row["abc"])):
                raise ValueError("development comparison mixed physical mechanisms")
            checks=compare_typical(row,physical) if label=="typical" else compare_narrow(row,physical)
            grade=row["S90"]["status"] if label=="typical" else row["status"]
            reopened=names[key]["status"]
            report.append({"case":key,"development_existence":grade,"sealed_existence":reopened,
                           "control_probes":checks,
                           "match":grade==reopened and all(result["reported"] in ("UNSCORED",result["new"])
                                                         and ("independent" not in result
                                                              or result["independent"]==result["new"])
                                                         for result in checks)})
        store_json(a.out/(label+".json"),sealed({"cohort":label,"development_is_external":True,
                   "rows":report,"matched":sum(item["match"] for item in report),
                   "development_sha256":file_hash(a.external/(label+".json")),"prior_science":summary["sha256"]}))
        print(label,sum(r["match"] for r in report),"/",len(report),flush=True)


if __name__=="__main__":
    main()
