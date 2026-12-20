#!/usr/bin/env python3
"""Render the archived W contacts and matched before/after section samples."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D

# Match the point decisions in the interactive inspector.
COLORS = ("#dce5e2", "#138576", "#ae563a", "#b69239", "#8d3b87", "#83909d")
STATES = ("OUTSIDE_IDEAL", "YES", "NO", "OPEN", "CONFLICT", "MISSING")
LABELS = ("Outside ideal", "Reachable", "Excluded by stops", "Open", "Conflict", "Unavailable")
PAIRS = (("09", "meridian"), ("10", "detail"))


def format_axes(axes: Any) -> None:
    for axis in axes:
        axis.set_aspect("equal", adjustable="box")
        axis.spines[["top", "right"]].set_visible(False)
        axis.set_xlabel("Cylindrical section coordinate")
        axis.set_ylabel("Z")


def finish(figure: Any, path: Path) -> None:
    figure.savefig(path, dpi=180, facecolor="white", bbox_inches="tight")
    plt.close(figure)


def section(arm: str, name: str, payload: dict[str, Any], output: Path) -> None:
    data = payload["arms"][arm]["planes"][name]
    width, center, n = data["width"], data["center"], data["n"]
    if len(data["records"]) != n*n:
        raise ValueError(f"sample inventory is incomplete for Arm {arm}")
    points = [(center[0]+(width/2)*(2*(i%n)+1-n)/n,
               center[1]+(width/2)*(2*(i//n)+1-n)/n) for i in range(n*n)]
    states = ([], [])
    for record in data["records"]:
        grade = record[-1] if record else {}
        previous = grade.get("previous")
        if previous is not None and not isinstance(previous, int):
            previous = STATES.index(previous)
        states[0].append(5 if previous is None else previous)
        states[1].append(record[0] if record else 5)
    displayed = set(states[0]+states[1])
    figure, axes = plt.subplots(1, 2, figsize=(9, 4.8), sharex=True, sharey=True)
    figure.subplots_adjust(bottom=.22, top=.84, wspace=.20)
    figure.suptitle(f"Arm {arm} · {name} at the registered bearing", fontsize=15, weight="semibold")
    format_axes(axes)
    for axis, title, sample in zip(axes, ("02F archived decisions", "02F.1 decisions"), states, strict=True):
        axis.scatter(*zip(*points, strict=True), c=[COLORS[i] for i in sample], s=2.5, marker="s", linewidths=0)
        axis.set_title(title)
    figure.legend([Line2D([], [], marker="s", color=COLORS[i], linestyle="") for i in sorted(displayed)],
                 [LABELS[i] for i in sorted(displayed)], loc="lower center", ncol=min(5,len(displayed)), frameon=False)
    figure.text(.5,.105,"Each square is one tested center at the same physical location in both panels.",
                ha="center",fontsize=9,color="#49676c")
    finish(figure,output)


def contacts(evidence: dict[str, Any], output: Path) -> None:
    grouped: dict[int, list[tuple[float,float,str,str]]] = {-1: [], 0: [], 1: []}
    for report in evidence["rows"]:
        if report["scope"] != "W_triplets":
            continue
        side = int(report["name"].rsplit("/",1)[1])
        x,y,z = (Fraction(value["value"]) for value in report["request"]["geometry"]["target"])
        if x != 0 or (side == 0 and abs(y) != Fraction(1,2)):
            raise ValueError("W contact record has a different test coordinate")
        grouped[side].append((float(y),float(z),report["strict_status"],report["position_status"]))
    if {len(rows) for rows in grouped.values()} != {36}:
        raise ValueError("expected 36 checked positions per W band")
    figure, axes = plt.subplots(1,3,figsize=(9.5,5),sharex=True,sharey=True)
    figure.subplots_adjust(bottom=.19,top=.80,wspace=.15)
    figure.suptitle("Arm W · lateral contact at x = 0 and |y| = 1/2",fontsize=15,weight="semibold")
    formats = {"OPEN":("#138576","o"), "YES":("#207587","D"), "NO":("#ae563a","x")}
    titles = ("One binary64 step inward","Exact lateral contact","One binary64 step outward")
    for axis,(side,title) in zip(axes,zip((-1,0,1),titles,strict=True),strict=True):
        rows=grouped[side]
        for status,group in formats.items():
            series=[(y,z) for y,z,strict,_ in rows if strict==status]
            if series:
                color,marker=group
                axis.scatter(*zip(*series,strict=True),c=color,marker=marker,s=25)
        counts=Counter((status,result) for _,_,status,result in rows)
        summary=" · ".join(f"{n} {result} ({status} strict)" for (status,result),n in counts.items())
        axis.set_title(title+"\n"+summary,fontsize=9.5)
        axis.set_xlabel("Y (model units)")
        axis.set_xticks([-.5,.5])
        axis.set_xlim(-.82,.82)
        axis.grid(alpha=.25)
    axes[0].set_ylabel("Z (model units)")
    figure.text(.5,.08,"The columns separate two adjacent binary64 positions and the exact contact.",
                ha="center",fontsize=9,color="#49676c")
    figure.text(.5,.037,"At contact the lateral terminal condition fixes X = V = 0; the planar remainder must meet all original stops.",
                ha="center",fontsize=9,color="#49676c")
    finish(figure,output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--contacts", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args=parser.parse_args()
    if not (args.samples or args.contacts):
        parser.error("supply sampled sections, checked contacts, or both")
    args.output.mkdir()
    if args.samples:
        data=json.loads(args.samples.read_bytes())
        for arm,part in PAIRS:
            section(arm,part,data,args.output/f"arm-{arm}-{part}.png")
    if args.contacts:
        contacts(json.loads(args.contacts.read_bytes()),args.output/"arm-W-contact.png")


if __name__ == "__main__":
    main()
