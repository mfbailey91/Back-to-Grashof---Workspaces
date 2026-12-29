"""02H.0 point receipt regressions, with Node arithmetic separate from the browser."""

import json
import subprocess
from copy import deepcopy
from fractions import Fraction
from math import isqrt
from pathlib import Path

import pytest
from uru_02g5_atlas import chart_for, prove_blocks

from grashof_workspace.pointing_families.uru_02f5e.model import pose_receipt
from grashof_workspace.pointing_families.uru_02f5e.registry import (
    CLASSES,
    make_profile,
    physical_id,
)
from grashof_workspace.pointing_families.uru_02f5g.scope import ARMS
from grashof_workspace.pointing_families.uru_02g2.records import sealed

Q = Fraction
ROOT = Path(__file__).resolve().parents[1]
INTERACTIVE = ROOT / "docs" / "paper" / "interactive"
CONTACT = ["-7/5", "0", "8/5"]
MISSING_WITNESS = ["-1399/1000", "0", "33/20"]
NODE = """
const fs = require('node:fs');
const vm = require('node:vm');
const context = vm.createContext({URLSearchParams, location: {search: '?canvas'},
    document: {createElement: () => ({getContext: () => null})}});
context.window = context;
for (const path of process.argv.slice(1))
    vm.runInContext(fs.readFileSync(path, 'utf8'), context, {filename:path});
const {row, tips} = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify(tips.map(tip => context.UruPointReceipts.inspect(row, tip))));
"""


def row_for(scale=1, *, blocks=False):
    physical = make_profile(tuple(scale*x for x in ARMS["02"]), CLASSES["typical90"])
    name = "02-typical90"
    chart, certificate, _ = chart_for(name, physical, None)
    return {"case": name, "physical": physical, "physical_id": physical_id(physical),
            "chart": chart, "chart_evidence": certificate,
            "blocked": prove_blocks(name, physical) if blocks else []}


def node_points(row, tips):
    paths = ["uru_joint_workspace_atlas_02g5/analysis.js", "pointing_lab/uru_inverse.js",
             "uru_joint_workspace_atlas_02g/render.js", "uru_02h/point.js"]
    value = subprocess.run(["node", "-e", NODE, *[str(INTERACTIVE / path) for path in paths]],
                           input=json.dumps({"row": row, "tips": tips}), text=True,
                           capture_output=True, check=False)
    assert value.returncode == 0, value.stderr
    return json.loads(value.stdout)


def reflected(tip, index):
    return [str(-Q(q)) if i == index else q for i, q in enumerate(tip)]


def cap_tips():
    # Integer construction of the archived input grid, without its verdicts.
    for z in range(1610, 2001, 10):
        for y in range(0, 41, 10):
            x = -isqrt(1400**2 - y**2 - (z - 1600)**2)
            yield [str(Q(n, 1000)) for n in (x, y, z)]


def test_exact_contact_and_cap_seed_find_both_regressed_poses():
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for()
    tips = [CONTACT, MISSING_WITNESS, reflected(CONTACT, 2), reflected(MISSING_WITNESS, 2)]
    for i, (tip, packet) in enumerate(zip(tips, node_points(row, tips), strict=True)):
        reopened = verify_point(packet, row, expected_tip=tip)
        assert (packet["reach"], packet["full_pointing"], packet["status"]) == (
            "YES", "NO", "COMPLETE",
        )
        assert reopened["residuals"]["position"]["value"] < 2e-12
        if i % 2 == 0:
            sign = 1 if i == 0 else -1
            assert packet["position_witness"]["q_deg"] == [0, -90*sign, -90*sign, 0, 0, 0]


def test_cap_scan_and_its_independent_legal_z_reflection():
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for()
    positive = list(cap_tips())
    negative = [reflected(tip, 2) for tip in positive]
    tips = positive + negative
    packets = node_points(row, tips)
    assert len(packets) == 400
    for tip, packet in zip(tips, packets, strict=True):
        assert packet["reach"] == "YES" and packet["position_witness"] is not None
        verify_point(packet, row, expected_tip=tip)
    for packet, opposite in zip(packets[:200], negative, strict=True):
        q = packet["position_witness"]["q_deg"]
        mirror = [q[0], -q[1], -q[2], q[3], -q[4], q[5]]
        exact_chain = pose_receipt(row["physical"], mirror)
        assert exact_chain["tip"] == pytest.approx([float(Q(v)) for v in opposite], abs=2e-12)
        d = packet["position_witness"]["direction"]
        assert exact_chain["tool_axis"] == pytest.approx([d[0], d[1], -d[2]], abs=2e-12)


@pytest.mark.parametrize("scale", (Q(1, 1000), Q(1), Q(1000)))
def test_squared_signed_cap_neighbors_transition_and_zero_displacement(scale):
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for(scale)
    original = [
        (CONTACT, "YES", "NO"),
        (["-139999999/100000000", "0", "8/5"], "YES", "NO"),
        (["-140000001/100000000", "0", "8/5"], "NO", "NO"),
        (["-7/5", "1/100", "8/5"], "NO", "NO"),
        (["-7/5", "-1/100", "8/5"], "NO", "NO"),
        (["0", "0", "8/5"], "YES", "YES"),
        (["0", "7/5", "8/5"], "YES", "YES"),
        (["3", "0", "0"], "YES", "NO"),
        (["-3", "0", "0"], "NO", "NO"),
    ]
    tips = [[str(Q(v)*scale) for v in tip] for tip, _, _ in original]
    for packet, tip, (_, reach, full) in zip(node_points(row, tips), tips, original, strict=True):
        assert (packet["reach"], packet["full_pointing"]) == (reach, full)
        verify_point(packet, row, expected_tip=tip)


