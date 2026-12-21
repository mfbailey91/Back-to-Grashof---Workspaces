#!/usr/bin/env python3
"""Render fixed-scale 02F.5E print plates from the admitted atlas."""
from argparse import ArgumentParser
from fractions import Fraction
from hashlib import sha256
import json
from math import ceil, cos, radians, sin
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
from matplotlib.patches import FancyBboxPatch, Rectangle
import numpy as np
from PIL import Image


CLASSES = {"wide": "Wide", "typical90": "Typical", "narrow": "Narrow"}
ORDER = ("04", "02", "09", "10", "01", "03", "05", "06", "07", "08")
LAYERS = ("R0", "F0", "RL", "FL")
LAYER_NAMES = {"R0": "Ideal reach", "F0": "Ideal pointing", "RL": "Limited reach", "FL": "Limited pointing"}
INK, SUB, NAVY = "#152c3c", "#435f71", "#142a3a"
TEAL, COOL, MUTED = "#00695d", "#4a7188", "#a2b5bf"
BG, WHITE, BORDER = "#f7f8f5", "#ffffff", "#d6e2e5"
ALERT, LIGHT_TEAL = "#8a5521", "#dcefe9"
STYLE = {"R0": ("#a1b7c2", "--", .8), "F0": ("#71a9a0", ":", 1.0),
         "RL": (COOL, "-", 1.1), "FL": (TEAL, "-", 1.55)}
PLANES = {"XY": (0, 1, 2), "XZ": (0, 2, 1), "YZ": (1, 2, 0)}
POSE_ERROR = 1e-6


def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()


def json_from(root, files, name):
    return json.loads(checked_path(root, files, name).read_bytes())


def checked_path(root, files, name):
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()) or file_hash(path) != files.get(name):
        raise ValueError(f"atlas source is outside the admitted manifest: {name}")
    return path


def rot(axis, angle):
    c, s = cos(radians(angle)), sin(radians(angle))
    if axis == "X":
        return np.array(((1,0,0),(0,c,-s),(0,s,c)))
    if axis == "Y":
        return np.array(((c,0,s),(0,1,0),(-s,0,c)))
    if axis == "Z":
        return np.array(((c,-s,0),(s,c,0),(0,0,1)))
    raise ValueError("unexpected joint axis")


def independent_link(physical, pose):
    axes = tuple(physical["axes"])
    slots = tuple(physical["slots"])
    if axes != tuple("ZYYZYX") or slots != (0,0,1,2,2,3):
        raise ValueError("drawing needs registered URU axes and slots")
    angles = pose["q_deg"]
    orientation = np.eye(3)
    position = np.zeros(3)
    lengths = tuple(map(Fraction, physical["abc"]))
    pivot, links = [], [position.copy()]
    for i, (axis, angle, stop) in enumerate(zip(axes, angles, physical["stops_deg"], strict=True)):
        bands = stop if isinstance(stop[0], list) else [stop]
        if not any(Fraction(lo) <= Fraction(angle) <= Fraction(hi) for lo,hi in bands):
            raise ValueError(f"reference pose crosses physical J{i+1} component")
        pivot.append(position.copy())
        orientation = orientation @ rot(axis, angle)
        if i in (1,2,4):
            position = position + float(lengths[len(links)-1]) * orientation[:,0]
            links.append(position.copy())
    e = max(float(np.max(np.linalg.norm(np.array(pivot)-pose["pivots"], axis=1))),
            float(np.linalg.norm(position-pose["tip"])),
            float(np.linalg.norm(orientation[:,0]-pose["tool_axis"])))
    if e > POSE_ERROR:
        raise ValueError("independent print model pivot or tool direction failed readback")
    return np.array(links), e


