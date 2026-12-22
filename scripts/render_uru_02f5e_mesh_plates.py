#!/usr/bin/env python3
"""Print two mesh-based views of the sealed 30-case URU limit study."""

from argparse import ArgumentParser
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from html import escape
import json
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import PolyCollection
from matplotlib.colors import to_rgb
import numpy as np

from check_uru_02f5e_gallery_geometry import read_obj
from render_uru_02f5e_plates import (
    ALERT, BG, BORDER, CLASSES, COOL, INK, LAYERS, LAYER_NAMES, SUB, TEAL, WHITE,
    approx_witness, badge, checked_path, file_hash, header, load, panel, pose_panels, text,
)


JOINTS = ("Base yaw", "Shoulder pitch", "Elbow pitch", "Wrist swivel", "Wrist bend", "Tool roll")
AXES = "ZYYZYX"
COLORS = {"R0":"#6a879e", "F0":"#4b9b90", "RL":"#52738c", "FL":"#138578"}
UNION = "∪"


def camera():
    azimuth, elevation = np.deg2rad((36, 25))
    right = (np.cos(azimuth), -np.sin(azimuth), 0)
    up = (np.sin(azimuth)*np.sin(elevation), np.cos(azimuth)*np.sin(elevation), np.cos(elevation))
    return np.array((right, up, np.cross(right, up)))


VIEW = camera()


@dataclass(frozen=True)
class SurfaceView:
    faces: np.ndarray
    colors: np.ndarray
    points: np.ndarray
    cutaway: bool
    sheets: tuple = ()


def compact(domain):
    bands = domain if isinstance(domain[0], list) else [domain]
    if len(bands) == 1:
        lo, hi = map(Fraction, bands[0])
        if lo == -hi:
            return f"±{hi}°"
    return f" {UNION} ".join(f"[{lo}°, {hi}°]" for lo, hi in bands)


def limit_cells(domain):
    if isinstance(domain[0], list) and len(domain) > 1:
        return f" {UNION}\n".join(f"[{lo}°, {hi}°]" for lo, hi in domain)
    return compact(domain)


def clip_polygon(polygon, coordinate, polarity):
    result = []
    for p, q in zip(polygon, np.roll(polygon, -1, axis=0), strict=True):
        a, b = polarity*p[coordinate], polarity*q[coordinate]
        if a >= 0:
            result.append(p)
        if (a >= 0) != (b >= 0):
            point = p + a/(a-b)*(q-p)
            point[coordinate] = 0
            result.append(point)
    return np.asarray(result)


def cut_triangles(projected):
    """Remove the front-right quadrant by clipping the source triangles in camera coordinates."""
    faces = []
    owners = []
    x, depth = projected[..., 0], projected[..., 2]
    keep = (x.max(axis=1) <= 0) | (depth.max(axis=1) <= 0)
    outside = (x.min(axis=1) >= 0) & (depth.min(axis=1) >= 0) & ~keep
    for index in np.flatnonzero(~keep & ~outside):
        source = projected[index]
        back = clip_polygon(source, 2, -1)
        front = clip_polygon(source, 2, 1)
        left_front = clip_polygon(front, 0, -1) if len(front) else front
        for poly in (back, left_front):
            for i in range(1, len(poly)-1):
                faces.append((poly[0], poly[i], poly[i+1]))
                owners.append(index)
    pieces = np.asarray(faces).reshape(-1, 3, 3)
    return np.concatenate((projected[keep], pieces)), np.r_[np.flatnonzero(keep), np.asarray(owners, dtype=int)]


