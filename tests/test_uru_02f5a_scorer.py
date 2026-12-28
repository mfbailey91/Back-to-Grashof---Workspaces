from copy import deepcopy
import gzip
import json

import pytest

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from run_uru_02f5_campaign import evaluate, initialize
from score_uru_02f5a_campaign import RegradeError, open_campaign, physical_rows, totals


@pytest.fixture(scope="module")
def proofs():
    initialize(True)
    rows=[]
    for tag,yaw,position in [("decisive-yes",15,"1"),("decisive-no",14,"1"),
                             ("P155-NZ",13,"-91267209/101000000")]:
        residual=tag=="P155-NZ"
        row={"id":tag,"profile":tag,"condition":"finite","request":{
            "abc":["4/3","2/3","1/5"] if residual else ["1","1","1/4"],
            "p":[position,"0","921891/5050000" if residual else "0"],
            "stops":[[-yaw,yaw],[-170,170],[[-175,-120],[120,175]] if residual else
                     [[-140,-100],[100,140]],[-165,165],[-165,165]]
        }}
        rows.append((row,*evaluate(row)))
    assert [summary["native"] for _,summary,_ in rows]==["YES","NO","OPEN"]
    return rows


def sealed_fixture(path,controls,rows,packets,summary_edit=None):
    input_id=digest(controls)
    summary={"rows":rows,"candidate":True,"policy":"stock-192-depth5-automatic-384",
             "counts":totals(rows),"input_seal":input_id}
    if summary_edit is not None:
        summary_edit(summary)
    (path/"input-seal.json").write_bytes(encoded({"requests":len(controls),"physical_inputs":input_id}))
    with gzip.open(path/"receipts.jsonl.gz","wb") as stream:
        for packet in packets:
            stream.write(encoded(packet))
    (path/"summary.json").write_bytes(encoded(summary))


@pytest.mark.parametrize(("tested","original","alter","mention"),[
    ("M01","OPEN","YES","new_analytical"),
    ("M02","YES","NO","native"),
    ("M02","NO","YES","native"),
])
def test_false_grades_fail_after_resealing(tmp_path,proofs,tested,original,alter,mention):
    source=next(r for r in proofs if r[1]["native"]==original)
    control,parent,packet=source
    original_summary=deepcopy(parent)
    sealed_fixture(tmp_path,[control],[original_summary],[packet])
    assert open_campaign(tmp_path,[control],"ordered",False)[control["id"],"finite"]["native"]==original
    changed={**parent,"native":alter}
    if tested=="M01":
        changed["new_analytical"]=alter
    for reverse in (False,True):
        sealed_fixture(tmp_path,[control],[changed],[packet])
        with pytest.raises(RegradeError,match=mention):
            open_campaign(tmp_path,[control],"ordered",reverse)


@pytest.mark.parametrize(("edit","expected"),[
    ("different-stops","physical request"),
    ("swap-lengths","physical request"),
    ("units","physical request"),
    ("drop","missing proof"),
    ("duplicate","physical request"),
    ("reverse-label","physical input seal"),
    ("policy","fallback policy|proof reader"),
    ("visited","cells"),
    ("method","previous_spatial"),
    ("reason","native_reason"),
    ("base","base_status"),
    ("position","position"),
    ("alter-witness","proof reader"),
    ("manual-heading","proof reader|nonautomatic"),
])
def test_each_bad_scope_is_rejected(tmp_path,proofs,edit,expected):
    controls,rows,packets=[deepcopy(list(column)) for column in zip(*proofs,strict=True)]
    reverse=False
    if edit=="different-stops":
        packets[0]=packets[1]
    elif edit=="swap-lengths":
        packets[2]["request"]["request"]["abc"].reverse()
    elif edit=="units":
        packets[0]["request"]["request"]["units"]="radians"
    elif edit=="drop":
        packets.pop()
    elif edit=="duplicate":
        packets[1]=packets[0]
    elif edit=="reverse-label":
        reverse=True
    elif edit=="policy":
        packets[2]["point"]["effective_full"]["base"]["policy"]["depth"]=8
    elif edit=="visited":
        rows[2]["cells"]+=1
    elif edit=="method":
        rows[2]["previous_spatial"]="YES"
    elif edit=="reason":
        rows[2]["native_reason"]="forged conclusion"
    elif edit=="base":
        rows[2]["base_status"]="YES"
    elif edit=="position":
        rows[2]["position"]["strict_status"]="NO" if rows[2]["position"]["strict_status"]=="YES" else "YES"
    elif edit=="alter-witness":
        packets[0]["point"]["checked_position"]["request_id"]="0"*64
    elif edit=="manual-heading":
        packets[0]["point"]["identities"]["selected_ray"]=[1,0,0]
    sealed_fixture(tmp_path,controls,rows,packets)
    with pytest.raises(RegradeError,match=expected):
        open_campaign(tmp_path,controls,"ordered",reverse)


def test_timing_does_not_change_scientific_rows(tmp_path,proofs):
    controls,rows,packets=[deepcopy(list(column)) for column in zip(*proofs,strict=True)]
    sealed_fixture(tmp_path,controls,rows,packets)
    before=open_campaign(tmp_path,controls,"ordered",False)
    rows[1]["seconds"]+=100
    sealed_fixture(tmp_path,controls,rows,packets)
    assert open_campaign(tmp_path,controls,"ordered",False)==before


def test_physical_manifest_rejects_reference_fields(tmp_path,proofs):
    row=proofs[0][0]
    (tmp_path/"profiles.json").write_text(json.dumps([
        {"id":row["profile"],"abc":row["request"]["abc"],"stops":row["request"]["stops"]}]))
    (tmp_path/"tips.json").write_text(json.dumps([{"id":"X","profile":row["profile"],
                                                "p":row["request"]["p"],"heading":[-19,0,10]}]))
    with pytest.raises(RegradeError,match="physical tip fields"):
        physical_rows(tmp_path)
