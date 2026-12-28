"""Sample the registered center sections and grids using the public decision path."""
from __future__ import annotations

import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from run_uru_02f1 import ATLAS, CACHE, read, save
from sample_uru_02f import DETAIL_WIDTH, GEOMETRY, centers, point, unit

from grashof_workspace.pointing_families.uru_02f.request import Profile, digest
from grashof_workspace.pointing_families.uru_02f.solver import enumerate as diagram
from grashof_workspace.pointing_families.uru_02f1.request import Policy
from grashof_workspace.pointing_families.uru_02f1.solver import decide
from grashof_workspace.pointing_families.uru_02f1.verify import reopen

MAIN = Policy()
PROBE_SPEC = {
    "09": {"arm09-lower", "arm09-gap", "arm09-upper", "09-070", "09-253",
           "arm09-lower-wide", "arm09-gap-wide", "arm09-upper-wide"},
    "10": {"arm10-pocket", "arm10-thin"},
    "W": {"w-ray-0.2", "w-ray-0.6", "w-ray-1.2", "w-ray-1.9", "w-ray-2.22", "W-019"},
}


def old_viewer(path):
    raw = (path / "viewer/lab/uru_02f/data.js").read_text().strip()
    if not raw.startswith("window.uru02f=") or not raw.endswith(";"):
        raise ValueError("unexpected sealed viewer syntax")
    return json.loads(raw[len("window.uru02f="):-1])


def compact(receipt, *, named=False):
    result = receipt["lanes"]["combined"]
    status, method, w = (result[k] for k in ("status", "method", "witness"))
    meta = {k: result[k] for k in ("strict_status", "pose_status", "coverage", "source_stage", "reason")}
    meta.update({"request_id": receipt["request"]["physical_id"], "proof_digest": receipt["sha256"]})
    if w is not None:
        if named:
            meta.update(w)
        else:
            meta["clearance"] = min((x for x in w["stop_clearance"] if x is not None), default=None)
        if w["contact"]:
            meta["contact"] = w["contact"]
    if method == "ideal_shell":
        return [0, meta]
    if status == "YES":
        return [1, None if w is None else w["source"], 0 if w is None else w["assembly"],
                0 if w is None else w["wrist"], None if w is None else w["fk_error"],
                None if w is None else w["independent_error"], method, meta]
    return [{"NO": 2, "OPEN": 3, "CONFLICT": 4}[status], method, receipt["sha256"], meta]


def sample_point(arm, position, *, full=False, policy=MAIN, profile=None):
    q = point(arm, position) if profile is None else point(arm, position, profile)
    try:
        receipt = decide(q, policy=policy, bulk=True, cache=CACHE, atlas_cache=ATLAS)
    except (ValueError, ArithmeticError) as e:
        if full:
            raise
        return [3, "calculation error", None, {"strict_status": "OPEN", "pose_status": "NONE",
                 "coverage": "OPEN", "source_stage": None, "reason": str(e),
                 "request_id": q.identity, "proof_digest": None}]
    return receipt if full else compact(receipt)


def pilot_row(args):
    arm, k = args
    vals = centers(27, sum(GEOMETRY[arm][0]))
    return [sample_point(arm, (vals[13], y, vals[k]), full=True, policy=Policy(assisted=False)) for y in vals]


