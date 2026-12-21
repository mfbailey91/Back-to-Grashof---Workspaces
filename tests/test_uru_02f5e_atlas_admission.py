from copy import deepcopy
from fractions import Fraction

import pytest

from build_uru_02f5d_mesh_atlas import normalize_radial, rule_for
from grashof_workspace.pointing_families.uru_02f.request import Request, digest
from grashof_workspace.pointing_families.uru_02f5c import boundary
from grashof_workspace.pointing_families.uru_02f5d import balanced, contact


def sweep_row():
    lengths = ["1.6", "0.6", "0.8"]
    r0, f0 = balanced.radial_sets(*lengths)
    rl, fl = balanced.radial_sets(*lengths, 135)
    return {"id": "07-J3-135", "cohort": "sweep", "abc": lengths, "elbow_deg": 135,
            "stops": [[-170, 170], [-180, 180], [-135, 135], [-180, 180], [-120, 120]],
            "radial": {"R0": r0, "F0": f0, "RL": rl, "FL": fl}}


def reseal(packet):
    return {**packet, "sha256": digest(packet)}


def test_impossible_arm_07_layer_is_rejected():
    row = sweep_row()
    assert normalize_radial(row)["FL"] == []
    row["radial"]["FL"] = deepcopy(row["radial"]["R0"])
    with pytest.raises(ValueError, match="FL.*component"):
        normalize_radial(row)


@pytest.mark.parametrize("edit, reason", [
    (lambda layers: layers.pop("RL"), "inventory"),
    (lambda layers: layers.update(EXTRA=[]), "inventory"),
    (lambda layers: layers["RL"][0].update(kind="sphere"), "dimension"),
    (lambda layers: layers["RL"][0].update(closed=False), "membership"),
    (lambda layers: layers["RL"][0]["lo"].update(bounds=["0", "9"]), "enclosure"),
])
def test_even_resealed_wrong_radial_semantics_are_rejected(edit, reason):
    row = sweep_row()
    edit(row["radial"])
    with pytest.raises(ValueError, match=reason):
        normalize_radial(reseal(row))


def test_foreign_contact_rule_is_rejected_before_constants():
    canonical = boundary.profile()
    row = {"id": "ordered-geometry", "abc": ["4/3", "2/3", "1/25"],
           "stops": [[-13, 13], [-170, 170], [[-175, -120], [120, 175]], [-165, 165], [-165, 165]]}
    foreign = Request.create(row["abc"], (0, 0, 0), stops=row["stops"], units="degrees")
    assert not boundary.recognized(foreign)
    assert boundary.recognized(canonical)
    cert = reseal({"profile": foreign.identity, "bounds": {
        key: value.json() for key, value in contact.constants()[-1].items()}})
    record = {"physical_id": foreign.identity, "certificate": cert, "proof": cert["sha256"], "kind": "p155"}
    with pytest.raises(ValueError, match="actual P155 physical scope"):
        rule_for(row, reseal({"rules": [record]}))
