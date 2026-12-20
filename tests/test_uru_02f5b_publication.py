"""Negative controls at the 02F.5B archive and replay boundaries."""

import pytest

from check_uru_02f5b_publication_mutations import reseal
from build_uru_02f4_lab import pack_offline
from publish_uru_02f5b_atlas import verify_native
from verify_uru_02f5b_release import ATLAS, RESEARCH, REQUIRED, verify_archive, verify_grid


def sealed_stub(tmp_path):
    root = tmp_path / "viewer"
    for name in REQUIRED:
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("{}")
    archive = tmp_path / "offline.zip"
    pack_offline(root, archive)
    return archive


def test_missing_figure_stays_required_after_archive_is_resealed(tmp_path):
    good = sealed_stub(tmp_path)
    forged = tmp_path / "forged.zip"
    reseal(good, RESEARCH + "figures/xz.png", forged)
    with pytest.raises(ValueError, match="required offline asset absent.*figures/xz.png"):
        verify_archive(forged)


def test_missing_grid_stays_required_even_when_registration_names_it():
    profile = {"id": "P047"}
    spec = {"id": "P047-detail", "json": "data/P047-detail.json", "script": "data/P047-detail.js"}
    ledger = {ATLAS + spec["json"]: "still-present"}
    with pytest.raises(ValueError, match="required voxel shard absent.*P047-detail.js"):
        verify_grid(None, profile, "detail", spec, ledger, [], None)


@pytest.mark.parametrize("mutation, expected", [
    ("missing", "missing browser replay input"),
    ("duplicate-story", "duplicate native browser story ID"),
    ("duplicate-choice", "missing or repeated choice input"),
    ("changed-mechanism", "choices use different mechanisms or tips"),
    ("missing-circles", "missing or unexpected exact circles"),
])
def test_native_replay_rejects_invalid_story_inventory(mutation, expected):
    request = {"abc": [1, 2, 3], "p": [0, 0, 0], "stops": [None] * 5}
    story = {"id": "sample", "input": request, "choices": [{"input": request}]}
    stories, replay = [story], []
    if mutation == "duplicate-story":
        stories.append(story)
    elif mutation == "duplicate-choice":
        story["choices"].append(story["choices"][0])
    elif mutation == "changed-mechanism":
        story["choices"] = [{"input": {**request, "abc": [2, 1, 3]}}]
    elif mutation == "missing-circles":
        replay = [{"request": request, "circles": {}}]
    with pytest.raises(ValueError, match=expected):
        verify_native(stories, replay)
