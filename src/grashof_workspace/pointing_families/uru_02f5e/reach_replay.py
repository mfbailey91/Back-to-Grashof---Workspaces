"""Sparse exact reach receipts for the original reconstruction lattices."""
from fractions import Fraction
from pathlib import Path

import numpy as np

from ..uru_02f.request import REACH, Profile, Request, digest
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f3.inner_alignment import BoundaryEngine
from ..uru_02f5c.reach import fallback
from ..uru_02f5c.verify_reach import read_fallback
from ..uru_02f5d.atlas_model import paired_tiers, read_json, rebuild_reach
from ..uru_02f5d.reconstruct.sampling import Evidence
from .reach_witness import propose
from .registration import lattice_surface


SCHEMA = "uru.02f5e.sparse-reach.v1"


def inventory(row, grid, hit, known):
    if row["units"] != "model":
        raise ValueError("sparse replay requires the original model unit")
    profile = Profile.create(row["stops"], units="degrees")
    lengths = tuple(map(Fraction, row["abc"]))
    indices = np.flatnonzero(~known.ravel())
    for index, xyz in zip(indices, grid.coordinates()[indices]):
        point = tuple(Fraction(int(v), grid.denominator) for v in xyz)
        raw = {"abc": row["abc"], "stops": row["stops"], "p": list(map(str, point))}
        yield int(index), raw, Request.from_profile(lengths, point, profile)


def counts(hit, known):
    return {"YES": int((hit & known).sum()), "NO": int((~hit & known).sum()), "OPEN": int((~known).sum())}


def record_for(index, raw, request, engine):
    grade, proof = fallback(request, raw, engine)
    if grade == "O":
        for ray in propose(request):
            directed = heading(request, ray)
            if directed["strict_status"] == "YES" and verify_heading(request, ray, directed):
                grade, proof = "Y", {"ray": ray, "heading": directed}
                break
    return {"index": index, "tip": raw["p"], "request": request.identity, "task": REACH,
            "task_id": request.task_id(REACH),
            "grade": grade, "proof": proof}


def verify_record(record, index, raw, request):
    if set(record) != {"index", "tip", "request", "task", "task_id", "grade", "proof"}:
        raise ValueError("invalid sparse reach receipt fields")
    if (type(record["index"]) is not int or record["index"] != index
            or record["tip"] != raw["p"] or record["request"] != request.identity
            or record["task"] != REACH or record["task_id"] != request.task_id(REACH)):
        raise ValueError("sparse reach receipt is detached from its original physical sample")
    grade, proof = record["grade"], record["proof"]
    if grade == "O" and proof is None:
        return grade
    if grade not in ("Y", "N") or not isinstance(proof, dict) or read_fallback(request, raw, proof) != grade:
        raise ValueError("duplicated or changed sparse reach grade")
    return grade


def prepare(row, levels):
    engine = BoundaryEngine()
    tiers = {}
    for level in levels:
        grid, hit, known = rebuild_reach(row, (level,) * 3)
        records = [record_for(index, raw, request, engine)
                   for index, raw, request in inventory(row, grid, hit, known)]
        if records:
            tiers[str(level)] = {"registration": digest(grid.wire()), "before": counts(hit, known), "receipts": records}
    return row["id"], tiers


def load(path):
    content = read_json(Path(path))
    if set(content) != {"schema", "levels", "rows", "sha256"} or content["schema"] != SCHEMA:
        raise ValueError("unknown sparse reach receipt schema")
    if content["sha256"] != digest({k: v for k, v in content.items() if k != "sha256"}):
        raise ValueError("unsealed sparse reach inventory")
    return content


def merge(row, level, grid, hit, known, tier):
    expected = list(inventory(row, grid, hit, known))
    before = counts(hit, known)
    if tier is None:
        if expected:
            raise ValueError("missing sparse reach packet at a previously OPEN sample")
    else:
        if (set(tier) != {"registration", "before", "receipts"} or tier["before"] != before
                or tier["registration"] != digest(grid.wire()) or not expected
                or len(expected) != len(tier["receipts"])):
            raise ValueError("sparse reach receipts do not cover the actual OPEN inventory")
        # Validate the complete packet first. If any receipt conflicts, leave
        # the input arrays unchanged and hold that layer.
        grades = [verify_record(record, index, raw, request)
                  for record, (index, raw, request) in zip(tier["receipts"], expected)]
        for (index, _, _), grade in zip(expected, grades):
            hit.flat[index] = grade == "Y"
            known.flat[index] = grade != "O"
    return {"intervals": level, "before": before, "after": counts(hit, known)}


def reconstruct(row, levels, path):
    content = load(path) if isinstance(path, (str, Path)) else path
    tiers = content["rows"].get(row["id"], {})
    if list(levels) != content["levels"] or set(tiers) - set(map(str, levels)):
        raise ValueError("sparse receipts belong to a different tier inventory")
    report = []
    samples = {}

    def callback(n):
        grid, hit, known = rebuild_reach(row, (n,) * 3)
        report.append(merge(row, n, grid, hit, known, tiers.get(str(n))))
        samples[n] = (grid, hit, known)
        return grid, hit, known

    mesh, result = paired_tiers(
        callback, levels, "Verified original lattice and independently reopened sparse position receipts",
        Evidence.VERIFIED.value, binary=True,
        diagnostics=lambda n, geometry: lattice_surface(geometry, *samples[n]))
    result["sparse_reach"] = {"proof": content["sha256"], "tiers": report,
                              "historical_17_position_addendum": "separate unchanged released evidence"}
    return mesh, result
