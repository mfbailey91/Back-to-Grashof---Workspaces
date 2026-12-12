"""Extract diagram inputs from checksummed transect receipts without running a solver."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path


def extract(directory):
    manifest = dict(
        line.split(maxsplit=1)[::-1] for line in (directory / "SHA256SUMS").read_text().splitlines()
    )

    def read(name):
        raw = (directory / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != manifest[name]:
            raise ValueError(f"Transect data checksum mismatch: {name}")
        return json.loads(raw)

    frozen = read("manifest.json")
    summary = read("run-summary.json")
    if (
        summary["run_sha256"] != frozen["identity_sha256"]
        or summary["new_charges"] != 18
        or summary["dispositions"] != 18
        or len(summary["groups"]) != 6
    ):
        raise ValueError("Expected the completed six-parent direct transect")
    groups = sorted(summary["groups"].items(), key=lambda item: (item[1]["r"], item[1]["t"]))
    slots = {slot["case_id"]: slot for slot in summary["slots"] if slot["divisor"] == 4}
    if len(slots) != len(groups):
        raise ValueError("Expected one h/4 slot per parent")
    cases = []
    for index, (group_id, group) in enumerate(groups, 1):
        slot = slots[f"{group_id}-0"]
        name = slot["receipt"]
        receipt = read(name)
        row = frozen["payload"]["schedule"][slot["slot"] - 1]
        evidence = receipt["payload"]["evidence"]
        capsule = row["geometry"]
        query = capsule["query"]
        ray = evidence["trace"]["rays"][0]
        samples = evidence["output_samples"][0]
        span = group["spans"]["4"]
        phase = [sample["designated"]["a"] for sample in samples]
        if not (
            receipt["identity"]["run"] == summary["run_sha256"]
            and evidence["case"] == row
            and row["refinement_divisor"] == 4
            and evidence["status"] == slot["status"] == "returned_numerical"
            and evidence["source_verification"]["passed"]
            and ray["direction"] == 1
            and ray["returned"]
            and len(samples) == len(ray["points"]) == span["sample_count"]
            and query["parent_group"] == group_id
            and query["chart_id"] == "ZYZ_WORLD"
            and query["tool_direction_local"] == [0.0, 0.0, 1.0]
            and capsule["parent"]["L1"] == 1.0
            and capsule["parent"]["L2"] == group["r"]
            and capsule["parent"]["tool_offset"] == group["t"]
            and math.isclose(
                max(phase) - min(phase), span["unwrapped_a_span_rad"], rel_tol=0, abs_tol=1e-12
            )
        ):
            raise ValueError(f"Trace and frozen geometry disagree for {group_id}")
        cases.append(
            {
                "label": f"T{index}",
                "parent_group": group_id,
                "r": group["r"],
                "t": group["t"],
                "target_m": query["target_m"],
                "lambda_rad": query["lambda_rad"],
                "analytical": group["analytical"],
                "comparison": group["comparison"],
                "signed_a_winding": group["signed_a_winding"],
                "saved_h4_unwrapped_span_rad": span["unwrapped_a_span_rad"],
                "saved_h4_span_proxy_rad": min(math.tau, span["unwrapped_a_span_rad"]),
                "receipt": name,
                "receipt_sha256": manifest[name],
                "sample_count": len(samples),
                "pointing_world": [sample["pointing_world"] for sample in samples],
            }
        )
    return {
        "schema": "pa_direct_transect_saved_pointing_v1",
        "run_sha256": summary["run_sha256"],
        "run_summary_sha256": manifest["run-summary.json"],
        "manifest_sha256": manifest["manifest.json"],
        "producer_commit": frozen["identity"]["producer"]["revision"],
        "source_q0_rad": frozen["payload"]["q0_rad"],
        "sampling": "Every saved world direction on each positive returned h/4 ray",
        "source_component_identity": summary["source_component_identity"],
        "accepted_for_reconstruction": summary["accepted_for_reconstruction"],
        "cases": cases,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("saved_run", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = extract(args.saved_run)
    args.output.write_text(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
    )
