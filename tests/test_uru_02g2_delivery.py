"""Semantic delivery controls on the verified current assets when available."""
from pathlib import Path
from shutil import copytree
import os
import subprocess
import sys
from zipfile import ZipFile

import pytest

from grashof_workspace.pointing_families.uru_02g2 import gallery_stage, records, release


def test_m37_reach_is_aggregated_from_the_same_physical_tip():
    p = ["0","0","0"]
    records_at_tip=[
        {"p":p,"ray":[1,0,0],"direction":"YES","pose":True,"proof":True,"reach":"YES","full":"NO"},
        {"p":["0/3","0","0"],"ray":[0,1,0],"direction":"NO","pose":None,"proof":True,"reach":"NO","full":"NO"},
    ]
    result=gallery_stage.aggregate_positions("physical",records_at_tip)
    assert len(result)==1 and result[0]["reach"]=="YES" and result[0]["full"]=="NO"
    swapped=gallery_stage.aggregate_positions("physical",records_at_tip[::-1])
    assert result==swapped


def test_conflicting_decisive_valid_evidence_stays_visible():
    entries=[
        {"p":["1","0","0"],"ray":[1,0,0],"direction":"YES","pose":True,"proof":True,
         "full":"YES","full_proof":True},
        {"p":["1","0","0"],"ray":[0,1,0],"direction":"NO","proof":True},
    ]
    assert gallery_stage.aggregate_positions("physical",entries)[0]["full"]=="CONFLICT"


@pytest.fixture(scope="module")
def delivered():
    root=os.environ.get("URU02G2_TEST_RUN")
    if not root:
        pytest.skip("final research atlas required for this semantic mutation")
    stage=Path(root)/"stages/D09"
    if not (stage/"atlas/manifest.json").exists() or records.read(stage/"browser.json").get("status")=="BLOCKED":
        pytest.skip("actual final offline browser receipt unavailable")
    return stage


@pytest.mark.parametrize("change",["error","downloads","witness","screenshots","inspection"],ids=["M34","M35_downloads","M35_polar","M35_screenshots","M35_inspection"])
def test_browser_receipt_fails_each_resealed_delivery_substitution(delivered,tmp_path,change):
    atlas=delivered/"atlas"
    gallery_stage.checked_browser(delivered,atlas)
    copytree(delivered/"browser",tmp_path/"browser")
    report=records.read(delivered/"browser.json")
    if change=="error":
        report["errors"]=["forced regression"]
    elif change=="downloads":
        report["exports"]=[]
    elif change=="witness":
        report["polar_witness"]=None
    elif change=="screenshots":
        report["screenshots"]=[]
    else:
        report["checked"].remove("exact coordinate reentry")
    records.write(tmp_path/"browser.json",report)
    with pytest.raises(ValueError):
        gallery_stage.checked_browser(tmp_path,atlas)


def test_m29_missing_registered_edge_is_invalid(tmp_path):
    run,kit=os.environ.get("URU02G2_TEST_RUN"),os.environ.get("URU02G2_TEST_KIT")
    if not run or not kit:
        pytest.skip("current serialized edge ledger required")
    rows=(Path(run)/"stages/D08/edges_js.jsonl").read_bytes().splitlines(keepends=True)
    assert len(rows)==618
    modified=tmp_path/"missing-triangle-observation.jsonl"
    modified.write_bytes(b"".join(rows[1:]))
    checked=subprocess.run([sys.executable,str(Path(kit)/"edge/check_edges.py"),"--include-legacy",
                            "--format","JS","--candidate",str(modified)],capture_output=True)
    assert checked.returncode==2


def test_m41_resealed_outer_archive_with_missing_dependency_is_rejected(tmp_path):
    atlas="run/stages/D09/URU_02G2_Offline_Atlas.zip"
    content=b"fictional archive asset used only in the omission regression"
    file=tmp_path/"candidate.zip"
    answer={"schema":"uru.02g2.portable.v1","files":{atlas:__import__("hashlib").sha256(content).hexdigest()},
            "nested":[atlas]}
    with ZipFile(file,"w") as archive:
        archive.writestr(atlas,content)
        archive.writestr("manifest.json",records.encoded(records.sealed(answer)))
    with pytest.raises(ValueError,match="nested dependency"):
        release.verify_archive(file,tmp_path/"extract")


def test_m43_reusing_one_output_is_not_independent(tmp_path):
    second=tmp_path/"alias"
    second.symlink_to(tmp_path,target_is_directory=True)
    with pytest.raises(ValueError,match="cannot also"):
        release.compare(tmp_path,second,{}, {})


def test_m44_scientific_report_keeps_exact_held_profile_during_presentation(tmp_path):
    class Context:
        authority={}
        code={}
    scope=records.result("D07",[
        records.claim("component","ACCEPT","verified",physical="yes",proof=("a.json",)),
        records.claim("component","PARTIAL","clipped event unknown",physical="unknown",proof=("b.json",)),
    ],{"topology_profiles":2})
    cohort={}
    for stage in ("D02","D03","D07","D08","D09"):
        science=scope if stage=="D07" else records.result(stage,[records.claim(stage,"ACCEPT","check")],
            {"rows_per_format":618,"finite_checker":{"JS":1,"OBJ":1}} if stage=="D08" else {})
        cohort[stage]={"science":science,"science_sha256":records.digest(science)}
    rendered=release.reports(Context(),cohort)
    prior=rendered["claims.json"]
    for name, content in rendered.items():
        (tmp_path/name).write_bytes(prior.replace(b"unknown",b"erased!") if name=="claims.json" else content)
    assert b"unknown" in rendered["OPEN_ISSUES.md"] and b"b.json" in rendered["OPEN_ISSUES.md"]
    with pytest.raises(ValueError,match="published report loses"):
        release.read_stage(tmp_path,Context(),cohort)
