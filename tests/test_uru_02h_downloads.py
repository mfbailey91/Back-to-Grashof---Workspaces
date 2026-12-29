"""Independent enrollment of the offline inspector's nine fixed controls."""

import json

import pytest
import uru_02h0_preview as preview

from grashof_workspace.pointing_families.uru_02h import point


@pytest.fixture
def browser(tmp_path, monkeypatch):
    # Isolate the roster gate. Real point semantics are tested in test_uru_02h_point.
    reports = []
    for name, (tip, reach, full) in preview.DOWNLOADS.items():
        packet = {
            "tip": tip,
            "reach": reach,
            "full_pointing": full,
            "status": "COMPLETE",
            "active_features": [],
            "residuals": None,
        }
        (tmp_path / name).write_text(json.dumps(packet))
        reports.append(
            {"file": name, "submitted_tip": tip.copy(), "reach": reach, "full_pointing": full}
        )
    monkeypatch.setattr(point, "verify_point", lambda packet, row, expected_tip: packet)
    return {
        "browser": "offline-test",
        "offline": True,
        "remote": [],
        "errors": [],
        "downloads": reports,
    }


@pytest.mark.parametrize(
    "change", ["subset", "duplicate", "rename", "tip", "grade", "witness", "browser"]
)
def test_full_download_roster_is_required(browser, tmp_path, change):
    manifest = tmp_path / "browser.json"
    manifest.write_text(json.dumps(browser))
    assert len(preview.replay_downloads(tmp_path, {})["downloads"]) == 9
    rows = browser["downloads"]
    if change == "subset":
        rows.pop()
    elif change == "duplicate":
        rows[-1] = rows[0]
    elif change == "rename":
        rows[0]["file"] = "other.json"
    elif change == "tip":
        rows[0]["submitted_tip"][1] = ".1"
    elif change == "grade":
        rows[0]["reach"] = "NO"
    elif change == "witness":
        member = tmp_path / rows[0]["file"]
        member.write_text(json.dumps({**json.loads(member.read_text()), "status": "INCOMPLETE"}))
    else:
        browser["browser"] = ""
    manifest.write_text(json.dumps(browser))
    with pytest.raises(ValueError):
        preview.replay_downloads(tmp_path, {})
