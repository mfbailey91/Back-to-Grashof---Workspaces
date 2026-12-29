"""Physical sections on either side of the signed inner-circle tangent."""

from fractions import Fraction as Q

import pytest
import uru_02h_sections as cli

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g5 import boundary
from grashof_workspace.pointing_families.uru_02h import sections

A, B, C = Q(8, 5), Q(6, 5), Q(1, 5)
ARM = make_profile((A, B, C), CLASSES["typical90"])
X = Q(
    13877089699048497601749368597672034253651923351327091620170616129629829059,
    14134776518227074636666380005943348126619871175004951664972849610340958208,
)


@pytest.mark.parametrize("sy,sz", [(1, 1), (1, -1), (-1, 1), (-1, -1)])
@pytest.mark.parametrize("shift", [0, Q(1, 10**74), -Q(1, 10**74)])
def test_signed_equator_preserves_a_gap_below_default_isolation_width(sy, sz, shift):
    # Independent exact sign. The triple-angle polynomial is increasing
    # here, so (X+c)/b above cos(10 deg) implies a nonzero gap.
    r = (X + shift + C) / B
    assert Q(7, 8) < r < 1
    gap = 4 * (4 * r**3 - 3 * r) ** 2 > 3
    assert gap == (shift > 0)
    p, q = (-X - shift, 0, sz * A), (-X - shift, sy * Q(3, 10), sz * A)
    packet = sections.reopen(ARM, sections.cut(ARM, p, q))
    assert packet["status"] == "ACCEPT" and not packet["contacts"]
    assert packet["method"] == "equatorial-circle"
    assert len(packet["intervals"]) == (2 if gap else 1)
    assert all(i["start_closed"] and i["finish_closed"] for i in packet["intervals"])
    assert sections.reopen(ARM, sections.cut(ARM, q, p)) == sections.reversed_packet(packet)
    if gap:
        enter, exit_ = packet["events"][1:-1]
        assert enter["features"] == exit_["features"] == ["middle-lateral"]
        assert enter["right"] == exit_["left"] == "NO"
        lo, hi = (tuple(map(Q, v["parameter"])) for v in (enter, exit_))
        assert 0 < hi[0] - lo[1] < hi[1] - lo[0] < Q(1, 10**35)


def test_cli_reopens_legacy_reference_and_rejects_boolean_budget(tmp_path):
    p, q = ("2", "0", "0"), ("21/10", "0", "0")
    packet = sections.cut(ARM, p, q)
    request = {k: packet[k] for k in ("physical_id", "start", "finish")}
    models = {request["physical_id"]: ARM}
    request["request_id"] = "test"
    path, ref = tmp_path / "new", tmp_path / "prior"
    records.write(path, {"request_id": "test", "packet": packet})
    old = boundary.cut(ARM, p, q)
    records.write(ref, {"request_id": "test", "packet": old})
    assert cli.verify(path, models, [request], ref, True)["reference_matches"] == 1
    old["work"] += 1
    records.write(ref, {"request_id": "test", "packet": old})
    with pytest.raises(ValueError, match="seal mismatch"):
        cli.verify(path, models, [request], ref, True)
    records.write(path, {"request_id": "test", "packet": sections.cut(ARM, p, q, root_budget=0)})
    with pytest.raises(ValueError, match="root budget"):
        cli.verify(path, models, [dict(request, root_budget=False)], None, False)
