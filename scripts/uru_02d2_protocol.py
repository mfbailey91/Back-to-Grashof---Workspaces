"""Receipts for reopened URU solids and fail-closed selection."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import math
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from uru_02d1_protocol import sha

from grashof_workspace.pointing_families.uru_02d.solids import XYZ, MeshReader

METHODS = ("B2", "C-seeded")
FOUR_GIB = 4 * 1024**3
ARTIFACT_NAMES = frozenset(("cells.json.gz", "surface.obj", "sidecar.json", "audit.json"))


def canonical(data: Any) -> bytes:
    return (json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode()


def read(path: Path) -> Any:
    def reject(value: str) -> None:
        raise ValueError(f"invalid JSON number {value}")
    return json.loads(path.read_bytes(), parse_constant=reject)


def write(path: Path, data: Any) -> None:
    with path.open("xb") as stream:
        stream.write(canonical(data))


def save_cells(path: Path, data: Any) -> None:
    with path.open("xb") as stream, gzip.GzipFile(fileobj=stream, filename="", mode="wb", mtime=0) as zipped:
        zipped.write(canonical(data))


def read_cells(path: Path) -> Any:
    return json.loads(gzip.decompress(path.read_bytes()))


def fingerprint(data: Any) -> str:
    return hashlib.sha256(canonical(data)).hexdigest()


@dataclass(frozen=True, order=True)
class Slot:
    split: str
    method: str
    arm: str
    n: int
    phase: int
    ceiling_T: int

    @property
    def key(self) -> str:
        return f"{self.method}-{self.arm}-{self.n}-{self.phase}-{self.ceiling_T}"


def slots(path: Path) -> tuple[Slot, ...]:
    with path.open(newline="", encoding="utf-8") as stream:
        rows = tuple(Slot(r["split"], r["method"], r["arm"], int(r["n"]), int(r["phase"]),
                          int(r["ceiling_T"])) for r in csv.DictReader(stream))
    if not rows or len(rows) != len(set(rows)) or len(rows) != len({row.key for row in rows}):
        raise ValueError("missing or duplicate slot schedule")
    return rows


def normalize_angle(angle: float, seam: float) -> float:
    return seam + (angle - seam) % math.tau


def cell_vote(cells: dict[str, Any], p: XYZ) -> str:
    if cells["frame"] == "base_xyz":
        votes = {cell["status"] for cell in cells["cells"] if all(
            low <= x <= high for low, x, high in zip(cell["lower"], p, cell["upper"], strict=True)
        )}
        if votes == {"IN"} or votes == {"OUT"}:
            return votes.pop()
        return "OPEN"
    r, z = math.hypot(p[0], p[1]), p[2]
    seam = cells["seam"]
    theta = normalize_angle(math.atan2(p[1], p[0]), seam)
    angles = (theta, seam+math.tau) if theta == seam else (theta,)
    votes = set()
    for cell in cells["cells"]:
        if not (cell["radius"][0] <= r <= cell["radius"][1]
                and cell["height"][0] <= z <= cell["height"][1]):
            continue
        inner, outer = cell["inner"], cell["outer"]
        if "CONFLICT" in cell["reasons"] or "UNSUPPORTED" in cell["reasons"]:
            votes.add("OPEN")
        elif (inner and r == 0) or any(lo <= a <= hi for lo, hi in inner for a in angles):
            votes.add("IN")
        elif (outer and r == 0) or any(lo <= a <= hi for lo, hi in outer for a in angles):
            votes.add("OPEN")
        else:
            votes.add("OUT")
    return votes.pop() if len(votes) == 1 else "OPEN"


def geometry_summary(mesh: MeshReader | None) -> dict[str, Any]:
    if mesh is None:
        return {"valid": False, "reason": "no reopened candidate OBJ"}
    return {
        "valid": mesh.valid, "method": mesh.method, "signed_volume": mesh.volume,
        "vertices": len(mesh.vertices), "faces": len(mesh.triangles),
        "components": mesh.components, "defects": mesh.defects,
        "bounds": [mesh.vertices.min(axis=0).tolist(), mesh.vertices.max(axis=0).tolist()],
        "scope": "reopened numerical inner approximation",
    }


def audit_probes(
    cells: dict[str, Any], mesh: MeshReader | None, probes: list[dict[str, Any]], scale: float,
) -> list[dict[str, Any]]:
    checked = []
    for query in probes:
        p = tuple(query["p"])
        expected = query["expected"]
        if len(p) != 3 or any(not math.isfinite(x) for x in p) or expected not in {"IN", "OUT"}:
            raise ValueError("invalid audit probe")
        partition = cell_vote(cells, p)
        membership = mesh.lookup(p) if mesh else "UNAVAILABLE"
        stencil = []
        step = 1e-6 * scale
        if expected == "IN" and partition == "IN" and membership == "IN" and mesh:
            for i in range(3):
                for sign in (-1, 1):
                    point = tuple(x + step*sign if j == i else x for j, x in enumerate(p))
                    stencil.append({"p": point, "partition": cell_vote(cells, point),
                                    "mesh": mesh.lookup(point)})
        referee = query.get("referee", {})
        independent = (referee.get("position") == ("YES" if expected == "IN" else "NO")
                       and (expected == "OUT" or (
                           referee.get("valid_pose") is True
                           and 0 <= referee.get("independent_error", math.inf) <= 1e-9*scale
                           and referee.get("min_margin", -math.inf) >= 0)))
        passing = (partition == expected and membership == expected and independent
                   and (expected == "OUT" or len(stencil) == 6 and all(
                       s["partition"] == "IN" and s["mesh"] == "IN" for s in stencil)))
        checked.append({**query, "partition": partition, "mesh": membership, "stencil": stencil,
                        "stencil_step": step, "passed": passing})
    return checked


def rounded_geometry_signature(record: dict[str, Any]) -> tuple[Any, ...]:
    return (record["mesh"]["valid"], tuple(row["passed"] for row in record["probes"]),
            record["status"])


def write_slot(
    folder: Path, slot: Slot, cells: dict[str, Any], probes: list[dict[str, Any]], *,
    scale: float, profile: Any, extraction: dict[str, Any], seconds: float, peak_bytes: int,
    ceiling_s: float | None, source: str, extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Write after cell creation and export. Tests and research use this same path."""
    write_cells = folder / "cells.json.gz"
    if not write_cells.exists():
        save_cells(write_cells, cells)
    else:
        if canonical(read_cells(write_cells)) != canonical(cells):
            raise ValueError("the scored cells differ from the saved partition")
    obj = folder / "surface.obj"
    mesh = MeshReader(obj) if obj.is_file() else None
    if mesh and mesh.method != slot.method:
        raise ValueError("foreign method OBJ")
    sidecar = {
        "slot": asdict(slot), "source": source, "profile": profile, "scale": scale,
        "units": "model units", "frame": "base_xyz", "proof_scope": "numerical estimate",
        "cell_sha256": sha(write_cells), "surface_sha256": sha(obj) if mesh else None,
        "extraction": extraction, "formal_volume": "OPEN", "global_topology": "OPEN",
    }
    write(folder / "sidecar.json", sidecar)
    scored = audit_probes(cells, mesh, probes, scale)
    on_budget = (ceiling_s is not None and 0 <= seconds <= ceiling_s and 0 < peak_bytes <= FOUR_GIB)
    result = "PASS" if mesh and mesh.valid and scored and all(p["passed"] for p in scored) else "HELD"
    record = {
        "slot": asdict(slot), "source": source, "mesh": geometry_summary(mesh),
        "probes": scored, "geometry_status": result,
        "status": result if on_budget else "HELD", "on_budget": on_budget,
        "elapsed_s": seconds, "peak_bytes": peak_bytes, "ceiling_s": ceiling_s,
        "sidecar_sha256": sha(folder / "sidecar.json"), "extra": extra or {},
    }
    write(folder / "audit.json", record)
    return record


