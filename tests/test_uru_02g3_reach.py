"""Physical-only regression tests. No meshes enter the reach classifier."""

import os
from fractions import Fraction as Q
from pathlib import Path

import numpy as np
import pytest

from grashof_workspace.pointing_families.uru_02f5e.model import solve_chain
from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g3.reach import OPEN, B, Bound, Chart
from grashof_workspace.pointing_families.uru_02g3.reach_reconstruction import (
    ROSTER,
    grid,
    inputs,
    line_cover,
)
from grashof_workspace.pointing_families.uru_02g3.reach_stage import controls, measurements


def arm10(scale=1):
    return make_profile([Q(i, 20) * scale for i in (31, 28, 1)], CLASSES["narrow"])


@pytest.mark.parametrize("scale", [Q(1, 1000), Q(1), Q(1000)])
def test_closed_shell_signed_reach_and_scale(scale):
    model = Chart.bind(arm10(scale))
    assert model.shell_exact
    assert all(Q(v) > 0 for k, v in model.guards().items() if k.endswith("_slack"))
    for x, y, z, grade in [
        (0, 0, 0, "NO"),
        (1, 0, 0, "YES"),
        (-1, 0, 0, "YES"),
        (0, 1, 0, "NO"),
        (0, 0, 1, "YES"),
        (2, 0, 0, "NO"),
    ]:
        assert model.point([scale * x, scale * y, scale * z]) == grade
    # An interval touching both sides of the yaw wall must stay undecided.
    assert model.classify([B(scale), Bound(0.0, float(scale)), B(Q(0))]) == OPEN


def test_fk_and_both_elbows():
    physical = arm10()
    chart = Chart.bind(physical)
    rng = np.random.default_rng(372)
    for bend in (-1, 1):
        for q in rng.uniform([-13, -170, 120, -165, -165, -360], [13, 170, 175, 165, 165, 360], (80, 6)):
            q[2] *= bend
            pivots, _ = solve_chain(physical["abc"], q)
            assert chart.point(pivots[-1]) == "YES"


def test_guard_scope_failure():
    for index, stop in [(1, [-160, 160]), (3, [-150, 150]), (5, [1, 2])]:
        physical = arm10()
        physical["stops_deg"][index] = stop
        with pytest.raises(ValueError):
            Chart.bind(physical)
    assert not Chart.bind(make_profile(["3/2", "3/4", "3/4"], CLASSES["narrow"])).shell_exact


def test_rear_typical_aperture_and_fresh_checks():
    physical = make_profile(["8/5", "6/5", "1/5"], CLASSES["typical90"])
    chart = Chart.bind(physical)
    assert [chart.point(["-27/20", y, 0]) for y in ("-1/10", 0, "1/10")] == ["YES", "NO", "YES"]
    for p, case in [(physical, "02-typical90"), (arm10(), "10-narrow")]:
        result = controls(p, case)
        assert set(result["chart_then_independent"]) == {"YES/YES", "NO/NO"}


def test_section_enclosure():
    section = grid(arm10(), "10-narrow", True, 8)
    l, u = map(Q, section["measure_bounds"])
    assert 0 < l < u < 4
    assert section["independent_center_counts"]["YES"] > 0
    assert all(
        a > b
        for a, b in zip(
            [Q(x["open_fraction"]) for x in section["convergence"]],
            [Q(x["open_fraction"]) for x in section["convergence"][1:]],
        )
    )


@pytest.mark.skipif(not os.getenv("URU02G2_TEST_RUN"), reason="requires verified D06 and D09")
def test_all_registered_reach_lines_and_rebinding():
    models, rows = inputs(Path(os.environ["URU02G2_TEST_RUN"]))
    lines = [
        item
        for case in ROSTER
        for item in line_cover(Chart.bind(models[case]), [r for r in rows if r["case"] == case])
    ]
    totals = measurements(lines)
    assert sum(r["verified_probe_matches"] for r in totals.values()) == 717
    assert sum(r["positive_bands"] for r in totals.values()) == 201
    assert sum(r["excluded_bands"] for r in totals.values()) == 21
    model = Chart.bind(models[rows[0]["case"]])
    for bad in ({"physical_id": "other"}, {"task": "full-pointing"}):
        with pytest.raises(ValueError):
            list(line_cover(model, [dict(rows[0], **bad)]))
    rows[0]["probes"][1]["t"] = "1/3"
    with pytest.raises(ValueError):
        list(line_cover(model, [rows[0]]))


def test_one_sided_projection_recovers_02_narrow_both_endpoint_choices():
    physical = make_profile(["8/5", "6/5", "1/5"], CLASSES["narrow"])
    model = Chart.bind(physical)
    g = model.guards()
    assert Q(g["former_absolute_margin"]) < 0 < Q(g["wrist_projection_slack"])
    assert model.shell_exact
    for sign in [-1, 1]:
        # 0.22 uses the distal wrist endpoint in the formerly excluded folded band.
        # 1.5 uses the proximal endpoint as rho + c exceeds M.
        for radius, grade in [("0.2", "NO"), ("0.22", "YES"), ("1.5", "YES"), ("1.65", "NO")]:
            assert model.point([sign * Q(radius), 0, 0]) == grade
    assert controls(physical, "02-narrow")["decisive_conflicts"] == 0


def test_wrist_relaxation_cannot_override_06_shoulder_failure():
    model = Chart.bind(make_profile(["19/10", "9/10", "1/5"], CLASSES["narrow"]))
    g = model.guards()
    assert Q(g["wrist_projection_slack"]) > 0
    assert Q(g["shoulder_cosine_slack"]) < 0
    assert not model.shell_exact
