"""Discriminating source controls for the KUKA and DLR TCP identities."""

import pytest
from pointing_06k0_dlr import exact_fk, interpretations, kuka_control

from grashof_workspace.pointing_families.uru_02g2 import records


def test_dlr_literal_and_figure_readings_preserve_the_source_conflict():
    literal, figure = interpretations()
    nominal = exact_fk(kuka_control())
    early = exact_fk(literal)
    pictorial = exact_fk(figure)
    assert literal["admission"] == figure["admission"] == "HOLD"
    assert literal["physical_id"] != figure["physical_id"]
    assert nominal["tcp_mm"] == pictorial["tcp_mm"] == [0, 0, 908]
    assert early["tcp_mm"] == [0, 0, 672]
    assert early["tcp_axes"] != pictorial["tcp_axes"]
    assert early["joint_lines"][:-1] == pictorial["joint_lines"][:-1]
    assert early["joint_lines"][-1]["axis"] == [0, -1, 0]
    assert pictorial["joint_lines"][-1]["axis"] == [0, 1, 0]


def test_equal_home_tcp_does_not_transfer_the_j7_reduction():
    early, pictorial = (exact_fk(model) for model in interpretations())
    nominal = exact_fk(kuka_control())
    for dlr in (early, pictorial):
        assert dlr["j7_tip_derivative_mm_per_rad"] == [118, 0, 0]
        assert dlr["j7_direction_derivative_per_rad"] == [1, 0, 0]
    assert nominal["j7_tip_derivative_mm_per_rad"] == [0, 0, 0]
    assert nominal["j7_direction_derivative_per_rad"] == [0, 0, 0]


def test_dlr_interval_cannot_follow_a_reversed_axis_silently():
    printed, figure = interpretations()
    stops = printed["joints"][-1]["closed_limits_deg"]
    assert stops == figure["joints"][-1]["closed_limits_deg"] == [-45, 135]
    assert [-stops[1], -stops[0]] != stops
    assert printed["joints"][-2]["closed_limits_deg"] == [-45, 80]
    with pytest.raises(ValueError, match="stop"):
        exact_fk(printed, [0]*6+[-90])
    with pytest.raises(ValueError, match="quarter"):
        exact_fk(printed, [0]*6+[45])
    assert exact_fk(printed, [0]*6+[90])["tcp_mm"] == [118, 0, 790]


def test_changed_model_cannot_keep_the_archived_physical_id():
    printed, _ = interpretations()
    printed["joints"][-1]["alpha_deg"] = 90
    packet = records.unseal(records.sealed(printed))
    with pytest.raises(ValueError, match="fingerprint"):
        exact_fk(packet)
