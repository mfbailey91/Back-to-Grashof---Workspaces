"""Exact matrix controls with parent or delivered artifacts supplied by the runner."""
from os import environ
from pathlib import Path
from shutil import copy2, copytree
from types import SimpleNamespace

import pytest

from grashof_workspace.pointing_families.uru_02f5e.gallery_build import script
from grashof_workspace.pointing_families.uru_02g_atlas.run_state import seal as legacy_seal
from grashof_workspace.pointing_families.uru_02g1 import dependencies,gallery,records,verify_records


def env_path(name):
    value=environ.get(name)
    if value is None:
        pytest.skip(f"{name} is required for this artifact-dependent matrix control")
    result=Path(value)
    if not result.is_dir():
        pytest.skip(f"missing artifact directory {result}")
    return result


@pytest.fixture(scope="module")
def context():
    base=Path(__file__).resolve().parents[1]
    return SimpleNamespace(source=base,parent=env_path("URU02G1_NEGATIVE_PARENT"),
                          kit=env_path("URU02G1_NEGATIVE_KIT"),
                          output=env_path("URU02G1_NEGATIVE_RUN"),
                          code=dependencies.source_fingerprint(base),workers=1)


def test_m01_different_source_tree_stops_before_output(tmp_path,monkeypatch):
    base=Path(__file__).resolve().parents[1]
    kit=env_path("URU02G1_NEGATIVE_KIT")
    parent=env_path("URU02G1_NEGATIVE_PARENT")
    git=dependencies.git

    def forged(source,*args):
        actual=git(source,*args)
        if args==("rev-parse",dependencies.BASE+"^{tree}"):
            assert actual==dependencies.BASE_TREE
            return dependencies.REVIEWED_TREE
        return actual

    output=tmp_path/"wrong-source"
    monkeypatch.setattr(dependencies,"git",forged)
    with pytest.raises(ValueError,match="parent source pin or workflow-only ancestry differs"):
        dependencies.load_context(base,kit,parent,output,output.name,1)
    assert not output.exists()


@pytest.mark.parametrize("mutation,stage", [("M03","G3"),("M04","F1a")],ids=("M03","M04"))
def test_resealed_historical_gate_does_not_substitute_summary(tmp_path,context,mutation,stage):
    source=context.parent/"stages"/stage
    candidate=tmp_path/stage
    candidate.mkdir()
    for name in verify_records.ROSTERS[stage]:
        copy2(source/name,candidate/name)
    value=dict(records.unseal(records.read(source/"stage.json")))
    if mutation=="M03":
        checked=verify_records.g3_science(records.read(candidate/"topology.json"))
        assert checked["summary"]["decisions"]=={"ACCEPT":51,"PARTIAL":57}
        value["result"]["decision"]="ACCEPT"
        value["result"]["summary"]["decisions"]={"ACCEPT":108}
    else:
        checked=verify_records.foundation_science(candidate,context.source)
        assert checked["work"]["tests"]==10
        value["result"]["work"]["tests"]=1000
    records.write(candidate/"stage.json",legacy_seal(value))
    with pytest.raises(ValueError,match="historical scientific summary differs"):
        verify_records.check_claim(stage,candidate,context.parent/"stages",checked)


@pytest.fixture(scope="module")
def delivered(context):
    selected=environ.get("URU02G1_NEGATIVE_ATLAS")
    stage=Path(selected).absolute() if selected else context.output/"stages/C08"
    if not all((stage/item).is_file() for item in ("atlas/manifest.json","atlas/atlas.json","atlas/atlas-data.js")):
        pytest.skip("the current C08 atlas has not been built")
    template=context.source/"docs/paper/interactive/uru_joint_workspace_atlas_02g1/atlas.js"
    if records.sha(template)!=records.sha(stage/"atlas/atlas.js"):
        pytest.skip("delivered browser program is from a different source generation")
    return stage


def reseal_atlas(root,document,*,javascript_only=False):
    if not javascript_only:
        records.write(root/"atlas.json",document)
    script(root/"atlas-data.js","UruAtlas",document)
    result=records.unseal(records.read(root/"manifest.json"))
    result["atlas"]=records.sha(root/"atlas.json")
    result["files"]=records.inventory(root,exclude=("manifest.json",))
    records.write(root/"manifest.json",records.sealed(result))


def test_m24_stale_counts_do_not_admit_current_meshes(tmp_path,context,delivered):
    root=copytree(delivered/"atlas",tmp_path/"atlas")
    document=records.read(root/"atlas.json")
    cases={row["case"]:row for row in document["cases"]}
    for case,count in (("02-narrow",21),("06-narrow",23),("10-narrow",17)):
        layer=cases[case]["layers"]["FL"]
        assert layer["material_components"]==gallery.SIGNED[case]
        layer["material_components"]=count
    reseal_atlas(root,document)
    with pytest.raises(ValueError,match="atlas evidence or shell inventory mismatch"):
        gallery.check_atlas(root,context)


