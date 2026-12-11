"""Plot physical anchor distance along PA-04 candidate rays from saved samples."""

import argparse
import json
from pathlib import Path

import matplotlib
import numpy as np

from grashof_workspace.parameter_atlas import uuru_pa04_run as run
from grashof_workspace.parameter_atlas.uuru_warm_start import Case
from grashof_workspace.spatial_fourbar_solver.constraints import FastLoopProblem
from grashof_workspace.spatial_fourbar_solver.continuation import physical_state_distance

matplotlib.use("Agg")
import matplotlib.pyplot as plt


def audit(repo):
    destination = repo / run.DESTINATION
    identity, protocol, state = run._load_run(repo, destination, live=False)
    attempts = run._read_attempts(identity, protocol["schedule"], state, destination)
    controls = []
    for slot, row in enumerate(protocol["schedule"], 1):
        if row["method"] != "assisted":
            continue
        record = attempts[str(slot)]
        path = destination / str(slot) / "candidate-evidence.json"
        digest = record["artifacts"][path.name]
        candidate = json.loads(path.read_bytes())
        case = Case.from_capsule(row["case_id"], candidate["case"]["geometry"])
        problem = FastLoopProblem(case.geometry)
        traces = []
        for ray in candidate["trace"]["rays"]:
            arc = np.array([point["arclength"] for point in ray["points"]])
            assert np.all(np.diff(arc) >= 0)
            # Localized events can share the last accepted step's arclength.
            steps = np.r_[0, np.cumsum(np.diff(arc) > 0)]
            gaps = [
                physical_state_distance(problem, case.witness, point["coordinates"]).maximum
                for point in ray["points"]
            ]
            traces.append(
                {
                    "direction": ray["direction"],
                    "accepted_steps": steps.tolist(),
                    "arclength": arc.tolist(),
                    "current_gap": gaps,
                    "running_minimum_gap": np.minimum.accumulate(gaps).tolist(),
                }
            )
        outcome = record["evidence"]["outcome"]
        result = outcome["result"]
        encounter = None
        if result["status"] == "numerical_anchor_encounter":
            ray = next(trace for trace in traces if trace["direction"] == result["ray_direction"])
            left, right = result["segment_indices"]
            assert ray["arclength"][left : right + 1] == result["segment_arclength"]
            encounter = {
                "direction": result["ray_direction"],
                "segment_indices": [left, right],
                "accepted_steps": [ray["accepted_steps"][left], ray["accepted_steps"][right]],
                "arclength": result["segment_arclength"],
                "localized_gap": result["physical_distance"],
            }
        controls.append(
            {
                "case_id": case.case_id,
                "assisted_slot": slot,
                "candidate_sha256": digest,
                "receipt_sha256": run.pilot._file_sha(path.with_name("receipt.json")),
                "initial_gap": traces[0]["current_gap"][0],
                "local_encounter": encounter,
                "rays": traces,
            }
        )
    assert len(controls) == 2
    assert controls[0]["local_encounter"] is None
    assert controls[1]["local_encounter"]["segment_indices"] == [74, 75]
    return {
        "run_sha256": state["run"],
        "new_research_solves": 0,
        "metric": "max(normalized body translation, body rotation rad, U-cross rotation rad)",
        "interpretation": "Posthoc saved-point diagnostic with a separately archived localization",
        "controls": controls,
    }


def render(data, output):
    fig, axes = plt.subplots(2, 2, figsize=(8.2, 5.3), sharey=True, layout="constrained")
    fig.suptitle("Candidate prefixes approaching the target anchor", weight="bold")
    color = {1: "#245e96", -1: "#ae542b"}
    for i, control in enumerate(data["controls"]):
        encounter = control["local_encounter"]
        for ax, x, title in zip(
            axes[i],
            ("accepted_steps", "arclength"),
            ("Accepted steps", "Trace arclength"),
            strict=True,
        ):
            for ray in control["rays"]:
                shade = color[ray["direction"]]
                ax.plot(ray[x], ray["current_gap"], color=shade, lw=0.9, alpha=0.42)
                ax.plot(
                    ray[x],
                    ray["running_minimum_gap"],
                    color=shade,
                    lw=1.7,
                    label=f"{ray['direction']:+d} ray, running minimum",
                )
            ax.set_yscale("log")
            ax.set_title(control["case_id"], loc="left", fontsize=10)
            ax.grid(axis="y", color="#dce0e4", linewidth=0.6)
            ax.spines[["top", "right"]].set_visible(False)
            ax.set_xlabel(title)
            if encounter:
                left, right = encounter[x]
                ax.axvspan(left, right, color="#182632", alpha=0.32)
            if x == "accepted_steps":
                ax.set_ylabel("Physical distance to anchor")
                if encounter is None:
                    note = "No local encounter recorded"
                else:
                    note = "Segment 74–75\nLocalized gap " + f"{encounter['localized_gap']:.2e}"
                ax.text(0.31, 0.05, note, transform=ax.transAxes, fontsize=8)
            elif i == 0:
                ax.legend(loc="lower right", fontsize=8, title="Light lines show current gap")
    for extension in ("png", "svg"):
        fig.savefig(output / f"candidate-prefix.{extension}", dpi=300)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data = audit(Path.cwd().resolve())
    render(data, args.output)
    (args.output / "candidate-prefix.json").write_text(
        json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