def test_resealed_point_receipts_reject_authority_mutations():
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for(blocks=True)
    tips = [CONTACT, ["2", "0", "0"], ["-99/100", "1/5", "8/5"]]
    contact, universal, blocked = node_points(row, tips)
    for packet, tip in zip((contact, universal, blocked), tips, strict=True):
        verify_point(sealed(packet), row, expected_tip=tip)
    mutations = [
        (contact, {"active_features": ["invented"]}),
        (contact, {"clearance": []}),
        (contact, {"authority": {"reach": "triangle mesh"}}),
        (contact, {"reason": "injected display prose"}),
        (contact, {"reach": "OPEN"}),
        (contact, {"status": "INCOMPLETE"}),
        (contact, {"physical_id": "0"*64}),
        (contact, {"physical": {**contact["physical"], "abc": ["8/5", "6/5", "1/10"]}}),
        (contact, {"tip": ["-7/5", "0", "160/100"]}),
        (contact, {"frame": "world"}),
        (contact, {"position_witness": {**contact["position_witness"], "q_deg": [0, -91, -90, 0, 0, 0]}}),
        (contact, {"position_witness": {**contact["position_witness"], "direction": [1, 0, 0]}}),
        (universal, {"full_certificate": None}),
        (universal, {"full_pointing": "NO"}),
        (blocked, {"missing_heading": None}),
    ]
    for packet, change in mutations:
        forged = deepcopy(packet)
        forged.update(change)
        with pytest.raises(ValueError):
            verify_point(sealed(forged), row, expected_tip=packet["tip"])


def test_missing_pose_is_not_silently_complete_or_a_direction_exclusion():
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for()
    packet, = node_points(row, [CONTACT])
    no_pose = dict(packet, position_witness=None)
    with pytest.raises(ValueError, match="status"):
        verify_point(no_pose, row)
    reopened = verify_point(dict(no_pose, status="INCOMPLETE"), row)
    assert reopened["status"] == "INCOMPLETE"
    assert reopened["reach"] == "YES" and reopened["missing_heading"] is None


def test_distinct_exact_neighbors_with_identical_binary64_coordinates():
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for()
    inner = "-1.3999999999999999999999999999999999999999"
    outer = "-1.4000000000000000000000000000000000000001"
    assert float(inner) == float(outer) == float(Q(CONTACT[0]))
    tips = [[x, "0", z] for z in ("8/5", "-8/5") for x in (inner, CONTACT[0], outer)]
    for i, (tip, packet) in enumerate(zip(tips, node_points(row, tips), strict=True)):
        expected = "NO" if i % 3 == 2 else "YES"
        assert packet["reach"] == expected
        assert (packet["position_witness"] is not None) == (expected == "YES")
        verify_point(packet, row, expected_tip=tip)


@pytest.mark.parametrize("scale", (Q(1, 1000), Q(1), Q(1000)))
def test_clipped_sagittal_side_has_verified_poses_through_both_yaw_stops(scale):
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for(scale)
    # At y=z=0 the lateral limit is x=-c/sin(10°), between -1.152 and
    # -1.151. Nearby tips exercise both yaw stops and both height signs.
    inside = [(-1100, 0, 0), (-1151, 0, 0)]
    inside.extend((x, y, z) for x in (-1100, -1151) for y in (-1, 1) for z in (-1, 1))
    outside = [(-1152, 0, 0), (-1160, -1, 1), (-1160, 1, -1)]
    tips = [[str(scale*Q(n, 1000)) for n in xyz] for xyz in inside + outside]
    for i, (tip, packet) in enumerate(zip(tips, node_points(row, tips), strict=True)):
        reopened = verify_point(packet, row, expected_tip=tip)
        assert (reopened["full_pointing"], reopened["status"]) == ("NO", "COMPLETE")
        if i < len(inside):
            assert reopened["reach"] == "YES"
            assert reopened["residuals"]["position"]["value"] < 2e-12*float(scale)
            assert reopened["residuals"]["stop_margin"]["value"] >= 0
            yaw = packet["position_witness"]["q_deg"][0]
            assert yaw == pytest.approx(-170 if Q(tip[1]) < 0 else 170)
        else:
            assert reopened["reach"] == "NO"
            assert packet["position_witness"] is None


def test_unseparated_full_enclosure_stays_incomplete_and_rejects_opposite_claim():
    from grashof_workspace.pointing_families.uru_02h.point import verify_point

    row = row_for()
    # The first coordinate lies just above the inner radial bound. The
    # second point lies just inside the lateral boundary at z=a. The legacy
    # meridian has OPEN for both, while the sharper reader can prove YES.
    tips = [["1.33345046660348484163896", "0", "0"],
            ["-0.98176930361464967123009", "0.20837781320031641862206", "1.6"]]
    unresolved, resolved = node_points(row, tips)
    for tip, packet, expected in zip(tips, (unresolved, resolved),
                                     (("OPEN", "INCOMPLETE"), ("YES", "COMPLETE")), strict=True):
        reopened = verify_point(packet, row, expected_tip=tip)
        assert (reopened["full_pointing"], reopened["status"]) == expected
        forged = dict(packet, full_pointing="NO", full_certificate=None, status="COMPLETE")
        with pytest.raises(ValueError, match="physical grade"):
            verify_point(sealed(forged), row, expected_tip=tip)
    for packet, tip, replacement in ((unresolved, tips[0], resolved), (resolved, tips[1], unresolved)):
        forged = dict(packet, **{key: replacement[key] for key in ("full_pointing", "status", "full_certificate")})
        with pytest.raises(ValueError, match="physical grade"):
            verify_point(sealed(forged), row, expected_tip=tip)
