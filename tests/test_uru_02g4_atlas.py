"""Cross-runtime checks for the local research atlas analytical readers."""

from fractions import Fraction as Q
import json
from pathlib import Path
from random import Random
from shutil import which
import subprocess

import pytest

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02f5e.typical_verify import read_point
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS, profile
from grashof_workspace.pointing_families.uru_02g2.sections import positive
from grashof_workspace.pointing_families.uru_02g3 import arm02_family, reach
from uru_02g4_atlas import blocked_sample, chart_config, verify_downloaded_heading

ROOT = Path(__file__).resolve().parents[1]
READER = ROOT / "docs/paper/interactive/uru_joint_workspace_atlas_02g4/analysis.js"
NODE = which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="Node is required for the browser arithmetic cross-check")


def browser_point(chart, tips):
    code = """
    const fs=require("fs");
    const reader=require(process.argv[1]);
    const doc=JSON.parse(fs.readFileSync(0,"utf8"));
    console.log(JSON.stringify(doc.tips.map(t=>reader.rangeDecision(doc.chart,t))));
    """
    return json.loads(subprocess.run([NODE, "-e", code, str(READER)], check=True, text=True,
                                     input=json.dumps({"chart": chart, "tips": tips}), capture_output=True).stdout)


def controls():
    rnd = Random(41002)
    return [[str(Q(rnd.randrange(-290, 291), 100)) for _ in range(3)] for _ in range(320)]


@pytest.mark.parametrize("scale", (Q(1, 1000), Q(1), Q(1000)))
def test_typical_browser_reader_agrees_with_independent_rational_scope(scale):
    physical = make_profile([str(scale*t) for t in ARMS["02"]], CLASSES["typical90"])
    chart, *_ = chart_config("02-typical90", physical, None)
    tips = [[str(scale*Q(t)) for t in row] for row in [
        ["-1", "0", "8/5"], ["-1", "0", "-8/5"], ["-101/100", "0", "8/5"],
        ["-62499/62500", "3/125000", "3208407/2000000"], ["0", "0", "0"], *controls()
    ]]
    checks = browser_point(chart, tips)
    known = [(row["reach"], row["full"]) for row in checks[:5]]
    assert known[:4] == [("YES", "YES"), ("YES", "YES"), ("YES", "NO"), ("YES", "YES")]
    assert known[4] == ("NO", "NO")
    for tip, result in zip(tips, checks, strict=True):
        expected = read_point(physical, tip)
        for grade, prior in zip((result["reach"], result["full"]), expected, strict=True):
            assert grade == "OPEN" or grade == prior
    assert all(row["full"] != "OPEN" for row in checks[5:])


def test_narrow_browser_keeps_signed_scope_and_legal_reach():
    original = arm02_family.target((170, 150, 165)).physical
    narrowed = profile(ARMS["02"], (170, 165, 165))
    widened, *_ = chart_config("02-narrow", narrowed, arm02_family.propose((170, 150, 165)))
    other = profile(ARMS["10"], (170, 165, 165))
    signed, *_ = chart_config("10-narrow", other, None)
    a = reach.Chart.bind(narrowed)
    b = reach.Chart.bind(other)
    tips = [["-4/5", "0", "0"], ["4/5", "0", "0"], ["-8/5", "0", "0"], *controls()]
    first = browser_point(widened, tips)
    second = browser_point(signed, tips)
    assert second[0]["reach"] == "YES" and second[0]["full"] == "OPEN"
    assert second[1]["full"] == "YES" and second[2]["full"] == "NO"
    for tip, p, q in zip(tips, first, second, strict=True):
        assert p["full"] == "OPEN" or p["full"] == arm02_family.classify_clear(original, tip)
        assert p["reach"] == "OPEN" or p["reach"] == a.point(tip)
        assert q["reach"] == "OPEN" or q["reach"] == b.point(tip)
        x, y, z = map(Q, tip)
        if x > 0 and q["full"] != "OPEN":
            bound = positive.x_interval(positive.admit(other), y, z)
            if bound["status"] == "INTERVAL":
                expected = Q(bound["lower"][1]) <= x <= Q(bound["upper"][0])
                assert (q["full"] == "YES") == expected
            elif bound["status"] == "EMPTY":
                assert q["full"] == "NO"


def test_atlas_does_not_admit_unproved_swivel_transfer():
    original = arm02_family.propose((170, 150, 165))
    with pytest.raises(ValueError, match="guards|swivel widening|out of calibrated scope"):
        chart_config("02-narrow", profile(ARMS["02"], (170, 165, 150)), original)


def test_browser_integer_display_ray_reopens_without_accepting_substitutions():
    physical = make_profile(ARMS["02"], CLASSES["typical90"])
    sample = blocked_sample(physical)
    assert all(type(value) is float for value in sample["proof"]["normalized"])
    def downloaded(values):
        return {**sample, "proof": {**sample["proof"], "normalized": values}}

    assert verify_downloaded_heading(physical, sample["tip"], downloaded([1, 0, 0]))
    assert not verify_downloaded_heading(physical, sample["tip"], downloaded([True, 0, 0]))
    assert not verify_downloaded_heading(physical, sample["tip"], downloaded([-1, 0, 0]))