def grid_row(args):
    arm, n, row = args
    vals = centers(n, sum(GEOMETRY[arm][0]))
    return [sample_point(arm, (x, vals[row % n], vals[row//n])) for x in vals]


def plane_row(args):
    arm, n, width, r0, z0, row = args
    vals = centers(n, width/2)
    dx, dy = unit(arm)
    return [sample_point(arm, ((r0+x)*dx, (r0+x)*dy, z0+vals[row])) for x in vals]


def pin_receipt(arm, old):
    q = point(arm, tuple(old["p"]), Profile.create(old["stops"]))
    receipt = sample_point(arm, tuple(old["p"]), full=True, profile=q.physical_profile)
    reopen(receipt)
    def alternative(vote):
        shown = {**receipt["lanes"]["combined"], "status": "YES",
                 "strict_status": "OPEN", "pose_status": "VERIFIED_NUMERIC", "method": vote["method"],
                 "source_stage": vote["source_stage"], "reason": "independently replayed branch",
                 "witness": vote["witness"]}
        return compact({**receipt, "lanes": {"combined": shown}, "sha256": vote["id"]}, named=True)
    F2 = []
    probe = decide(q, policy=Policy(False, True), cache=CACHE, atlas_cache=ATLAS)
    reopen(probe)
    for vote in probe["evidence"]:
        if vote["source_stage"] == "F2" and vote["witness"] is not None:
            F2.append((vote, alternative(vote)))
    alternatives = [{"record": data, "proof": vote, "receipt": probe, "witness_id": vote["witness"]["witness_id"]}
                    for vote, data in F2 if vote["witness"] != receipt["lanes"]["combined"]["witness"]]
    chart = diagram(q, collect=True, max_strata=18000)
    chart = {k: v for k, v in chart.items() if k not in {"strata", "fibers", "proof", "certificate"}}
    chart["parent_request_id"] = q.identity
    chart["site"] = F2[0][0]["proof"].get("site") if F2 else None
    data = compact(receipt, named=True)
    data[-1]["previous"] = old["record"][0]
    return {"id": old["id"], "p": old["p"], "stops": old["stops"], "request_id": q.identity,
            "record": data, "receipt": receipt, "alternatives": alternatives, "chart": chart,
            "arrangement": chart}


def mark_previous(rows, old):
    for row, old_row in zip(rows, old, strict=True):
        row[-1]["previous"] = old_row[0]
    return rows


def emit_piece(output, name, source, run, rows, pool, resume):
    path = output / name
    if path.exists():
        if not resume:
            raise FileExistsError(path)
        previous = read(path)
        if previous["registration"] != source or previous["sha256"] != digest(previous["rows"]):
            raise ValueError(f"substituted sample piece {name}")
        return previous["rows"]
    data = [item for batch in pool.map(run, rows, chunksize=2) for item in batch]
    save(path, {"registration": source, "sha256": digest(data), "rows": data})
    return data


def sample(parent: Path, output: Path, workers: int, *, pilot_only: bool, resume: bool = False):
    old = old_viewer(parent)["arms"]
    if not resume:
        output.mkdir()
    arms = {}
    stats = {}
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for arm, (abc, _) in GEOMETRY.items():
            old_arm = old[arm]
            grid = old_arm["grids"]["27"]
            baseline = [grid[13+27*i] for i in range(729)]
            stem = {"arm": arm, "kind": "pilot", "n": 27, "policy": "without assistance"}
            pilot = emit_piece(output, f"{arm}-pilot-receipts.json", stem, pilot_row,
                               ((arm, k) for k in range(27)), pool, resume)
            lanes = {k: {} for k in ("rules", "rules_atlas", "combined")}
            for lane in lanes:
                lanes[lane] = dict(Counter(r["lanes"][lane]["status"] for r in pilot))
            misses = [{"i": i, "id": f"{arm}-13-{i%27}-{i//27}"}
                      for i, r in enumerate(pilot) if r["lanes"]["rules"]["status"] == "OPEN"
                      and r["lanes"]["rules_atlas"]["status"] == "YES"]
            for r in pilot:
                reopen(r)
            details = []
            for old_pin in old_arm["probes"]:
                if old_pin["id"] in PROBE_SPEC[arm]:
                    details.append(pin_receipt(arm, old_pin))
            if {p["id"] for p in details} != PROBE_SPEC[arm]:
                raise ValueError(f"missing registered pins for arm {arm}")
            data = {"abc": abc, "bearing": unit(arm), "stops": old_arm["stops"], "probes": details,
                    "pilot": mark_previous([compact(r) for r in pilot], baseline),
                    "misses": misses, "grids": {}, "planes": {}}
            if not pilot_only:
                for n in (27, 41):
                    stem = {"arm": arm, "kind": "grid", "n": n, "policy": "public main"}
                    rows = emit_piece(output, f"{arm}-grid-{n}.json", stem, grid_row,
                                      ((arm, n, row) for row in range(n*n)), pool, resume)
                    data["grids"][str(n)] = mark_previous(rows, old_arm["grids"][str(n)])
                    print(arm, n, dict(Counter(r[0] for r in rows)), flush=True)
                for kind, old_plane in old_arm["planes"].items():
                    n = 121
                    width = 2*sum(abc) if kind == "meridian" else DETAIL_WIDTH[arm]
                    r0, z0 = old_plane["center"]
                    stem = {"arm": arm, "kind": kind, "n": n, "width": width, "center": [r0, z0]}
                    rows = emit_piece(output, f"{arm}-{kind}.json", stem, plane_row,
                                      ((arm, n, width, r0, z0, k) for k in range(n)), pool, resume)
                    data["planes"][kind] = {"n": n, "width": width, "center": [r0, z0],
                                            "records": mark_previous(rows, old_plane["records"])}
                    print(arm, kind, dict(Counter(r[0] for r in rows)), flush=True)
            arms[arm] = data
            stats[arm] = {"lanes": lanes, "atlas_added": misses, "probes": len(details)}
            print(arm, stats[arm], flush=True)
    payload = {"schema": "uru.02f1.viewer.v1", "arms": arms,
               "scope": "center samples, separate whole-cell comparison",
               "sample_instances": 2187 if pilot_only else 353658, "provisional": pilot_only}
    save(output / "viewer-data.json", payload)
    save(output / "summary.json", {"kind": "pilot" if pilot_only else "full",
         "sample_instances": payload["sample_instances"], "arm_stats": stats, "sha256": digest(payload)})
