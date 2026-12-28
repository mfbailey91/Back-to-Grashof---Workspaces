#!/usr/bin/env python3
"""Render signed sections and verified radial contact evidence for 02F.5F."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from math import ceil, floor
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.directions import verify_heading
from grashof_workspace.pointing_families.uru_02f5c.verify_disk import verify as verify_disk
from grashof_workspace.pointing_families.uru_02f5d.balanced import five_axis
from grashof_workspace.pointing_families.uru_02f5e.registry import load, read_registry
from grashof_workspace.pointing_families.uru_02f5f import edges, verify_edges, verify_shoulders, verify_topology
from uru_02f5f_topology import profiles, verify_package


INK="#19314f"
SUB="#4e6275"
GRID="#dbe7ea"
TEAL="#126c65"
TEAL_FILL="#bfe8df"
ORANGE="#ab4d2c"
ORANGE_FILL="#f5d6bf"
PURPLE="#7353a2"
PURPLE_FILL="#e2d7ef"
PAPER="#f8fbfc"
FRONT=["planar","swivel","lower-bend","upper-bend"]
EDGE_COLORS=["#216a80","#877148","#a64b2b","#825fa5"]
EDGE_LABELS=["Planar","Swivel contact","Lower bend","Upper bend"]
LAYERS={"YES":TEAL,"NO":ORANGE,"OPEN":PURPLE}
plt.rcParams.update({"font.family":"DejaVu Sans","text.color":INK,"axes.titlecolor":INK,"axes.labelcolor":SUB,
                     "axes.edgecolor":GRID,"xtick.color":SUB,"ytick.color":SUB,"grid.color":GRID,
                     "axes.axisbelow":True,"axes.titleweight":"bold"})


def write(path, body):
    with path.open("xb") as stream:
        stream.write(encoded(body))


def midpoint(bounds):
    return float(sum(map(Q,bounds))/2)


def sample(entry):
    physical,r,budget=entry
    _,lengths=verify_topology.scope(physical)
    proposed=edges.produce(lengths,r*r,budget=budget)
    envelope=verify_edges.check(lengths,r*r,proposed)
    mode,shoulder=verify_shoulders.shoulder_bound(lengths,r*r)
    return {"radius":str(r),"envelope":envelope,"edge_packet":proposed,
            "shoulder_mode":mode,"B":None if shoulder is None else shoulder.json()}


def study_rows(selected, checked, count, budget, workers):
    inputs=[]
    layout=[]
    for arm,physical in selected.items():
        (radial_lo,radial_hi)=checked[arm]["radius"]
        scale=1_000_000
        lo=ceil(Q(radial_lo[1])*scale)+1
        hi=floor(Q(radial_hi[0])*scale)-1
        axis=[Q(lo+((hi-lo)*n)//(count-1),scale) for n in range(count)]
        inputs.extend((physical,r,budget) for r in axis)
        layout.append(arm)
    with ProcessPoolExecutor(workers) as pool:
        results=list(pool.map(sample,inputs,chunksize=2))
    return {arm:results[i*count:(i+1)*count] for i,arm in enumerate(layout)}


def values(physical, rows):
    d=verify_topology.data(physical)
    r=np.array([float(Q(v["radius"])) for v in rows])
    y0=float((d[6].lo+d[6].hi)/2)
    top=np.sqrt(np.maximum(0,r*r-y0*y0))
    edges_w={}
    for label in ("L","U"):
        edges_w[label]=np.array([[float(Q(u)) for u in v["envelope"][label]] if v["envelope"] else
                                  [np.nan,np.nan] for v in rows])
    shoulders=np.array([[float(Q(u)) for u in v["B"]] if v["B"] else [np.nan,np.nan] for v in rows])
    interior=[verify_topology.barrier(d,Q(v["radius"])**2)[0] for v in rows]
    zstar=np.array([float((h.lo+h.hi)/2) for h in interior])
    return r,top,edges_w["L"],edges_w["U"],shoulders,zstar


def ax_style(ax):
    ax.set_facecolor("white")
    ax.grid(True,lw=.65)
    ax.tick_params(labelsize=9,length=0)
    ax.spines[["top","right"]].set_visible(False)


def save_figure(fig,directory,name):
    for extension in ("png","pdf"):
        fig.savefig(directory/(name+"."+extension),dpi=190,facecolor=fig.get_facecolor())
    plt.close(fig)


def polygon(ax,r,a,b,side,vertical,**style):
    valid=np.flatnonzero(np.isfinite(a)&np.isfinite(b)&(a<=b))
    for group in np.split(valid,1+np.flatnonzero(np.diff(valid)>1)):
        if len(group)<2:
            continue
        lo,hi=group[0],group[-1]
        # Follow the radial end circle instead of connecting by a Cartesian chord.
        z=np.r_[a[group],np.linspace(a[hi],b[hi],40),b[group][::-1],np.linspace(b[lo],a[lo],40)]
        rr=np.r_[r[group],np.full(40,r[hi]),r[group][::-1],np.full(40,r[lo])]
        x=side*np.sqrt(np.maximum(0,rr*rr-z*z))
        ax.fill(x,vertical*z,**style)


def figures_sections(out, selected, study, topology, points):
    fig,axes=plt.subplots(1,3,figsize=(13.6,5.4),facecolor=PAPER)
    fig.subplots_adjust(left=.065,right=.985,bottom=.19,top=.80,wspace=.19)
    fig.suptitle("Full pointing through the shoulder plane",x=.062,y=.958,ha="left",fontsize=21,weight="bold")
    fig.text(.064,.875,"Narrow stops · y = 0 · shared shoulder-frame scale",fontsize=11,color=SUB)
    for ax,(arm,physical) in zip(axes,selected.items(),strict=True):
        r,H,L,U,B,_=values(physical,study[arm])
        ax_style(ax)
        ax.set_title(f"Arm {arm}  ·  {topology[arm]['component_count']} verified components",loc="left",fontsize=12)
        ax.axhline(0,color="#9cadb8",lw=.8,zorder=1)
        ax.axvline(0,color="#9cadb8",lw=.8,zorder=1)
        fill=dict(fc=TEAL_FILL,ec=TEAL,lw=.75)
        polygon(ax,r,-H,H,1,1,**fill)
        if arm=="02":
            polygon(ax,r,-H,H,-1,1,**fill)
        else:
            polygon(ax,r,-H,H,-1,1,fc="#f7f2ec",ec="#c4a889",lw=.7)
            l,u,b=(v.mean(axis=1) for v in (L,U,B))
            for sign in (-1,1):
                polygon(ax,r,np.maximum(b,0),np.minimum(H,l),-1,sign,**fill)
                polygon(ax,r,np.maximum(u,-l),H,-1,sign,**fill)
        for dot in points.get(arm,[]):
            x,y,z=map(float,map(Q,dot["tip"]))
            # Off-meridian data are shown on the separate residual panel.
            if y==0:
                mark={"YES":"o","NO":"X","OPEN":"D"}[dot["grade"]]
                ax.scatter(x,z,s=19,c=LAYERS[dot["grade"]],marker=mark,linewidths=.45,edgecolors="white",zorder=4)
        ax.set(xlim=(-1.5,1.5),ylim=(-1.5,1.5),xticks=(-1,0,1),yticks=(-1,0,1),xlabel="Shoulder X")
        ax.set_aspect("equal")
    axes[0].set_ylabel("Shoulder Z")
    fig.legend(handles=[Patch(facecolor=TEAL_FILL,edgecolor=TEAL,label="Full-pointing section preview"),
                        Patch(facecolor="#f7f2ec",edgecolor="#c4a889",label="Yaw and radial envelope"),
                        Line2D([0],[0],marker="o",markersize=5,color=TEAL,lw=0,label="Verified disk witness")],
               loc="lower left",bbox_to_anchor=(.055,.023),ncol=3,fontsize=9,frameon=False)
    save_figure(fig,out,"signed_sections")


def figures_bands(out,selected,study):
    fig,axes=plt.subplots(1,3,figsize=(13.6,5.4),facecolor=PAPER)
    fig.subplots_adjust(left=.065,right=.985,bottom=.20,top=.80,wspace=.25)
    fig.suptitle("Negative-sheet limits by radius",x=.062,y=.958,ha="left",fontsize=21,weight="bold")
    fig.text(.064,.875,"Independent intervals at exact radii. Interpolated ribbons are visual guides.",fontsize=11,color=SUB)
    for ax,(arm,physical) in zip(axes,selected.items(),strict=True):
        r,H,L,U,B,zstar=values(physical,study[arm])
        ax_style(ax)
        ax.set_title(f"Arm {arm}",loc="left",fontsize=12)
        l,u,b=(v.mean(axis=1) for v in (L,U,B))
        if arm=="02":
            ax.fill_between(r,0,H,color=TEAL_FILL)
        else:
            ax.fill_between(r,np.maximum(np.minimum(H,b),0),np.minimum(H,l),where=(l>=b),
                            color=TEAL_FILL)
            ax.fill_between(r,np.maximum(u,-l),H,where=(H>=np.maximum(u,-l)),color=TEAL_FILL)
            ax.fill_between(r,0,np.minimum(H,b),color=PURPLE_FILL,alpha=.7)
        ax.plot(r,H,lw=1.35,color=TEAL)
        ax.plot(r,zstar,lw=1.15,color=INK,ls=(0,(4,3)))
        for limits in (L,U):
            ax.fill_between(r,limits[:,0],limits[:,1],color=ORANGE_FILL,alpha=.9)
            ax.plot(r,limits.mean(axis=1),color=ORANGE,lw=1.05)
        ax.plot(r,b,color=PURPLE,lw=.9)
        ax.set(xlim=(.18,1.5),ylim=(0,1.5),xlabel="Tip radius r")
    axes[0].set_ylabel("Height in model units")
    fig.legend(handles=[Line2D([0],[0],color=TEAL,label="Yaw ceiling Y"),
                        Line2D([0],[0],color=ORANGE,label="First mixed band L and U"),
                        Line2D([0],[0],color=PURPLE,label="Both shoulders B"),
                        Line2D([0],[0],color=INK,ls="--",label="Separating graph Z*")],
               loc="lower left",bbox_to_anchor=(.055,.027),ncol=4,fontsize=9,frameon=False)
    save_figure(fig,out,"radial_bands")


def figures_active(out,study):
    fig,axes=plt.subplots(2,3,figsize=(13.6,5.45),sharex=True,sharey=True,facecolor=PAPER)
    fig.subplots_adjust(left=.145,right=.981,bottom=.18,top=.79,wspace=.13,hspace=.28)
    fig.suptitle("Which edges can set the mixed bounds?",x=.098,y=.958,ha="left",fontsize=21,weight="bold")
    fig.text(.1,.877,"A circle marks one remaining edge. A dash marks an edge still in contention.",fontsize=11,color=SUB)
    for col,(arm,rows) in enumerate(study.items()):
        axes[0,col].set_title(f"Arm {arm}",loc="left",fontsize=12)
        for level,key in enumerate(("active_lower_candidates","active_upper_candidates")):
            ax=axes[level,col]
            ax_style(ax)
            for row in rows:
                if row["envelope"] is None:
                    continue
                radius=float(Q(row["radius"]))
                candidates=row["envelope"][key]
                for name in candidates:
                    index=FRONT.index(name)
                    ax.scatter(radius,index,c=EDGE_COLORS[index],marker="o" if len(candidates)==1 else "_",
                               s=13 if len(candidates)==1 else 50,lw=.85)
            ax.set(xlim=(.18,1.5),ylim=(-.5,3.5),yticks=np.arange(4),yticklabels=EDGE_LABELS)
            if col:
                ax.tick_params(labelleft=False)
            if level:
                ax.set_xlabel("Tip radius r")
    fig.text(.024,.661,"Minimum L",fontsize=9,color=SUB,rotation=90,va="center")
    fig.text(.024,.351,"Maximum U",fontsize=9,color=SUB,rotation=90,va="center")
    save_figure(fig,out,"active_edges")


def contact_pair(physical,fixture):
    q=physical_input({**five_axis(physical),"p":fixture["tip"]})
    answers={}
    for row in fixture["directed_checks"]:
        if not verify_heading(q,row["ray"],row["proof"]):
            raise ValueError("the supplied contact ray failed exact readback")
        answers[str(row["ray"])]=row["proof"]["strict_status"]
    if "NO" not in answers.values() or "YES" not in answers.values():
        raise ValueError("contact control lacks both reach and missing direction")
    candidate=fixture["nearby"]
    target=physical_input({**five_axis(physical),"p":candidate["tip"]})
    if candidate["disk"]["strict_status"]!="YES" or not verify_disk(target,candidate["disk"]):
        raise ValueError("neighboring full disk failed independent readback")
    r2=sum(v*v for v in q.query.exact_target)
    read_only=[]
    lengths=q.query.exact_lengths
    for p in range(65):
        t=Q(p,64)
        v=verify_edges.value_at(lengths,r2,"lower-bend",t)
        read_only.append({"parameter":str(t),"height":v[1].wire()})
    return {"lost":{"tip":fixture["tip"],"ray_grades":answers,"full":"NO","reach":"YES"},
            "nearby":{"tip":candidate["tip"],"disk":candidate["disk"]["sha256"],"full":"YES","reach":"YES"},
            "edge":read_only,"radius_squared":str(r2),
            "scope":"original radius equation rechecked at each normalized edge parameter"}


def figures_contact(out,item):
    fig,axes=plt.subplots(1,2,figsize=(12.2,4.7),facecolor=PAPER)
    fig.subplots_adjust(left=.11,right=.979,top=.75,bottom=.16,wspace=.40)
    fig.suptitle("Arm 06 · A failure at the interior of an edge",x=.08,y=.949,ha="left",fontsize=20,weight="bold")
    fig.text(.082,.854,"A corner-only check misses the upper height of the opposite wrist failure.",fontsize=11,color=SUB)
    for ax in axes:
        ax_style(ax)
    a,b=axes
    t=np.array([float(Q(r["parameter"])) for r in item["edge"]])
    band=np.array([[float(Q(x)) for x in r["height"]] for r in item["edge"]])
    zp=float(Q(item["lost"]["tip"][2]))
    a.fill_between(t,band[:,0]-zp,band[:,1]-zp,color=ORANGE_FILL)
    a.plot(t,band.mean(axis=1)-zp,color=ORANGE,lw=1.7)
    a.scatter([0,1],band[[0,-1]].mean(axis=1)-zp,c=INK,s=22,zorder=4)
    a.axhline(0,color=SUB,ls="--",lw=1)
    a.set(xlabel="Normalized lower-bend edge parameter",ylabel="Z+ minus failed tip height",title="Same radius as the lost tip")
    a.ticklabel_format(axis="y",style="sci",scilimits=(-3,3),useMathText=True)
    for k,color in (("lost",ORANGE),("nearby",TEAL)):
        x,_,z=map(float,map(Q,item[k]["tip"]))
        b.scatter(x,z,color=color,s=47,marker="X" if k=="lost" else "o",zorder=4)
        b.annotate("Reachable, missing a direction" if k=="lost" else "Verified full pointing",
                   (x,z),xytext=(10,-16 if k=="lost" else 9),textcoords="offset points",fontsize=8,color=color)
    b.set(xlabel="Shoulder X",ylabel="Shoulder Z",title="Independently reopened tips",xlim=(-.9955,-.9944),ylim=(.8319,.8328))
    b.ticklabel_format(axis="both",style="plain",useOffset=False)
    save_figure(fig,out,"edge_contact")


def observations(graded, topology):
    result={arm:[{"tip":row["tip"],"grade":"YES","provenance":"independent disk witness"}
                 for row in datum["witnesses"]] for arm,datum in topology["profiles"].items()}
    if graded:
        source=load(graded)
        if set(source)!={"schema","points","cohorts","sha256"} or source["sha256"]!=digest(
                {k:v for k,v in source.items() if k!="sha256"}):
            raise ValueError("unsealed observation file")
        for row in source["points"]:
            if row["arm"] not in result or row["analytical"] not in LAYERS or row["combined"] not in LAYERS:
                raise ValueError("invalid published residual point")
            if row["analytical"]=="OPEN":
                result[row["arm"]].append({"tip":row["tip"],"grade":"OPEN","combined":row["combined"],
                                           "provenance":"analytical residual, input sealed independently"})
    return result


def figures_open(out,points,graded):
    fig,axes=plt.subplots(1,3,figsize=(13.6,5.25),facecolor=PAPER)
    fig.subplots_adjust(left=.07,right=.985,top=.79,bottom=.19,wspace=.25)
    fig.suptitle("Analytical residuals by signed radius",x=.061,y=.952,ha="left",fontsize=20,weight="bold")
    population=0 if graded is None else sum(row["unique"] for row in graded["cohorts"])
    subtitle=(f"{population:,} sealed cohort entries · signed tip radius and absolute height" if graded
              else "Off-meridian tips are shown at signed radius and absolute height.")
    fig.text(.063,.868,subtitle,fontsize=11,color=SUB)
    for ax,(arm,records) in zip(axes,points.items(),strict=True):
        ax_style(ax)
        residual=[r for r in records if r["grade"]=="OPEN"]
        ax.set_title(f"Arm {arm}  ·  {len(residual)} analytical OPEN",loc="left",fontsize=11)
        for row in records:
            x,y,z=map(float,map(Q,row["tip"]))
            horizontal=np.copysign(np.linalg.norm([x,y,z]),x)
            color=LAYERS[row["grade"]]
            remains=row.get("combined")=="OPEN"
            ax.scatter(horizontal,abs(z),s=15 if row["grade"]=="OPEN" else 23,color=color,
                       marker="x" if remains else ("." if row["grade"]=="OPEN" else "o"),
                       alpha=.65 if row["grade"]=="OPEN" else 1)
        if graded is None:
            ax.text(.05,.93,"No graded residual roster supplied",transform=ax.transAxes,color=SUB,fontsize=8)
        ax.set(xlim=(-1.5,1.5),ylim=(0,1.5),xlabel="Signed tip radius")
    axes[0].set_ylabel("Absolute height |z|")
    fig.legend(handles=[Line2D([0],[0],marker=".",color=PURPLE,lw=0,label="Analytical OPEN"),
                        Line2D([0],[0],marker="x",color=PURPLE,lw=0,label="OPEN after fallback"),
                        Line2D([0],[0],marker="o",color=TEAL,lw=0,label="Verified component witness")],
               loc="lower left",bbox_to_anchor=(.06,.035),ncol=3,fontsize=9,frameon=False)
    save_figure(fig,out,"residuals")


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--registry",type=Path,required=True)
    cli.add_argument("--topology",type=Path,required=True)
    cli.add_argument("--edge-fixture",type=Path,required=True)
    cli.add_argument("--residual-observations",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--count",type=int,default=33)
    cli.add_argument("--budget",type=int,default=64)
    cli.add_argument("--workers",type=int,default=4)
    args=cli.parse_args()
    if args.count<4:
        cli.error("supply at least four distinct radial probes")
    selected=profiles(read_registry(args.registry))
    top=load(args.topology)
    checked=verify_package(args.registry,top)
    args.out.mkdir()
    study=study_rows(selected,checked,args.count,args.budget,args.workers)
    contact=contact_pair(selected["06"],load(args.edge_fixture))
    points=observations(args.residual_observations,top)
    evidence={"schema":"uru.02f5f.figures.v1","bound_scope":"exact radii with independently verified one-dimensional cover",
              "topology":top["sha256"],"radial":study,"contact":contact,"observations":points}
    write(args.out/"figures_evidence.json",{**evidence,"sha256":digest(evidence)})
    figures_sections(args.out,selected,study,checked,points)
    figures_bands(args.out,selected,study)
    figures_active(args.out,study)
    figures_contact(args.out,contact)
    figures_open(args.out,points,load(args.residual_observations) if args.residual_observations else None)
    print({k:sum(v["envelope"] is not None for v in rows) for k,rows in study.items()})


if __name__=="__main__":
    main()
