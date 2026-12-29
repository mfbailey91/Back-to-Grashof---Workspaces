#!/usr/bin/env python3
"""Report archived 02H.1 timing scopes with hash-matched geometry evidence."""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath
from statistics import median

from grashof_workspace.pointing_families.uru_02g2 import records

H1_LEDGER = "432e07c319b30b6c6efe91775b2b23bd5c51401395ea4c98aae44324a2c11e11"
H0_LEDGER = "113291c36b311804c4ad341339f862e47d32945adccfe1eda8710f3e2edbbdf2"
KEYS = ("case", "method", "variant", "level")
FORMATS = ("JS", "OBJ")
STATS = ("min", "median", "max")


class Archive:
    """Read only files with byte identities in the immutable archive ledger."""

    def __init__(self, root, expected_sha):
        self.root = root
        ledger = records.member(root, "SHA256SUMS")
        if records.sha(ledger) != expected_sha:
            raise ValueError("wrong archived ledger")
        self.ledger = {}
        for line in ledger.read_text().splitlines():
            digest, name = line.split("  ", 1)
            if name in self.ledger:
                raise ValueError(f"duplicate archived path: {name}")
            self.ledger[name] = digest

    def path(self, name):
        path = records.member(self.root, name)
        if records.sha(path) != self.ledger[name]:
            raise ValueError(f"changed archived bytes: {name}")
        return path

    def read(self, name):
        return records.read(self.path(name))

    def matching(self, pattern):
        return sorted(name for name in self.ledger if PurePosixPath(name).match(pattern))

    def evidence(self, name):
        return self.read(name), {"archive": self.root.name, "path": name, "sha256": self.ledger[name]}


def row_key(row):
    return tuple(row[field] for field in KEYS)


def index_unique(rows, key):
    result = {}
    for row in rows:
        name = key(row)
        if name in result:
            raise ValueError(f"duplicate timing or evidence record: {name}")
        result[name] = row
    return result


def range_columns(prefix, values):
    values = [value for value in values if value is not None]
    spread = (min(values), median(values), max(values)) if values else (None, None, None)
    return {f"{prefix}_{stat}_s": value for stat, value in zip(STATS, spread, strict=True)}


def frozen_columns(saved, cold):
    per_format = saved.get("per_format", {})
    return {
        **range_columns("cold_to_both", [row.get("cold_to_both_serialized_s") for row in cold]),
        "cold_construction_runs": len(cold),
        "fresh_build_process_median_peak_rss_bytes": sample_median(cold, "process_peak_rss_bytes"),
        "shared_readback_peak_rss_bytes": saved.get("process_peak_rss_bytes"),
        "fresh_physics_readback_median_peak_rss_bytes": None,
        "core_bytes": saved.get("historical_core_array_bytes"),
        "wire_pair_bytes": total(per_format.values(), "serialized_bytes") if set(per_format) == set(FORMATS) else None,
        "independent_readback_s": saved.get("owner_and_dual_wire_readback_s"),
        "inherited_chart_incremental_s": saved.get("historical_incremental_s"),
        "inherited_chart_cumulative_estimate_s": saved.get("historical_cumulative_construction_estimate_s"),
    }


def sample_median(rows, field):
    observed = [row[field] for row in rows if row.get(field) is not None]
    return median(observed) if len(observed) == len(rows) and observed else None


def total(rows, field):
    values = [row.get(field) for row in rows]
    return sum(values) if values and None not in values else None


def voxel_columns(saved):
    block = saved.get("cold", {})
    count = block.get("runs", 0)
    if count == 1:
        measured = block.get("measured", {})
        bounds = range_columns("cold_to_both", [measured.get("cold_to_js_and_obj_seconds")])
        core, wire, peak = (measured.get(field) for field in
                            ("core_array_bytes", "serialized_wire_bytes", "peak_process_rss_bytes"))
    else:
        aggregate = block.get("time_to_js_and_obj_seconds", {})
        bounds = {f"cold_to_both_{stat}_s": aggregate.get(key) for stat, key in
                  zip(STATS, ("minimum", "median", "maximum"), strict=True)}
        core, wire, peak = (block.get(field, {}).get("median") for field in
                            ("core_array_bytes", "serialized_wire_bytes", "peak_process_rss_bytes"))
    return {
        **bounds, "cold_construction_runs": count,
        "fresh_build_process_median_peak_rss_bytes": peak,
        "shared_readback_peak_rss_bytes": None,
        "fresh_physics_readback_median_peak_rss_bytes": saved.get("physical_reader_peak_rss_bytes"),
        "core_bytes": core, "wire_pair_bytes": wire, "independent_readback_s": saved.get("physical_reader_seconds"),
        "inherited_chart_incremental_s": None, "inherited_chart_cumulative_estimate_s": None,
    }


