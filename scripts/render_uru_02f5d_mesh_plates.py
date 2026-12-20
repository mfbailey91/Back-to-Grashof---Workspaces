#!/usr/bin/env python3
"""Render exact-coordinate XZ mesh sections as common-scale comparison plates."""
from argparse import ArgumentParser
from fractions import Fraction
from itertools import groupby
from pathlib import Path
import json

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
import numpy as np


TITLE = ("Reachable", "Ideal pointing", "Joint-limited reach", "Joint-limited pointing")
KEYS = ("R0","F0","RL","FL")
COLORS = ("#56738e","#087a6c","#395c7d","#08685d")
INK = "#263849"
MUTED = "#506879"


def reading(path):
    return json.loads(path.read_bytes())


def pages(rows):
    cohorts={name:[r for r in rows if r["cohort"]==name] for name in ("original","balanced","sweep")}
    original=cohorts["original"]
    for ids in (("P001","P163"),("P046","P154"),("P047","P155"),("W5-13","W5-14","W5-15")):
        group=[next(r for r in original if r["id"]==p) for p in ids]
        yield "Ordered link comparisons",group
    for c,group in groupby(cohorts["balanced"],lambda r:r["abc"][2]):
        yield f"Balanced shoulder comparison · c = {c}",list(group)
    for arm,group in groupby(cohorts["sweep"],lambda r:r["arm"]):
        yield f"Arm {arm} · elbow travel",list(group)


def proof_label(layer):
    if layer.get("mesh_scope","").endswith("open"):
        return "Partial contour"
    if layer["geometry"]=="empty":
        return "Empty set"
    if layer["geometry"]=="unknown":
        return "Unresolved"
    if layer["geometry"]=="radial":
        return "Exact radial rule"
    if layer["geometry"]=="samples":
        return "Checked centers"
    return "Numerical contour"


def sketch(ax,row):
    ax.axis("off")
    ax.text(0, .80,row["id"],fontsize=11.2,fontweight="bold",color=INK,transform=ax.transAxes)
    ax.text(0,.66," / ".join(map(str,row["abc"])),fontsize=9,color=MUTED,transform=ax.transAxes)
    span=[float(Fraction(x)) for x in row["abc"]]
    d=np.array([-.8,.57,.07]); x,y=.02,.17
    for k in range(3):
        nx=x+.62*span[k]/sum(span)*np.cos(d[k]);ny=y-.62*span[k]/sum(span)*np.sin(d[k])
        ax.plot([x,nx],[y,ny],color=("#466e8c","#168475","#bd833a")[k],linewidth=2,transform=ax.transAxes)
        x,y=nx,ny


def render(atlas, target, thumbnail):
    rows=reading(atlas/"atlas.json")["rows"]
    limit=max(sum(map(Fraction,row["abc"])) for row in rows)
    size=float(limit)*1.03
    with PdfPages(target,metadata={"Title":"URU 02F.5D workspace comparison plates","Subject":"Shoulder XYZ XZ sections"}) as pdf:
        for pagenum,(title,group) in enumerate(pages(rows),1):
            fig=plt.figure(figsize=(12.2,7.7),facecolor="white")
            fig.text(.055,.94,"URU · JOINT LIMITS",color=COLORS[-1],fontsize=9,fontweight="bold")
            fig.text(.055,.88,"Joint-limit workspace atlas",fontsize=27,color=INK,fontweight="bold")
            fig.text(.055,.837,title+"   ·   XZ section at y = 0",fontsize=11,color=MUTED)
            fig.text(.95,.94,f"02F.5D  /  {pagenum:02d}",ha="right",color=MUTED,fontsize=9)
            grid=fig.add_gridspec(3,5,top=.765,bottom=.12,left=.055,right=.95,hspace=.62,wspace=.20,
                                 width_ratios=[.90,1,1,1,1])
            for col,label in enumerate(("Mechanism",*TITLE)):
                xpos=.055+col*.180
                fig.text(xpos,.787,label,ha="left",color=(INK,*COLORS)[col],fontweight="bold",fontsize=9.3)
            for i,row in enumerate(group):
                sketch(fig.add_subplot(grid[i,0]),row)
                sections=reading(atlas/row["sections"])["sections"]
                for j,(key,color) in enumerate(zip(KEYS,COLORS),1):
                    ax=fig.add_subplot(grid[i,j])
                    layer=row["layers"][key]
                    seg=np.asarray(sections[key]["XZ"])
                    ax.set_xlim(-size,size)
                    ax.set_ylim(-size,size)
                    ax.set_aspect("equal")
                    ax.set_xticks([]);ax.set_yticks([])
                    for spine in ax.spines.values():spine.set_color("#d9e4ea")
                    ax.axhline(0,color="#dce6ed",lw=.55);ax.axvline(0,color="#dce6ed",lw=.55)
                    if seg.size:
                        paths=LineCollection(seg[:,:,[0,2]],lw=.65,colors=color)
                        ax.add_collection(paths)
                    elif layer["geometry"]=="empty":
                        ax.text(0,0,"∅",ha="center",va="center",color="#91a9b9",fontsize=22)
                    elif layer["topology"]["points"]==0:
                        ax.text(0,0,"Unresolved",ha="center",va="center",color=MUTED,fontsize=9)
                    if "point" in layer.get("dimensions",[]):
                        ax.scatter([0],[0],s=8,color=color,zorder=5)
                    ax.text(.5,-.115,proof_label(layer),ha="center",va="top",transform=ax.transAxes,color=INK,fontsize=8.6)
                    volume=layer.get("analytic_volume")
                    if volume is not None and layer["geometry"]!="empty":
                        caption=f"{volume:.4g} model units³ · analytic"
                    elif layer["topology"]["signed_volume_estimate"] is not None and layer["geometry"]=="mesh":
                        caption=f"{layer['topology']['signed_volume_estimate']:.4g} model units³ · estimated"
                    else:
                        caption=""
                    ax.text(.5,-.233,caption,ha="center",va="top",transform=ax.transAxes,color=MUTED,fontsize=7.8)
            fig.text(.055,.055,f"Common physical scale ±{float(limit):g} model units. Section boundaries use unchanged mesh coordinates.",fontsize=9,color=MUTED)
            pdf.savefig(fig)
            if pagenum==3 and thumbnail:
                fig.savefig(thumbnail,dpi=125)
            plt.close(fig)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("--atlas",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--thumbnail",type=Path)
    a=p.parse_args()
    render(a.atlas,a.output,a.thumbnail)
