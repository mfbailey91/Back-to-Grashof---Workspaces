"""Sealed holdout requests are deterministic and independent of any solver outcome."""

from collections import Counter

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import (
    CLASSES,
    make_profile,
    physical_id,
)
from grashof_workspace.pointing_families.uru_02h import challenges

ARM = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])


def test_challenge_attempt_counts_and_exact_physical_keys():
    rows = challenges.draw(ARM, "external-test", "0" * 64)
    assert Counter(r["family"] for r in rows) == {
        "rear-oblique": 24, "clipped-seam": 12, "polar-chord": 12, "polar-plane": 16,
    }
    assert all(r["physical_id"] == physical_id(ARM) for r in rows)
    assert len({r["request_id"] for r in rows}) == len(rows)
    for row in rows:
        if row["kind"] == "segment":
            assert challenges.segment_key(physical_id(ARM), row["start"], row["finish"]) == row["request_id"]
            assert challenges.segment_key(physical_id(ARM), row["finish"], row["start"]) == row["request_id"]
    assert rows == challenges.draw(ARM, "external-test", "0" * 64)
    assert rows != challenges.draw(ARM, "alternate-test", "0" * 64)
    assert rows != challenges.draw(ARM, "external-test", "1" * 64)


def test_challenges_require_sealed_candidates_and_keep_duplicate_attempts():
    with pytest.raises(ValueError, match="seed"):
        challenges.draw(ARM, "", "0" * 64)
    with pytest.raises(ValueError, match="seal"):
        challenges.draw(ARM, "external-test", "")
    original = challenges.draw(ARM, "external-test", "0" * 64)
    row = original[0]
    repeated = challenges.draw(ARM, "external-test", "0" * 64, excluded={row["request_id"]})
    assert len(repeated) == len(original)
    assert repeated[0]["eligibility"] == "DUPLICATE"
    assert all(r["eligibility"] == "PENDING" for r in repeated[1:])
