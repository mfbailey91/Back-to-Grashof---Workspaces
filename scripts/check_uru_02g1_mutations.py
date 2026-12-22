#!/usr/bin/env python3
"""Run and account for the 29 registered 02G.1 mutations from actual tests."""
from argparse import ArgumentParser
from ast import FunctionDef,parse
from collections import Counter
import csv
from os import environ,pathsep
from pathlib import Path
import subprocess
import sys
from xml.etree import ElementTree

from grashof_workspace.pointing_families.uru_02g1 import records


ROOT=Path(__file__).resolve().parents[1]
SCHEMA="uru.02g1.mutation-evidence.v1"
MATRIX="contracts/mutation_matrix.csv"


def test(file,test_name):
    return f"tests/test_uru_02g1_{file}.py::{test_name}"


def control(name):
    return test("mutation_controls",name)


def known_bindings():
    same_point=test("points","test_detached_tip_and_cached_answer_mutations")
    fake_timing=test("points","test_timing_shape_and_order_are_enforced")
    fully={
        "M01":control("test_m01_different_source_tree_stops_before_output"),
        "M02":test("records","test_symlink_output_alias_is_rejected_before_writes"),
        "M03":control("test_resealed_historical_gate_does_not_substitute_summary[M03]"),
        "M04":control("test_resealed_historical_gate_does_not_substitute_summary[M04]"),
        "M05":test("records","test_transitive_helper_change_invalidates_fingerprint"),
        "M06":test("records","test_resume_requires_evidence"),
        "M07":same_point,"M08":same_point,"M09":same_point,
        "M10":control("test_blind_false_grade_meets_opposite_exact_receipt[M10]"),
        "M11":control("test_blind_false_grade_meets_opposite_exact_receipt[M11]"),
        "M12":test("points","test_transfer_rejects_shoulder_sign_and_wrist_changes"),
        "M13":control("test_m13_resealed_prepared_policy_rejected_and_original_still_opens"),
        "M14":control("test_authenticated_full_timing_batch_mutations[M14]"),
        "M15":control("test_authenticated_full_timing_batch_mutations[M15]"),
        "M16":control("test_m16_skip_batch_and_duplicate_another_with_same_file_count"),
        "M17":test("meshes","test_reach08_rejects_relabel_of_unattempted_tick_as_proven_no"),
        "M18":test("meshes","test_dropped_root_is_rejected_after_rebuilding_the_report"),
        "M19":test("meshes","test_closed_patch_has_exactly_one_endpoint_vertex_at_each_pole_and_manifold_seams"),
        "M20":control("test_m20_old_arm02_export_and_resealed_new_flags_fail"),
        "M21":test("meshes","test_reversed_cavity_is_rejected_despite_closed_edge_incidence"),
        "M22":test("c07","test_only_full_axis_cannot_be_replaced_by_near_turn"),
        "M23":test("c07","test_delete_join_witness_rejects_corridor_count"),
        "M24":control("test_m24_stale_counts_do_not_admit_current_meshes"),
        "M25":control("test_m25_js_only_change_rejected_after_resealing"),
        "M26":control("test_m26_primary_control_relabel_rejected_after_resealing"),
        "M27":control("test_m27_actual_missing_asset_offline_check_and_hidden_exports"),
        "M28":test("records","test_nested_archive_omission_with_resealed_outer_metadata"),
        "M29":control("test_m29_stale_browser_report_rejected_even_when_wrapper_is_current"),
    }
    related={
        "M03":test("records","test_resume_rejects_resealed_result"),
        "M04":test("records","test_resume_rejects_resealed_result"),
        "M13":test("points","test_returned_preparation_policy_is_isolated"),
        "M14":fake_timing,"M15":fake_timing,
        "M16":test("meshes","test_reach08_batches_reject_translated_ticks_and_omissions"),
        "M20":test("meshes","test_02_local_reach_hole_survives_and_stale_qualified_metadata_is_rejected"),
    }
    return fully,related


def available(selector):
    file,name=selector.split("::")
    path=ROOT/file
    if not path.is_file():
        return False
    literal=name.split("[")[0]
    return literal in {node.name for node in parse(path.read_text()).body if isinstance(node,FunctionDef)}


def roster(kit):
    source=kit/MATRIX
    with source.open(newline="") as stream:
        entries=list(csv.DictReader(stream))
    if [r["id"] for r in entries]!=[f"M{n:02d}" for n in range(1,30)]:
        raise ValueError("incomplete or reordered mutation plan")
    return entries


