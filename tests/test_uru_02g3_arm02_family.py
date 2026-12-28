import os
from copy import deepcopy
from fractions import Fraction as Q
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_02g2.records import sealed, unseal
from grashof_workspace.pointing_families.uru_02g3 import arm02_family as family
from grashof_workspace.pointing_families.uru_02g3 import arm02_family_cap as cap


@pytest.fixture(scope="module")
def certs():
    return {stops: family.propose(stops) for stops in family.SCOPE}


def test_whole_profile_and_clipping_distinguished(certs):
    assert len(certs) == 7
    for stops, packet in certs.items():
        result = family.read(stops, packet)
        assert result["components"] == 2
        assert all(Q(v) > 0 for v in result["strict_margins"].values())
        if stops == cap.CLEAR:
            assert result["controls"] == {"YES": 5, "NO": 0}
            clear = result["cap_clearance"]
            assert clear["cells"] == {"direct": 12, "outer": 16}
            assert clear["determinant_cells"] == 37
            assert all(Q(v) > 0 for v in clear["strict_lower_bounds"].values())
        else:
            assert result["controls"] == {"YES": 3, "NO": 2}
            assert result["cap_clearance"] is None


@pytest.mark.parametrize("mutation", [
    "gap", "overlap", "end", "claim", "wrong-profile", "disk", "budget", "contact",
    "heading", "reflection", "bounds", "false-clear",
])
def test_resealed_failure(certs, mutation):
    blocked = (170, 150, 150)
    stops = blocked if mutation in {"heading", "reflection", "false-clear"} else cap.CLEAR
    packet = unseal(deepcopy(certs[stops]))
    cells = packet["cap_cover"]
    if mutation == "gap":
        del cells[4]
    elif mutation == "overlap":
        cells.insert(1, cells[0])
    elif mutation == "end":
        cells.pop()
    elif mutation == "claim":
        cells[0][-1] = "unsupported"
    elif mutation == "wrong-profile":
        stops = blocked
    elif mutation == "disk":
        packet["controls"][4]["proof"]["grade"] = "OPEN"
    elif mutation == "budget":
        packet["controls"][0]["proof"]["work_budget"] *= 2
    elif mutation == "contact":
        packet["domain"]["failure_arcs"] = "closed"
    elif mutation == "heading":
        packet["controls"][4]["ray"][0] += 1
    elif mutation == "reflection":
        packet["controls"][4] = packet["controls"][3]
    elif mutation == "bounds":
        packet["bounds"]["wrist_radius"][0] = "1"
    elif mutation == "false-clear":
        packet["cap_cover"] = certs[cap.CLEAR]["cap_cover"]
    with pytest.raises(ValueError):
        family.read(stops, sealed(packet))


def test_clear_chart_yaw_radial_and_reflections():
    model = family.target(cap.CLEAR)
    for sign in (-1, 1):
        for x, grade in [(".88908229", "NO"), (".88908230", "YES"),
                         ("1.24222051", "YES"), ("1.24222052", "NO")]:
            p = (sign*Q(x), 0, 0)
            assert family.classify_clear(model.physical, p) == grade
        assert family.classify_clear(model.physical, ("-.894", 0, sign*Q(".86"))) == "YES"
        assert family.classify_clear(model.physical, ("-.894", ".01", sign*Q(".86"))) == "NO"


def test_reject_transfer_to_less_permissive_bend_or_different_chain():
    tip = ("-.894", 0, ".86")
    blocked = family.target((170, 150, 150))
    with pytest.raises(ValueError):
        family.classify_clear(blocked.physical, tip)
    with pytest.raises(ValueError):
        cap.produce_cover(blocked)
    other = family.target(cap.CLEAR).physical
    other["abc"][0] = "2"
    with pytest.raises(ValueError):
        family.classify_clear(other, tip)
    with pytest.raises(ValueError):
        family.target((170, 165, 165))


@pytest.mark.skipif(not os.environ.get("URU02G2_TEST_RUN"), reason="requires original D07 stage")
def test_reopen_roster_and_refuse_modified_result(tmp_path):
    from uru_02g3_arm02_family import run

    previous = Path(os.environ["URU02G2_TEST_RUN"])
    target = tmp_path / "family"
    result = run(previous, target, False)
    assert result["counts"] == {"ACCEPT": 94, "PARTIAL": 14}
    assert result["components"] == {"2": 65, "4": 29}
    assert run(previous, target, True) == result
    with pytest.raises(FileExistsError):
        run(previous, target, False)
    ledger = target / "topology.csv"
    ledger.write_text(ledger.read_text().replace("PARTIAL", "ACCEPT", 1))
    with pytest.raises(ValueError, match="changed replay summary"):
        run(previous, target, True)