def test_m25_js_only_change_rejected_after_resealing(tmp_path,context,delivered):
    root=copytree(delivered/"atlas",tmp_path/"atlas")
    document=records.read(root/"atlas.json")
    document["scope"]="Substituted Javascript payload"
    reseal_atlas(root,document,javascript_only=True)
    with pytest.raises(ValueError,match="actual atlas JS and JSON payload differ"):
        gallery.check_atlas(root,context)


def test_m26_primary_control_relabel_rejected_after_resealing(tmp_path,context,delivered):
    root=copytree(delivered/"atlas",tmp_path/"atlas")
    document=records.read(root/"atlas.json")
    first=next(row for row in document["cases"] if row["cohort"]=="primary")
    first["cohort"]="control"
    reseal_atlas(root,document)
    with pytest.raises(ValueError,match="atlas case or physical cohort differs"):
        gallery.check_atlas(root,context)


def browser_artifact(context,delivered):
    pointer=delivered/"delivery.json"
    if not pointer.is_file() or records.read(pointer)["status"]!="ACCEPT":
        pytest.skip("no accepted disconnected browser replay")
    raw=delivered/"browser/browser.json"
    if not raw.is_file():
        pytest.skip("the actual browser JSON is unavailable")
    stage=records.unseal(records.read(delivered/"stage.json")) if (delivered/"stage.json").is_file() else None
    if stage is not None:
        assert stage["files"]["browser/browser.json"]==records.sha(raw)
    delivery=records.read(pointer)
    bound=records.read(raw)
    assert bound["atlas_sha256"]==delivery["atlas_sha256"]==records.read(delivered/"atlas/manifest.json")["sha256"]
    return delivery,bound


def test_m27_actual_missing_asset_offline_check_and_hidden_exports(context,delivered):
    _, browser=browser_artifact(context,delivered)
    assert "missing asset" in browser["checked"]
    assert "offline path with spaces" in browser["checked"]
    assert browser["external_requests"]==[] and browser["errors"]==[]
    assert len(browser["routes"])==40


def test_m29_stale_browser_report_rejected_even_when_wrapper_is_current(tmp_path,context,delivered):
    delivery,browser=browser_artifact(context,delivered)
    if records.read(delivered/"atlas/atlas.json")["source"]!=records.digest(context.code):
        pytest.skip("atlas was built with a different source fingerprint")
    stage=tmp_path/"stale-browser-stage"
    stage.mkdir()
    (stage/"atlas").symlink_to(delivered/"atlas",target_is_directory=True)
    (stage/"URU_02G1_Offline_Atlas.zip").symlink_to(delivered/"URU_02G1_Offline_Atlas.zip")
    records.write(stage/"delivery.json",delivery)
    (stage/"browser").mkdir()
    alternate=records.digest({"different_atlas":browser["atlas_sha256"],"unchanged_routes":browser["routes"]})
    assert alternate!=delivery["atlas_sha256"]
    records.write(stage/"browser/browser.json",{**browser,"atlas_sha256":alternate})
    with pytest.raises(ValueError,match="browser receipt is for a different atlas"):
        gallery.read_stage(stage,context,{})


@pytest.mark.parametrize("mutation,tip,wrong,strict",[
    ("M10",(".2",".002",".02"),"YES","NO"),
    ("M11",("1.25","0","0"),"NO","YES"),
],ids=("M10","M11"))
def test_blind_false_grade_meets_opposite_exact_receipt(mutation,tip,wrong,strict):
    from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS,BASE,profile
    from grashof_workspace.pointing_families.uru_02g1 import points,point_stage

    physical=profile(ARMS["06"],BASE)
    job=(physical,tip)
    proof=point_stage.independent(job)
    reference=point_stage.verify_blind(job,proof)
    assert reference==strict
    absent={"combined":wrong,**points.request(physical,tip)}
    summary=point_stage.statistics([], [absent], [reference], [], {})
    assert summary["blind_conflicts"]==[{key:absent[key] for key in ("physical_id","request","tip")}]
    assert summary["wrong_label_controls"][wrong]==absent["request"]


def test_m13_resealed_prepared_policy_rejected_and_original_still_opens(context):
    from grashof_workspace.pointing_families.uru_02g1 import prepared,timings
    from grashof_workspace.pointing_families.uru_02g1.archived_point_inputs import open_inputs

    with open_inputs(context) as inputs:
        registry,topology,_,_=timings.state(inputs)
        stored=context.output/"stages/C03/prepared-table.json"
        packet=records.read(stored) if stored.is_file() else prepared.prepare(registry,topology)
        accepted=prepared.load(packet,registry,topology)
        changed=records.unseal(packet)
        changed["policy"]={**changed["policy"],"fallback":"neighbor-grade"}
        with pytest.raises(ValueError,match="wrong prepared evidence version, source or policy"):
            prepared.load(records.sealed(changed),registry,topology)
        assert prepared.load(packet,registry,topology)==accepted