def load(atlas_path, pilot):
    root = atlas_path.parent
    manifest = json.loads((root/"manifest.json").read_bytes())
    files = manifest["files"]
    if manifest["atlas"] != files.get(atlas_path.name):
        raise ValueError("atlas selection differs from its manifest")
    atlas = json_from(root,files,atlas_path.name)
    if atlas["pilot"] != pilot:
        raise ValueError("provide --pilot only when testing a pilot atlas")
    roster = {}
    source_hashes = {atlas_path.name: manifest["atlas"]}
    assets = {}
    max_error = 0
    for row in atlas["cases"]:
        variant = row["profile"]
        if row["cohort"] != "primary" or variant not in CLASSES:
            continue
        arm = row["arm"]
        if (arm,variant) in roster or arm not in ORDER:
            raise ValueError("unexpected repeating or unknown physical arm class")
        model = row["model"]
        if model != f"arms/{arm}.glb" or row["physical"]["abc"] != atlas["arms"][arm]["abc"]:
            raise ValueError("print card model belongs to a different mechanism")
        checked_path(root,files,model)
        sections = json_from(root,files,row["sections"])
        proofs = json_from(root,files,row["proofs"])
        if sections["case"] != row["case"] or set(sections["sections"]) != set(LAYERS):
            raise ValueError("case section identity or four-layer roster changed")
        if proofs["existence"]["existence"] != row["existence"]:
            raise ValueError("existence badge differs from the admitted case receipt")
        links, e = independent_link(row["physical"],row["poses"][0])
        max_error = max(max_error,e)
        roster[(arm,variant)] = (row,sections,proofs["existence"],links)
        source_hashes.update({name:files[name] for name in (model,row["sections"],row["proofs"])})
        if arm not in assets:
            thumbnail = f"thumbs/{arm}.png"
            with Image.open(checked_path(root,files,thumbnail)) as raster:
                assets[arm] = raster.convert("RGBA")
            source_hashes[thumbnail] = files[thumbnail]
    arms = [arm for arm in ORDER if (arm,"wide") in roster]
    expected = len(arms)*3 if pilot else 30
    if len(roster) != expected or set(roster) != {(arm,variant) for arm in arms for variant in CLASSES}:
        raise ValueError("print roster is not the complete three-class comparison")
    dimensions = {img.size for img in assets.values()}
    if len(dimensions) != 1:
        raise ValueError("physical thumbnails must share the original raster registration")
    boxes = [img.getbbox() for img in assets.values()]
    if not all(boxes):
        raise ValueError("articulated thumbnail has no visible silhouette")
    pad = 12
    crop = (min(b[0] for b in boxes)-pad,min(b[1] for b in boxes)-pad,
            max(b[2] for b in boxes)+pad,max(b[3] for b in boxes)+pad)
    assets = {arm:np.asarray(img.crop(crop)) for arm,img in assets.items()}
    largest = max(sum(map(Fraction,record[0]["physical"]["abc"])) for record in roster.values())
    rendered_bounds = max(float(np.max(np.abs(b))) for b in (r[3] for r in roster.values()))
    return atlas,roster,arms,assets,source_hashes,max_error,ceil(float(largest)*2)/2,ceil(rendered_bounds*2)/2


def panel(canvas,x,y,w,h,color=WHITE,edge=BORDER):
    canvas.patches.append(FancyBboxPatch(
        (x,y),w,h,boxstyle="round,pad=0.004,rounding_size=0.012",transform=canvas.transFigure,
        facecolor=color,edgecolor=edge,linewidth=.65,zorder=-3))


def text(fig,x,y,s,size=10,color=INK,weight="normal",**kwargs):
    fig.text(x,y,s,fontsize=size,color=color,weight=weight,ha=kwargs.pop("ha","left"),va="center",**kwargs)


def badge(fig,x,y,status,size,wide=False):
    label = {"NONEMPTY":"Nonempty", "EMPTY":"Empty", "OPEN":"Open", "UNRESOLVED":"Open"}[status]
    face = LIGHT_TEAL if status=="NONEMPTY" else "#edf1f3" if status=="EMPTY" else "#fff0db"
    color = TEAL if status=="NONEMPTY" else SUB if status=="EMPTY" else ALERT
    rect = FancyBboxPatch((x,y-.012),.075 if wide else .048,.025,
            boxstyle="round,pad=0.003,rounding_size=0.008",transform=fig.transFigure,
            facecolor=face,edgecolor="none")
    fig.patches.append(rect)
    text(fig,x+(.0375 if wide else .024),y,label,size,color,"bold",ha="center")


