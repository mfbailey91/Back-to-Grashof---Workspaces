#!/usr/bin/env python3
"""Read the immutable chart controls and time the original pipeline separately."""

import argparse
import json
import resource
import sys
from fractions import Fraction as Q
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from grashof_workspace.pointing_families.uru_02f5e.registry import make_profile, physical_id
from grashof_workspace.pointing_families.uru_02g2 import records, triangles
from grashof_workspace.pointing_families.uru_02g2.sections import assets
from grashof_workspace.pointing_families.uru_02g3 import endpoints
from grashof_workspace.pointing_families.uru_02g5 import surface, surface_assets

STAGE = "02H.1"
BASE = "5498daeaeef6e7d91a12a38f79bc8a66763adae3"
FROZEN_LEDGER = "d7ce17c10a07fa215bfff8fc77bac016732630f32cfb088ba045136302682c7f"
CASE_ORDER = ("02-typical90", "01-typical90", "06-typical90")
VARIANTS = ("R", "RL", "RP", "RLP")


def identity(case, variant, level):
    return f"{variant}/{case}-FL-L{level}"


def validate_roster(packets):
    keys = tuple(identity(case, variant, level) for case in CASE_ORDER
                 for level in (1, 2, 3) for variant in VARIANTS)
    if packets.keys() != set(keys):
        raise ValueError("incomplete or unexpected frozen C inventory")
    return keys


def cumulative_core(costs, case, variant, level):
    current = costs[identity(case, variant, level)]["construction_s"]
    inherited = sum(costs[identity(case, "R", n)]["construction_s"] for n in range(1, level))
    return current + inherited


def candidate(case, variant, level, packet, known_crossings):
    key = identity(case, variant, level)
    return {
        "method": "C", "variant": variant, "case": case, "level": level,
        "physical_id": packet["physical_id"], "triangles": packet["triangles"],
        "status": packet["status"], "wire": packet["wire"], "format_sha256": packet["format_sha256"],
        "geometry": "REJECT" if key in known_crossings else "PARTIAL",
        "geometry_scope": "exact inherited crossing" if key in known_crossings
        else "frozen indexed wire and owner readback; exhaustive geometry unavailable",
        "source": "frozen", "directory": f"surface/variants/{variant}",
        "training_exposure": "registered segment refinement in the original analytical chart",
    }


def frozen_inputs(frozen, parent, models_path):
    ledger = records.member(frozen, "SHA256SUMS")
    if records.sha(ledger) != FROZEN_LEDGER:
        raise ValueError("wrong frozen 02G.5 ledger")
    entries = dict(reversed(line.split("  ", 1)) for line in ledger.read_text().splitlines())

    def pinned(name):
        relative = f"surface/{name}"
        file = records.member(frozen, relative)
        if records.sha(file) != entries[relative]:
            raise ValueError(f"expected frozen bytes changed: {relative}")
        return records.read(file)

    packets = records.unseal(pinned("wire-seal.json"))
    validate_roster(packets)
    costs = pinned("construction-costs.json")
    validate_roster(costs)
    receipt = records.read(parent)
    if receipt["stage"] != "02H.0" or receipt["head_commit"] != BASE:
        raise ValueError("wrong 02H.0 predecessor checkpoint")
    models = {}
    for case, row in records.read(models_path).items():
        physical = make_profile(row["ordered_lengths"], row["literal_stops_deg"])
        if physical_id(physical) != row["physical_id"]:
            raise ValueError("detached source model")
        models[case] = physical
    if models.keys() != set(CASE_ORDER):
        raise ValueError("unexpected ordered-length case")
    for key, packet in packets.items():
        case = key.split("/")[1].split("-FL-")[0]
        if packet["physical_id"] != physical_id(models[case]):
            raise ValueError(f"frozen chart has the wrong physical scope: {key}")

    path = "verification/clean-geometry.json"
    crossing_file = records.member(parent.parent, path)
    if [{"path": path, "sha256": records.sha(crossing_file)}] != [
        item for item in receipt["evidence"] if item["path"] == path
    ]:
        raise ValueError("02H.0 mesh attribution is detached from its verified handoff")
    crossings = set()
    witnesses = records.read(crossing_file)
    if witnesses["wire_seal_sha256"] != entries["surface/wire-seal.json"]:
        raise ValueError("upstream witnesses refer to different frozen wires")
    for name, row in witnesses["cases"].items():
        arm, variant = name.split("/")
        key = identity(f"{arm}-typical90", variant, 3)
        frozen_row = packets[key]
        if row["physical_id"] != frozen_row["physical_id"] or {
            fmt: row[fmt]["raw_sha256"] for fmt in ("JS", "OBJ")
        } != frozen_row["format_sha256"] or not all(
            row[fmt]["intersection"]["kind"] == "strict-piercing" for fmt in ("JS", "OBJ")
        ):
            raise ValueError(f"detached 02H.0 negative control: {name}")
        crossings.add(key)
    if len(crossings) != 6:
        raise ValueError("missing 02H.0 crossing controls")
    return packets, costs, models, crossings


def peak_bytes():
    units = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return units if sys.platform == "darwin" else units * 1024


