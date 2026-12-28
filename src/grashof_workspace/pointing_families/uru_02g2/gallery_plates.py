"""Additional static research plates from authenticated section evidence."""
from fractions import Fraction as Q
import json
from shutil import copy2

import numpy as np

from ..uru_02f5d.reconstruct.topology import Mesh
from . import records, triangles


def plates(root, context, cases, tied):
    from matplotlib import use
    use("Agg")
    from matplotlib import pyplot as plt

    from .sections.triangles import triangle_cut
    from .sections.wire import Plane

    folder=root/"sections"
    folder.mkdir(exist_ok=True)
    model={row["case"]:row for row in cases}
    reach=tied(context,"D06","reach_section_details.json")
    reach_figure=tied(context,"D06","reach02_comparison.png")
    reach_meta=records.read(reach)
    copy2(reach_figure,folder/"02-typical90-reach.png")
    copy2(reach,folder/"02-typical90-reach.json")
    values=[{"figure":"02-typical90-reach.png","evidence":"02-typical90-reach.json",
             "title":"Arm 02 Typical90 reach · side/cap opening at x = −1.35",
             "physical":reach_meta["physical_id"]}]

    arm=model["08-narrow"]
    diagnostic=triangles.wire_mesh(root/arm["layers"]["RL"]["mesh"],arm["layers"]["RL"]["key"])
    section=triangle_cut(Mesh(diagnostic.xyz,diagnostic.faces,diagnostic.points),Plane.create((0,0,1),0))
    fig,ax=plt.subplots(figsize=(6.6,4.8),layout="constrained")
    for loop in section["loops"]:
        closed=np.array([[float(x),float(y)] for x,y,_ in loop+loop[:1]])
        ax.plot(*closed.T,color="#275970",linewidth=1.4)
    ax.set_aspect("equal")
    ax.set(xlabel="shoulder X (model units)",ylabel="shoulder Y (model units)",
           title="Arm 08 Narrow · z = 0 diagnostic reach section")
    ax.text(.02,.02,"Outer surface and cavity · sampled export held",transform=ax.transAxes,color="#275970")
    fig.savefig(folder/"08-narrow-cavity.png",dpi=140,metadata={"Software":"URU 02G.2"})
    plt.close(fig)
    copy2(tied(context,"D06","arm08_volume.json"),folder/"08-narrow-cavity.json")
    values.append({"figure":"08-narrow-cavity.png","evidence":"08-narrow-cavity.json",
                   "title":"Arm 08 Narrow reach · numerical cavity section","physical":arm["physical_id"]})

    arm=model["09-wide"]
    layer=arm["layers"]["F0"]
    intervals=layer["intervals"]
    radii={Q(item["lo"]["rational"]) for item in intervals if item["lo"]["rational"]==item["hi"]["rational"]}
    if radii!={Q(0),Q(3,2)}:
        raise ValueError("09 ideal point and sphere contact changed")
    fig,panes=plt.subplots(1,2,figsize=(8.2,4.4),layout="constrained")
    angles=np.linspace(0,2*np.pi,321)
    panes[0].plot(1.5*np.cos(angles),1.5*np.sin(angles),color="#04766d")
    panes[0].scatter([0],[0],c="#ac5028",zorder=4)
    panes[0].set_title("Equator z = 0")
    panes[1].scatter([0],[0],c="#ac5028",zorder=4)
    panes[1].set_title("Tangent z = 1.5")
    for ax in panes:
        ax.set(xlim=(-1.65,1.65),ylim=(-1.65,1.65),xlabel="X (model units)",ylabel="Y (model units)")
        ax.set_aspect("equal")
    fig.savefig(folder/"09-wide-contact.png",dpi=140,metadata={"Software":"URU 02G.2"})
    plt.close(fig)
    records.write(folder/"09-wide-contact.json",{"physical_id":arm["physical_id"],"task":"ideal full pointing",
                  "equator":{"offset":"0","isolated_point":["0","0","0"],"closed_circle_radius":"3/2"},
                  "tangency":{"offset":"3/2","point":["0","0","3/2"]}})
    values.append({"figure":"09-wide-contact.png","evidence":"09-wide-contact.json",
                   "title":"Arm 09 ideal full pointing · exact lower-dimensional contacts","physical":arm["physical_id"]})

    wrist=tied(context,"D07","wrist06.json")
    receipts=records.unseal(records.read(wrist))
    with tied(context,"D07","bands.jsonl").open() as stream:
        bound=next(v["packet"] for line in stream if (v:=json.loads(line)).get("lane")=="wrist06"
                   and v["packet"]["method"]=="double-wrist-strip")
    enclosing=tuple(map(Q,bound["bounds"]["r_inner"]))
    threshold=float(sum(enclosing)/2)
    absent=next(r for r in receipts["near_contact_rays"] if r["physical_id"]==bound["physical_id"]
                and r["proof"]["strict_status"]=="NO")
    left=float(abs(Q(absent["tip"][0])))
    right=float(abs(Q(bound["witnesses"][0]["tip"][0])))
    padding=(right-left)*.5
    fig,ax=plt.subplots(figsize=(7.4,2.8),layout="constrained")
    ax.axvspan(threshold,right+padding,color="#c8e5db")
    ax.axvline(threshold,color="#04766d",label="Verified radial threshold (rounded)")
    ax.scatter([left,right],[0,0],color=["#b3572a","#04766d"],zorder=4)
    ax.annotate("Missing heading",(left,0),xytext=(0,16),textcoords="offset points",ha="center")
    ax.annotate("Verified direction disk",(right,0),xytext=(0,-23),textcoords="offset points",ha="center")
    ax.set(xlim=(left-padding,right+padding),ylim=(-.65,.65),yticks=[],xlabel="Tip radius (model units)",
           title="Arm 06 · full shoulder and 150° swivel / bend")
    ax.legend(loc="upper right",frameon=False)
    fig.savefig(folder/"06-wrist-boundary.png",dpi=140,metadata={"Software":"URU 02G.2"})
    plt.close(fig)
    copy2(wrist,folder/"06-wrist-boundary.json")
    values.append({"figure":"06-wrist-boundary.png","evidence":"06-wrist-boundary.json",
                   "title":"Arm 06 · missing heading at 1.267 and verified disk at 1.268",
                   "physical":bound["physical_id"]})
    records.write(folder/"additional-plates.json",values)
    return values
