"""Regression tests for canonical result and recovery checks."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from grashof_workspace.pointing_families.uru_02g1 import records


def runner(tmp_path):
    context = SimpleNamespace(output=tmp_path, workers=1, command=())
    for name in ("stages", "attempts"):
        (tmp_path / name).mkdir()

    def produce(directory, _context, _upstream):
        records.write(directory / "proof.json", {"ids": ["a", "b"], "results": ["YES", "NO"]})

    def read(directory, _context, _upstream):
        proof = records.read(directory / "proof.json")
        if proof["ids"] != ["a", "b"]:
            raise ValueError("missing, duplicate or substituted physical IDs")
        return records.result("C01", [
            records.claim("fixture", "ACCEPT", value, physical=id_, proof=("proof.json",))
            for id_, value in zip(proof["ids"], proof["results"], strict=True)
        ], {"nodes": len(proof["ids"])})

    return context, records.Hooks(produce, read)


def reseal(path, editing):
    value = records.unseal(records.read(path))
    editing(value)
    records.write(path, records.sealed(value))


def test_resume_rejects_resealed_result(tmp_path):
    context, hooks = runner(tmp_path)
    identity = {"source": "initial"}
    records.execute("C01", hooks, context, identity, {}, resume=False)
    target = tmp_path / "stages/C01"
    reseal(target / "stage.json", lambda value: value["science"]["work"].update(nodes=1000))
    with pytest.raises(ValueError, match="scientific result differs"):
        records.execute("C01", hooks, context, identity, {}, resume=True)


def test_resume_requires_evidence(tmp_path):
    context, hooks = runner(tmp_path)
    records.execute("C01", hooks, context, {}, {}, resume=False)
    target = tmp_path / "stages/C01"
    (target / "proof.json").unlink()
    with pytest.raises(ValueError, match="missing or changed evidence"):
        records.execute("C01", hooks, context, {}, {}, resume=True)


@pytest.mark.parametrize("ids", (["a"], ["a", "a"], ["a", "c"], ["b", "a"]))
def test_resealed_physical_roster_still_checked(tmp_path, ids):
    context, hooks = runner(tmp_path)
    records.execute("C01", hooks, context, {}, {}, resume=False)
    target = tmp_path / "stages/C01"
    proof = target / "proof.json"
    records.write(proof, {"ids": ids, "results": ["YES", "NO"]})
    reseal(target / "stage.json", lambda value: value["files"].update({"proof.json": records.sha(proof)}))
    with pytest.raises(ValueError, match="physical IDs"):
        records.execute("C01", hooks, context, {}, {}, resume=True)


@pytest.mark.parametrize("where", ("before-install", "after-install"))
def test_interruption_and_independent_comparison(tmp_path, where):
    clean_dir, retry_dir = tmp_path / "clean", tmp_path / "retry"
    clean_dir.mkdir()
    retry_dir.mkdir()
    clean, hooks = runner(clean_dir)
    retry, _ = runner(retry_dir)
    baseline = records.execute("C01", hooks, clean, {}, {}, resume=False)

    def interrupt(_, boundary):
        if boundary == where:
            raise InterruptedError(boundary)

    with pytest.raises(InterruptedError):
        records.execute("C01", hooks, retry, {}, {}, resume=True, checkpoint=interrupt)
    resumed = records.execute("C01", hooks, retry, {}, {}, resume=True)
    assert resumed["science_sha256"] == baseline["science_sha256"]
    assert resumed["files"] == baseline["files"]
    assert (retry_dir / "stages/C01/stage.json").is_file()


def test_transitive_helper_change_invalidates_fingerprint(tmp_path):
    from grashof_workspace.pointing_families.uru_02g1.dependencies import identity, source_fingerprint

    helper = tmp_path / "src/scientific/interval.py"
    helper.parent.mkdir(parents=True)
    helper.write_text("def limit():\n    return 40\n")
    context = SimpleNamespace(authority={}, code=source_fingerprint(tmp_path), versions={})
    a = identity("C00", context, {})
    helper.write_text("def limit():\n    return 60\n")
    context.code = source_fingerprint(tmp_path)
    b = identity("C00", context, {})
    assert a != b
    downstream = {"C00": {"science_sha256": records.digest(a)}}
    c = identity("C01", context, downstream)
    downstream["C00"]["science_sha256"] = records.digest(b)
    assert c != identity("C01", context, downstream)


def test_immutable_expected_physical_identity():
    from grashof_workspace.pointing_families.uru_02g1.records import result, claim
    grade = claim("reach", "ACCEPT", "proof", physical="arm", request="tip")
    with pytest.raises(ValueError, match="duplicate"):
        result("C01", [grade, {**grade, "reason": "repeated"}])


def test_symlink_output_alias_is_rejected_before_writes(tmp_path):
    from grashof_workspace.pointing_families.uru_02g1.dependencies import load_context

    parent, kit = tmp_path / "parent", tmp_path / "kit"
    parent.mkdir()
    kit.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(parent, target_is_directory=True)
    with pytest.raises(ValueError, match="overlaps"):
        load_context(tmp_path, kit, parent, alias / "run", "run", 1)
    assert list(parent.iterdir()) == []


def test_nested_archive_omission_with_resealed_outer_metadata(tmp_path):
    from zipfile import ZipFile
    from grashof_workspace.pointing_families.uru_02g1.handoff import verify_archive, PARENT_ZIP

    archive_path = tmp_path / "bundle.zip"
    offline = "run/stages/C08/URU_02G1_Offline_Atlas.zip"
    content = b"offline"
    manifest = {"schema": "uru.02g1.portable.v1", "nested": [offline],
                "members": {offline: __import__("hashlib").sha256(content).hexdigest()}}
    with ZipFile(archive_path, "w") as archive:
        archive.writestr(offline, content)
        archive.writestr("manifest.json", records.encoded(records.sealed(manifest)))
    with pytest.raises(ValueError, match="nested evidence membership"):
        verify_archive(archive_path, tmp_path / "extracted")
