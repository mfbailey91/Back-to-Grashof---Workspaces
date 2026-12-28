#!/usr/bin/env python3
"""Render matched sections and parameter slices from the verified 02F.5A atlas."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded

GREEN="#168677"
TAN="#bd8546"
BLUE="#587e9c"
RUST="#a6563f"
INK="#263d49"
LABELS={"Y":"Certified full","N":"Proved finite loss","O":"Finite OPEN"}


def read(path):
    return json.loads(path.read_bytes())


def field_grid(root,profile,window):
    spec=profile["grids"][window]
    grid=read(root/spec["json"])
    if spec["proof"]!=grid["proof"] or digest({k:v for k,v in grid.items() if k!="proof"})!=grid["proof"]:
        raise ValueError("figure source is not the registered checked grid")
    return grid


def draw_sections(root,atlas,output):
    registered={r["id"]:r for r in atlas["profiles"]}
    names=("P046","P154","W5-14")
    views=[field_grid(root,registered[name],"lens" if name=="W5-14" else "detail") for name in names]
    figure,axes=plt.subplots(len(views),2,figsize=(13,9),layout="constrained")
    figure.suptitle("URU joint-limited full pointing · verified voxel centers",color=INK)
    for row,(name,grid) in enumerate(zip(names,views,strict=True)):
        g=grid["axes"]
        count={axis:len(g[axis]) for axis in ("x","y","z")}
        for col,vertical in enumerate(("y","z")):
            axis=axes[row,col]
            groups={label:([],[]) for label in LABELS}
            for vertical_index,value in enumerate(g[vertical]):
                for ix,x in enumerate(g["x"]):
                    iy=vertical_index if vertical=="y" else count["y"]//2
                    iz=vertical_index if vertical=="z" else count["z"]//2
                    k=(iz*count["y"]+iy)*count["x"]+ix
                    if grid["fields"]["free"][k]=="Y":
                        xs,ys=groups[grid["fields"]["finite"][k]]
                        xs.append(x/grid["denominator"])
                        ys.append(value/grid["denominator"])
            for label,color in (("N",RUST),("O",TAN),("Y",GREEN)):
                axis.scatter(*groups[label],color=color,s=7,alpha=.82)
            axis.set_title(f"{name} · X{vertical.upper()}" + (" · thin-region lens" if name=="W5-14" else ""))
            axis.set_xlim(g["x"][0]/grid["denominator"],g["x"][-1]/grid["denominator"])
            axis.set_ylim(g[vertical][0]/grid["denominator"],g[vertical][-1]/grid["denominator"])
            axis.set_xlabel("X (model length)")
            axis.set_ylabel(vertical.upper()+" (model length)")
            axis.set_aspect("equal")
            axis.grid(alpha=.2)
            if name=="W5-14":
                axis.add_patch(Rectangle((1.0339,-.0001),.0002,.0002,fill=False,ec=INK,lw=1.3))
    axes[0,0].legend(handles=[Line2D([],[],linestyle="",marker="o",color=color,label=LABELS[label])
                 for label,color in (("Y",GREEN),("N",RUST),("O",TAN))],loc="upper left",fontsize=7)
    figure.savefig(output/"guided-xy-xz.png",dpi=155)
    plt.close(figure)
    return {name:grid["proof"] for name,grid in zip(names,views,strict=True)}


def draw_parameters(atlas,output):
    rows=atlas["boundary"]["cells"]
    figure,axes=plt.subplots(3,3,figsize=(12,9),sharex=True,sharey=True,layout="constrained")
    figure.suptitle("Finite full-pointing profile existence by ordered link share and finger length")
    states={"NONEMPTY":GREEN,"EMPTY":RUST,"MIXED":BLUE,"OPEN":TAN}
    for i,band in enumerate(((90,130),(100,140),(120,175))):
        for j,yaw in enumerate((13,14,15)):
            panel=axes[i,j]
            panel.set_title(f"Elbow {band[0]}°–{band[1]}° · yaw ±{yaw}°",fontsize=10)
            for row in rows:
                if tuple(row["stops"][2][-1])!=band or row["stops"][0][1]!=yaw:
                    continue
                x,u=map(float,map(Q,row["share"]))
                y,v=map(float,map(Q,row["finger"]))
                panel.add_patch(Rectangle((x,y),u-x,v-y,facecolor=states[row["status"]],
                                alpha=.22,edgecolor=states[row["status"]]))
                for cut in row["cuts"]:
                    c=float(Q(cut["finger"]))
                    for left,right in cut["included"]:
                        panel.plot([float(Q(left)),float(Q(right))],[c,c],color=GREEN,lw=.65)
            panel.set_xlim(.1,.9)
            panel.set_ylim(0,.27)
            panel.grid(alpha=.18)
    for axis in axes[-1,:]:
        axis.set_xlabel("Ordered share a/(a+b)")
    for axis in axes[:,0]:
        axis.set_ylabel("Finger length at a+b=2")
    axes[-1,-1].legend(handles=[Line2D([],[],linestyle="",marker="s",color=color,label=grade)
                               for grade,color in states.items()],loc="lower right",fontsize=8)
    figure.savefig(output/"ordered-share-finger.png",dpi=155)
    plt.close(figure)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    data=read(args.atlas/"manifest.json")
    if data["sha256"]!=digest({k:v for k,v in data.items() if k!="sha256"}) or data["boundary"]["status"]!="VERIFIED":
        raise ValueError("figures require the sealed workspace and boundary atlas")
    args.out.mkdir()
    panels=draw_sections(args.atlas,data,args.out)
    draw_parameters(data,args.out)
    (args.out/"figure-scope.json").write_bytes(encoded({"workspace_atlas":data["sha256"],"sections":panels,
        "parameter_cells":len(data["boundary"]["cells"]),"traced":data["boundary"]["traced"],
        "XY":"left column","XZ":"right column",
        "scope":"Section voxels are centers. The W5 rectangle is the independently proven closed cube."}))


if __name__=="__main__":
    main()
