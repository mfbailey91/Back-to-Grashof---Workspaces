from collections import Counter
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2.sections.wire import Plane
from grashof_workspace.pointing_families.uru_02h import challenges, transfer_challenges

SEED = "a1"*32
SEAL = "7c"*32


@pytest.mark.parametrize("abc", [("6/5", "6/5", "3/5"), ("8/5", "6/5", "1/5"), ("19/10", "9/10", "1/5")])
def test_fixed_draw_uses_geometry_seed_and_preserves_all_strata(abc):
    physical = make_profile(abc, CLASSES["typical90"])
    rows = transfer_challenges.draw(physical, SEED, SEAL)
    assert rows == transfer_challenges.draw(physical, SEED, "1a"*32)
    assert rows != transfer_challenges.draw(physical, "c3"*32, SEAL)
    assert Counter(row["family"] for row in rows) == transfer_challenges.FAMILY_SIZES
    assert len({row["request_id"] for row in rows}) == len(rows) == 72
    for row in rows:
        if row["kind"] == "segment":
            assert row["request_id"] == challenges.segment_key(row["physical_id"], row["finish"], row["start"])
        else:
            plane = Plane.create(row["plane"]["normal"], row["plane"]["offset"])
            assert plane.wire() == row["plane"]
            assert row["request_id"] == challenges.plane_key(row["physical_id"], plane, row["domain"])
            assert 0 < Q(row["geometry_draw"]["relative_depth"]) < 1


def test_duplicate_and_unsupported_requests_do_not_create_retry_paths():
    arm = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])
    rows = transfer_challenges.draw(arm, SEED, SEAL)
    key = rows[0]["request_id"]
    held = transfer_challenges.draw(arm, SEED, SEAL, excluded=(key,))
    assert held[0] == {**rows[0], "eligibility": "DUPLICATE"}
    assert held[1:] == rows[1:]
    with pytest.raises(ValueError):
        transfer_challenges.draw(arm, SEED, "unsealed")
    wrong_arm = make_profile(("8/5", "6/5", "1/5"), CLASSES["wide"])
    with pytest.raises(ValueError):
        transfer_challenges.draw(wrong_arm, SEED, SEAL)
