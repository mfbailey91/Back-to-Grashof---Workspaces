from pathlib import Path
import subprocess
import sys

from uru_02f5d_rules import solve_families
from uru_02f5b_spatial import read_json


def test_family_selection_follows_physical_geometry(tmp_path):
    common = {"abc": ["2/9", "16/9", "1/25"], "denominator": 1,
              "stops": [[-13, 13], [-170, 170], [[-140, -100], [100, 140]],
                        [-165, 165], [-165, 165]],
              "axes": {"x": [-1, 0, 1], "y": [0], "z": [0]}}
    eligible = {**common, "id": "unfamiliar", "profile": "reversed"}
    other = {**common, "id": "misleading", "profile": "P001",
             "abc": ["16/9", "2/9", "1/25"]}
    registrations, certificates = solve_families([eligible, other], tmp_path)
    assert list(registrations) == ["unfamiliar"]
    assert read_json(tmp_path / "unfamiliar.json")["finite"] == "NNN"
    assert not (tmp_path / "misleading.json").exists()
    assert len(certificates) == 1


def test_candidate_cannot_open_section_comparators():
    script = Path(__file__).resolve().parents[1] / "scripts" / "uru_02f5d_rules.py"
    help_text = subprocess.check_output([sys.executable, str(script), "solve", "--help"], text=True)
    assert "--sections" not in help_text
