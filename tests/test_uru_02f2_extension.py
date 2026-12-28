"""Strict outer-shell controls from the 02F2 counterexample."""
from copy import deepcopy

import pytest

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f2.extension import (
    extension_exclusion,
    verify_extension,
)


def request(elbow, *, abc=(1, 1, 1), position=(3, 0, 0), angles=None):
    return physical_input({"abc": abc, "p": position,
                           "stops": [None, None, elbow, None, None],
                           "angles": angles or {}})


@pytest.mark.parametrize("elbow,previous_turn", [
    (["0.00000001", "10"], 0), (["360.00000001", "370"], 1),
    (["-370", "-360.00000001"], -2), ([170, 190], 0), ([10, 10], 0),
])
def test_outer_shell_elbow_gap(elbow, previous_turn):
    q = request(elbow)
    proof = extension_exclusion(q)
    assert proof is not None and verify_extension(q, proof)
    assert proof["elbow_components"][0]["previous_turn"] == previous_turn


@pytest.mark.parametrize("elbow", [None, [0, 10], [360, 370], [350, 370], [-720, -720]])
def test_inclusive_straight_elbow_never_excluded(elbow):
    assert extension_exclusion(request(elbow)) is None


def test_scaled_and_sign_reversed_disjoint_calibration():
    q = request([[0, 2], [6, 12]], abc=(2, 2, 2), position=(6, 0, 0),
                angles={"signs": [1, 1, -1, 1, 1], "offsets": [0, 0, 4, 0, 0]})
    proof = extension_exclusion(q)
    assert proof is not None and verify_extension(q, proof)
    assert [row["source_interval"] for row in proof["elbow_components"]] == [["-8", "-2"], ["2", "4"]]
    assert [row["authored_sides"] for row in proof["elbow_components"]] == [[1, 0], [1, 0]]
    changed = deepcopy(proof)
    changed["elbow_components"].pop()
    assert not verify_extension(q, changed)
    changed = deepcopy(proof)
    changed["elbow_components"][0]["previous_turn"] = -2
    assert not verify_extension(q, changed)


def test_exact_radians_bracket_separates_overlap():
    angle = {"units": "radians"}
    disjoint = request(["6.2831853072", "6.31"], angles=angle)
    proof = extension_exclusion(disjoint)
    assert proof is not None and verify_extension(disjoint, proof)
    spanning = request(["6.2831853071795864", "6.283185307179587"], angles=angle)
    assert extension_exclusion(spanning) is None
    assert not verify_extension(spanning, proof)
    indeterminate_lock = request("6.28318530717958647692528676655900577", angles=angle)
    assert extension_exclusion(indeterminate_lock) is None


def test_only_exact_outer_surface_considered():
    just_inside = request([1, 2], position=("2.999999999999999999999", 0, 0))
    assert extension_exclusion(just_inside) is None
    c_zero = request([1, 2], abc=(1, 1, 0), position=(2, 0, 0))
    assert verify_extension(c_zero, extension_exclusion(c_zero))

