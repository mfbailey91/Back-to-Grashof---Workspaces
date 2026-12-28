#!/usr/bin/env python3
"""Plot independently reopened physical line cuts with the frozen mesh control."""

from argparse import ArgumentParser
from fractions import Fraction as Q
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Patch

from grashof_workspace.pointing_families.uru_02f5e.registry import CLASSES, make_profile
from grashof_workspace.pointing_families.uru_02g2 import records
from grashof_workspace.pointing_families.uru_02g5 import boundary, boundary_reader


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-plane", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    physical = make_profile(("8/5", "6/5", "1/5"), CLASSES["typical90"])
    measured = records.read(args.baseline_plane)["L3-OBJ"]["intersections"]
    controls = [
        ("-0.99", "Physical lateral gap", "0", None),
        ("-0.98175", "False mesh gap", "0.01", "0.98175"),
        ("-0.981770", "Beyond the physical onset", "0", "0.981770"),
        ("-0.981769", "Before the physical onset", "0", "0.981769"),
    ]
    figure, axes = plt.subplots(4, 1, figsize=(10, 6.9), sharex=True)
    for ax, (x, label, low, key) in zip(axes, controls, strict=True):
        start, finish = [x, low, "8/5"], [x, "3/10", "8/5"]
        packet = boundary_reader.reopen(physical, boundary.cut(physical, start, finish))
        if packet["status"] != "ACCEPT":
            raise ValueError("cannot plot a partial physical line as accepted")
        length = Q(finish[1])-Q(low)

        def y(box):
            return float(Q(low)+length*sum(map(Q, box))/2)

        for interval in packet["intervals"]:
            left, right = y(interval["start"]), y(interval["finish"])
            ax.broken_barh([(left, right-left)], (.51, .32), facecolor="#007d71")
        for pt in packet["contacts"]:
            ax.plot(y(pt["parameter"]), .67, marker="o", color="#007d71")
        if key is not None:
            low_gap, high_gap = measured[key]
            ax.broken_barh([(low_gap, high_gap-low_gap)], (.12, .27),
                           facecolor="#f9ddcf", edgecolor="#ad422b", hatch="///")
        ax.set_title(f"{label}  ·  x = {x}", loc="left", fontsize=11, color="#183509" if key is None else "#173348")
        ax.set(xlim=(0, .30), ylim=(0, 1), yticks=[])
        ax.grid(axis="x", color="#dce3e8", linewidth=.65)
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_color("#c6d1db")
    figure.suptitle("Arm 02 · Typical90   |   Sections at z = 1.6", x=.12, ha="left",
                    fontweight="bold", fontsize=17, color="#173348")
    axes[-1].set_xlabel("Y (model units)")
    figure.legend(handles=[Patch(color="#007d71", label="Admitted by independent physical reader"),
                           Patch(facecolor="#f9ddcf", edgecolor="#ad422b", hatch="///",
                                 label="Gap in the frozen 02G.4 OBJ control")],
                  loc="lower center", frameon=False, ncol=2, fontsize=9)
    figure.tight_layout(rect=(.04, .064, 1, .95))
    figure.savefig(args.output, dpi=160)
    plt.close(figure)


if __name__ == "__main__":
    main()
