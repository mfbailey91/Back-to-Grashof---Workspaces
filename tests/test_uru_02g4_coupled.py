from copy import deepcopy
from fractions import Fraction as Q

import pytest

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g4 import coupled


@pytest.fixture(scope="module")
def certificates():
    return {arm: coupled.propose(arm) for arm in coupled.SCOPE}


@pytest.mark.parametrize("arm", tuple(coupled.SCOPE))
def test_reopen_whole_mixed_profile(arm, certificates):
    answer = coupled.reopen(arm, certificates[arm])
    assert answer["decision"] == "ACCEPT"
    assert answer["components"] == 4
    assert answer["exact_height_envelope"] == "OPEN"
    assert answer["controls"] == {"full_direction_disks": 4, "strict_exclusions": 2,
                                  "same_tip_reach": 2, "full_turn_heading": 2}
    assert set(answer["cover"]) == ({"all-radii"} if arm == "06" else {"below-split", "above-split"})
    assert all(Q(x) > 0 for part in answer["cover"].values() for x in part["strict_margins"].values())


@pytest.mark.parametrize("mutation", ("unbound-stops", "strict-contact", "missing-cell",
                                      "unverified-wrist", "wrong-direction", "wrong-reach"))
def test_resealed_topology_mutations_rejected(mutation, certificates):
    packet = deepcopy(records.unseal(certificates["10"]))
    if mutation == "unbound-stops":
        packet["physical"]["stops_deg"][1] = ["-169", "169"]
    elif mutation == "strict-contact":
        packet["contact_interpretation"] = "open-physical-stops"
    elif mutation == "missing-cell":
        packet["covers"]["below-split"] = packet["covers"]["below-split"][:-1]
    elif mutation == "unverified-wrist":
        packet["wrist_prerequisite"] = certificates["06"]["wrist_prerequisite"]
    elif mutation == "wrong-direction":
        packet["witnesses"]["rays"][0]["ray"][0] += 1
    else:
        packet["witnesses"]["rays"][0]["reachable_heading"] = packet["witnesses"]["rays"][0]["heading"]
    with pytest.raises(ValueError):
        coupled.reopen("10", records.sealed(packet))


@pytest.mark.parametrize("arm", tuple(coupled.SCOPE))
@pytest.mark.parametrize("scale", (Q(1, 1000), Q(1000)))
def test_separator_heading_and_reach_under_unit_rescaling(arm, scale):
    model = coupled.target(arm)
    source = five_axis(model.physical)
    source["abc"] = [str(scale*value) for value in model.lengths]
    for tip, ray in coupled.blocked_requests(arm):
        query = physical_input({**source, "p": [str(scale*x) for x in tip]})
        proof = heading(query, ray)
        reach = heading(query, coupled.REACH_RAY)
        assert proof["strict_status"] == "NO" and verify_heading(query, ray, proof)
        assert reach["strict_status"] == "YES" and verify_heading(query, coupled.REACH_RAY, reach)
