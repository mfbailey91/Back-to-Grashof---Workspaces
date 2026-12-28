"""Small diagnostic figures from checked sections of the sealed wires."""
from math import cos, radians, sin


def render(output, onset, polar):
    import matplotlib
    matplotlib.use("Agg")
    matplotlib.rcParams["svg.hashsalt"] = "uru.02g5.surface.v1"
    import matplotlib.pyplot as plt
    import numpy as np

    figures=output/"figures"
    figures.mkdir(exist_ok=True)
    fig,axis=plt.subplots(figsize=(10.5,4.8),layout="constrained")
    y=np.linspace(.19,.23,800)
    y_center=1.2*sin(radians(10))
    star=1.2*cos(radians(10))-.2
    physical=star+.2-np.sqrt(.2**2-(y-y_center)**2)
    line=.98175
    axis.plot(y,(physical-line)*1e6,color="#00786f",lw=2.2,label="Analytical circle")
    for name, color in (("R","#af3a21"),("RL","#263e64"),("RLP","#ab711a")):
        values=np.array(onset[name]["vertices_y_X"])
        axis.plot(values[:,0],(values[:,1]-line)*1e6,color=color,lw=1.4,ls="--" if name=="RLP" else "-",
                  label=f"{name} L3 · decoded JS")
    roots=onset["R"]["intersections"]["0.98175"]
    if len(roots)==2:
        axis.axvspan(*roots,color="#efaf91",alpha=.27,label="False gap on control")
    axis.axhline(0,color="#475963",lw=.8,ls=":")
    axis.set_xlim(.2015,.215)
    axis.set_ylim(-32,178)
    axis.set_title("Arm 02 Typical90  |  Rear seam, z = 1.6",loc="left",weight="bold",color="#163040")
    axis.set_ylabel("Offset from x = −0.98175 (millionths of a model unit)")
    axis.set_xlabel("y (model units)")
    axis.legend(loc="upper center",ncol=2,frameon=False,fontsize=9)
    axis.grid(axis="y",alpha=.25)
    for suffix in ("png","svg"):
        fig.savefig(figures/f"arm02-onset.{suffix}",dpi=180,metadata={"Date":None} if suffix=="svg" else None)
    plt.close(fig)

    fig,axis=plt.subplots(figsize=(8.1,4.8),layout="constrained")
    for name,color,style in (("R","#af3a21","o-"),("RL","#263e64","^--"),("RP","#00786f","s-"),
                             ("RLP","#ab711a","d--")):
        values=[polar[name][level]["relative_error"]*100 for level in (1,2,3)]
        axis.plot((1,2,3),values,style,color=color,label=name,lw=1.65)
    axis.axhline(2,color="#475963",lw=.9,ls=":",label="2% maximum budget")
    axis.set_title("Arm 01 Typical90  |  Near-pole section area",loc="left",weight="bold",color="#163040")
    axis.set_xticks((1,2,3),labels=("L1","L2","L3"))
    axis.set_ylabel("Area error relative to analytical integral (%)")
    axis.grid(axis="y",alpha=.25)
    axis.annotate(f"{polar['RLP'][3]['relative_error']*100:.2f}%",
                  xy=(3,polar["RLP"][3]["relative_error"]*100),xytext=(-58,24),textcoords="offset points",
                  arrowprops={"arrowstyle":"-","color":"#ab711a"},color="#7e531e")
    axis.legend(frameon=False,ncol=3)
    for suffix in ("png","svg"):
        fig.savefig(figures/f"arm01-polar-area.{suffix}",dpi=180,metadata={"Date":None} if suffix=="svg" else None)
    plt.close(fig)
