"""Independent checks on exact Cartesian extrema and printed free-prefix receipts."""

from copy import deepcopy
from fractions import Fraction as Q
from math import tau

import pytest
from pointing_06k2_readback import arc_advisory, check_result, exact_minimum

from grashof_workspace.pointing_families.lwr06k import free


def request(tip, heading, tool=0):
    return {
        "tip_mm": list(map(str, tip)),
        "direction": list(map(str, heading)),
        "tool_mm": str(tool),
    }


@pytest.mark.parametrize(
    ("tip", "heading", "tool", "expected"),
    [
        ((0, 0, 0), (0, 0, 1), 118, ("NO", "elbow-floor")),
        ((0, 0, 790), (0, 0, 1), 0, ("YES", "outer-tangent")),
        ((0, 0, "790.000000000001"), (0, 0, 1), 0, ("NO", "outer-wrist-radius")),
        ((0, 0, -790), (0, 0, -1), 0, ("NO", "shoulder-cap")),
        ((0, 0, 400), (0, 0, 1), 0, ("YES", "constant-heading")),
        ((600, 0, 0), (-10, 0, 1), 0, ("NO", "shoulder-rim")),
        ((400, 0, 0), (0, 0, 1), 0, ("YES", "shoulder-rim")),
        ((0, 508, 400), (0, 1, 0), 118, ("YES", "unconstrained-minimum")),
        (
            (0, 0, "4232517352395720607/8192000000000000"),
            (0, 0, -1),
            0,
            ("OPEN", "constant-heading"),
        ),
    ],
)
def test_exact_extremum_controls(tip, heading, tool, expected):
    result = exact_minimum(request(tip, heading, tool))
    assert (result["grade"], result["extremum"]) == expected


def test_regular_witness_checks_complete_bearings_signed_modes_and_requests():
    p, d, tool = (-172, -593, 439), (-1, 2, Q(23, 6)), 61
    spec = request(p, d, tool)
    result = free.solve(p, d, tool_mm=tool)
    replay = check_result(spec, result)
    assert replay["independent"]["grade"] == "YES"
    assert replay["proximal_bearings_checked"] == 2
    assert all(row["regular_signed_mode_count_checked"] for row in replay["signed_witness_replay"])
    assert exact_minimum(spec) == exact_minimum(request(p, tuple(v * Q(9, 7) for v in d), tool))
    changes = deepcopy(result)
    changes["witnesses"].pop()
    with pytest.raises(ValueError, match="proximal bearing"):
        check_result(spec, changes)
    changes = deepcopy(result)
    changes["witnesses"][0]["lift"]["lifts"].pop()
    with pytest.raises(ValueError, match="signed bend"):
        check_result(spec, changes)
    changes = deepcopy(result)
    changes["wrist_squared_mm2"] = ["0", "0"]
    with pytest.raises(ValueError, match="enclos"):
        check_result(spec, changes)
    changes = deepcopy(result)
    changes["grade"], changes["witnesses"] = "NO", []
    with pytest.raises(ValueError, match="independent Cartesian"):
        check_result(spec, changes)


def test_exact_outer_contact_reopens_complete_singular_family():
    request_at_contact = request((0, 0, 908), (0, 0, 1), 118)
    result = free.solve((0, 0, 908), (0, 0, 1), tool_mm=118)
    replay = check_result(request_at_contact, result)
    assert replay["arc_display_inspection"]["seam_at_zero"]
    assert replay["arc_display_inspection"]["seam_at_two_pi"]
    assert replay["signed_witness_replay"][0]["family_endpoint_probes"] == 4
    changed = deepcopy(result)
    changed["witnesses"][0]["lift"]["families"][0]["free_deg"]["J3"] = [-169, 170]
    with pytest.raises(ValueError, match="spins"):
        check_result(request_at_contact, changed)


def test_arc_coordinates_and_display_seam_do_not_grade_the_request():
    r = request((500, 0, 0), (0, 0, 1))
    display = arc_advisory(r, [[0, 0.2], [6, tau]])
    assert display["seam_at_zero"] and display["seam_at_two_pi"] and display["locations"] == 6
    with pytest.raises(ValueError, match="overlapping"):
        arc_advisory(r, [[0, 1], [0.2, 2]])
    with pytest.raises(ValueError, match="coordinates"):
        arc_advisory(r, [[0, 7]])
