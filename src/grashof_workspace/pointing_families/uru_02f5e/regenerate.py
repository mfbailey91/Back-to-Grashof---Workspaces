"""Check physical registration, equivalent controls and the original dimensional features."""
from pathlib import Path

from ..uru_02f.request import digest
from ..uru_02f5d.balanced import radial_sets
from .model import pose_receipt, registry_models
from .radial_admission import check_radial
from .registry import build, choose_pose, compare_frozen, load, make_profile, reduced_key, write


def radial_record(physical, elbow):
    abc=physical["abc"]
    R0,F0=radial_sets(*abc)
    RL,FL=radial_sets(*abc,elbow)
    return {"R0":R0, "F0":F0, "RL":RL, "FL":FL}


def admit_controls(registry,sweep):
    content={key:value for key,value in sweep.items() if key!="sha256"}
    if sweep["sha256"]!=digest(content) or len(sweep["rows"])!=30:
        raise ValueError("detached historical elbow authority")
    arms=registry["arms"]
    aliases={}
    radial={}
    variations={}
    counts={"wide":0,"typical180":0}
    for row in sweep["rows"]:
        if row["arm"] not in arms or row["elbow_deg"] not in (100,135,170):
            raise ValueError("unexpected historical sweep profile")
        expected=make_profile(arms[row["arm"]]["abc"],
                              [[-170,170],[-180,180],[-row["elbow_deg"],row["elbow_deg"]],
                               [-180,180],[-120,120],[-360,360]])
        claim=make_profile(row["abc"],row["stops"]+[[-360,360]])
        if reduced_key(expected)!=reduced_key(claim):
            raise ValueError("historical sweep length or physical stops changed")
        check_radial({**row,"cohort":"sweep"})
        joints=choose_pose(claim["stops_deg"])
        variations[row["id"]]={"physical":claim,"pose":pose_receipt(claim,joints),
                               "radial":row["radial"],"key":reduced_key(claim)}
    for member in registry["members"]:
        kind=member["profile"]
        if kind not in counts:
            continue
        physical=member["physical"]
        elbow=physical["stops_deg"][2][1]
        current=radial_record(physical,elbow)
        radial[member["case"]]=check_radial({"cohort":"sweep","abc":physical["abc"],
                                            "stops":physical["stops_deg"][:5], "elbow_deg":elbow,"radial":current})
        counts[kind]+=bool(current["FL"])
        if kind=="typical180":
            old=member["arm"]+"-J3-135"
            if member["reduced_key"]!=variations[old]["key"] or current!=variations[old]["radial"]:
                raise ValueError("open-shoulder control does not match one exact elbow study member")
            aliases[member["case"]]=old
    return {"schema":"uru.02f5e.radial-admission.v1","radial":radial,"aliases":aliases,
            "historical_sweep":variations,"counts":counts}


def prepare(arms, proposal, models, historical, output):
    registry=build(Path(arms).read_bytes())
    compare_frozen(registry,load(proposal))
    result=registry_models(registry, models)
    radial=admit_controls(registry,load(historical))
    output.mkdir()
    for name,packet in (("registry",registry),("models",result),("radial",radial)):
        write(output/(name+".json"),{**packet,"sha256":digest(packet)})
    return registry


def footer(packet):
    return {**packet,"sha256":digest(packet)}