def verify_slot(
    folder: Path, expected: Slot, source: str, *, probes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    record = read(folder / "audit.json")
    sidecar = read(folder / "sidecar.json")
    if record["slot"] != asdict(expected) or sidecar["slot"] != asdict(expected):
        raise ValueError("slot identity mismatch")
    if record["source"] != source or sidecar["source"] != source:
        raise ValueError("changed source")
    if (record["sidecar_sha256"] != sha(folder / "sidecar.json")
            or sidecar["cell_sha256"] != sha(folder / "cells.json.gz")):
        raise ValueError("inconsistent slot hashes")
    cells = read_cells(folder / "cells.json.gz")
    obj = folder / "surface.obj"
    if obj.is_file() != (sidecar["surface_sha256"] is not None):
        raise ValueError("missing or undeclared OBJ")
    mesh = MeshReader(obj) if obj.is_file() else None
    if mesh and (mesh.method != expected.method or sha(obj) != sidecar["surface_sha256"]):
        raise ValueError("foreign method or changed OBJ")
    if probes is None:
        probes = [{k: v for k, v in p.items()
                   if k not in {"passed", "mesh", "partition", "stencil", "stencil_step"}}
                  for p in record["probes"]]
    recomputed = audit_probes(cells, mesh, probes, sidecar["scale"])
    valid = bool(mesh and mesh.valid and recomputed and all(p["passed"] for p in recomputed))
    seconds, peak, ceiling = (record[name] for name in ("elapsed_s", "peak_bytes", "ceiling_s"))
    on_budget = ceiling is not None and 0 <= seconds <= ceiling and 0 < peak <= FOUR_GIB
    if (canonical(record["probes"]) != canonical(recomputed)
            or canonical(record["mesh"]) != canonical(geometry_summary(mesh))
            or record["geometry_status"] != ("PASS" if valid else "HELD")
            or record["status"] != ("PASS" if valid and on_budget else "HELD")
            or record["on_budget"] != on_budget):
        raise ValueError("forged or inconsistent audit summary")
    return record


def reduce_rows(expected: Iterable[Slot], reports: Iterable[dict[str, Any]]) -> dict[str, Any]:
    required = set(expected)
    rows = {}
    for report in reports:
        slot = Slot(**report["slot"])
        if slot not in required or slot in rows:
            raise ValueError("unexpected or duplicate scored row")
        rows[slot] = report
    gates = {}
    for method in sorted({slot.method for slot in required}):
        expected_method = sorted(slot for slot in required if slot.method == method)
        counts = {
            "expected": len(expected_method),
            "passed": sum(rows.get(slot, {}).get("status") == "PASS" for slot in expected_method),
            "held": [slot.key for slot in expected_method if rows.get(slot, {}).get("status") != "PASS"],
            "missing": [slot.key for slot in expected_method if slot not in rows],
        }
        gates[method] = {"status": "PASS" if not counts["held"] else "HELD", **counts}
    return gates


def freeze_design(
    source: str, schedule: tuple[Slot, ...], settings: dict[str, Any], eligibility: dict[str, Any],
) -> dict[str, Any]:
    design = {"source": source, "schedule": [asdict(slot) for slot in schedule],
              "settings": settings, "eligible": sorted(
                  method for method, row in eligibility.items() if row["status"] == "PASS"
              )}
    return {"design": design, "digest": fingerprint(design)}


def verify_bank(bank: Path, frozen: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    if fingerprint(frozen["design"]) != frozen["digest"]:
        raise ValueError("changed frozen design")
    data = read(bank / "queries.json")
    if (data.get("freeze") != frozen["digest"] or data.get("split") != "confirmation"
            or data.get("cases_sha256") != settings["cases_sha256"]
            or data.get("design_sha256") != settings["generator_design_sha256"]):
        raise ValueError("stale bank or changed input")
    expected_files = {f"{arm}.jsonl" for arm in settings["bank_arms"]}
    if set(data["files"]) != expected_files or data["profile"] != settings["profile"]:
        raise ValueError("bank scope mismatch")
    for name, entry in data["files"].items():
        file = bank / name
        if sha(file) != entry["sha256"]:
            raise ValueError("changed bank bytes")
        rows, ids = {}, set()
        for line in file.read_text().splitlines():
            row = json.loads(line)
            kind = row["kind"]
            arm = file.stem
            key = f"{arm}/{kind}/{rows.get(kind, 0):05d}"
            if row["id"] != key or key in ids or row["arm"] != arm:
                raise ValueError("invalid bank row identity")
            ids.add(key)
            rows[kind] = rows.get(kind, 0) + 1
            canonical(row)
        if rows != entry["rows"] or rows != settings["bank_counts"]:
            raise ValueError("bank count mismatch")
    return data


def sample_surface(mesh: MeshReader, count: int, seed: int) -> np.ndarray:
    """Reopened area-weighted triangle samples with square-root barycentrics."""
    rng = np.random.default_rng(seed)
    areas = np.linalg.norm(mesh.normals, axis=1) / 2
    indices = rng.choice(len(areas), count, p=areas / areas.sum())
    u, v = rng.random((2, count))
    root = np.sqrt(u)
    weights = np.stack((1-root, root*(1-v), root*v))
    return np.einsum("ki,ikj->ij", weights, mesh.triangles[indices])
