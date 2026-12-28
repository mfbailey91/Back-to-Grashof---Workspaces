"""Identity and acceptance rules for Work 02D.1."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

BASE = "7224bb72973600aa3d7a95a44724583a48551c7e"
LAB = Path("docs/paper/interactive/pointing_lab")
PARENT_02C = Path("results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative")
PARENT_02D = Path("results/pointing_program/02d_uru/2026-12-17_work02d_review")
POLICY = {
    "position": "retained 02C direct point decisions",
    "cell_arithmetic": "guarded binary64",
    "formal_cells": "OPEN except separately proved analytical controls",
    "max_flagged_area_ratio": 0.5,
    "max_crossing_displacement_over_scale": 0.002,
    "max_validated_volume_gap_fraction": 0.01,
    "memory_ceiling_bytes": 4 * 1024**3,
    "workers": 1,
}


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def as_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, data: Any) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


def git(root: Path, *args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=root, text=True)


def read_inventory(root: Path) -> dict[str, str]:
    """Verify every listed parent payload before accepting its identity."""
    entries: dict[str, str] = {}
    root = root.resolve()
    for line in (root / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        file = root / name
        if (not re.fullmatch("[0-9a-f]{64}", digest) or "\\" in name
                or any(part in {"", ".", ".."} for part in name.split("/"))
                or not file.resolve().is_relative_to(root) or file.is_symlink()):
            raise ValueError(f"unsafe checksum row {name}")
        if name in entries:
            raise ValueError(f"duplicate checksum row {name}")
        if not file.is_file() or sha(file) != digest:
            raise ValueError(f"changed checksum input {name}")
        entries[name] = digest
    if not entries:
        raise ValueError("empty checksum ledger")
    return entries


def source_identity(root: Path) -> dict[str, Any]:
    paths = set(git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard",
                    "--", "src", "scripts", "tests", "configs", str(LAB),
                    "pyproject.toml").split("\0"))
    paths.discard("")
    return {"git_base": git(root, "rev-parse", "HEAD").strip(),
            "source": {name: sha(root / name) for name in sorted(paths)
                       if (root / name).is_file()}}


def parents(root: Path, reference: Path, kit: Path) -> dict[str, Any]:
    result = {}
    for tag, folder in (("02C", reference / PARENT_02C), ("02D", root / PARENT_02D),
                        ("kit", kit)):
        entries = read_inventory(folder)
        required = {"02C": 311, "02D": 358, "kit": 22}[tag]
        if len(entries) != required:
            raise ValueError(f"unexpected parent {tag} inventory {len(entries)}")
        result[tag] = {"inventory": sha(folder / "SHA256SUMS"), "files": entries}
    return result


def require_identity(declared: dict[str, Any], actual: dict[str, Any]) -> None:
    if declared != actual:
        raise ValueError("frozen source or parent identity drift")


def gate_results(
    sections: dict[str, Any], candidates: dict[str, Any], comparison: dict[str, Any],
) -> dict[str, Any]:
    discovered = [name for name, row in candidates.items()
                  if sections.get("controls_pass") is True
                  and all(row.get(key) is True for key in (
                      "blind_neighborhood", "qualifying_solid", "phase_controls_pass",
                      "independent_witnesses"))]
    engineering = []
    volumes = []
    topology = []
    for name in discovered:
        row = comparison.get(name, {})
        area, legacy = row.get("worst_area"), row.get("baseline_worst_area")
        displacement = row.get("crossing_p95_over_scale")
        if (row.get("matched_ceiling") is True and row.get("confirmation_complete") is True
                and row.get("all_strata_nonworsening") is True
                and row.get("new_missing_crossings") == 0
                and isinstance(area, (int, float)) and isinstance(legacy, (int, float))
                and 0 <= area <= POLICY["max_flagged_area_ratio"] * legacy
                and isinstance(displacement, (int, float))
                and 0 <= displacement <= POLICY["max_crossing_displacement_over_scale"]):
            engineering.append(name)
        bounds = row.get("validated_volume_bounds")
        if (row.get("branch_complete_enclosure") is True and isinstance(bounds, list) and bounds
                and all(isinstance(pair, list) and len(pair) == 2
                        and all(isinstance(v, (int, float)) for v in pair)
                        and 0 <= pair[0] <= pair[1] and pair[1] > 0
                        and (pair[1] - pair[0]) / pair[1] <= POLICY["max_validated_volume_gap_fraction"]
                        for pair in bounds)):
            volumes.append(name)
        if row.get("independent_topology_review") is True and row.get("open_connections") == 0:
            topology.append(name)
    return {
        "G2": {"status": "PASS" if discovered else "HELD", "methods": discovered,
               "requirement": "blind neighborhood, phase checks and a qualifying serialized solid"},
        "G3": {"status": "PASS" if engineering else "HELD", "methods": engineering,
               "requirement": "matched ceiling, paired strata, worst flagged area and displacement"},
        "G4": {"status": "PASS" if volumes else "HELD", "methods": volumes,
               "requirement": "reviewed whole-domain enclosures and <=1% relative gap"},
        "G5": {"status": "PASS" if topology else "HELD", "methods": topology,
               "requirement": "independent argument covering open connections and contacts"},
    }
