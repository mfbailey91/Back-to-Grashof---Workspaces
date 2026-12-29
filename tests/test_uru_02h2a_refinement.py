"""Regressions for the final C1 split veto and radial orientation readback."""

import numpy as np
import pytest
from uru_02h1_correction import check_seed_ancestry, radial_orientation

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2.sections import typical
from grashof_workspace.pointing_families.uru_02g5.surface import Layer
from grashof_workspace.pointing_families.uru_02h import chart_correction as correction


def test_fold_veto_rechecks_survivors_at_the_last_round(monkeypatch):
    chart = typical.bind(make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"]))
    triangles = np.array([[0, 1, 2], [0, 3, 1], [4, 5, 6], [4, 7, 5]], dtype=np.int32)
    layer = Layer(np.zeros((8, 3)), triangles, np.array(["inner-1"]*4), np.arange(4),
                  np.full(4, -1), np.arange(4), 4, (), np.empty((0, 3)))
    monkeypatch.setattr(correction, "ROUND_LIMIT", 1)
    monkeypatch.setattr(correction, "midpoints",
                        lambda _, points, labels: (points.mean(axis=1), np.ones(len(labels), dtype=bool)))

    def faces(_, vertices, parents, sides, labels):
        child = np.column_stack((parents, sides))
        active = np.any(sides >= 0, axis=1)
        indices = np.flatnonzero(active)
        layouts = {1 << i: correction._child_layout(1 << i)[0] for i in range(3)}
        groups = [(np.asarray([i]), child[i][None, layouts[1 << np.flatnonzero(sides[i] >= 0)[0]]])
                  for i in indices]
        return (
            groups,
            active & (parents[:, 2] == 2),
            0,
        )

    monkeypatch.setattr(correction, "_select_children", faces)
    result, receipt = correction.refine(chart, layer, {(0, 1): [0, 1], (4, 5): [2, 3]})
    assert receipt["accepted_edges"] == 1
    assert receipt["fold_veto_edges"] == 1
    assert receipt["rejected_parent_ids"] == [0, 1]
    assert receipt["vetoed_edges"] == [
        {"edge": [0, 1], "parent_ids": [0, 1], "seed_ids": [0, 1], "reason": "fold-veto"}
    ]
    assert len(result.faces) == 6
    assert result.seed.tolist() == [0, 1, 2, 2, 3, 3]


def test_radial_orientation_reads_decimal_obj_without_float_rounding():
    points = [
        ["1", "1", "0"],
        ["1", "1.000000000000000000000000000001", "0"],
        ["0", "0", "1"],
    ]
    ids = np.array([18, 29])
    triangles = np.array([[0, 1, 2], [2, 1, 0]])
    labels = np.array(["inner-1", "inner-1"])
    exact = radial_orientation(points, triangles, labels, ids)
    rounded = radial_orientation(np.asarray(points, dtype=float), triangles, labels, ids)
    assert exact["wrong_facing_inner_ids"] == [18]
    assert exact["zero_or_indeterminate_inner_ids"] == []
    assert rounded["wrong_facing_inner_ids"] == []
    assert rounded["zero_or_indeterminate_inner_ids"] == [18, 29]


def test_seed_ancestry_reads_the_complete_chain():
    seed_faces = np.array([[0, 1, 2], [2, 1, 3]])
    seed_labels = np.array(["inner-1", "outer-1"])
    lineage = np.array([[2, 0], [3, 0], [4, 2], [5, 2]])
    active = np.array([1, 3, 4, 5])
    owner = {
        "lineage": lineage, "ids": active, "parents": np.array([-1, 0, 2, 2]),
        "seed": np.array([1, 0, 0, 0]),
    }
    faces = np.array([[2, 1, 3], [4, 1, 2], [0, 5, 2], [5, 4, 2]])
    labels = seed_labels[owner["seed"]]
    assert check_seed_ancestry(faces, labels, owner, seed_faces, seed_labels)["max_depth"] == 2
    owner["seed"] = np.array([1, 0, 1, 0])
    with pytest.raises(ValueError, match="seed ancestry"):
        check_seed_ancestry(faces, labels, owner, seed_faces, seed_labels)