def surface(group, info, layer, signed_detail=False):
    projected = group.vertices @ VIEW.T
    points = group.points @ VIEW.T
    faces = projected[group.faces]
    if not len(faces):
        return SurfaceView(np.empty((0, 3, 2)), np.empty((0, 3)), points, False)
    cutaway = info["geometry"] == "radial" and len(info["topology"]["components"]) > 1
    base = np.asarray(to_rgb(COLORS[layer]))
    normal = np.cross(faces[:, 1]-faces[:, 0], faces[:, 2]-faces[:, 0])
    norm = np.linalg.norm(normal, axis=1)
    normal = np.divide(normal, norm[:, None], out=np.zeros_like(normal), where=norm[:, None] > 0)
    light = np.asarray((-.36, .56, .74))
    lambert = np.abs(normal @ light)
    # A continuous shade gives small facets contrast while preserving the layer's palette.
    rgb = base[None, :] * (.70 + .30*lambert[:, None]) + .20*lambert[:, None]
    if info["volume_status"] == "withheld":
        rgb = .80*rgb + .20*np.array(to_rgb(WHITE))
    if cutaway:
        faces, owners = cut_triangles(faces)
        rgb = rgb[owners]
    order = np.argsort(faces[..., 2].mean(axis=1), kind="stable")
    shades=np.clip(rgb[order],0,1)
    polygons=faces[order, :, :2]
    sheets=()
    if signed_detail:
        signs=group.vertices[group.faces][:,:,0]
        parts=[np.flatnonzero(np.all(sign*signs[order]>0,axis=1)) for sign in (-1,1)]
        if all(len(part) for part in parts):
            sheets=tuple((polygons[part],shades[part]) for part in parts)
    return SurfaceView(polygons, shades, points, cutaway, sheets)


def admit(root, manifest, row):
    files = manifest["files"]
    path = checked_path(root, files, row["geometry"])
    material = path.with_suffix(".mtl")
    names = (row["geometry"], material.relative_to(root).as_posix())
    checked_path(root, files, names[1])
    groups = read_obj(path)
    history = {}
    rendered = {}
    for layer, group in groups.items():
        info = row["layers"][layer]
        actual = len(group.vertices), len(group.faces), len(group.points)
        wanted = tuple(info["topology"][k] for k in ("vertices", "triangles", "points"))
        support = np.concatenate((group.vertices, group.points))
        bounds = [support.min(axis=0).tolist(), support.max(axis=0).tolist()] if len(support) else None
        if actual != wanted or bounds != info["bounds"] or (info["geometry"] == "empty" and any(actual)):
            raise ValueError(f"{row['case']} {layer}: source primitives differ from the admitted layer")
        view = surface(group, info, layer, signed_detail=row["profile"]=="narrow" and layer=="FL")
        rendered[layer] = view
        history[layer] = {"vertices":actual[0], "triangles":actual[1], "points":actual[2],
                          "geometry":info["geometry"], "volume_status":info["volume_status"],
                          "rendered_triangles":len(view.faces), "display_cutaway":view.cutaway,
                          "signed_inset_triangles":[len(faces) for faces, _ in view.sheets]}
    return rendered, history, {name:files[name] for name in names}


def label(info, view):
    if info["geometry"] == "empty":
        return "Proved empty"
    if info["geometry"] == "unknown":
        return "Contour unavailable"
    if info["geometry"] == "radial":
        dims = set(info["dimensions"])
        if dims == {"point", "sphere"}:
            return "Exact point and sphere"
        if dims == {"point"}:
            return "Isolated point"
        if dims == {"sphere"}:
            return "Zero-volume sphere"
        return "Exact radial set · display cutaway" if view.cutaway else "Exact radial set"
    if info["volume_status"] == "withheld":
        return "Partial reconstruction · volume withheld"
    return "Qualified sampled contour"


def legend_class(info):
    return ALERT if info["geometry"] == "unknown" or info["volume_status"] == "withheld" else SUB


def mesh_panel(fig, box, layer, info, view, span):
    x, y, w, h = box
    text(fig, x+.013, y+h-.026, LAYER_NAMES[layer], 12, INK, "bold")
    text(fig, x+.013, y+.022, label(info, view), 8, legend_class(info))
    ax = fig.add_axes((x+.016, y+.045, w-.032, h-.081))
    ax.set(xlim=(-span, span), ylim=(-span,span), aspect="equal")
    ax.axis("off")
    if len(view.faces):
        ax.add_collection(PolyCollection(view.faces, facecolors=view.colors, edgecolors="none",
                                         antialiased=False, rasterized=True))
    if len(view.points):
        ax.scatter(view.points[:, 0], view.points[:, 1], s=18, marker="D", linewidth=.9,
                   facecolors=WHITE, edgecolors=INK, zorder=3)
    if not (len(view.faces) or len(view.points)):
        note = "∅" if info["geometry"] == "empty" else "No admitted surface"
        ax.text(0, 0, note, ha="center", va="center", fontsize=21 if note == "∅" else 9, color=SUB)
    else:
        # The bar uses the same projected model coordinates as the mesh.
        low = -span+.16
        ax.plot((low, low+1), (-span+.15, -span+.15), color=SUB, lw=.85, solid_capstyle="butt")
        ax.text(low+.5, -span+.27, "1 unit", color=SUB, fontsize=6.5, ha="center")


