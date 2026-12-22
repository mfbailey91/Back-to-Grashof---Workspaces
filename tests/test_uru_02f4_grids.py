"""Physical indexing, profile scope, grid interruption and parameter regions."""

import json
from fractions import Fraction
from random import Random

import pytest
from grashof_workspace.pointing_families.uru_02f.request import encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.full import FullPolicy
from grashof_workspace.pointing_families.uru_02f4 import spatial
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator, compare
from grashof_workspace.pointing_families.uru_02f4.bank import (
    open_dataset,
    write_dataset,
)
from grashof_workspace.pointing_families.uru_02f4.grid import (
    Lattice,
    ideal_flags,
    registered_studies,
)
from grashof_workspace.pointing_families.uru_02f4.parameters import (
    parameter_tile,
    tiles,
    verify_parameter_tile,
)

W5 = registered_studies({})


def test_w5_native_canonical_pin_and_independent_41_pin():
    canonical = Lattice.create(W5["w5-15-27"])
    assert canonical.coordinate(9847) == [1.0, 0.0, 0.0]
    assert canonical.volume_index([1.0, 0.0, 0.0]) == 9847
    assert Lattice.create(W5["w5-15-41"]).volume_index([1.0, 0.0, 0.0]) is None
    assert (
        canonical.query(9847).identity
        == physical_input(canonical.native.point(9847)).identity
    )
    plane = Lattice.create({**W5["w5-15-27"], "axis": "z", "offset": 0.0})
    assert plane.volume_index([1.0, 0.0, 0.0]) == 370
    for axis in "xyz":
        section = Lattice.create({**W5["w5-15-27"], "axis": axis, "offset": 0.0})
        for i in (0, 49, 370, 728):
            shared = canonical.volume_index(section.coordinate(i))
            assert shared is not None
            assert canonical.query(shared).identity == section.query(i).identity


@pytest.mark.parametrize("name", ["w5-14-local", "w5-14-local-xz", "w5-14-local-yz"])
def test_local_exact_center_survives_without_global_coarse_full_samples(name):
    local = Lattice.create(W5[name])
    atlas = Evaluator(local)
    center = ["517/500", "0", "0"]
    assert local.coordinate(7320) == center
    row, _ = atlas.row(7320)
    assert row["full"]["status"] == "FULL"
    assert atlas.global_proof["status"] == "PROVED_NONEMPTY"
    assert atlas.verify_row(row)[0]
    assert Lattice.create(W5["w5-14-27"]).volume_index(center) is None


def test_lattice_identity_depends_on_changed_stops_solver_policy_and_plane():
    spec = W5["w5-15-27"]
    lattice = Lattice.create(spec)
    familiar = Lattice.create(json.loads(encoded(spec)))
    assert lattice.metadata()["id"] == familiar.metadata()["id"]
    assert lattice.metadata()["id"] != Lattice.create(W5["w5-14-27"]).metadata()["id"]
    assert (
        lattice.metadata()["id"]
        != Lattice.create(spec, FullPolicy(auto_refine=False)).metadata()["id"]
    )
    assert (
        Evaluator(lattice, fallback=False).grid["id"]
        != Evaluator(lattice, fallback=True).grid["id"]
    )
    off_grid = Lattice.create({**spec, "axis": "z", "offset": "1/500"})
    assert off_grid.coordinate(370) == [1.0, 0.0, "1/500"]
    assert lattice.volume_index(off_grid.coordinate(370)) is None
    assert (
        off_grid.query(370).identity == physical_input(off_grid.physical(370)).identity
    )


def test_one_warm_profile_does_not_bind_a_new_point_or_change_shuffled_output():
    atlas = Evaluator(Lattice.create(W5["w5-14-local"]))
    indices = [0, 23, 7320, 7321, 13000, 14640]
    first = {i: atlas.row(i)[0] for i in indices}
    Random(57279).shuffle(indices)
    second = {i: atlas.row(i)[0] for i in indices}
    assert encoded(first) == encoded(second)
    assert len({r["request_id"] for r in second.values()}) == len(second)
    assert spatial.prepare(atlas.lattice.query(7320)) is spatial.prepare(
        atlas.lattice.query(7321)
    )


def test_cancel_leaves_only_complete_shards_and_resumes_with_identical_bytes(tmp_path):
    spec = {**W5["w5-15-27"], "n": 3}
    atlas = Evaluator(Lattice.create(spec))
    clocks = iter(range(28))
    assert (
        write_dataset(
            tmp_path, "interrupted", atlas, interrupted=lambda: next(clocks) > 12
        )
        is None
    )
    assert (tmp_path / "interrupted/chunks/000000.json").is_file()
    assert not (tmp_path / "interrupted/index.json").exists()
    resumed = write_dataset(tmp_path, "interrupted", atlas, resume=True)
    cold = write_dataset(tmp_path, "fresh", Evaluator(Lattice.create(spec)))
    assert encoded(resumed) == encoded(cold)
    assert (tmp_path / "interrupted/centers.csv.gz").read_bytes() == (
        tmp_path / "fresh/centers.csv.gz"
    ).read_bytes()
    assert encoded(open_dataset(tmp_path, "interrupted", atlas)) == encoded(resumed)


def test_ideal_radius_handles_inner_and_outer_contacts_without_stop_inference():
    a, b, c = map(Fraction, ["3/2", "3/4", "3/4"])
    assert ideal_flags((a, b, c), (0, 0, 0)) == {"position": "YES", "full": "FULL"}
    assert ideal_flags((a, b, c), (Fraction(1, 100), 0, 0)) == {
        "position": "YES",
        "full": "NO",
    }
    assert ideal_flags((a, b, c), (Fraction(3, 2), 0, 0)) == {
        "position": "YES",
        "full": "FULL",
    }
    assert ideal_flags((a, b, c), (Fraction(3), 0, 0)) == {
        "position": "YES",
        "full": "NO",
    }
    assert ideal_flags((a, b, c), (Fraction("3.00000000000000001"), 0, 0)) == {
        "position": "NO",
        "full": "NO",
    }


def test_global_emptiness_separate_from_grid_sample_and_tightening():
    models = [Evaluator(Lattice.create(W5[f"w5-{n}-27"])) for n in (15, 14, 13)]
    rows = [model.row(9847)[0] for model in models]
    assert [r["full"]["status"] for r in rows] == ["FULL", "NO", "NO"]
    assert [model.global_proof["status"] for model in models] == [
        "PROVED_NONEMPTY",
        "PROVED_NONEMPTY",
        "PROVED_EMPTY",
    ]
    assert compare(rows[0], rows[1]) == "full-lost-position-unresolved"
    assert compare(rows[1], rows[0]) == "conflict"


def test_parameter_atlas_includes_both_elbows_fresh_ratio_and_lifted_calibration():
    assert {entry["status"] for entry in tiles()} == {"NONEMPTY", "EMPTY", "MIXED"}
    assert all(verify_parameter_tile(entry) for entry in tiles())
    assert parameter_tile([14, 14], ["6/25", "6/25"], True)["status"] == "NONEMPTY"
    assert parameter_tile([14, 14], ["6/25", "6/25"], False)["status"] == "EMPTY"
    row = {
        "abc": [1, 1, "6/25"],
        "p": [1, 0, 0],
        "stops": [
            [-14, 14],
            [-170, 170],
            [[220, 260], [460, 500]],
            [-165, 165],
            [-165, 165],
        ],
        "angles": {"signs": [-1, 1, 1, -1, 1]},
    }
    q = physical_input(row)
    proof = spatial.evaluate(q)
    assert proof["status"] == "YES" and spatial.verify(q, proof)
