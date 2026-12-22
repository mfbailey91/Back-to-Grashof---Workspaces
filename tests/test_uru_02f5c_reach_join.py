from pathlib import Path
import gzip
import zipfile

import pytest

from project_uru_02f5c import coherent_reach
from verify_uru_02f5c_reach_admission import grammar


def test_position_reach_does_not_inherit_a_negative_full_pointing_grade():
    assert coherent_reach("O","N")==("U","O","N")
    assert coherent_reach("Y","N")==("U","Y","N")
    assert coherent_reach("U","N")==("U","U","N")


def test_no_position_packet_proves_universal_pointing_or_its_own_source():
    assert coherent_reach("Y","O")==("U","Y","O")
    assert coherent_reach("U","O")==("U","U","O")
    assert coherent_reach("U","Y")==("Y","Y","Y")


def test_reach_and_full_conflict_stops_admission():
    with pytest.raises(ValueError,match="pointing YES and independently verified position NO"):
        coherent_reach("N","Y")


def test_duplicate_key_is_rejected_before_candidate_readback(tmp_path):
    path=tmp_path/"duplicated-row.jsonl.gz"
    with gzip.open(path,"wt") as stream:
        stream.write('{"grade":"N","grade":"Y"}\n')
    with pytest.raises(ValueError,match="repeated JSON key grade"):
        grammar(tmp_path)


def test_duplicate_npz_member_is_rejected_before_candidate_readback(tmp_path):
    path=tmp_path/"duplicated-members.npz"
    with zipfile.ZipFile(path,"w") as stream:
        stream.writestr("codes.npy",b"first")
        with pytest.warns(UserWarning,match="Duplicate name"):
            stream.writestr("codes.npy",b"second")
    with pytest.raises(ValueError,match="ambiguous compact certificate members"):
        grammar(tmp_path)