def rule(fig, x0, x1, y):
    fig.add_artist(plt.Line2D((x0,x1), (y,y), transform=fig.transFigure, linewidth=.7, color=BORDER))


def signed_insets(fig, view, box):
    x,y,w,h=box
    limits=[]
    for faces,_ in view.sheets:
        low,high=faces.min(axis=(0,1)),faces.max(axis=(0,1))
        limits.append(((low+high)/2,float(np.max(high-low))))
    extent=max(size for _,size in limits)*.57
    for index, ((faces,colors),(center,_)) in enumerate(zip(view.sheets,limits,strict=True)):
        at_y=y+.090
        at_x=x+.014 if index==0 else x+w-.104
        panel(fig,at_x,at_y,.090,.155,color=BG)
        text(fig,at_x+.045,at_y+.140,("−X","+X")[index],7.2,INK,"bold",ha="center")
        axes=fig.add_axes((at_x+.007,at_y+.013,.076,.114),zorder=3)
        lower,upper=center-extent,center+extent
        axes.set(xlim=(lower[0],upper[0]),ylim=(lower[1],upper[1]),aspect="equal")
        axes.axis("off")
        axes.add_collection(PolyCollection(faces, facecolors=colors, edgecolors="none",
                                          antialiased=False, rasterized=True))
    # Two insets have the same zoom. Report their visible model width explicitly.
    text(fig,x+w-.015,y+.054,f"Enlarged signed views · {extent*2:.3g} units across",6.7,SUB,ha="right")


def detail_limits(fig, row):
    x = .058
    text(fig, x, .453, "All joint limits", 13, INK, "bold")
    text(fig, x, .423, "Closed intervals in degrees", 8.5, SUB)
    for i, (name, axis, domain) in enumerate(zip(JOINTS, AXES, row["physical"]["stops_deg"], strict=True)):
        y = .380-.044*i
        text(fig, x, y, f"J{i+1}  {name}", 8.6, INK, "bold")
        text(fig, .267, y, limit_cells(domain), 8.2, SUB, ha="right", linespacing=1)
        rule(fig, .057, .269, y-.023)
    text(fig, x, .096, "Axes, in joint order  " + " · ".join(AXES), 8, SUB)
    text(fig, x, .074, "Pointing criterion leaves tool roll free.", 7.8, SUB)


def detail(pdf, atlas, row, proof, links, thumb, views, span, link_limit, number, total):
    fig = plt.figure(figsize=(13.2, 8.4), facecolor=BG)
    header(fig, f"Arm {row['arm']}  /  {CLASSES[row['profile']]}",
           "Actual workspace meshes · orthographic shoulder frame", atlas["registry"])
    left, width, height = .044, .376, .351
    panel(fig, left, .055, .243, .76)
    panel(fig, .313, .455, width*.82, height)
    panel(fig, .639, .455, width*.82, height)
    panel(fig, .313, .076, width*.82, height)
    panel(fig, .639, .076, width*.82, height)
    text(fig, .058, .781, "Mechanism and limits", 13, INK, "bold")
    lengths = " / ".join(f"{float(Fraction(v)):g}" for v in row["physical"]["abc"])
    text(fig, .058, .751, f"a / b / c    {lengths}", 9, SUB)
    pose_panels(fig, .056, .580, .217, .135, thumb, links, link_limit, 8)
    text(fig, .058, .535, "Full-pointing set", 9.2, INK, "bold")
    badge(fig, .189, .535, row["existence"], 8.3, wide=True)
    note = approx_witness(proof)
    if note:
        text(fig, .058, .497, note, 8.3, TEAL)
    detail_limits(fig, row)
    for tag, x, y in zip(LAYERS, (.313,.639,.313,.639), (.455,.455,.076,.076), strict=True):
        mesh_panel(fig, (x,y,width*.82,height), tag, row["layers"][tag], views[tag], span)
    if views["FL"].sheets:
        signed_insets(fig,views["FL"],(.639,.076,width*.82,height))
    text(fig, .046, .030, "Main meshes share one physical scale. A diamond marks an isolated point. Cutaways are display only.",
         8, SUB)
    text(fig, .948, .030, f"{number} / {total}", 8, SUB, ha="right")
    pdf.savefig(fig, dpi=180)
    plt.close(fig)


