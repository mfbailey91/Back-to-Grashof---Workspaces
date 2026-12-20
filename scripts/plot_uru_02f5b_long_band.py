#!/usr/bin/env python3
"""Plot the independently reopened long-elbow mechanism-existence boundaries."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction as Q
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from uru_02f5b_long_band import inputs, load, verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "evidence", "parent-pack", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    bank = load(args.evidence)
    verdict, atlas = verify(args.inputs, bank, load(args.parent_pack))
    cells, _, _, _ = inputs(args.inputs)
    fig, axes = plt.subplots(4, 4, figsize=(14, 10), layout="constrained")
    fig.suptitle("Verified existence boundaries · central long-elbow mechanism boxes", fontsize=15)
    args.out.mkdir(parents=True, exist_ok=False)
    data = []
    for ax, (key, accepted) in zip(axes.flat, atlas["cells"].items(), strict=True):
        row = cells[key]
        group = verdict["cases"][key]["group"]
        lo, hi = (float(Q(x)) for x in row["share"])
        c0, c1 = (float(Q(x)) for x in row["finger"])
        alpha = row["stops"][0][1]
        scale = float(Q(row["total"]) / 2)
        share = np.linspace(lo, hi, 450)
        ab = 4 * share * (1-share)
        M = np.sqrt(4-3*ab)
        m = np.sqrt(4-2*ab*(1-np.cos(np.deg2rad(175))))
        z = np.sin(np.deg2rad(alpha))
        yaw = scale*M*z/(1+z)
        shell = scale*(M-m)/2
        ax.fill_between(share, c0, np.clip(yaw, c0, c1), color="#41a69c", alpha=.27,
                        label="Finite workspace exists")
        ax.plot(share, yaw, color="#d37842", lw=1.5, label="Yaw limit")
        ax.plot(share, shell, color="#356c81", ls="--", lw=1.2, label="Redundant radial limit")
        for cut in accepted:
            for left, right in cut["included"]:
                v = float(Q(cut["finger"]))
                ax.plot([float(Q(left)),float(Q(right))], [v,v], color="#187c73", alpha=.35, lw=.35)
            data.append({"box":key,"group":group,"yaw_deg":alpha,"finger":cut["finger"],
                         "status":cut["status"],"included":str(cut["included"]),
                         "possible":str(cut["possible"]),"proof":cut["proof"]})
        ax.set(title=f"{key} · ±{alpha}° · {group}", xlim=(lo,hi), ylim=(c0,c1),
               xlabel="Ordered share", ylabel="Finger length (model units)")
        ax.grid(alpha=.18)
    axes.flat[0].legend(fontsize=8,loc="lower left")
    fig.savefig(args.out/"long-elbow-boundaries.png", dpi=155)
    plt.close(fig)
    with (args.out/"long-elbow-cuts.csv").open("x",newline="") as stream:
        csv_out = csv.DictWriter(stream,fieldnames=list(data[0]))
        csv_out.writeheader()
        csv_out.writerows(data)


if __name__ == "__main__":
    main()
