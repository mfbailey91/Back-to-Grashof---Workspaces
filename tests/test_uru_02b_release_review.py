"""Release-runner contracts for the independent 02B corrective review kit."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

RUNNER = Path(__file__).parents[1] / "scripts/run_pointing_work02b.py"
SPEC = importlib.util.spec_from_file_location("run_pointing_work02b", RUNNER)
assert SPEC is not None and SPEC.loader is not None
runner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runner)


def _review_kit(tmp_path: Path) -> Path:
    kit = tmp_path / "review"
    kit.mkdir(parents=True)
    files = {
        "README.md": b"review\n",
        "URU_02B_Review.md": b"report\n",
        "URU_02B_Sections.html": b"<html></html>\n",
        "URU_02B_Arm08.png": b"png\n",
        "replay-by-arm.csv": b"id,unknown\nW,2\n",
        "evidence.jsonl": b'{"decision":"YES"}\n',
        "verification.json": b"{}\n",
        "locks.py": b"print('{}')\n",
        "cases.cjs": b"console.log('{}');\n",
        "review_02b_reach.cjs": b"console.log('{}');\n",
        "verify.py": b"print('{}')\n",
        "reach.json": json.dumps(
            {
                "scope": "selected grid nodes only",
                "totals": {
                    "recovered_yes": 7,
                    "excluded_distance": 11,
                    "excluded_refinement": 2,
                    "unknown": 0,
                },
            }
        ).encode(),
    }
    lines = []
    for name, payload in files.items():
        path = kit / name
        path.write_bytes(payload)
        lines.append(f"{hashlib.sha256(payload).hexdigest()}  {name}\n")
    (kit / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
    return kit


def test_review_kit_verification_and_status_separation(tmp_path: Path) -> None:
    kit = _review_kit(tmp_path)
    reviewed = runner.verify_review_kit(kit)

    assert reviewed["checksums_verified"] == 12
    assert reviewed["reference_totals"]["excluded_refinement"] == 2
    assert reviewed["production_status"]["recovered_yes"] == "YES"
    assert reviewed["production_status"]["excluded_distance"] == "NO"
    assert reviewed["production_status"]["excluded_refinement"] == "UNKNOWN"
    assert reviewed["production_status"]["remaining_unknown"] == 2


def test_review_kit_rejects_tampering_and_unsafe_paths(tmp_path: Path) -> None:
    kit = _review_kit(tmp_path)
    (kit / "reach.json").write_text("{}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        runner.verify_review_kit(kit)

    kit = _review_kit(tmp_path / "other")
    with (kit / "SHA256SUMS").open("a", encoding="utf-8") as stream:
        stream.write(f"{'0' * 64}  ../outside\n")
    with pytest.raises(ValueError, match="unsafe review-kit checksum path"):
        runner.verify_review_kit(kit)