def section_ax(fig, box, section_data, row, proof, plane, limit, title_size=9):
    axes = fig.add_axes(box,facecolor="#fbfcfa")
    u,v,normal = PLANES[plane]
    axes.set(xlim=(-limit,limit),ylim=(-limit,limit),aspect="equal")
    locations = [float(n) for n in (-2,0,2) if abs(n)<limit]
    axes.set_xticks(locations)
    axes.set_yticks(locations)
    axes.tick_params(labelsize=title_size*.73,length=2.2,pad=1,colors=SUB)
    for loc in locations:
        axes.axhline(loc,color="#e0eaed",linewidth=.55,zorder=0)
        axes.axvline(loc,color="#e0eaed",linewidth=.55,zorder=0)
    for side in axes.spines.values():
        side.set_color(BORDER)
        side.set_linewidth(.7)
    pos = {"XY":"z", "XZ":"y", "YZ":"x"}[plane]
    axes.set_title(f"{plane}  ·  {pos} = 0",fontsize=title_size,color=INK,pad=4)
    for layer in LAYERS:
        description = row["layers"][layer]
        color,linestyle,width = STYLE[layer]
        if description["geometry"]=="empty":
            continue
        if description["geometry"]=="radial":
            angles = np.linspace(0,2*np.pi,181)
            positions = {float(piece[edge]["value"]) for piece in description["intervals"] for edge in ("lo","hi")}
            for radius in sorted(positions):
                if radius>0:
                    axes.plot(radius*np.cos(angles),radius*np.sin(angles),color=color,lw=width,ls=linestyle,zorder=2)
            if any(piece["kind"]=="point" for piece in description["intervals"]):
                axes.scatter([0],[0],marker="o",s=12,facecolor=WHITE,edgecolor=color,linewidth=.9,zorder=4)
            continue
        part = section_data["sections"][layer][plane]
        if part["axis"]!=normal or part["offset"]!=0:
            raise ValueError("print cut does not match admitted zero-offset plane")
        geometry = np.asarray(part["segments"])
        if len(geometry):
            if np.max(np.abs(geometry[:,:,normal]))>1e-7:
                raise ValueError("exported section is outside its claimed plane")
            partial = "partial" in description.get("mesh_status","")
            axes.add_collection(LineCollection(geometry[:,:,(u,v)],colors=color,
                                linewidths=width,linestyles="dashed" if partial else "solid",
                                alpha=.8 if partial else 1,zorder=3))
        if part["points"]:
            values=np.array(part["points"])[:,(u,v)]
            axes.scatter(*values.T,s=12,facecolor=WHITE,edgecolor=color,zorder=4,linewidth=.8)
    witnesses = []
    candidate = proof.get("witness")
    if candidate and candidate["full"] == "YES":
        witnesses.append(candidate["exact_tip"])
    witnesses.extend(item["witness"]["physical"]["p"] for item in proof.get("sheets",[])
                     if item.get("witness") and item["witness"]["full"]["grade"] == "YES")
    exact_points = np.array([(float(tip[u]),float(tip[v])) for vals in witnesses
                             if (tip:=tuple(map(Fraction,vals)))[normal] == 0])
    if len(exact_points):
        axes.scatter(*exact_points.T,s=12,facecolor=TEAL,edgecolor=WHITE,linewidth=.55,zorder=5)
    return axes


def pose_panels(fig, x,y,w,h, image, links, limit, title_size=9):
    arm = fig.add_axes((x,y,w*.48,h),zorder=1)
    arm.imshow(image,interpolation="antialiased")
    arm.axis("off")
    arm.set_title("Hypothetical arm",fontsize=title_size,color=INK,pad=2)
    fk = fig.add_axes((x+w*.51,y,w*.47,h),zorder=1)
    fk.set(xlim=(-.26,limit+.14),ylim=(-.25,limit+.14),aspect="equal")
    fk.axis("off")
    fk.set_title("FK linkage",fontsize=title_size,color=INK,pad=2)
    fk.axhline(0,.07,.93,color=BORDER,lw=.7,zorder=0)
    for index,color in enumerate((NAVY,TEAL,"#a95f29")):
        fk.plot(links[index:index+2,0],links[index:index+2,2],color=color,lw=3,
                solid_capstyle="round",zorder=3)
    fk.plot(links[:3,0],links[:3,2],"o",color=NAVY,mfc=WHITE,mew=1.05,ms=4,zorder=4)
    fk.plot(links[3,0],links[3,2],"o",color="#a95f29",ms=3.3,zorder=4)


def short_layer(desc):
    if desc["geometry"]=="empty":
        return "Proved empty"
    if desc["geometry"]=="radial":
        types = set(desc["dimensions"])
        if types=={"point","sphere"}:
            return "Exact point + sphere"
        if types=={"sphere"}:
            return "Exact sphere"
        if types=={"point"}:
            return "Exact point"
        return "Exact radial set"
    mark = desc.get("mesh_status","")
    if desc["geometry"]=="unknown":
        return "Contour unavailable"
    if "partial" in mark:
        return "Partial contour"
    if desc["region_status"]=="OPEN":
        return "Undecided"
    if "continuous analytic" in desc["proof_scope"]:
        return "Analytic set · sampled cut"
    return "Verified centers · sampled cut"


def stop_label(domain):
    bands = domain if isinstance(domain[0],list) else [domain]
    if len(bands)==1 and bands[0][0]==-bands[0][1]:
        return f"±{bands[0][1]}°"
    return " ∪ ".join(f"[{lo}°, {hi}°]" for lo,hi in bands)


