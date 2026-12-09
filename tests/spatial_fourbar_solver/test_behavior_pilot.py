from __future__ import annotations

from pathlib import Path

from grashof_workspace.spatial_fourbar_solver.behavior_pilot import (
    build_behavior_pilot_report,
    write_report,
)

ROOT = Path(__file__).resolve().parents[2]


def test_behavior_pilot_retains_both_axes_and_conservative_scope(tmp_path: Path) -> None:
    report = build_behavior_pilot_report(
        ROOT,
        "a" * 40,
        cases_per_family=1,
        refinement_case_indices=(),
    )

    selection = report["selection"]
    assert isinstance(selection, dict)
    assert selection["specimens_attempted"] == 6
    assert selection["axis_records_attempted"] == 12
    assert selection["heldout_outcomes_consulted"] is False
    assert len(report["family_axis_denominators"]) == 6
    for family in report["family_axis_denominators"]:
        assert family["specimens_attempted"] == 1
        assert family["specimen_denominator"] == 1
        assert family["globally_accounted_specimens"] == 0
        assert [axis["axis"] for axis in family["axes"]] == ["a", "b"]
        for axis in family["axes"]:
            assert axis["attempted"] == 1
            assert sum(axis["covers_full_circle"].values()) == 1
            assert sum(axis["monotone_driveable"].values()) == 1

    for case in report["cases"]:
        component = case["component_behavior"]
        assert [axis["axis"] for axis in component["axes"]] == ["a", "b"]
        assert len({axis["source_trace_sha256"] for axis in component["axes"]}) == 1
        summary = case["specimen_summary"]
        assert summary["all_components_accounted"]["verdict"] == "UNKNOWN"
        assert summary["certified_behavior_available"]["verdict"] == "UNKNOWN"
        assert case["globally_accounted_component_count"] is False

    scope = report["scope"]
    assert scope["component_completeness_claimed"] is False
    assert scope["certified_behavior_claimed"] is False
    output = tmp_path / "behavior.json"
    write_report(output, report)
    write_report(output, report)


def test_behavior_pilot_rejects_refinement_outside_selected_denominator() -> None:
    try:
        build_behavior_pilot_report(
            ROOT,
            "a" * 40,
            cases_per_family=1,
            refinement_case_indices=(1,),
        )
    except ValueError as error:
        assert "refinement case indices" in str(error)
    else:
        raise AssertionError("invalid refinement allocation was accepted")
