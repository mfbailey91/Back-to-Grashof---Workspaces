from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results" / "spatial_fourbar" / "sf4"
CONTINUATION_SHA256 = (
    "510139112ad789c80bb2c9b4d87a2199e6ca74fa2723891890c5e3ac323b62a8"
)


def _load(path: Path) -> dict[str, object]:
    value = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(value, dict)
    return cast(dict[str, object], value)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_sf4_03_clean_production_report_passes_scoped_gate() -> None:
    path = RESULTS / "continuation_pilot.json"
    assert _sha256(path) == CONTINUATION_SHA256
    report = _load(path)
    assert report["code_commit"] == "c8a12453cd82dc2c8b5955cea8f9ece064b98bf5"
    source = cast(dict[str, object], report["source_tree"])
    assert source["head_matches_declared_commit"] is True
    assert source["worktree_clean_before_output_write"] is True
    assert source["dirty_entry_count"] == 0
    heldout = cast(dict[str, object], report["heldout_freeze"])
    assert heldout["outcomes_consulted"] is False

    denominators = cast(list[dict[str, object]], report["family_denominators"])
    assert len(denominators) == 6
    assert all(item["attempted"] == 2 for item in denominators)
    assert all(item["resolved_cycle_after_recovery"] == 2 for item in denominators)
    assert all(item["unresolved"] == 0 for item in denominators)

    controls = cast(list[dict[str, object]], report["deep_controls"])
    assert len(controls) == 6
    assert {item["family"] for item in controls} == {
        "UUUR",
        "UURU",
        "URUU",
        "USRR",
        "URSR",
        "URRS",
    }
    for control in controls:
        assert control["return_labels_stable"] is True
        assert control["termination_labels_stable"] is True
        assert control["physical_overlaps_stable"] is True
        for key in ("reversal_overlap", "reseed_overlap"):
            overlap = cast(dict[str, object], control[key])
            assert overlap["mutually_recovered"] is True
            assert overlap["left_covered_fraction"] == 1.0
            assert overlap["right_covered_fraction"] == 1.0
        refinements = cast(
            list[dict[str, object]],
            control["refinement_physical_overlaps"],
        )
        assert len(refinements) == 3
        assert all(item["mutually_recovered"] is True for item in refinements)
    urrs = next(item for item in controls if item["family"] == "URRS")
    cross_chart = cast(dict[str, object], urrs["cross_chart_overlap"])
    assert cross_chart["identity_verified"] is True
    assert cross_chart["direct_covered_fraction"] == 1.0
    assert cross_chart["reduced_seam_covered_fraction"] == 1.0

    recovery_controls = cast(list[dict[str, object]], report["recovery_controls"])
    singular = next(
        item
        for item in recovery_controls
        if item["control_id"] == "usrr_singular_threshold_h_h2_h4"
    )
    assert singular["termination_labels_stable"] is True
    assert cast(float, singular["maximum_adjacent_bracket_physical_distance"]) < 1e-6
    for record in cast(list[dict[str, object]], singular["scale_records"]):
        assert record["localization"] == "converged"
        assert cast(float, record["bracket_width"]) <= 1e-8
        assert record["left_fast_rank"] == 6
        assert record["right_fast_rank"] == 6
        assert record["left_independent_body_rank"] == 20
        assert record["right_independent_body_rank"] == 20


def test_sf4_03_all_six_animation_artifacts_match_report() -> None:
    report = _load(RESULTS / "continuation_pilot.json")
    animations = cast(list[dict[str, object]], report["animations"])
    assert len(animations) == 6
    for record in animations:
        path = ROOT / cast(str, record["path"])
        sidecar_path = ROOT / cast(str, record["resume_sidecar_path"])
        assert _sha256(path) == record["file_sha256"]
        with Image.open(path) as image:
            assert image.format == "GIF"
            assert int(getattr(image, "n_frames", 1)) == record["frame_count"] == 72
            assert list(image.size) == record["pixel_size"] == [640, 560]
        sidecar = _load(sidecar_path)
        assert sidecar["state"] == "COMPLETE"
        artifact = cast(dict[str, object], sidecar["artifact"])
        assert artifact["file_sha256"] == record["file_sha256"]


def test_status_preserves_global_blocker_and_heldout_denominators() -> None:
    status = _load(RESULTS / "family_status.json")
    assert status["program_status"] == "PARTIAL_WITH_BLOCKERS"
    tasks = cast(dict[str, object], status["task_status"])
    assert tasks["SF4-03"] == "ACCEPTED"
    assert tasks["SF4-04"] == "BLOCKED_AFTER_DOCUMENTED_RECOVERY"
    assert tasks["SF4-05"] == "PARTIAL_WITH_GLOBAL_CERTIFICATION_BLOCKER"
    assert tasks["SF4-09"] == "NOT_READY"
    contract = cast(dict[str, object], status["heldout_contract"])
    assert contract["release_denominator_per_family"] == 64
    assert contract["attempted_per_family"] == 0
    assert contract["resolved_per_family"] == 0
    for family in cast(list[dict[str, object]], status["families"]):
        assert family["globally_certified_specimens"] == 4
        assert family["global_unresolved_specimens"] == 12
        assert family["heldout_release_denominator"] == 64
        assert family["heldout_attempted"] == 0
        assert family["heldout_resolved"] == 0