def correction_columns(saved):
    build, readback = saved.get("construction", {}), saved.get("readback", {})
    cold = build.get("cold_wall_to_wires_s", {}).get("observations", [])
    wires = saved.get("wire_bytes", {})
    return {
        **range_columns("cold_to_both", cold), "cold_construction_runs": len(cold),
        "fresh_build_process_median_peak_rss_bytes": build.get("peak_rss_bytes", {}).get("median"),
        "shared_readback_peak_rss_bytes": None,
        "fresh_physics_readback_median_peak_rss_bytes": readback.get("peak_rss_bytes", {}).get("median"),
        "core_bytes": saved.get("core_array_bytes"),
        "wire_pair_bytes": sum(wires.values()) if set(wires) == set(FORMATS) else None,
        "independent_readback_s": readback.get("readback_s", {}).get("median"),
        "inherited_chart_incremental_s": None, "inherited_chart_cumulative_estimate_s": None,
    }


def common_columns(row, observed):
    if any(tuple(doc[field] for field in ("physical_id", "format_sha256", "triangles"))
           != tuple(row[field] for field in ("physical_id", "format_sha256", "triangles")) for doc in observed):
        raise ValueError("decoded-wire timing bound to different physical mesh")
    if any(len({doc["formats"][fmt]["query_sha256"] for doc in observed}) > 1 for fmt in FORMATS):
        raise ValueError("decoded-wire timing repeats produced different answers")
    return {
        "same_wire_readback_runs": len(observed),
        "fresh_common_wire_readback_median_peak_rss_bytes": sample_median(observed, "process_peak_rss_bytes"),
        **range_columns("decode", [doc.get("decode_both_and_order_s") for doc in observed]),
        **{key: value for fmt in FORMATS for suffix, field in (("first", "first_query_s"), ("repeat", "repeat_mean_s"))
           for key, value in range_columns(f"{fmt.lower()}_{suffix}",
                                           [doc["formats"][fmt].get(field) for doc in observed]).items()},
    }


def voxel_geometry(row, audits, parity):
    """Qualify a wire pair through matching raw hashes and actual geometry checks."""
    matched = defaultdict(list)
    for audit, proof in audits:
        fmt, checked = audit["format"], audit["geometry"]
        if (fmt in FORMATS and audit["physical_id"] == row["physical_id"]
                and audit["wire_sha256"] == row["format_sha256"][fmt] and checked["checked_faces"] == row["triangles"]):
            matched[fmt].append((checked, proof))
    rejected = [proof for checks in matched.values() for checked, proof in checks if checked["verdict"] == "REJECT"]
    if rejected:
        return "REJECT", rejected
    approved = {fmt: [(checked, proof) for checked, proof in checks
                      if checked["verdict"] == "ACCEPT" and not checked["issues"]]
                for fmt, checks in matched.items()}
    if all(approved.get(fmt) for fmt in FORMATS):
        return "ACCEPT", [proof for fmt in FORMATS for _, proof in approved[fmt]]
    identical = [proof for body, proof in parity
                 if (body["physical_id"] == row["physical_id"] and body["file_hashes"] == row["format_sha256"]
                     and body["faces"] == row["triangles"] and body["preexport_js_and_literal_obj_identical"] is True)]
    if identical:
        for primary, secondary in (FORMATS, FORMATS[::-1]):
            for left, first in approved.get(primary, ()):
                for right, second in matched.get(secondary, ()):
                    if left["mesh_sha256"] == right["mesh_sha256"]:
                        return "ACCEPT", [first, second, *identical]
    return "PARTIAL", [proof for checks in matched.values() for _, proof in checks]


def frozen_geometry(row, historical):
    found = [proof for audit, proof in historical if audit["physical_id"] == row["physical_id"]
             and all(audit[fmt]["raw_sha256"] == row["format_sha256"][fmt]
                     and audit[fmt]["intersection"]["kind"] == "strict-piercing" for fmt in FORMATS)]
    return ("REJECT", found) if found else ("PARTIAL", [])


def c1_geometry(row, ancestry, external):
    checked = []
    rejected = []
    for audit, proof in external:
        if (audit["physical_id"], audit["level"], audit["format_sha256"]) != (
                row["physical_id"], row["level"], row["format_sha256"]):
            continue
        if (audit["triangles"] != row["triangles"]
                or any(audit[field] != ancestry[field] for field in ("ownership_sha256", "source_sha256"))):
            raise ValueError("orientation audit differs from archived source or ancestry")
        radial = audit["radial_orientation"]
        checked.append(proof)
        if (audit["whole_mesh_validity"] == "REJECT_RADIAL_ORIENTATION" and radial["status"] == "REJECT"
                and set(radial["final"]) == {"source", "JS", "OBJ"}
                and any(v["wrong_facing_inner"] or v.get("wrong_facing_outer", 0) for v in radial["final"].values())):
            rejected.append(proof)
    return ("REJECT", rejected) if rejected else ("PARTIAL", checked)


def named_samples(archive, patterns):
    grouped = defaultdict(list)
    for pattern in patterns:
        for name in archive.matching(pattern):
            for key, row in archive.read(name).items():
                grouped[key].append(row)
    return grouped


def external_orientation(paths):
    return [(records.read(path), {"archive": "02H.2A orientation inputs", "path": path.name,
                                  "sha256": records.sha(path)}) for path in paths]


