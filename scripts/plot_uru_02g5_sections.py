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


def plot_components(source, output):
    summary = records.unseal(records.read(source / "summary.json"))
    scopes = {"G-06-170-150-150", "G-10-170-150-150"}
    packets = []
    for identity in summary["scopes"]:
        body = records.unseal(records.read(source / f"{identity}.json"))
        if body["profile"] in scopes:
            if body["components"] != 4 or body["physical_id"] != identity:
                raise ValueError("component diagram requires a verified four-component profile")
            packets.append(body)
    if {packet["profile"] for packet in packets} != scopes:
        raise ValueError("component diagram source roster changed")
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.9), sharex=True, sharey=True)
    for ax, packet in zip(axes, sorted(packets, key=lambda row: row["profile"]), strict=True):
        for row in packet["witnesses"]["disks"]:
            if row["disk"]["grade"] != "YES" or row["disk"]["physical_id"] != packet["physical_id"]:
                raise ValueError("component witness identity differs from the admitted profile")
            x, y, z = map(Q, row["tip"])
            if y:
                raise ValueError("component diagram expects witnesses in the shoulder XZ plane")
            ax.scatter(float(x), float(z), s=68, color="#007d71", zorder=3)
            horizontal = -7 if x > 1 else 8
            offset = (horizontal, -13 if z < 0 else 8)
            ax.annotate(row["band"].replace("-", " "), (float(x), float(z)),
                        xytext=offset, textcoords="offset points", ha="right" if x > 1 else "left",
                        fontsize=9, color="#173348")
        ax.set_title(packet["profile"], loc="left", color="#173348", fontweight="bold")
        ax.set(xlim=(-1.8, 1.8), ylim=(-1.55, 1.55), xlabel="Shoulder X (model units)",
               aspect="equal")
        ax.axhline(0, color="#c6d1db", linewidth=.8)
        ax.axvline(0, color="#c6d1db", linewidth=.8)
        ax.grid(color="#e1e7eb", linewidth=.6)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Shoulder Z (model units)")
    fig.suptitle("Four components · independently verified witnesses", x=.075, ha="left", fontsize=16,
                 fontweight="bold", color="#173348")
    fig.text(.075, .024, "Each marker is a different verified component. Shown in the Y = 0 slice.",
             fontsize=9, color="#445c70")
    fig.tight_layout(rect=(.04, .12, .98, .91))
    fig.savefig(output, dpi=160)
    plt.close(fig)


def main():
    parser = ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--baseline-plane", type=Path)
    inputs.add_argument("--topology", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.topology:
        plot_components(args.topology, args.output)
        return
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
