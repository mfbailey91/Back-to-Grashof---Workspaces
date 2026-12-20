#!/usr/bin/env python3
"""Render the independently verified 02F.5A central-share profile criteria."""
from __future__ import annotations

import argparse
import csv
from fractions import Fraction
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import digest
from grashof_workspace.pointing_families.uru_02f5a.independent import verify_cut


def load(path):
    return json.loads(path.read_bytes())


def val(n):
    return float(Fraction(n))


def caps(share,yaw,band,total):
    p=4*share*(1-share)
    lower,upper=np.radians(band)
    outer=np.sqrt(4-2*p*(1-np.cos(lower)))
    inner=np.sqrt(4-2*p*(1-np.cos(upper)))
    sine=np.sin(np.radians(yaw))
    return (outer-inner)*total/4,outer*sine*total/(2*(1+sine))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("cells","evidence","benchmark-left","benchmark-right","output"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(exist_ok=True)
    cells={row["id"]:row for row in load(args.cells)}
    checked=load(args.evidence)
    if (checked["schema"]!="uru.02f5a.theorem-campaign.v1" or checked["sha256"]!=digest(
            {k:v for k,v in checked.items() if k!="sha256"})):
        raise ValueError("the chart input does not have a valid seal")
    traces=checked["boundaries"]
    fig,axes=plt.subplots(4,4,figsize=(15,11),layout="constrained")
    fig.suptitle("Finite profile existence in 14 previously MIXED boxes",fontsize=16)
    index=[]
    for n,ax in enumerate(axes.flat):
        if n>=len(traces):
            ax.axis("off")
            continue
        name=list(traces)[n]
        cell=cells[name]
        if not all(verify_cut(cell,packet) for packet in traces[name]):
            raise ValueError("an independently checked boundary trace failed")
        lo,hi=map(val,cell["share"])
        c0,c1=map(val,cell["finger"])
        yaw,band=cell["stops"][0][1],cell["stops"][2][1]
        t=np.linspace(lo,hi,550)
        shell,wedge=caps(t,yaw,band,val(cell["total"]))
        cap=np.minimum(shell,wedge)
        ax.fill_between(t,c0,np.maximum(c0,np.minimum(c1,cap)),color="#41a69c",alpha=.30,
                        label="Verified existence criterion")
        ax.plot(t,shell,color="#356c81",lw=1.5,label="Radial limit")
        ax.plot(t,wedge,color="#d37842",lw=1.5,label="Yaw limit")
        ax.set(xlim=(lo,hi),ylim=(c0,c1),title=f"{name} · ±{yaw}°, elbow {band[0]}–{band[1]}°")
        ax.set_xlabel("Ordered share")
        ax.set_ylabel("Finger length")
        ax.grid(alpha=.2)
        if n==0:
            ax.legend(fontsize=7,loc="lower center")
        for row in traces[name]:
            index.append({"cell":name,"angle":yaw,"elbow":f"{band[0]}–{band[1]}","finger":row["finger"],
                          "radial_min_product":str(row["radial_min_product"]),
                          "yaw_max_product":str(row["yaw_max_product"]),"status":row["status"],
                          "included_closed_share":str(row["included_closed_share"]),
                          "possible_closed_share":str(row["possible_closed_share"]),"proof":row["sha256"]})
    fig.savefig(args.output/"central-share-curves.png",dpi=165)
    plt.close(fig)
    with (args.output/"central-share-cuts.csv").open("x",newline="") as out:
        csv_table=csv.DictWriter(out,fieldnames=list(index[0]))
        csv_table.writeheader()
        csv_table.writerows(index)
    benchmarks=[load(path) for path in (args.benchmark_left,args.benchmark_right)]
    fig,axes=plt.subplots(1,2,figsize=(11,4.5),layout="constrained")
    for side,ax in zip(benchmarks,axes,strict=True):
        cell=side["physical"]
        proof=side["proof"]
        if not verify_cut(cell,proof) or proof["status"]!="NONEMPTY":
            raise ValueError("benchmark cut failed independent reopening")
        x0,x1=map(val,proof["included_closed_share"][0])
        lo,hi=x0-.005,x1+.005
        t=np.linspace(lo,hi,400)
        shell,wedge=caps(t,13,(100,140),val(cell["total"]))
        ax.axhline(.248,color="#2d2f35",lw=.8,label="Finger length .248")
        ax.axhline(.249,color="#747a87",lw=.8,ls="--",label="Finger length .249")
        ax.axvspan(x0,x1,color="#41a69c",alpha=.25,label="Verified .248 feasible shares")
        ax.plot(t,shell,color="#356c81",label="Radial limit")
        ax.plot(t,wedge,color="#d37842",label="Yaw limit")
        ax.set(xlim=(lo,hi),ylim=(.246,.250),title=f"{side['cell']} · {x0:.9f} to {x1:.9f}",
               xlabel="Ordered share",ylabel="Finger length")
        ax.grid(alpha=.2)
    axes[0].legend(fontsize=8)
    fig.suptitle("Narrow finite existence window and its ordered-link mirror")
    fig.savefig(args.output/"narrow-share-window.png",dpi=170)
    plt.close(fig)
    print(f"Plotted {len(traces)} independently verified boxes and {len(index)} exact cuts")


if __name__=="__main__":
    main()
