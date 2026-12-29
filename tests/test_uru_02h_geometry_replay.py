"""A selected-pair diagnostic cannot substitute for the frozen 02G.5 replay."""

import hashlib
import sys

import pytest
import uru_02h_geometry_replay as replay


def test_full_replay_requires_trace_paths_and_both_pins(tmp_path, monkeypatch):
    roster = tmp_path / "roster.json"
    roster.write_bytes(b'{"cases":{}}')
    args = ["replay", "--require-baseline", "--run", str(tmp_path), "--roster", str(roster)]
    monkeypatch.setattr(sys, "argv", args)
    with pytest.raises(SystemExit) as exc:
        replay.main()
    assert exc.value.code == 2
    args.extend(["--prior-run", str(tmp_path), "--prior-kit", str(tmp_path)])
    with pytest.raises(ValueError, match="baseline roster"):
        replay.main()
    monkeypatch.setattr(replay, "BASELINE_ROSTER", hashlib.sha256(roster.read_bytes()).hexdigest())
    seal = tmp_path / "surface" / "wire-seal.json"
    seal.parent.mkdir()
    seal.write_text("{}")
    with pytest.raises(ValueError, match="baseline wire seal"):
        replay.main()


def records():
    reports = {}
    for key, pair in replay.BASELINE_PAIRS.items():
        arm, treatment = key.split("/")
        first = f"{treatment}/L3/1" if arm == "01" else "initial/endpoints/4"
        hit = {"kind": "strict-piercing", "point": ["1", "2", "3"]}
        reports[key] = {
            "face_pair": pair,
            "JS": {"intersection": hit},
            "OBJ": {"intersection": hit},
            "pre_export": {
                "binary32_encoding_matches_JS": True,
                "first_observed_defect_on_selected_ancestry": first,
                "trace": [
                    {"stage": "initial/chart", "intersection": None},
                    {"stage": first, "intersection": hit},
                    {"stage": "pre-export-final", "array_face_pair": pair, "intersection": hit},
                ],
                "final_defect": hit,
            },
        }
    return reports


def test_baseline_requires_the_exact_six_pairs():
    rows = records()
    assert len(rows) == 6
    replay.require_baseline_reports(rows)
    rows.pop("06/R")
    with pytest.raises(ValueError, match="six"):
        replay.require_baseline_reports(rows)
    rows = records()
    rows["01/RL"]["face_pair"] = rows["01/RLP"]["face_pair"]
    with pytest.raises(ValueError, match="wrong baseline face pair"):
        replay.require_baseline_reports(rows)


@pytest.mark.parametrize("wire", ["JS", "OBJ"])
def test_baseline_requires_both_wire_piercings(wire):
    rows = records()
    rows["06/R"][wire]["intersection"] = {"kind": "nonincident-contact"}
    with pytest.raises(ValueError, match="strict wire piercing"):
        replay.require_baseline_reports(rows)


@pytest.mark.parametrize("change", ["missing", "encoded", "first", "final", "location"])
def test_baseline_requires_reconstructed_source_and_correct_first_event(change):
    rows = records()
    case = rows["06/R"]
    src = case["pre_export"]
    if change == "missing":
        del case["pre_export"]
    elif change == "encoded":
        src["binary32_encoding_matches_JS"] = False
    elif change == "first":
        src["trace"][1]["stage"] = "initial/endpoints/3"
    elif change == "final":
        src["final_defect"] = None
        src["trace"][-1]["intersection"] = None
    else:
        src["final_defect"] = {"kind": "strict-piercing", "point": ["4", "5", "6"]}
    with pytest.raises(ValueError, match="binary64"):
        replay.require_baseline_reports(rows)
