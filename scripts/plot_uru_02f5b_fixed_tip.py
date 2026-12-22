#!/usr/bin/env python3
"""Draw the verified P047 domain and the separate exact P155 counterexamples."""
from __future__ import annotations

import argparse
from fractions import Fraction as Q
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
import numpy as np

from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f5a.contact import verify as verify_contact
from grashof_workspace.pointing_families.uru_02f5b.verify_fixed_tip import verify_domain


def physical(row):
    return physical_input({key:value for key,value in row.items() if key!="id"})


def picture(inputs,readback,output):
    rows={row["id"]:row for row in json.loads(inputs.read_bytes())}
    data={row["id"]:row for row in (json.loads(line) for line in readback.read_text().splitlines() if line.strip())}
    focal=physical(rows["V17"])
    proof=data["V17"]["claimed"]["profile"]
    if not verify_domain(focal,proof):
        raise ValueError("an independently verified whole-region receipt is required")
    blockers=[]
    for case in ("V19","V20"):
        q=physical(rows[case])
        certificate=data[case]["independent"]["meridian_blocker"]
        if not certificate or not verify_contact(q,certificate):
            raise ValueError("P155 annotation requires the checked all-branch proof")
        blockers.append(q.query.exact_target)

    # Rendering uses floats, only after the symbolic region receipt has
    # independently reopened. The axes have one common physical scale.
    a,b,c=map(float,focal.query.exact_lengths)
    angle=math.radians(13)
    H=math.sqrt(a*a+b*b-a*b)-c
    h0=c/math.sin(angle)
    Z=math.sqrt(H*H-h0*h0)
    ymax=math.sin(angle)*math.sqrt(H*H-c*c)-c*math.cos(angle)

    fig,axes=plt.subplots(1,2,figsize=(11,3.8),layout="constrained")
    for axis,extent,slope,coordinate in ((axes[0],ymax,math.cos(angle),"y"),
                                          (axes[1],Z,0.0,"z")):
        vertical=np.linspace(-extent,extent,801)
        inner=(c+slope*abs(vertical))/math.sin(angle)
        outer=np.sqrt(np.maximum(0,H*H-vertical*vertical))
        for sign in (-1,1):
            axis.fill_betweenx(vertical,sign*inner,sign*outer,color="#0e8276",alpha=.28)
            axis.plot(sign*inner,vertical,color="#146d63",lw=1.3)
            axis.plot(sign*outer,vertical,color="#146d63",lw=1.3)
        axis.axhline(0,color="#8f9da9",lw=.7,zorder=0)
        axis.axvline(0,color="#8f9da9",lw=.7,zorder=0)
        axis.set(xlim=(-1,1),ylim=(-.39,.39),aspect="equal",xlabel="x · model length",
                 ylabel=f"{coordinate} · model length")
        axis.spines[["top","right"]].set_visible(False)
        axis.set_title("XY section · z = 0" if coordinate=="y" else "XZ section · y = 0",
                       loc="left",fontsize=12,color="#263d49")
        if coordinate=="z":
            picked=np.unique([(float(p[0]),float(p[2])) for p in blockers],axis=0)
            axis.scatter(picked[:,0],picked[:,1],marker="x",c="#a64f39",lw=2.4,zorder=5)
            axis.annotate("Same tip, reversed P155\nverified excluded directions",
                          xy=tuple(picked[0]),xytext=(-.58,-.28),
                          arrowprops={"arrowstyle":"-","color":"#a64f39"},fontsize=9,color="#a64f39")
    fig.suptitle("P047 · proved five-stop full-pointing workspace",fontsize=17,color="#263d49")
    fig.savefig(output,dpi=180)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("inputs","readback","out"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    picture(args.inputs,args.readback,args.out)


if __name__=="__main__":
    main()

