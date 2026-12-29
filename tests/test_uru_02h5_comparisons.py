import json

import numpy as np
import pytest
import uru_02h5_comparisons as view

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.mesh_manifest import write_obj
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02f5e.gallery_build import mesh_asset
from grashof_workspace.pointing_families.uru_02g2 import records


def test_identical_numeric_projection_retains_distinct_literal_wire_hash(tmp_path):
    js, obj = (tmp_path/name for name in ("example.js", "example.obj"))
    vertices = np.array(((.1, 0, 0), (1, 0, 0), (0, 1, 0)), dtype="<f4")
    mesh = Mesh(vertices, np.array(((0, 1, 2),), dtype="<u4"), np.empty((0, 3), dtype="<f4"))
    mesh_asset(js, "test-FL-L1", mesh)
    write_obj(obj, {"FL": mesh})
    assert records.sha(js) != records.sha(obj)
    audit = view.projection(js, obj, "test-FL-L1", 1)
    assert (audit["vertices"], audit["triangles"], audit["points"]) == (3, 1, 0)
    original = obj.read_text()
    mutated = [s if not s.startswith("v ") else "v 0 0 0" for s in original.splitlines()]
    obj.write_text("\n".join(mutated)+"\n")
    with pytest.raises(ValueError, match="numeric projection"):
        view.projection(js, obj, "test-FL-L1", 1)


def test_classic_script_exposes_the_same_sealed_canonical_data():
    row = records.sealed({"schema": view.SCHEMA, "geometry": "ACCEPT", "scientific_fitness": "FAIL",
                          "title": "Boundary\u2028diagnostic", "qualified": False})
    script = view.data_js(row).decode()
    assert script.startswith("window.Uru02h5Comparisons=")
    assert "\u2028" not in script
    embedded = json.loads(script.removeprefix("window.Uru02h5Comparisons=").removesuffix(";\n"))
    assert embedded == row


def test_verification_refuses_a_changed_offline_member(tmp_path):
    source = tmp_path/"parent.json"
    source.write_text('{"fidelity":"FAIL"}\n')
    target = tmp_path/"site"
    relative = view.EVIDENCE/"test.json"
    assert view.stage_copy(target, relative, source, verify=False) == relative.as_posix()
    assert view.stage_copy(target, relative, source, verify=True) == relative.as_posix()
    (target/relative).write_text('{"fidelity":"PASS"}\n')
    with pytest.raises(ValueError, match="detached offline"):
        view.stage_copy(target, relative, source, verify=True)


def test_corrected_holdout_rejects_resealed_request_or_representation_substitution(tmp_path):
    identity = {"candidate":"B-02-typical90-L3", "format":"JS", "case":"02-typical90",
                "method":"B", "variant":"B-rep", "level":3, "triangles":24, "geometry":"ACCEPT"}
    request = {"request_id":"point-request", "start":["0","0","0"], "finish":["1","0","0"]}
    old_refs = {"roster_file_sha256":"c"*64, "cases":{identity["case"]:{
        "historical_lines":[{"request":request, "eligibility":"REFERENCE_OPEN"}],
    }}}
    old_summary = {"representations":[identity]}
    ref_file = tmp_path/"requests/holdout-references.json"
    score_file = tmp_path/"results/holdout-summary.json"
    for file in (ref_file, score_file):
        file.parent.mkdir()

    def reseal(refs, row):
        records.write(ref_file, records.sealed(refs))
        summary = {"references_file_sha256":records.sha(ref_file), "representations":[row]}
        records.write(score_file, records.sealed(summary))

    reseal(old_refs, identity)
    assert view.corrected_holdout(tmp_path, old_summary, old_refs)[0]["representations"] == [identity]
    changed = {**old_refs, "cases":{identity["case"]:{"historical_lines":[
        {"request":{**request, "finish":["2","0","0"]}, "eligibility":"REFERENCE_OPEN"},
    ]}}}
    reseal(changed, identity)
    with pytest.raises(ValueError, match="change a physical request"):
        view.corrected_holdout(tmp_path, old_summary, old_refs)
    reseal(old_refs, {**identity,"triangles":25})
    with pytest.raises(ValueError, match="change a frozen representation"):
        view.corrected_holdout(tmp_path, old_summary, old_refs)