def comparative_limits(fig, records):
    x = .053
    text(fig, x, .526, "All joint limits", 13, INK, "bold")
    text(fig, x, .496, "Closed intervals in degrees", 8.5, SUB)
    centers = (.143,.216,.289)
    for center, class_name in zip(centers, CLASSES.values(), strict=True):
        text(fig, center, .453, class_name, 8.3, TEAL, "bold", ha="center")
    for i in range(6):
        y = .413-.048*i
        text(fig, x, y, f"J{i+1} {JOINTS[i]}", 7.4, INK, "bold")
        for center, (row, *_) in zip(centers, records, strict=True):
            s = limit_cells(row["physical"]["stops_deg"][i])
            text(fig, center, y, s, 7.9, SUB, ha="center", linespacing=1)
        rule(fig,.053,.323,y-.024)
    text(fig,x,.107,"J6 is tool roll. Pointing leaves roll free.",8,SUB)
    text(fig,x,.078,"The shoulder control changes only J2.",8,SUB)


def comparison(pdf, atlas, records, renders, thumb, span, link_limit, number, total):
    first = records[0]
    arm = first[0]["arm"]
    fig = plt.figure(figsize=(14.6, 8.5), facecolor=BG)
    header(fig, f"Arm {arm}  /  Joint-limit classes",
           "Wide, Typical and Narrow · actual limited workspace meshes at the same physical scale", atlas["registry"])
    panel(fig, .039, .056, .297, .76)
    text(fig, .053, .780, "Mechanism and limits", 13, INK,"bold")
    lengths = " / ".join(f"{float(Fraction(v)):g}" for v in first[0]["physical"]["abc"])
    text(fig, .053, .748, f"a / b / c    {lengths}", 9, SUB)
    pose_panels(fig, .058, .578, .250, .130, thumb, first[3], link_limit, 8)
    comparative_limits(fig, records)
    for i, (row, _, proof, _) in enumerate(records):
        x = .352 + .203*i
        w = .193
        panel(fig, x, .056, w, .76)
        text(fig, x+.012, .78, CLASSES[row["profile"]], 15, INK, "bold")
        badge(fig, x+.122, .779, row["existence"], 7.5)
        note = approx_witness(proof)
        if note:
            text(fig, x+.012, .746, note, 8, TEAL)
        for layer, y in (("RL", .410), ("FL", .075)):
            mesh_panel(fig, (x,y,w,.302), layer, row["layers"][layer], renders[row["case"]][layer], span)
        rule(fig,x+.012,x+w-.012,.406)
    text(fig, .042, .029, "Badges describe full-pointing existence. Ideal layers appear in the 30-example set.", 8, SUB)
    text(fig, .949, .029, f"{number} / {total}", 8, SUB, ha="right")
    pdf.savefig(fig, dpi=180)
    plt.close(fig)


