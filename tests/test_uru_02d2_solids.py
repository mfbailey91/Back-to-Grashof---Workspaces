from math import cos, pi, sin

import pytest

from grashof_workspace.pointing_families.uru_02d.solids import (
    Block,
    MeshReader,
    export_solid,
)


def test_reopened_gap_and_hanging_face(tmp_path):
    path = tmp_path / "test-SYNTHETIC.obj"
    blocks = [
        Block((0, 0, 0), (1, 1, 1), "lower"),
        Block((1, 0, 0), (2, .5, 1), "upper-left"),
        Block((1, .5, 0), (2, 1, 1), "upper-right"),
        Block((0, 0, 2), (1, 1, 3), "second-region"),
    ]
    export_solid(path, blocks, "SYNTHETIC")
    mesh = MeshReader(path)
    assert mesh.valid
    assert mesh.components == 2
    assert mesh.volume == pytest.approx(3)
    assert mesh.lookup((.2, .3, .5)) == "IN"
    assert mesh.lookup((.2, .3, 1.5)) == "OUT"
    assert mesh.lookup((.2, .3, 2.5)) == "IN"
    assert mesh.lookup((1, .3, .5)) == "IN"
    assert mesh.lookup((.2, .3, 1.)) == "AMBIGUOUS"


def test_periodic_face_cancellation_axis_and_hole(tmp_path):
    path = tmp_path / "test-B2.obj"
    blocks = [
        Block((.5, -pi, -1), (1, -2, 1), "negative"),
        Block((.5, 2, -1), (1, pi, 1), "positive"),
        Block((0, -1, -1), (.5, 1, 1), "axis"),
    ]
    export_solid(path, blocks, "B2", seam=-pi)
    mesh = MeshReader(path)
    assert mesh.valid
    assert mesh.lookup((-.75, 0, 0)) == "IN"
    assert mesh.lookup((.3 * cos(.8), .3 * sin(.8), .2)) == "IN"
    assert mesh.lookup((-.3, 0, 0)) == "OUT"


def test_nonmanifold_point_touch_and_invalid_bytes_stay_open(tmp_path):
    path = tmp_path / "test-C.obj"
    export_solid(path, [
        Block((0, 0, 0), (1, 1, 1), "one"),
        Block((1, 1, 1), (2, 2, 2), "two"),
    ], "C")
    mesh = MeshReader(path)
    assert not mesh.valid
    assert mesh.lookup((.5, .5, .5)) == "AMBIGUOUS"
    path.write_text("o method=C\nv nan 0 0\n")
    with pytest.raises(ValueError, match="finite"):
        MeshReader(path)
