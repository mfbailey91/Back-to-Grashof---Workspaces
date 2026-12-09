from __future__ import annotations

import json
from pathlib import Path

import pytest

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.corpus import (
    CORPUS_ID,
    HELDOUT_PER_FAMILY,
    PROGRAM_SEED,
    SPLIT_COUNTS,
    CorpusSplit,
    generate_regular_case,
    stable_case_seed,
    verify_frozen_heldout,
)
from grashof_workspace.spatial_fourbar_solver.models import SpatialFourBarGeometry

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_corpus_config_freezes_split_and_distribution_before_tuning() -> None:
    config_path = REPO_ROOT / "configs/sf4/corpus_v1.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))

    assert config["corpus_id"] == CORPUS_ID
    assert config["program_seed"] == PROGRAM_SEED
    assert config["splits"] == {split.value: count for split, count in SPLIT_COUNTS.items()}
    assert config["freeze"]["cases_per_family"] == HELDOUT_PER_FAMILY
    assert config["freeze"]["total_cases"] == 384
    assert config["split_policy"]["heldout_frozen_before_sf4_02_tuning"] is True
    assert config["split_policy"]["all_heldout_cases_remain_in_denominator"] is True
    assert config["scope"]["accepted_for_reconstruction"] is False


def test_sha256_seed_scheme_is_stable_and_identity_sensitive() -> None:
    seed = stable_case_seed(OrderedFamily.UUUR, CorpusSplit.HELDOUT, 0)
    assert seed == 344905168598456805
    assert seed != stable_case_seed(OrderedFamily.UURU, CorpusSplit.HELDOUT, 0)
    assert seed != stable_case_seed(OrderedFamily.UUUR, CorpusSplit.DEVELOPMENT, 0)
    assert seed != stable_case_seed(OrderedFamily.UUUR, CorpusSplit.HELDOUT, 1)
    assert seed != stable_case_seed(
        OrderedFamily.UUUR, CorpusSplit.HELDOUT, 0, attempt=1
    )


@pytest.mark.parametrize("family", tuple(OrderedFamily))
def test_regular_draw_is_deterministic_serialized_and_rank_screened(
    family: OrderedFamily,
) -> None:
    first = generate_regular_case(family, CorpusSplit.HELDOUT, 0)
    second = generate_regular_case(family, CorpusSplit.HELDOUT, 0)

    assert first.case_payload() == second.case_payload()
    assert first.geometry.geometry_sha256 == second.geometry.geometry_sha256
    assert first.geometry.intrinsic_sha256 == second.geometry.intrinsic_sha256
    assert first.geometry.family is family
    assert first.geometry.provenance == "mechanism_explorer_only"
    assert first.geometry.accepted_for_reconstruction is False
    assert max(first.geometry.body_attachment_lengths) / min(
        first.geometry.body_attachment_lengths
    ) <= 4.0
    round_trip = SpatialFourBarGeometry.from_json_dict(first.geometry.to_json_dict())
    assert round_trip.geometry_sha256 == first.geometry.geometry_sha256
    assert first.physical_domain["joint_limits_distinct_from_search_box"] is True
    assert first.physical_domain["self_collision_modeled"] is False


def test_committed_heldout_freeze_retains_all_384_cases() -> None:
    manifest = REPO_ROOT / "configs/sf4/corpus_v1/heldout_manifest.json"
    if not manifest.exists():
        pytest.skip("held-out files are generated only after the generator is committed")

    summary = verify_frozen_heldout(REPO_ROOT)
    assert summary.case_count == 384
    assert summary.family_counts == {family.value: 64 for family in OrderedFamily}
    assert len(summary.corpus_content_sha256) == 64
    assert len(summary.domain_content_sha256) == 64
