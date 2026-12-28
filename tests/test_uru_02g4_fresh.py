"""Independent finite chord controls and their geometry bindings."""
from collections import Counter
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g4 import fresh

ARM02 = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])


def test_oblique_chord_requires_two_transverse_intersections_inside_the_segment():
    with pytest.raises(ValueError, match="bracket a transverse interval"):
        fresh.rear_chord(ARM02, 13, Q(1, 90), 1, 1)


def test_fresh_physical_probes_have_both_reflections_and_exclude_prior_identity():
    roster = fresh.roster(ARM02, "02-typical90", {"JS": "test", "OBJ": "test"}, set())
    entries = roster["rows"]
    assert Counter(row["stratum"] for row in entries) == {"oblique-rear": 60, "clipped-seam": 12}
    for row in entries:
        fresh.independently_check_probes(ARM02, row)
    clash = {entries[0]["edge_id"]}
    with pytest.raises(ValueError, match="repeats a prior physical request"):
        fresh.roster(ARM02, "02-typical90", {"JS": "test", "OBJ": "test"}, clash)


def test_patch_registry_readback_uses_canonical_json(tmp_path):
    from grashof_workspace.pointing_families.uru_02g4 import boundary, study

    path = tmp_path / "patches.json"
    registry = boundary.describe(ARM02)
    study.records_wire(path, registry, create=True)
    study.records_wire(path, registry, create=False)
    registry["physical_id"] = "unrelated-mechanism"
    with pytest.raises(ValueError, match="semantic readback differs"):
        study.records_wire(path, registry, create=False)