@pytest.mark.parametrize("mutation",["M14","M15"],ids=["M14","M15"])
def test_authenticated_full_timing_batch_mutations(context,mutation):
    from grashof_workspace.pointing_families.uru_02f5f import baseline as io
    from grashof_workspace.pointing_families.uru_02g1 import timings
    from grashof_workspace.pointing_families.uru_02g1.archived_point_inputs import open_inputs

    stage=context.output/"stages/C03"
    file=stage/"timings.jsonl.gz"
    if not file.is_file():
        pytest.skip("the complete C03 timing records are not published")
    if (stage/"stage.json").is_file():
        binding=records.unseal(records.read(stage/"stage.json"))
        assert binding["files"][file.name]==records.sha(file)
    schedule=timings.frozen_schedule(context)
    trial=next(io.read_stream(file))
    mode="reference"
    raw=trial["measurements"][mode]
    original=raw["batches"][0]["samples"]
    assert len(original)==len(schedule[0][1])>1
    if mutation=="M14":
        raw["batches"][0]["samples"]=original[:1]
        reason="wrong timing batch or sample count"
    else:
        original[0]["request"]=original[1]["request"]
        original[0]["physical"]=original[1]["physical"]
        reason="timing row detached from ordered physical request"
    with open_inputs(context) as inputs:
        state=timings.state(inputs)
        with pytest.raises(ValueError,match=reason):
            timings.verify_run(raw,mode,1,schedule,{},"",state)


def test_m16_skip_batch_and_duplicate_another_with_same_file_count(tmp_path,monkeypatch):
    import numpy as np
    from fractions import Fraction as Q
    from gzip import compress
    from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES,make_profile,physical_id
    from grashof_workspace.pointing_families.uru_02g1 import recover08

    physical=make_profile((Q(".9"),Q(".7"),Q("1.4")),CLASSES["narrow"])
    member={"physical":physical,"physical_id":physical_id(physical)}
    ticks=np.array([[6,0,0],[7,0,0]],dtype=np.int64)
    grid=SimpleNamespace(denominator=1,coordinates=lambda: ticks,wire=lambda: {"fixture":True},
                         ticks=([6,7],[0],[0]))
    monkeypatch.setattr(recover08,"LEVELS",(44,))
    monkeypatch.setattr(recover08,"POLICY",1)
    monkeypatch.setattr(recover08,"authority",lambda _: (tmp_path,member))
    monkeypatch.setattr(recover08,"assignments",
                        lambda *_: (grid,np.array([ord("O"),ord("O")],np.uint8),np.array([0,1])))
    (tmp_path/"L44-grades.txt.gz").write_bytes(compress(b"OO",mtime=0))
    work=tmp_path/"batch-inventory"
    work.mkdir()
    paths=[work/"L44-00000.json.gz",work/"L44-00001.json.gz"]
    actual=recover08.complete(tmp_path,work,1,only_verify=False)
    assert actual[2]["44"]["batch_count"]==2
    assert recover08.complete(tmp_path,work,1,only_verify=True)[2]==actual[2]
    paths[1].write_bytes(paths[0].read_bytes())
    with pytest.raises(ValueError,match="detached reach batch"):
        recover08.complete(tmp_path,work,1,only_verify=True)


def test_m20_old_arm02_export_and_resealed_new_flags_fail(context):
    from fractions import Fraction as Q
    import numpy as np
    from grashof_workspace.pointing_families.uru_02f5e import typical_verify
    from grashof_workspace.pointing_families.uru_02g_atlas import mesh_checks
    from grashof_workspace.pointing_families.uru_02g1 import geometry_audit_stage as audit

    source,cases=audit.atlas(context)
    base=cases["02-typical90"]
    mesh=audit.reopened(source,base,"RL")
    tris=mesh.vertices[mesh.faces]
    import csv
    conflicts=0
    with (context.kit/"contracts/edge_inputs.csv").open(newline="") as reader:
        for row in csv.DictReader(reader):
            if (row["case"],row["layer"])!=("02-typical90","RL"):
                continue
            tip=tuple(Q(row[axis+"m"]) for axis in "xyz")
            grade=typical_verify.read_point(base["physical"],tip)[0]
            winding=abs(mesh_checks.winding(np.array(list(map(float,tip))),tris))
            if (grade=="NO" and abs(winding-1)<1e-6) or (grade=="YES" and winding<1e-6):
                conflicts+=1
                break
    assert conflicts
    original={"case":"02-typical90","layer":"RL","qualification":"partial",
              "physical_id":base["physical_id"],"mesh":base["layers"]["RL"]["mesh"]}
    stale={**original,"qualification":"qualified-sampled"}
    with pytest.raises(ValueError,match="reclassified"):
        audit.verify_attachment_roster([stale],[original])
