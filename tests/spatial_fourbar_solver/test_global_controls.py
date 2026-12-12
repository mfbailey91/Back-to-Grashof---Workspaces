from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from grashof_workspace.spatial4bar_explorer.models import OrderedFamily
from grashof_workspace.spatial_fourbar_solver.assembly import (
    EMPTY_CONTROLS_PER_FAMILY,
    GLOBAL_CONTROLS_PER_FAMILY,
    REGULAR_CONTROLS_PER_FAMILY,
    build_global_control_cases,
    certify_polygon_exclusion,
    verify_frozen_global_controls,
)

ROOT = Path(__file__).resolve().parents[2]


def test_global_control_contract_was_frozen_before_backend_outcomes() -> None:
    config = json.loads((ROOT / "configs/sf4/global_controls_v1.json").read_text())
    assert config["controls_per_family"] == {
        "regular_full_periodic_candidates": 12,
        "polygon_excluded_full_periodic": 4,
        "total": 16,
    }
    assert config["regular_selection"]["selection_used_behavior_outcomes"] is False
    assert config["scope"]["heldout_outcomes_consulted"] is False
    assert config["evidence_policy"]["failed_discovery_is_not_no_assembly"] is True


def test_frozen_global_control_bank_retains_all_predeclared_denominators() -> None:
    summary = verify_frozen_global_controls(ROOT)
    assert summary.case_count == 96
    assert summary.cases_per_family == GLOBAL_CONTROLS_PER_FAMILY
    assert summary.regular_per_family == REGULAR_CONTROLS_PER_FAMILY
    assert summary.empty_per_family == EMPTY_CONTROLS_PER_FAMILY
    assert summary.content_sha256 == (
        "f7315fcf3c3b7729911b76da86eebc517f73919ab8ea6c1152d2bdd321230580"
    )


def test_control_geometries_are_intrinsically_distinct_and_scope_safe() -> None:
    cases = build_global_control_cases()
    counts = Counter((case.family.value, case.control_kind) for case in cases)
    assert len(cases) == 96
    for family in OrderedFamily:
        family_cases = tuple(case for case in cases if case.family is family)
        assert len(family_cases) == 16
        assert len({case.geometry.intrinsic_sha256 for case in family_cases}) == 16
        assert counts[(family.value, "regular_full_periodic_candidate")] == 12
        assert counts[(family.value, "polygon_excluded_full_periodic")] == 4
        assert all(case.geometry.provenance == "mechanism_explorer_only" for case in family_cases)
        assert all(case.geometry.accepted_for_reconstruction is False for case in family_cases)


def test_every_declared_empty_control_has_replayable_positive_margin() -> None:
    cases = build_global_control_cases()
    empty_cases = tuple(case for case in cases if case.control_kind.startswith("polygon"))
    assert len(empty_cases) == 24
    for case in empty_cases:
        certificate = certify_polygon_exclusion(case.geometry)
        assert certificate is not None
        assert certificate.exclusion_margin_lower > 0.0
        assert certificate.certificate_sha256 == case.exclusion_certificate.certificate_sha256