def measure_query(wire, scale):
    begin = perf_counter()
    indexed = endpoints.IndexedWire(wire)
    indexed_seconds = perf_counter() - begin
    # Identical physical line across methods and formats. It is a timing query.
    p, q = (-scale, scale/7, scale/11), (scale, scale/7, scale/11)
    begin = perf_counter()
    response = indexed.edge(p, q, (Q(1, 4), Q(1, 2), Q(3, 4)))
    first = perf_counter() - begin
    begin = perf_counter()
    for _ in range(5):
        repeat = indexed.edge(p, q, (Q(1, 4), Q(1, 2), Q(3, 4)))
    repeated = (perf_counter() - begin) / 5
    if response != repeat:
        raise ValueError("frozen wire query changes after its first call")
    return {"index_s": indexed_seconds, "first_query_s": first, "repeat_mean_s": repeated,
            "query_sha256": records.digest(response), "query_status": response["status"]}


def reopen(frozen, case, variant, level, packet, scale):
    begin = perf_counter()
    wires, owners = surface_assets.read(frozen / "surface", case, level, variant, packet)
    duration = perf_counter() - begin
    resources = {"owner_and_dual_wire_readback_s": duration, "per_format": {}}
    path = frozen / "surface/variants" / variant
    for fmt, wire in wires.items():
        key = "mesh" if fmt == "JS" else "obj"
        resources["per_format"][fmt] = {**measure_query(wire, scale),
             "core_array_bytes": sum(v.nbytes for v in (wire.xyz, wire.faces, wire.points)),
             "serialized_bytes": records.member(path, packet["wire"][key]).stat().st_size}
    resources["owner_array_bytes"] = sum(v.nbytes for v in owners.values())
    resources["process_peak_rss_bytes"] = peak_bytes()
    triangles.TriangleMesh.vertex.cache_clear()
    return resources


def cold_rebuild(frozen, prior_run, prior_kit, case, variant, level, packet):
    start = perf_counter()
    unit = next(unit for unit in endpoints.inputs(prior_run, prior_kit) if unit[1] == case)
    _, _, physical, group = unit
    if physical_id(physical) != packet["physical_id"]:
        raise ValueError("cold control reconstruction has the wrong model")
    segments = [endpoints.endpoints(row) for row in group]
    loaded = perf_counter()
    seed_layers = surface.levels(physical, segments)
    for chart, number, control in seed_layers:
        if number == level:
            break
    layer, result = surface.treat(chart, control, variant, level)
    constructed = perf_counter()
    with TemporaryDirectory(prefix="URU frozen C timing ") as temp:
        temp = Path(temp)
        descriptor = assets.candidate(temp, case, "FL", level, layer.mesh())
        serialized = perf_counter()
        hashes = {fmt: records.sha(temp / descriptor[field])
                  for fmt, field in (("JS", "mesh"), ("OBJ", "obj"))}
        if (hashes != packet["format_sha256"] or descriptor != packet["wire"]
                or result["status"] != packet["status"]):
            raise ValueError("cold reproduction changed immutable chart bytes")
        after_comparison = perf_counter()
    readback = reopen(frozen, case, variant, level, packet, sum(map(Q, physical["abc"])))
    return {
        **readback, "input_read_s": loaded-start, "full_construction_s": constructed-loaded,
        "encode_both_s": serialized-constructed, "cold_to_both_serialized_s": serialized-start,
        "byte_comparison_s": after_comparison-serialized,
        "cold_reproduction": "byte-identical timing copy of original construction only",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("read", "cold"))
    parser.add_argument("--stage", required=True, choices=(STAGE,))
    parser.add_argument("--frozen", required=True, type=Path)
    parser.add_argument("--parent-receipt", required=True, type=Path)
    parser.add_argument("--models", required=True, type=Path)
    parser.add_argument("--case", choices=CASE_ORDER)
    parser.add_argument("--variant", choices=VARIANTS)
    parser.add_argument("--level", choices=(1, 2, 3), type=int)
    parser.add_argument("--prior-run", type=Path)
    parser.add_argument("--prior-kit", type=Path)
    parser.add_argument("--output", required=True, type=Path, help="New independently read result JSON")
    parser.add_argument("--timings", required=True, type=Path, help="New performance-only JSON")
    args = parser.parse_args()
    if args.output.exists() or args.timings.exists():
        raise FileExistsError("preserve completed and failed evidence paths")
    if args.action == "cold" and not all(
            (args.case, args.variant, args.level, args.prior_run, args.prior_kit)):
        parser.error("cold requires an exact case, variant, level, and both source fixture paths")
    packets, costs, models, crossings = frozen_inputs(args.frozen, args.parent_receipt, args.models)
    rows, timings = [], {}
    for case in (args.case,) if args.case else CASE_ORDER:
        for level in (args.level,) if args.level else (1, 2, 3):
            for variant in (args.variant,) if args.variant else VARIANTS:
                key = identity(case, variant, level)
                packet = packets[key]
                row = candidate(case, variant, level, packet, crossings)
                scale = sum(map(Q, models[case]["abc"]))
                checked = (cold_rebuild(args.frozen, args.prior_run, args.prior_kit, case, variant, level, packet)
                           if args.action == "cold" else reopen(args.frozen, case, variant, level, packet, scale))
                timings[key] = {**checked,
                    "historical_incremental_s": costs[key]["construction_s"],
                    "historical_cumulative_construction_estimate_s": cumulative_core(costs, case, variant, level),
                    "historical_core_array_bytes": costs[key]["core_array_bytes"]}
                row["checked"] = ["file-bytes", "face-order", "chart-owners", "vertex-incidence"]
                rows.append(row)
                print(key, row["triangles"], row["geometry"], flush=True)
    with args.output.open("xb") as out:
        out.write(records.encoded(records.sealed({"schema": "uru.02h1.frozen.v1", "rows": rows})))
    with args.timings.open("x") as out:
        json.dump(timings, out, indent=2, sort_keys=True, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