def compute(h1, h0, orientation):
    catalog = records.unseal(h1.read("results/candidates.json"))
    frozen = h1.read("verification/frozen-read-timings.json")
    cold = named_samples(h1, ("verification/frozen-cold/*.timing.json",
                             "verification/frozen-cold-levels/*.timing.json",
                             "verification/frozen-cold-matched/*.timing.json"))
    common = defaultdict(list)
    for name in h1.matching("verification/common-wire-timing/*.json"):
        doc = h1.read(name)
        common[row_key(doc)].append(doc)
    voxels = index_unique(h1.read("verification/voxel-summary.json")["candidates"],
                          lambda row: (row["physical_id"], row["candidate"]))
    corrections = index_unique(h1.read("verification/correction-cold-summary.json")["rows"],
                               lambda row: (row["physical_id"], row["level"]))
    voxel_audits = [h1.evidence(name) for name in h1.matching("verification/voxel-*-arm-*-*.json")]
    parity, parity_ref = h1.evidence("verification/voxel-preexport-parity.json")
    frozen_audit, frozen_ref = h0.evidence("verification/clean-geometry.json")
    crossings = [(v, frozen_ref) for v in frozen_audit["cases"].values()]
    results = []
    for row in catalog["rows"]:
        method, profile, level = row["method"], row["physical_id"], row["level"]
        if method == "C":
            key = f"{row['variant']}/{row['wire']['key']}"
            measured = frozen_columns(frozen.get(key, {}), cold[key])
            grade, proofs = frozen_geometry(row, crossings)
        elif method == "V":
            loc = PurePosixPath(row["directory"]).name
            saved = voxels.get((profile, loc), {})
            if saved and saved["triangles"] != row["triangles"]:
                raise ValueError("voxel timing references another mesh")
            measured = voxel_columns(saved)
            grade, proofs = voxel_geometry(row, voxel_audits, [(p, parity_ref) for p in parity])
        elif method == "C1":
            saved = corrections.get((profile, level), {})
            if saved and saved["triangles"] != row["triangles"]:
                raise ValueError("C1 timing references another mesh")
            measured = correction_columns(saved)
            ancestry = records.unseal(h1.read(f"{row['directory']}/candidate.json"))
            grade, proofs = c1_geometry(row, ancestry, orientation)
        else:
            raise ValueError(f"unknown archived method: {method}")
        results.append(({**{key: row[key] for key in (*KEYS, "triangles")},
                         "construction_status": row["status"], "geometric_status": grade,
                         **measured, **common_columns(row, common[row_key(row)])}, proofs))
    return results


def compare(results, old_path):
    with old_path.open(newline="") as stream:
        prior = index_unique(csv.DictReader(stream),
                             lambda row: (row["case"], row["method"], row["variant"], int(row["level"])))
    if set(prior) != {row_key(row) for row, _ in results}:
        raise ValueError("timing comparison would change the historical denominator")
    rows = []
    for row, proofs in results:
        old = prior[row_key(row)]
        observed = old["observed_peak_rss_bytes"]
        rows.append({
            **row, "geometry_proofs": proofs, "historical_geometric_status": old["geometric_status"],
            "historical_observed_peak_rss_bytes": float(observed) if observed else None,
        })
    return {
        "schema": "uru.02h2a.timing-comparison.v1",
        "historical_csv_sha256": records.sha(old_path),
        "rows": rows,
        "geometry_before": Counter(row["historical_geometric_status"] for row in rows),
        "geometry_after": Counter(row["geometric_status"] for row in rows),
        "changed_geometry": [{k: row[k] for k in (*KEYS, "historical_geometric_status", "geometric_status",
                                                   "geometry_proofs")} for row in rows
                             if row["historical_geometric_status"] != row["geometric_status"]],
        "memory_scope": {
            "historical": "Legacy mixed field uses a shared readback snapshot on C and a fresh build peak on V or C1.",
            "shared_readback": "Process high-water snapshot in the shared sequential frozen C run.",
            "fresh_build": "Median process high-water across available fresh runs. Frozen C cold trials include "
                           "construction, dual serialization and readback in the same process.",
            "fresh_physics_readback": "Fresh physics-readback peak for V or median of separately reopened C1 samples.",
            "fresh_common_wire_readback": "Median process high-water across matching fresh common wire readbacks.",
            "missing": "Null in JSON and blank in CSV.",
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--parent-run", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--comparison", required=True, type=Path)
    parser.add_argument("--orientation-audit", action="append", default=[], type=Path)
    args = parser.parse_args()
    if args.output == args.comparison or args.output.exists() or args.comparison.exists():
        raise FileExistsError("preserve historical timing outputs")
    h1, h0 = Archive(args.run, H1_LEDGER), Archive(args.parent_run, H0_LEDGER)
    results = compute(h1, h0, external_orientation(args.orientation_audit))
    summary = compare(results, h1.path("results/timing-summary.csv"))
    with args.output.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0][0]))
        writer.writeheader()
        writer.writerows(row for row, _ in results)
    with args.comparison.open("xb") as stream:
        stream.write(records.encoded(summary))
    print(records.encoded({k: summary[k] for k in ("geometry_before", "geometry_after", "changed_geometry")}).decode())


if __name__ == "__main__":
    main()
