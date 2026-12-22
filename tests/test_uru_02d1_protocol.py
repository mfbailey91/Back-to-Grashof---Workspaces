import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from uru_02d1_protocol import gate_results, read_inventory, require_identity


def test_missing_or_unmatched_pilots_cannot_pass():
    state = gate_results({}, {}, {})
    assert [state[f"G{i}"]["status"] for i in (2, 3, 4, 5)] == ["HELD"] * 4
    state = gate_results(
        {"controls_pass": True},
        {"B1": {"blind_neighborhood": True, "qualifying_solid": False,
                "phase_controls_pass": True, "independent_witnesses": True}},
        {"B1": {"matched_ceiling": True, "baseline_worst_area": .1, "worst_area": .01}},
    )
    assert state["G2"]["status"] == "HELD"
    assert state["G3"]["status"] == "HELD"


def test_ledger_rejects_unsafe_duplicate_or_changed_files(tmp_path):
    from hashlib import sha256

    payload = b"pinned"
    digest = sha256(payload).hexdigest()
    file = tmp_path / "point.json"
    file.write_bytes(payload)
    checks = tmp_path / "SHA256SUMS"
    checks.write_text(f"{digest}  point.json\n")
    assert len(read_inventory(tmp_path)) == 1
    file.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        read_inventory(tmp_path)
    checks.write_text(f"{digest}  ../point.json\n")
    with pytest.raises(ValueError, match="unsafe"):
        read_inventory(tmp_path)
    file.write_bytes(payload)
    checks.write_text(f"{digest}  point.json\n" * 2)
    with pytest.raises(ValueError, match="duplicate"):
        read_inventory(tmp_path)


def test_declared_snapshot_compares_membership_and_values():
    require_identity({"src": {"a.py": "x"}}, {"src": {"a.py": "x"}})
    with pytest.raises(ValueError, match="drift"):
        require_identity({"src": {"a.py": "x"}}, {"src": {"a.py": "y"}})
    with pytest.raises(ValueError, match="drift"):
        require_identity({"src": {"a.py": "x"}}, {"src": {"a.py": "x", "b.js": "z"}})