def approx_witness(record):
    candidate = record.get("witness")
    if candidate:
        val = tuple(map(Fraction,candidate["exact_tip"]))
        if not any(val[1:]):
            return f"Verified tip  x ≈ {float(val[0]):.4f}"
        return "Verified fixed-tip witness"
    positive = [w["witness"] for w in record.get("sheets",[]) if w.get("witness") and w["sector"]==1]
    negative = [w["witness"] for w in record.get("sheets",[]) if w.get("witness") and w["sector"]==-1]
    if positive and negative:
        p = Fraction(positive[0]["physical"]["p"][0])
        n = Fraction(negative[0]["physical"]["p"][0])
        if p == -n:
            return f"Verified tips  x ≈ ±{float(p):.4f}"
        return "Verified tips on both signed sheets"
    return "Exact radial authority" if record.get("radial") else ""


def legend(fig,x,y,spacing,size):
    for i,layer in enumerate(LAYERS):
        color,ls,width=STYLE[layer]
        xx=x+i*spacing
        fig.add_artist(plt.Line2D((xx,xx+.018),(y,y),transform=fig.transFigure,
                                  color=color,lw=max(width,1.2),ls=ls))
        text(fig,xx+.024,y,f"{layer}  {LAYER_NAMES[layer]}",size)


def header(fig,title,sub,registry):
    fig.patches.append(Rectangle((0,.852),1,.148,transform=fig.transFigure,facecolor=NAVY,zorder=-4))
    text(fig,.04,.933,title,25,WHITE,"bold")
    text(fig,.041,.884,sub,10,"#a3e2d7")
    text(fig,.96,.920,f"02F.5E  /  {registry[:12]}",9,"#a3e2d7",ha="right")


def scale_note(fig,x,y,limit,reference,size=8):
    text(fig,x,y,f"Fixed section scale  ±{limit:g} model units    ·    {reference}",size,SUB)


def overview_page(pdf, regs, names, images, atlas, section_limit, link_limit, index, count):
    fig = plt.figure(figsize=(14,8.5),facecolor=BG)
    header(fig,"Joint-limit workspace classes","URU arm atlas  /  common physical scale", atlas["registry"])
    legend(fig,.041,.816,.198,9)
    text(fig,.960,.816,"Green dots mark verified tips",8.5,SUB,ha="right")
    class_width=.227
    for i,arm in enumerate(names):
        y=.447 if i==0 else .082
        h=.322
        panel(fig,.043,y,.176,h)
        base=regs[(arm,"wide")]
        abc=" / ".join(f"{float(Fraction(a)):g}" for a in base[0]["physical"]["abc"])
        text(fig,.052,y+.276,f"Arm {arm}",17,INK,"bold")
        text(fig,.052,y+.231,f"a / b / c   {abc}",9,SUB)
        pose_panels(fig,.049,y+.077,.165,.121,images[arm],base[3],link_limit,7)
        text(fig,.052,y+.045,"Common legal reference pose",7.4,SUB)
        if set(base[0]["layers"]["F0"]["dimensions"])=={"point","sphere"}:
            text(fig,.052,y+.020,"Ideal pointing has a point and sphere",6.8,TEAL)
        for j,variant in enumerate(CLASSES):
            x=.230+j*.244
            data,section,proof,_=regs[(arm,variant)]
            panel(fig,x,y,class_width,h)
            text(fig,x+.012,y+.277,CLASSES[variant],14,INK,"bold")
            badge(fig,x+.165,y+.277,data["existence"],7.4)
            text(fig,x+.012,y+.240,f"Shoulder  {stop_label(data['physical']['stops_deg'][1])}",8,SUB)
            message=approx_witness(proof)
            if message:
                text(fig,x+.214,y+.240,message,7,SUB,ha="right")
            for k,plane in enumerate(("XY","XZ")):
                section_ax(fig,(x+.017+k*.104,y+.074,.091,.147),section,data,proof,plane,section_limit,7.4)
            text(fig,x+.012,y+.047,f"RL   {short_layer(data['layers']['RL'])}",7.3,SUB)
            text(fig,x+.012,y+.019,f"FL   {short_layer(data['layers']['FL'])}",7.3,
                 ALERT if "Partial" in short_layer(data["layers"]["FL"]) else SUB)
    scale_note(fig,.044,.041,section_limit,"Badges report full-pointing existence. Dashed slate or teal cuts are partial.")
    text(fig,.955,.041,f"{index} / {count}",8,SUB,ha="right")
    pdf.savefig(fig)
    plt.close(fig)


