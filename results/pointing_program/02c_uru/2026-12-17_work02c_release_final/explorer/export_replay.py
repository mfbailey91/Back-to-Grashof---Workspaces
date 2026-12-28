"""Extract verified saved fixed-lambda controls. This never dispatches a worker."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from grashof_workspace.parameter_atlas import uuru_confirmation as confirmation
from grashof_workspace.parameter_atlas import uuru_pilot as pilot
from grashof_workspace.parameter_atlas import uuru_reference as reference
from grashof_workspace.parameter_atlas import uuru_warm_start as warm
from grashof_workspace.parameter_atlas.uuru_pa04 import CONTROL_POINTS
from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.continuation import (
    SF4ContinuationSettings,
    refinement_settings,
)
from grashof_workspace.spatial_fourbar_solver.source_uuru import lift_fixed_lambda_coordinates


def export(repo):
    destination = repo / confirmation.DESTINATION
    status = confirmation.status(repo, destination)
    if status["charged_jobs"] != 6 or status["cumulative_jobs"] != 18:
        raise ValueError("Reference ledger disagrees with the six archived confirmations")
    config_path = repo / pilot.CONFIG
    config_hash = pilot._file_sha(config_path)
    settings = SF4ContinuationSettings.from_solver_config(json.loads(config_path.read_bytes()))
    records = []
    for case_id, (_, fine_hash) in CONTROL_POINTS.items():
        traces, receipts = [], {}
        for divisor in reference.DIVISORS:
            path = destination / case_id / str(divisor) / "receipt.json"
            digest = pilot._file_sha(path)
            receipts[str(divisor)] = digest
            if divisor == 4 and digest != fine_hash:
                raise ValueError(f"Frozen h/4 receipt changed: {case_id}")
            record = confirmation._checkpoint(path, json.loads(path.read_bytes())["identity"])
            evidence = record["evidence"]
            row = evidence["case"]
            case = warm.Case.from_capsule(case_id, row["geometry"])
            problem = FastLoopProblem(case.geometry)
            refined = settings if divisor == 1 else refinement_settings(settings, divisor)
            traces.append(reference._validated_trace(problem, record, row, refined, config_hash))
        qualification = reference._qualify(problem, row, config_hash, traces)
        if qualification["status"] != "qualified_numerical":
            raise ValueError(f"Reference does not qualify: {case_id}")
        capsule = row["geometry"]
        parent = capsule["parent"]
        closure = capsule["source"]["virtual_closure"]
        query = case.query
        if (
            query.chart_id != "ZYZ_WORLD"
            or query.chart_sequence != "ZYZ"
            or query.tool_direction_local != (0.0, 0.0, 1.0)
            or not np.array_equal(closure["basis"], np.eye(3))
            or not np.array_equal(closure["reference"], np.eye(3))
        ):
            raise ValueError(f"Unsupported source chart or tool for replay: {case_id}")
        beta_anchor = query.source_coordinates[1]
        lam = query.lambda_rad
        samples = []
        for point, saved in zip(
            traces[-1].rays[0].points, evidence["output_samples"][0], strict=True
        ):
            axis_a = case.geometry.designated_readouts(point.lifted_coordinates)["a"]
            if abs(axis_a - saved["designated"]["a"]) > 1e-12:
                raise ValueError("Recorded designated readout disagrees")
            source_x = lift_fixed_lambda_coordinates(
                query.source_coordinates, point.lifted_coordinates
            )
            if np.linalg.norm(source_x - saved["source_x"]) > 1e-12:
                raise ValueError("Recorded source map disagrees")
            q = case.source.physical_q(source_x)
            fk = case.source.independent_chain.evaluate(q)
            beta = beta_anchor + axis_a
            expected = np.array(
                [np.cos(lam) * np.sin(beta), np.sin(lam) * np.sin(beta), np.cos(beta)]
            )
            if (
                np.linalg.norm(fk.p - query.target_m) / case.geometry.reference_length > 1e-8
                or np.linalg.norm(fk.d - saved["pointing_world"]) > 1e-12
                or np.linalg.norm(expected - fk.d) > 1e-8
            ):
                raise ValueError("Saved sample fails the independent FK or fixed-lambda chart gate")
            samples.append({"q": list(q), "d": saved["pointing_world"], "axis_a": axis_a})
        values = [sample["axis_a"] for sample in samples]
        records.append(
            {
                "case_id": case_id,
                "run": status["allocation_sha256"],
                "receipts": receipts,
                "geometry": case.geometry.geometry_sha256,
                "lengths": [parent["L1"], parent["L2"], parent["tool_offset"]],
                "target": list(query.target_m),
                "lambda": lam,
                "beta_anchor": beta_anchor,
                "winding": qualification["signed_winding"],
                "span": max(values) - min(values),
                "chart": query.chart_id,
                "samples": samples,
                "source_component_identity": query.component_identity,
                "accepted_for_reconstruction": False,
            }
        )
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    records = export(Path.cwd())
    args.output.write_text(
        "window.PointingReplay = "
        + json.dumps(records, sort_keys=True, separators=(",", ":"), allow_nan=False)
        + ";\n"
    )
    print("Verified saved replay samples:", sum(len(r["samples"]) for r in records))
