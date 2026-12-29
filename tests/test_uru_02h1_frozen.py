"""Reopening C preserves its exact roster, performance scope and geometry holds."""

import pytest
from uru_02h1_frozen import candidate, cumulative_core, validate_roster


def test_frozen_roster_rejects_omissions_and_forged_variants():
    cases = ("02-typical90", "01-typical90", "06-typical90")
    packets = {f"{variant}/{case}-FL-L{level}": {}
               for case in cases for variant in ("R", "RL", "RP", "RLP") for level in (1, 2, 3)}
    assert len(validate_roster(packets)) == 36
    removed = "R/06-typical90-FL-L3"
    del packets[removed]
    packets["C1/06-typical90-FL-L3"] = {}
    with pytest.raises(ValueError, match="frozen C"):
        validate_roster(packets)


def test_cumulative_cost_adds_only_preceding_control_levels():
    costs = {"R/02-typical90-FL-L1": {"construction_s": 2.0},
             "R/02-typical90-FL-L2": {"construction_s": 4.0},
             "R/02-typical90-FL-L3": {"construction_s": 8.0},
             "RL/02-typical90-FL-L3": {"construction_s": 13.0}}
    assert cumulative_core(costs, "02-typical90", "RL", 3) == 19.0
    assert cumulative_core(costs, "02-typical90", "R", 3) == 14.0


def test_verified_negative_crossing_is_qualified_separately_from_construction():
    identifier = "RL/01-typical90-FL-L3"
    packet = {"physical_id": "physical", "triangles": 6, "status": "FINISHED",
              "wire": {"mesh": "x", "obj": "y"}, "format_sha256": {"JS": "a", "OBJ": "b"}}
    row = candidate("01-typical90", "RL", 3, packet, {identifier})
    assert row["status"] == "FINISHED"
    assert row["geometry"] == "REJECT"
    assert row["source"] == "frozen"
    assert candidate("01-typical90", "RL", 3, packet, set())["geometry"] == "PARTIAL"