def case_png(path, record, atlas, image, section_limit, link_limit):
    data,section,proof,links = record
    arm,variant = data["arm"],data["profile"]
    fig = plt.figure(figsize=(13.2,8.4),facecolor=BG)
    header(fig,f"Arm {arm}  /  {CLASSES[variant]}","URU joint-limit workspace classes",atlas["registry"])
    panel(fig,.046,.565,.300,.248)
    pose_panels(fig,.054,.610,.281,.165,image,links,link_limit,10)
    text(fig,.057,.585,"Common legal reference pose",9,SUB)
    panel(fig,.365,.565,.584,.248)
    text(fig,.378,.780,"Full pointing at a fixed tip",15,INK,"bold")
    badge(fig,.860,.781,data["existence"],9.5,wide=True)
    message = approx_witness(proof)
    if message:
        text(fig,.379,.735,message,10,TEAL)
    elif data["existence"]=="EMPTY":
        text(fig,.379,.735,"No tip admits all tool directions.",10,SUB)
    else:
        text(fig,.379,.735,"The available evidence leaves existence open.",10,ALERT)
    abc="   /   ".join(f"{float(Fraction(a)):g}" for a in data["physical"]["abc"])
    text(fig,.379,.686,f"Ordered lengths  a / b / c   {abc}",10.5,INK,"bold")
    for j,stop in enumerate(data["physical"]["stops_deg"]):
        col=j%3
        x=.379+col*.182
        y=.638-(j//3)*.043
        text(fig,x,y,f"J{j+1}  {stop_label(stop)}",8.55,SUB)
    legend(fig,.052,.525,.215,9.0)
    for i,plane in enumerate(PLANES):
        section_ax(fig,(.080+i*.305,.168,.235,.312),section,data,proof,plane,section_limit,10)
    for j,layer in enumerate(LAYERS):
        x=.045+.227*j
        desc=data["layers"][layer]
        panel(fig,x,.058,.218,.067)
        text(fig,x+.010,.106,f"{layer}  {LAYER_NAMES[layer]}",8.9,INK,"bold")
        label=short_layer(desc)
        text(fig,x+.010,.079,label,8,ALERT if "Partial" in label or "Undecided" in label else SUB)
    scale_note(fig,.047,.027,section_limit,"Green dots mark verified tips. Dashed slate or teal cuts are partial.")
    fig.savefig(path,dpi=135,metadata={"Title":f"URU {arm} {CLASSES[variant]}",
                                      "Description":f"Atlas physical registry {atlas['registry']}"})
    plt.close(fig)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--atlas",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--pilot",action="store_true")
    args=parser.parse_args()
    plt.rcParams.update({"font.family":"DejaVu Sans","pdf.fonttype":42,"svg.fonttype":"none",
                         "axes.unicode_minus":False})
    atlas,roster,arms,assets,source_hashes,error,section_limit,link_limit=load(args.atlas,args.pilot)
    args.out.mkdir()
    cards=args.out/"cases"
    cards.mkdir()
    pages=[arms[i:i+2] for i in range(0,len(arms),2)]
    pdf_path=args.out/"URU_02F5E_Comparison_Plates.pdf"
    with PdfPages(pdf_path,metadata={"Title":"URU Work 02F.5E — Joint-limit workspace classes",
                    "CreationDate":None,"ModDate":None}) as pdf:
        for index,names in enumerate(pages,1):
            overview_page(pdf,roster,names,assets,atlas,section_limit,link_limit,index,len(pages))
    for (arm,variant),record in roster.items():
        case_png(cards/f"{record[0]['case']}.png",record,atlas,assets[arm],section_limit,link_limit)
    output_files = sorted(p for p in args.out.rglob("*") if p.is_file())
    manifest={"schema":"uru.02f5e.print-plates.v1","registry":atlas["registry"],
              "source_files":source_hashes,"arm_order":arms,"pages":pages,"pilot":args.pilot,
              "case_count":len(roster),"layers":list(LAYERS),"print_sections":list(PLANES),
              "max_reference_fk_error_units":error,"section_scale":section_limit,"linkage_scale":link_limit,
              "files":{p.relative_to(args.out).as_posix():file_hash(p) for p in output_files}}
    (args.out/"print-manifest.json").write_text(json.dumps(manifest,sort_keys=True,indent=2)+"\n")
    print(f"Rendered {len(pages)} comparison pages and {len(roster)} case tiles from {atlas['registry']}.")


if __name__=="__main__":
    main()