def observations(path):
    result={}
    if not path.is_file():
        return result
    root=ElementTree.parse(path).getroot()
    for node in root.iter("testcase"):
        origin=node.get("file")
        if not origin or not origin.startswith("tests/"):
            continue
        identity=origin+"::"+node.get("name")
        if identity in result:
            raise ValueError(f"duplicate pytest observation {identity}")
        adverse=next((key for key in ("failure","error","skipped") if node.find(key) is not None),None)
        result[identity]={"outcome":("passed" if adverse is None else adverse),
                          "detail":None if adverse is None else node.find(adverse).get("message")}
    return result


def selected(observed,selector):
    return [{"node":node,**evidence} for node,evidence in sorted(observed.items())
            if node==selector or node.startswith(selector+"[")]


def report(kit,observed,exit_code,hashes):
    exact,related=known_bindings()
    claims=[]
    for announced in roster(kit):
        key=announced["id"]
        target=selected(observed,exact[key])
        secondary=selected(observed,related[key]) if key in related else []
        if target and all(row["outcome"]=="passed" for row in target):
            grade,reason="PASS","the exact mutation was exercised and rejected"
        elif any(row["outcome"] in ("error","failure") for row in target):
            grade,reason="BLOCKED","the exact control failed; see the test evidence"
        elif any(row["outcome"]=="passed" for row in target+secondary):
            grade,reason="PARTIAL","a narrower related control passed; exact validation remains unverified"
        else:
            grade,reason="BLOCKED","the required control did not run to a verified rejection"
        claims.append({**announced,"status":grade,"reason":reason,"exact_selector":exact[key],
                       "exact_observations":target,"related_observations":secondary,
                       "evidence":[{"file":"pytest-results.xml","node":x["node"]} for x in target+secondary]})
    return records.sealed({"schema":SCHEMA,"contract_sha256":records.sha(kit/MATRIX),
                           "observations_sha256":hashes,"pytest_exit_code":exit_code,
                           "counts":dict(Counter(row["status"] for row in claims)),"rows":claims})


def same_files(directory):
    return {name:records.sha(directory/name) for name in ("pytest-results.xml","pytest-output.log")
            if (directory/name).is_file()}


def check(kit,directory):
    packet=records.read(directory/"mutations.json")
    records.unseal(packet)
    if packet!=report(kit,observations(directory/"pytest-results.xml"),
                      packet["pytest_exit_code"],same_files(directory)):
        raise ValueError("published mutation summary differs from the actual structured test report")
    return packet["counts"]


def run(kit,parent,release,destination,atlas_stage=None):
    expected,related=known_bindings()
    unique=[node for node in dict.fromkeys((*expected.values(),*related.values())) if available(node)]
    destination.mkdir()
    junit=destination/"pytest-results.xml"
    command=[sys.executable,"-m","pytest","-p","no:cacheprovider","-o","addopts=",
             "-o","junit_family=xunit1","-q","--junitxml",str(junit),*unique]
    active={
        **environ,"PYTHONPATH":pathsep.join(map(str,(ROOT/"src",ROOT/"scripts"))),
        "PYTHONDONTWRITEBYTECODE":"1","OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1",
        "URU02G1_NEGATIVE_KIT":str(kit),"URU02G1_NEGATIVE_PARENT":str(parent),
        "URU02G1_NEGATIVE_RUN":str(release),
    }
    if atlas_stage is not None:
        active["URU02G1_NEGATIVE_ATLAS"]=str(atlas_stage)
    elif "URU02G1_NEGATIVE_ATLAS" in active:
        del active["URU02G1_NEGATIVE_ATLAS"]
    with (destination/"pytest-output.log").open("w") as output:
        execution=subprocess.run(command,cwd=ROOT,env=active,stdout=output,stderr=subprocess.STDOUT,check=False)
    packet=report(kit,observations(junit),execution.returncode,same_files(destination))
    records.write(destination/"mutations.json",packet)
    return check(kit,destination)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--kit",type=Path,required=True)
    parser.add_argument("--parent",type=Path)
    parser.add_argument("--run",type=Path)
    parser.add_argument("--atlas-stage",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--verify",action="store_true")
    inputs=parser.parse_args()
    kit=inputs.kit.resolve(strict=True)
    output=inputs.output.resolve()
    if inputs.verify:
        print(check(kit,output))
    else:
        if inputs.parent is None or inputs.run is None:
            parser.error("mutation execution needs --parent and --run")
        print(run(kit,inputs.parent.resolve(strict=True),inputs.run.resolve(strict=True),output,
                  inputs.atlas_stage.resolve(strict=True) if inputs.atlas_stage else None))
