from pathlib import Path
from types import SimpleNamespace

import pytest

from grashof_workspace.pointing_families.uru_02g2 import records


def fixture(root):
    for name in ("stages", "attempts"):
        (root / name).mkdir(parents=True)
    context = SimpleNamespace(output=root, command=(), workers=1)

    def produce(directory, context, upstream):
        records.write(directory/"proof.json", {"physical": "arm", "tip": ["1","0","0"], "nodes": 12})

    def read(directory, context, upstream):
        exact = records.read(directory / "proof.json")
        if exact != {"physical":"arm","tip":["1","0","0"],"nodes":12}:
            raise ValueError("detached physical identity")
        return records.result("D00", [records.claim("fixture", "ACCEPT", "replayed",
            physical=exact["physical"], proof=("proof.json",))], {"visited": exact["nodes"]})

    return context, records.Hooks(produce, read)


def test_parent_like_resealed_science_does_not_survive(tmp_path):
    context, hooks = fixture(tmp_path)
    records.execute("D00", hooks, context, {}, {})
    saved = tmp_path / "stages/D00/stage.json"
    document = records.unseal(records.read(saved))
    document["science"]["work"]["visited"] = 108
    document["science_sha256"] = records.digest(document["science"])
    records.write(saved, records.sealed(document))
    with pytest.raises(ValueError, match="semantic result differs"):
        records.execute("D00", hooks, context, {}, {}, resume=True)


def test_changed_parent_file_even_with_old_grade_is_rejected(tmp_path):
    context, hooks = fixture(tmp_path)
    records.execute("D00", hooks, context, {}, {})
    path = tmp_path / "stages/D00/proof.json"
    records.write(path, {"physical":"arm","tip":["2","0","0"],"nodes":12})
    with pytest.raises(ValueError, match="file identity changed"):
        records.execute("D00", hooks, context, {}, {}, resume=True)


@pytest.mark.parametrize("boundary", ["before-install", "after-install"])
def test_two_install_faults_keep_checked_identity(tmp_path, boundary):
    clean, clean_hooks = fixture(tmp_path / "clean")
    root, hooks = fixture(tmp_path / "resumed")
    target = records.execute("D00", clean_hooks, clean, {}, {})
    def interrupt(stage, event):
        if event==boundary:
            raise InterruptedError(boundary)
    with pytest.raises(InterruptedError, match=boundary):
        records.execute("D00", hooks, root, {}, {}, checkpoint=interrupt)
    resumed = records.execute("D00", hooks, root, {}, {}, resume=True)
    assert resumed["science_sha256"]==target["science_sha256"] and resumed["files"]==target["files"]
    receipts = list((root.output / "attempts").glob("*/failure.json"))
    assert len(receipts) == 1
    assert records.read(receipts[0])["published"] == (boundary == "after-install")


def test_new_policy_invalidates_checked_record(tmp_path):
    context, hooks = fixture(tmp_path)
    records.execute("D00", hooks, context, {"policy":"0.001"}, {})
    with pytest.raises(ValueError, match="dependency or source fingerprint"):
        records.execute("D00", hooks, context, {"policy":"0.01"}, {}, resume=True)
