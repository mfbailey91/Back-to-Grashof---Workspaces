"""Regressions for physical roster and archived-position admission."""

from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_uru_02f3a_scenarios import roster
from grashof_workspace.pointing_families.uru_02f4.atlas import Evaluator
from grashof_workspace.pointing_families.uru_02f4.grid import Lattice, registered_studies


def test_roster_requires_unique_receipt_ids():
    rows = [{"id": tag} for tag in ("A", "B")]
    assert roster(rows, 2) == roster(rows[::-1], 2)
    with pytest.raises(ValueError, match="duplicate"):
        roster([rows[0], rows[0]], 2)


@pytest.mark.parametrize("evidence", [None, "0" * 64])
def test_raw_position_metadata_cannot_exclude_a_certified_full_center(evidence):
    lattice = Lattice.create(registered_studies({})["w5-14-axial"])
    model = Evaluator(lattice)
    index = 1267
    assert model.row(index)[0]["full"]["status"] == "FULL"
    forged = {
        "index": index, "request_id": lattice.query(index).identity,
        "status": "NO", "strict_status": "NO", "source": "checked-position",
        "evidence_id": evidence,
    }
    with pytest.raises(ValueError, match="not reopened"):
        model.row(index, archive=forged)
    assert model.row(index)[0]["full"]["status"] == "FULL"