def write_index(out, arms, rows, examples, pairs):
    names={profile:name for profile,name in CLASSES.items()}
    by_arm={}
    for page,(row,*_) in enumerate(rows,1):
        by_arm.setdefault(row["arm"],[]).append(
            f'<a href="{examples.name}#page={page}">{escape(names[row["profile"]])}</a>')
    links="".join(f'<tr><th scope="row">Arm {arm}</th><td><a href="{pairs.name}#page={page}">Compare classes</a></td>'
                  f'<td>{" · ".join(by_arm[arm])}</td></tr>' for page,arm in enumerate(arms,1))
    html=f"""<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>URU 02F.5E Mesh Plates</title>
<style>
:root{{font:16px system-ui;color:#152c3c;background:#f7f8f5}}
main{{max-width:880px;margin:auto;padding:2rem 1.15rem}}h1{{font-size:clamp(2.1rem,7vw,3.4rem);margin:0}}
nav{{display:flex;flex-wrap:wrap;gap:.6rem;margin:1.4rem 0}}a{{color:#00695d}}nav a{{padding:.65rem .85rem;background:white;border:1px solid #b7cbcd;border-radius:.35rem}}
table{{width:100%;border-collapse:collapse;text-align:left}}th,td{{padding:.67rem .35rem;border-bottom:1px solid #d6e2e5}}
</style><main>
<p>Back to Grashof · URU 02F.5E</p><h1>Workspace mesh plates</h1>
<p>Wide, Typical and Narrow. Each printed left pane shows the arm, linkage, and every joint limit.</p>
<nav><a href="{examples.name}">{len(rows)} mesh examples</a><a href="{pairs.name}">{len(arms)} arm comparisons</a>
<a href="manifest.json">Mesh and print manifest</a></nav>
<table><thead><tr><th scope="col">Arm</th><th scope="col">Comparison</th><th scope="col">Detail pages</th></tr></thead>
<tbody>{links}</tbody></table></main></html>
"""
    (out/"index.html").write_text(html)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", type=Path, required=True, help="Path to the sealed atlas.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--arm", action="append", help="Restrict a proof run to selected two-digit arms")
    args = parser.parse_args()
    plt.rcParams.update({"font.family":"DejaVu Sans", "pdf.fonttype":42, "axes.unicode_minus":False})
    root = args.atlas.parent
    atlas, roster, arms, thumbs, hashes, error, limit, link_limit = load(args.atlas, False)
    if args.arm:
        if set(args.arm) - set(arms):
            parser.error("unknown arm")
        arms = list(dict.fromkeys(args.arm))
    rows = [roster[arm, profile] for arm in arms for profile in CLASSES]
    manifest = json.loads((root/"manifest.json").read_text())
    surfaces, inventory = {}, {}
    for row, *_ in rows:
        record, counts, sources = admit(root, manifest, row)
        surfaces[row["case"]] = record
        inventory[row["case"]] = {"stops_deg":row["physical"]["stops_deg"], "axes":row["physical"]["axes"],
                                  "worksheet":row["geometry"], "existence":row["existence"], "layers":counts}
        hashes.update(sources)
    args.out.mkdir()
    opts = {"CreationDate":None, "ModDate":None}
    span = limit+.35
    examples = args.out/"URU_02F5E_30_Mesh_Examples.pdf"
    with PdfPages(examples, metadata={**opts, "Title":"URU 02F.5E · 30 mesh examples"}) as book:
        for index, (row, _, proof, links) in enumerate(rows, 1):
            detail(book,atlas,row,proof,links,thumbs[row["arm"]],surfaces[row["case"]],span,link_limit,index,len(rows))
    pairs = args.out/"URU_02F5E_Mesh_Comparison.pdf"
    with PdfPages(pairs, metadata={**opts, "Title":"URU 02F.5E · Mesh comparison"}) as book:
        for index, arm in enumerate(arms, 1):
            records = [roster[arm, profile] for profile in CLASSES]
            comparison(book,atlas,records,surfaces,thumbs[arm],span,link_limit,index,len(arms))
    write_index(args.out,arms,rows,examples,pairs)
    record = {"schema":"uru.02f5e.mesh-plates.v1", "atlas_sha256":manifest["atlas"],
              "source_files":hashes,"camera":{"azimuth_deg":36,"elevation_deg":25,"half_extent":span},
              "max_fk_error_units":error,"case_count":len(rows),"comparison_pages":len(arms),
              "layer_geometries":Counter(info["geometry"] for row in inventory.values() for info in row["layers"].values()),
              "cases":inventory,"files":{path.name:file_hash(path) for path in (examples,pairs,args.out/"index.html")}}
    (args.out/"manifest.json").write_text(json.dumps(record, sort_keys=True, indent=2)+"\n")
    print(f"Rendered {len(rows)} mesh examples and {len(arms)} arm comparisons.")


if __name__ == "__main__":
    main()
