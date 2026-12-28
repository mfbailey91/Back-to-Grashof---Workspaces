"""Regressions for the corrected offline atlas question and physical proof scope."""

from fractions import Fraction as Q
import json
import shutil
import subprocess

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile, physical_id
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, profile
from uru_02g5_atlas import WEB, chart_for, prove_blocks, read_grade, verify_point

NODE = shutil.which("node")


def browser_grade(chart, tips):
    if NODE is None:
        pytest.skip("Node is required for the browser arithmetic cross-check")
    code = """
    const fs = require("node:fs");
    const {chart,tips} = JSON.parse(fs.readFileSync(0,"utf8"));
    const reader = require(process.argv[1]);
    console.log(JSON.stringify(tips.map(tip => reader.rangeDecision(chart,tip))));
    """
    return json.loads(subprocess.run([NODE, "-e", code, str(WEB / "analysis.js")],
                                     input=json.dumps({"chart": chart, "tips": tips}),
                                     text=True, check=True, capture_output=True).stdout)


@pytest.mark.parametrize("scale", (Q(1, 1000), Q(1), Q(1000)))
def test_guarded_extended_reach_closes_exact_sphere(scale):
    physical = make_profile(tuple(scale*t for t in ARMS["02"]), CLASSES["typical90"])
    row = {"physical": physical, "case": "02-typical90"}
    chart, _, _ = chart_for(row["case"], physical, None)
    cases = [
        (("3", "0", "0"), "YES"), (("0", "3", "0"), "YES"), (("0", "0", "3"), "YES"),
        (("0", "0", "-3"), "YES"), (("9/5", "0", "12/5"), "YES"), (("-3", "0", "0"), "NO"),
        (("2.999999", "0", "0"), "YES"), (("3.000001", "0", "0"), "NO"),
    ]
    tips = [[str(Q(coordinate)*scale) for coordinate in point] for point, _ in cases]
    found = browser_grade(chart, tips)
    for tip, (_, position), grades in zip(tips, cases, found, strict=True):
        assert read_grade(row, tip) == (grades["reach"], grades["full"]) == (position, "NO")


@pytest.mark.parametrize("sign", (-1, 1))
def test_narrow_folded_radius_exclusion_and_continuing_open(sign):
    physical = profile(ARMS["10"], (170, 165, 165))
    row = {"physical": physical, "case": "10-narrow"}
    chart, _, _ = chart_for(row["case"], physical, None)
    tips = [[str(sign*Q("23/100")), "0", "0"], ["-4/5", "0", "0"]]
    inside, undecided = browser_grade(chart, tips)
    assert inside["active_chart"] == "folded elbow radius"
    assert Q(inside["clearance"][0]) > 0
    assert undecided["active_chart"] != "folded elbow radius"
    assert (inside["reach"], inside["full"]) == read_grade(row, tips[0]) == ("YES", "NO")
    assert (undecided["reach"], undecided["full"]) == read_grade(row, tips[1]) == ("YES", "OPEN")


def test_exact_folded_radius_equality_does_not_trigger_strict_exclusion():
    physical = profile(ARMS["10"], (170, 165, 165))
    chart, _, _ = chart_for("10-narrow", physical, None)
    # Isolate the equality branch with an exactly representable fold radius.
    chart["fold"] = ["9/50", "9/50"]
    outside, contact, interior = browser_grade(chart, [
        ["-230001/1000000", "0", "0"], ["-23/100", "0", "0"], ["-229999/1000000", "0", "0"]])
    assert outside["active_chart"] != "folded elbow radius"
    assert contact["active_chart"] != "folded elbow radius"
    assert interior["active_chart"] == "folded elbow radius"


def test_valid_position_witness_cannot_supply_universal_certificate():
    physical = make_profile(ARMS["02"], CLASSES["typical90"])
    name = "02-typical90"
    _, evidence, _ = chart_for(name, physical, None)
    row = {"case": name, "physical": physical, "chart_evidence": evidence, "blocked": prove_blocks(name, physical)}
    packet = {"schema": "uru.02g5.atlas-point.v1", "case": name,
              "physical": physical, "physical_id": physical_id(physical), "tip": ["3", "0", "0"],
              "task": "full-pointing", "frame": "shoulder-xyz", "units": "model",
              "reach": "YES", "full_pointing": "NO", "missing_heading": None, "full_certificate": None,
              "position_witness": {"q_deg": [0]*6, "tip": [3, 0, 0], "axis": [1, 0, 0], "direction": [1, 0, 0]}}
    verify_point(packet, row)
    with pytest.raises(ValueError, match="independent point grade"):
        verify_point(dict(packet, full_pointing="YES", full_certificate=evidence), row)
    with pytest.raises(ValueError, match="physical request"):
        verify_point(dict(packet, case="02-narrow"), row)
