"""Plot rejected recorded return candidates and their local bracket replay."""

import argparse
import json
from pathlib import Path

import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.replay.read_text())["controls"]
    rows = [
        (case, trace["divisor"], event)
        for case, controls in data.items()
        for trace in controls["traces"]
        for event in trace["events"]
        if event["event_kind"] == "NEAR_RETURN_REJECTED"
    ]
    positions = list(range(len(rows)))
    recorded = [event["fast_residual"] for _, _, event in rows]
    replayed = [event["replay_fast_residual"] for _, _, event in rows]
    labels = [
        f"{case.removeprefix('uru-')}\n{'h' if divisor == 1 else f'h/{divisor}'} · {'+' if event['direction'] > 0 else '−'} ray"
        for case, divisor, event in rows
    ]
    fig, ax = plt.subplots(figsize=(7.4, 4.1), layout="constrained")
    ax.set_yscale("log")
    for x, before, after in zip(positions, recorded, replayed, strict=True):
        ax.plot([x, x], [before, after], color="#a3adb8", linewidth=1.5, zorder=1)
    ax.scatter(positions, recorded, label="Recorded candidate", color="#b74936", marker="x", s=55)
    ax.scatter(positions, replayed, label="Corrected bracket replay", color="#176b87", s=34)
    ax.axhline(
        rows[0][2]["fast_tolerance"],
        color="#394453",
        linestyle="--",
        linewidth=1,
        label="Fast closure limit",
    )
    ax.set_xticks(positions, labels)
    ax.set_xlim(-0.55, len(positions) - 0.45)
    ax.set_ylim(min(replayed) / 5, max(recorded) * 5)
    ax.set_ylabel("Fast closure residual norm")
    ax.set_title("Saved UURU seed-section brackets", loc="left", weight="bold")
    fig.legend(frameon=False, loc="outside lower center", ncols=3, fontsize=8)
    ax.spines[["right", "top"]].set_visible(False)
    fig.savefig(args.output, dpi=220)


if __name__ == "__main__":
    main()
