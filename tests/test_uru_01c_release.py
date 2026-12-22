import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))

from attest_uru_01c import verify_files, verify_grid


def grid_control():
    proof={"elevation":0,"points":[{"weights":[4,4,4,4],"full":[True]*6,"meridian":True,"transverse":True}]}
    data={"elevation":0,"points":[{"weights":[4,4,4,4],"labels":["FULL"]*6,
                                   "routes":{"M":True,"T":True},"winding":["NOT_APPLICABLE","YES","YES"],
                                   "replays":{}}]}
    return [data],[proof]


def test_refuses_forged_lattice_label_and_winding():
    actual,expected=grid_control()
    assert verify_grid(actual,expected)["totals"]["yaw_expected"]==1
    actual[0]["points"][0]["labels"][1]="ARCS"
    with pytest.raises(ValueError,match="altered analytical label"):
        verify_grid(actual,expected)
    actual,expected=grid_control()
    actual[0]["points"][0]["winding"][2]="NO"
    with pytest.raises(ValueError,match="turn disposition"):
        verify_grid(actual,expected)


def test_changed_frozen_source_is_a_blocker(tmp_path):
    file=tmp_path/"source.py"
    file.write_bytes(b"first")
    declared={"source.py":hashlib.sha256(file.read_bytes()).hexdigest()}
    verify_files(tmp_path,declared)
    file.write_bytes(b"changed")
    with pytest.raises(ValueError,match="hashed input"):
        verify_files(tmp_path,declared)
