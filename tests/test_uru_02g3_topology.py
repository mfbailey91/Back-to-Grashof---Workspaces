from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02g2.records import sealed
from grashof_workspace.pointing_families.uru_02g3 import topology


@pytest.fixture(scope="module")
def receipt():
    return topology.propose()


def test_reopened_two_components_include_the_first_held_cell(receipt):
    result = topology.reopen(receipt)
    assert result["components"] == 2
    assert result["local_cell"] == {"radius": ["31/25", "1241/1000"], "prior_parameter": ["7/16", "9/16"]}
    assert result["scope"] == "whole-profile"
    assert result["point_controls"] == {"YES": 3, "NO": 2}
    assert all(Q(margin) > 0 for margin in result["strict_margins"].values())


@pytest.mark.parametrize("change", ("count", "identity", "contact", "domain", "witness", "missing-reflection"))
def test_resealed_mutations_fail_the_independent_reader(receipt, change):
    altered = deepcopy(receipt)
    if change == "count":
        altered["components"] = 4
    elif change == "identity":
        altered["physical"]["stops_deg"][1] = ["-170", "170"]
    elif change == "contact":
        altered["domain"]["failure_arcs"] = "closed"
    elif change == "domain":
        altered["bounds"]["forearm_backward"][1] = "1"
    elif change == "witness":
        altered["point_controls"][0]["proof"]["grade"] = "OPEN"
    else:
        altered["point_controls"].pop()
    with pytest.raises(ValueError):
        topology.reopen(sealed({key: value for key, value in altered.items() if key != "sha256"}))
