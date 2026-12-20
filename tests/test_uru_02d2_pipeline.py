import sys
from pathlib import Path

import pytest

from grashof_workspace.pointing_families.uru_02d.solids import Block, export_solid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from uru_02d2_mini import mini_design
from uru_02d2_protocol import (
    Slot,
    canonical,
    read,
    reduce_rows,
    verify_bank,
    verify_slot,
    write_slot,
)

SLOT = Slot("mini", "SYNTHETIC", "test-gap", 2, 0, 4)
SOURCE = "dedicated-analytical-test-design"


def test_live_mini_comparison_and_bridged_gap(tmp_path):
    good = tmp_path / "good"
    bad = tmp_path / "bad"
    assert mini_design(good)["confirmation"] == "PASS"
    assert mini_design(bad, bridge=True)["confirmation"] == "NOT_ELIGIBLE"
    audited = verify_slot(good / SLOT.key, SLOT, SOURCE)
    rejected = verify_slot(bad / SLOT.key, SLOT, SOURCE)
    assert audited["status"] == "PASS"
    assert rejected["status"] == "HELD"
    assert rejected["probes"][1]["mesh"] == "IN"
    assert reduce_rows((SLOT,), (audited,))["SYNTHETIC"]["status"] == "PASS"
    assert reduce_rows((SLOT,), ())["SYNTHETIC"]["missing"] == [SLOT.key]
    with pytest.raises(ValueError, match="duplicate"):
        reduce_rows((SLOT,), (audited, audited))


def test_stale_bank_changed_source_and_forged_summary(tmp_path):
    out = tmp_path / "test"
    mini_design(out)
    folder = out / SLOT.key
    frozen = read(out / "freeze.json")
    verify_bank(out / "bank", frozen, frozen["design"]["settings"])
    metadata = out / "bank/queries.json"
    altered = read(metadata)
    altered["freeze"] = "0" * 64
    metadata.write_bytes(canonical(altered))
    with pytest.raises(ValueError, match="stale"):
        verify_bank(out / "bank", frozen, frozen["design"]["settings"])
    with pytest.raises(ValueError, match="source"):
        verify_slot(folder, SLOT, "different")
    audit = folder / "audit.json"
    assert verify_slot(folder, SLOT, SOURCE)["status"] == "PASS"
    fake = read(audit)
    fake["probes"][0]["mesh"] = "OUT"
    audit.write_bytes(canonical(fake))
    with pytest.raises(ValueError, match="forged"):
        verify_slot(folder, SLOT, SOURCE)
    audit.write_text('{"time":NaN}')
    with pytest.raises(ValueError, match="invalid JSON"):
        verify_slot(folder, SLOT, SOURCE)


def test_empty_and_foreign_candidate(tmp_path):
    cells = {"frame": "base_xyz", "cells": []}
    folder = tmp_path / "empty"
    folder.mkdir()
    row = write_slot(folder, SLOT, cells, [], scale=1, profile="test-only",
                     extraction={}, seconds=0, peak_bytes=1, ceiling_s=1, source=SOURCE)
    assert row["status"] == "HELD"
    folder = tmp_path / "foreign"
    folder.mkdir()
    export_solid(folder / "surface.obj", [Block((0, 0, 0), (1, 1, 1), "one")], "C")
    with pytest.raises(ValueError, match="foreign"):
        write_slot(folder, SLOT, cells, [], scale=1, profile="test-only",
                   extraction={}, seconds=0, peak_bytes=1, ceiling_s=1, source=SOURCE)
