#!/usr/bin/env python3
"""Draw proof-backed URU reference sections and discrete ordered-link profile grades."""
from __future__ import annotations

import argparse
import gzip
import html
import json
from collections import Counter, defaultdict
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
import numpy as np

from grashof_workspace.pointing_families.uru_02f.request import digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.directions import heading, verify_heading
from grashof_workspace.pointing_families.uru_02f4.grid import ideal_flags
from grashof_workspace.pointing_families.uru_02f5 import spatial
from grashof_workspace.pointing_families.uru_02f5.bounds import constants
from grashof_workspace.pointing_families.uru_02f5.domain import prepare
from grashof_workspace.pointing_families.uru_02f5.verify import verify, verify_profile
from serve_uru_02f5 import OrderedPointwise


GUIDE = ("B01","A01","A04","A05","A06","A02","A03")
COLORS = {"YES":"#16795d","NO":"#b44b35","OPEN":"#616b7b","NONEMPTY":"#16795d","EMPTY":"#b44b35"}
FREE = "#4499bd"
PAPER = "#f8fafd"
INK = "#182b40"
MUTED = "#566981"


def load(path):
    return json.loads(path.read_bytes())


def request(row, target=None, *, free=False):
    data = {key:deepcopy(row[key]) for key in ("abc","stops")}
    data["p"] = list(row["p"] if target is None else target)
    if free:
        for joint in (1,3,4):
            data["stops"][joint] = None
    return data


def section_point(raw, engine):
    q = physical_input(raw)
    result,_ = engine.point(raw,False)
    point = reopen_point(raw,result,binary64=False)
    free = request(raw,free=True)
    q_free = physical_input(free)
    proof = spatial.evaluate(q_free)
    if not verify(q_free,proof) or point["request_id"]!=q.identity:
        raise ValueError("guided section proof did not reopen")
    position = point["position_evidence"]
    sphere = point["effective_full"]
    summary = {"p":raw["p"],"finite_physical_id":q.identity,"free_physical_id":q_free.identity,
               "finite_full":sphere["strict_status"],"finite_method":sphere["method"],
               "finite_receipt":sphere["sha256"],"free_full":proof["status"],"free_receipt":proof["sha256"],
               "position":position,"ideal":ideal_flags(q.query.exact_lengths,q.query.exact_target)}
    if summary["finite_full"]=="YES" and summary["free_full"]=="NO":
        raise ValueError("finite sphere contradicts the matched free reference")
    return summary, {"finite_request":raw,"finite":point,"free_request":free,"free":proof}


def guide_data(pins):
    engine = OrderedPointwise()
    table, bank = [], {}
    for name in GUIDE:
        pin = pins[name]
        raw = request(pin)
        main, proof = section_point(raw,engine)
        rays = [heading(physical_input(raw),ray) for ray in pin["rays"]]
        if not all(verify_heading(physical_input(raw),r,h) for r,h in zip(pin["rays"],rays,strict=True)):
            raise ValueError(f"guided ray did not reopen for {name}")
        selected = [{"ray":r,"grade":h["strict_status"],"has_pose":h["witness"] is not None,
                     "receipt":digest(h)} for r,h in zip(pin["rays"],rays,strict=True)]
        signed = tuple(map(Fraction,raw["p"]))
        probes, packets = [], []
        for axis in (1,2):
            for delta in (Fraction(-1,20),Fraction(1,20)):
                target = list(signed)
                target[axis] += delta
                variant = request(raw,[str(v) for v in target])
                summary, receipt = section_point(variant,engine)
                probes.append(summary)
                packets.append(receipt)
        if name=="B01" and ([x["grade"] for x in selected]!=["YES"]*6+["NO"]
                            or not all(x["has_pose"] for x in selected[:6])):
            raise AssertionError("guided B01 no longer exhibits six realized axes and one excluded oblique ray")
        freeq=physical_input(request(raw,free=True))
        finiteq=physical_input(raw)
        domain, scale = prepare(freeq)
        free_profile = spatial.profile_theorem(freeq)
        finite_profile = spatial.profile_theorem(finiteq)
        if not (verify_profile(freeq,free_profile) and verify_profile(finiteq,finite_profile)):
            raise AssertionError(f"guided profile did not reopen for {name}")
        m,M,sine,cosine = constants(domain).lower_radius,constants(domain).upper_radius,constants(domain).sine,constants(domain).cosine
        c = Fraction(raw["abc"][2])
        record={"id":name,"abc":raw["abc"],"stops":raw["stops"],"pin":main,"off_axis":probes,"rays":selected,
                "free_profile":free_profile,"finite_profile":finite_profile,
                "free_geometry":{"shell_inner_directed":[str(m.lo*scale+c),str(m.hi*scale+c)],
                                 "shell_outer_directed":[str(M.lo*scale-c),str(M.hi*scale-c)],
                                 "yaw_sine_directed":sine.json(),"yaw_cosine_directed":cosine.json()}}
        table.append(record)
        bank[name]={"pin":proof,"local_off_axis_samples":packets,"rays":rays}
    return table,bank


def campaign_data(contracts, summary_path, path):
    profiles=load(contracts/"profiles.json")
    tips=load(contracts/"tips.json")
    summary=load(summary_path)
    if not summary["candidate"]:
        raise ValueError("profile plot requires checked variant summary")
    by_profile={row["id"]:row for row in profiles}
    by_tip={row["id"]:row for row in tips}
    counts=defaultdict(Counter)
    preferred={}
    expected=set()
    for row in summary["rows"]:
        key=(row["profile"],row["condition"])
        tip=by_tip[row["id"]]
        if tip["profile"]!=row["profile"] or row["condition"] not in {"free","finite"}:
            raise ValueError("campaign profile or condition changed")
        q=physical_input(request(by_profile[row["profile"]],tip["p"],free=row["condition"]=="free"))
        identity=(row["id"],row["condition"])
        if identity in expected or q.identity!=row["physical_id"] or row["native"] not in {"YES","NO","OPEN"}:
            raise ValueError("campaign sample identity or grade changed")
        expected.add(identity)
        kind="axial" if not any(Fraction(v) for v in tip["p"][1:]) else "off-axis"
        counts[key][(kind,row["native"])]+=1
        if row["native"]=="YES" and (key not in preferred or kind=="off-axis" and preferred[key][1]=="axial"):
            preferred[key]=(row,kind)
    if len(expected)!=len(tips)*2:
        raise ValueError("campaign did not include both matched conditions for every tip")
    requested={(row["id"],row["condition"]):row for row,_ in preferred.values()}
    witnessed={}
    with gzip.open(path,"rb") as stream:
        for line in stream:
            if not line.strip():
                continue
            packet=json.loads(line)
            sample=packet["request"]
            key=(sample["id"],sample["condition"])
            if key not in requested:
                continue
            if key in witnessed:
                raise ValueError("duplicate campaign witness")
            source=requested[key]
            physical=request(by_profile[source["profile"]],by_tip[source["id"]]["p"],free=source["condition"]=="free")
            if physical!=sample["request"]:
                raise ValueError("campaign witness moved to another exact target")
            point=reopen_point(physical,packet["point"],binary64=False)
            proof=point["effective_full"]
            if point["request_id"]!=source["physical_id"] or proof["strict_status"]!="YES" or proof["sha256"]!=source["native_proof"]:
                raise ValueError("campaign witness did not reopen")
            witnessed[key]={"id":source["id"],"p":physical["p"],"receipt":proof["sha256"],"physical_id":point["request_id"]}
    if requested.keys()!=witnessed.keys():
        raise ValueError("campaign is missing a requested profile witness")
    table=[]
    for row in profiles:
        a,b,c=map(Fraction,row["abc"])
        profile={"id":row["id"],"share":str(a/(a+b)),"finger":str(c),"abc":row["abc"],
                 "band":row["stops"][2][1],"yaw":row["stops"][0][1],"outcomes":{}}
        for condition in ("finite","free"):
            key=(row["id"],condition)
            q=physical_input(request(row,["0","0","0"],free=condition=="free"))
            certificate=spatial.profile_theorem(q)
            if not verify_profile(q,certificate):
                raise ValueError("profile certificate did not reopen")
            decision=certificate["status"]
            witness=preferred.get(key)
            proof=None if witness is None else witnessed[(witness[0]["id"],witness[0]["condition"])]
            if decision=="EMPTY" and proof:
                raise ValueError("campaign witness contradicts a global emptiness proof")
            by_kind={kind:{grade:counts[key][kind,grade] for grade in ("YES","NO","OPEN")}
                     for kind in ("axial","off-axis")}
            if sum(by_kind["axial"].values())!=2 or sum(by_kind["off-axis"].values())!=4:
                raise ValueError("profile lost its two axial or four off-axis samples")
            outcome="NONEMPTY" if proof else decision
            authority="profile theorem" if decision!="OPEN" else "checked tip witness" if proof else "unresolved"
            profile["outcomes"][condition]={"status":outcome,"authority":authority,"theorem":certificate,
                                             "witness":proof,"samples":by_kind}
        table.append(profile)
    return table


def constrained_extent(x, region, axis, finger):
    inner=float(Fraction(region["shell_inner_directed"][1]))
    outer=float(Fraction(region["shell_outer_directed"][0]))
    sine=float(Fraction(region["yaw_sine_directed"][0]))
    cosine=float(Fraction(region["yaw_cosine_directed"][1]))
    d=np.abs(x)
    ceiling=np.sqrt(np.maximum(0,outer*outer-x*x))
    floor=np.sqrt(np.maximum(0,inner*inner-x*x))
    if axis=="XY":
        ceiling=np.minimum(ceiling,(d*sine-finger)/cosine)
    admitted=(d<=outer)&(d*sine>=finger)&(floor<=ceiling)
    return floor,ceiling,admitted


def draw_sections(rows, path):
    plt.rcParams.update({"font.size":9,"text.color":INK,"axes.labelcolor":INK,
                         "axes.edgecolor":"#b8c6d5","xtick.color":MUTED,"ytick.color":MUTED})
    fig,axes=plt.subplots(len(rows),2,figsize=(12,17),sharex=True,sharey=True,layout="constrained",facecolor=PAPER)
    names=("XY","XZ")
    x=np.linspace(-1.24,1.24,2201)
    for i,row in enumerate(rows):
        a,b,c=map(Fraction,row["abc"])
        reference=row["pin"]
        for column,(name,ax) in enumerate(zip(names,axes[i],strict=True)):
            ax.set_facecolor("white")
            ax.set_aspect("equal")
            ax.grid(color="#e9eff5",zorder=0)
            ax.axhline(0,color="#c7d4e0",lw=.65)
            ax.axvline(0,color="#c7d4e0",lw=.65)
            high,floor=a+b-c,abs(a-b)+c
            radii={high}
            if 0<floor<high:
                radii.add(floor)
            if c>abs(a-b):
                radii.add(min(high,c-abs(a-b)))
            theta=np.linspace(0,2*np.pi,720)
            for radius in radii:
                radius=float(radius)
                ax.plot(radius*np.cos(theta),radius*np.sin(theta),ls="--",lw=.8,color="#a4aebc",zorder=1)
            low,upper,relevant=constrained_extent(x,row["free_geometry"],name,float(c))
            ax.fill_between(x,low,upper,where=relevant,color=FREE,alpha=.25,lw=0,zorder=2)
            ax.fill_between(x,-upper,-low,where=relevant,color=FREE,alpha=.25,lw=0,zorder=2)
            if row["finite_profile"]["status"]=="NONEMPTY" and row["finite_profile"]["complete_domain"]:
                ax.fill_between(x,low,upper,where=relevant,color=COLORS["YES"],alpha=.24,lw=0,zorder=3)
                ax.fill_between(x,-upper,-low,where=relevant,color=COLORS["YES"],alpha=.24,lw=0,zorder=3)
            for sample in row["off_axis"]:
                values=tuple(map(Fraction,sample["p"]))
                if values[2-column] != 0:
                    continue
                ax.scatter(float(values[0]),float(values[1+column]),s=34,marker="o",facecolor="white",
                           edgecolor=COLORS[sample["finite_full"]],lw=1.2,zorder=4)
            px,py,pz=map(lambda v:float(Fraction(v)),reference["p"])
            ax.scatter(px,(py,pz)[column],s=179,marker="*",facecolor=COLORS[reference["finite_full"]],
                       edgecolor="white",zorder=5)
            ax.set(xlim=(-1.24,1.24),ylim=(-.56,.56),ylabel=f"{name[-1].lower()} · length units")
            if i==len(rows)-1:
                ax.set_xlabel("x · length units")
            ax.set_title(f"{row['id']}  /  {name}     finite {reference['finite_full']} · free {reference['free_full']}",
                         loc="left",fontweight="bold",fontsize=10)
    handles=[Patch(color=FREE,alpha=.25,label="Matched free-axes full sphere"),
             Line2D([],[],ls="--",color="#a4aebc",label="Ideal full-sphere boundary"),
             Line2D([],[],marker="*",markersize=11,color=INK,lw=0,label="Exact guided tip"),
             Line2D([],[],marker="o",mfc="white",color=INK,lw=0,label="Checked local sample")]
    handles.extend(Line2D([],[],marker="o",color=v,lw=0,label=k) for k,v in COLORS.items() if k in {"YES","NO","OPEN"})
    fig.legend(handles=handles,loc="outside upper center",ncols=4,frameon=False,fontsize=9)
    fig.savefig(path,dpi=155,facecolor=PAPER)
    plt.close(fig)


def draw_parameters(profiles,path):
    bands=sorted({tuple(row["band"]) for row in profiles})
    yaws=sorted({row["yaw"] for row in profiles})
    x=np.linspace(.02,.98,1001)
    a,b=2*x,2*(1-x)
    fig,axes=plt.subplots(len(bands),len(yaws),figsize=(12,9),sharex=True,sharey=True,layout="constrained",facecolor=PAPER)
    for i,band in enumerate(bands):
        for j,yaw in enumerate(yaws):
            ax=axes[i][j]
            ax.set_facecolor("white")
            alpha=np.deg2rad(yaw)
            M=np.sqrt(a*a+b*b+2*a*b*np.cos(np.deg2rad(band[0])))
            m=np.sqrt(a*a+b*b+2*a*b*np.cos(np.deg2rad(band[1])))
            limit=np.minimum((M-m)/2,M*np.sin(alpha)/(1+np.sin(alpha)))
            ax.plot(x,limit,color=FREE,lw=1.5)
            ax.fill_between(x,0,limit,color=FREE,alpha=.12)
            for row in profiles:
                if tuple(row["band"])!=band or row["yaw"]!=yaw:
                    continue
                share,finger=(float(Fraction(row[key])) for key in ("share","finger"))
                for condition,dx,marker in (("free",-.014,"o"),("finite",.014,"s")):
                    status=row["outcomes"][condition]["status"]
                    color=COLORS[status]
                    ax.scatter(share+dx,finger,marker=marker,s=33,edgecolor=color,lw=1.4,
                               facecolor=color if status!="OPEN" else "white",zorder=3)
            ax.grid(color="#ebf0f6")
            ax.set(xlim=(.04,.96),ylim=(0,.294))
            ax.set_title(f"Elbow {band[0]}–{band[1]}°   /   yaw ±{yaw}°",loc="left",fontsize=10,fontweight="bold")
            if i==len(bands)-1:
                ax.set_xlabel("Ordered share a/(a+b)")
            if j==0:
                ax.set_ylabel("Finger length c")
    handles=[Patch(color=FREE,alpha=.2,label="Free-axis theorem region"),
             Line2D([],[],marker="o",color=INK,lw=0,label="Free profile"),
             Line2D([],[],marker="s",color=INK,lw=0,label="Five-stop profile")]
    handles.extend(Line2D([],[],marker="o",mfc="white" if grade=="OPEN" else color,
                          color=color,lw=0,label=grade) for grade,color in COLORS.items()
                   if grade in {"EMPTY","NONEMPTY","OPEN"})
    fig.legend(handles=handles,loc="outside upper center",ncols=6,frameon=False,fontsize=9)
    fig.savefig(path,dpi=155,facecolor=PAPER)
    plt.close(fig)


def page(report):
    e=html.escape
    pins=[]
    for row in report["guided_sections"]:
        pin=row["pin"]
        position=pin["position"]
        probes=Counter(x["finite_full"] for x in row["off_axis"])
        pins.append(f'<tr><th scope="row">{row["id"]}</th><td>{e(", ".join(pin["p"]))}</td><td>{pin["ideal"]["full"]}</td><td>{pin["free_full"]}</td><td>{pin["finite_full"]}</td><td>{position["status"]} / strict {position["strict_status"]}</td><td>{probes["YES"]} / {probes["NO"]} / {probes["OPEN"]}</td></tr>')
    def samples(out):
        a,z=(out["samples"][name] for name in ("axial","off-axis"))
        return f'{a["YES"]}/2 axial · {z["YES"]}/4 off-axis · {a["OPEN"]+z["OPEN"]} open'
    profile_rows=[]
    for row in report["profiles"]:
        conditions=[]
        for condition in ("free","finite"):
            out=row["outcomes"][condition]
            conditions.append(f'<td><strong class="{out["status"].lower()}">{out["status"]}</strong><br>{out["authority"]}</td><td>{samples(out)}</td>')
        band="–".join(map(str,row["band"]))
        profile_rows.append(f'<tr data-status="{row["outcomes"]["finite"]["status"]}"><th scope="row">{row["id"]}</th><td>{e(row["share"])}</td><td>{e(row["finger"])}</td><td>{band}° / ±{row["yaw"]}°</td>{"".join(conditions)}</tr>')
    finite=Counter(row["outcomes"]["finite"]["status"] for row in report["profiles"])
    free=Counter(row["outcomes"]["free"]["status"] for row in report["profiles"])
    rows="".join(profile_rows)
    pins="".join(pins)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>URU 02F.5 sections and ordered-link profiles</title><style>
:root{{color-scheme:light;--ink:#16283e;--muted:#4b5d74;--line:#dce5ef;--paper:#f6f8fc}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);font:16px/1.55 system-ui,sans-serif;color:var(--ink)}}
header,main{{max-width:1200px;margin:auto;padding:1.75rem clamp(1rem,4vw,3rem)}}h1{{font-size:clamp(2rem,4vw,3.1rem);line-height:1.12;margin:.3rem 0 .75rem}}
h2{{font-size:1.5rem;margin-top:0}}section{{background:white;border:1px solid var(--line);border-radius:12px;padding:1.25rem;margin:0 0 1rem}}
p,figcaption{{max-width:90ch;color:var(--muted)}}figure{{margin:1.35rem 0}}img{{display:block;width:100%;height:auto;border:1px solid var(--line);border-radius:8px}}
figcaption{{font-size:.9rem;margin-top:.5rem}}table{{border-collapse:collapse;width:100%;font-size:.88rem}}td,th{{padding:.55rem;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--ink)}}.table{{overflow:auto}}a{{color:#135778;text-underline-offset:3px}}.nonempty{{color:#16795d}}.empty{{color:#9a3d2e}}.open{{color:#566681}}.counts{{font-size:.96rem;display:flex;gap:.9rem;flex-wrap:wrap;margin:.85rem 0}}.counts span{{border:1px solid var(--line);padding:.25rem .75rem;border-radius:7px}}
label{{display:inline-block;margin:.5rem 0}}select{{color:var(--ink);font:inherit;margin-left:.5rem}}[hidden]{{display:none}}
</style><header><h1>URU full-pointing sections and profiles</h1><p>Matched sections of the seven guided configurations and the 189 ordered-link profile experiment. Each sphere grade requires all directions at one exact tip.</p></header><main>
<section aria-labelledby="sections"><h2 id="sections">Matched XY and XZ sections</h2><p>Every panel uses the same scales. The XY plane has z = 0 and the XZ plane has y = 0. Blue is the proved geometric region with shoulder and wrists free. The dashed boundaries are the unrestricted ideal full-pointing reference. Stars show the checked guide tips. Circles are four local off-axis five-stop samples per guide tip and carry individual grades. Unshaded finite space has no continuous finite classification.</p>
<figure><a href="guided-xy-xz.png"><img src="guided-xy-xz.png" alt="Matched XY and XZ sections, one pair for each of seven exact URU guide tips"></a><figcaption>B01 has six individually checked axis poses and a blocked oblique ray. A01, A04, A05 and A06 share one exact tip. A02 and A03 share the reflected tip.</figcaption></figure>
<div class="table"><table><thead><tr><th>Pin</th><th>Exact tip</th><th>Ideal full</th><th>Free full</th><th>Five-stop full</th><th>Position</th><th>Local sample YES / NO / OPEN</th></tr></thead><tbody>{pins}</tbody></table></div></section>
<section aria-labelledby="profiles"><h2 id="profiles">Ordered link share and finger length</h2><p>Curves give the free-axis existence threshold with a+b = 2. Circles and squares are outcomes for the authored free and five-stop profiles. Their small horizontal offsets distinguish paired markers. A finite NONEMPTY grade comes from a theorem or a checked full-sphere witness. EMPTY requires a global exclusion. OPEN remains visible when neither exists.</p>
<div class="counts"><span>Free · {free["NONEMPTY"]} NONEMPTY · {free["EMPTY"]} EMPTY · {free["OPEN"]} OPEN</span><span>Five stops · {finite["NONEMPTY"]} NONEMPTY · {finite["EMPTY"]} EMPTY · {finite["OPEN"]} OPEN</span></div>
<figure><a href="ordered-share-finger.png"><img src="ordered-share-finger.png" alt="Nine parameter panels by elbow band and yaw, showing ordered share against finger length"></a><figcaption>Each profile has two axial and four off-axis campaign samples. The picture does not connect finite profile markers to make a continuous claim.</figcaption></figure>
<label>Five-stop profile grade <select id="filter"><option value="all">All profiles</option><option>NONEMPTY</option><option>EMPTY</option><option>OPEN</option></select></label>
<div class="table"><table id="profiles-table"><thead><tr><th>Profile</th><th>Share</th><th>Finger</th><th>Elbow / yaw</th><th>Free profile</th><th>Free samples YES</th><th>Five-stop profile</th><th>Five-stop samples YES</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section><h2>Reproducible evidence</h2><ul><li><a href="atlas-figures.json">Exact inputs and figure results</a></li><li><a href="section-points.json.gz">Guided point and ray receipts</a></li></ul></section>
</main><script>document.querySelector('#filter').addEventListener('change',e=>document.querySelectorAll('[data-status]').forEach(row=>row.hidden=e.target.value!=='all'&&row.dataset.status!==e.target.value));</script></html>"""


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("contracts","summary","receipts","output"):
        parser.add_argument("--"+key,type=Path,required=True)
    args=parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    pins={row["id"]:row for row in load(args.contracts/"pins.json")}
    guide,bank=guide_data(pins)
    profiles=campaign_data(args.contracts,args.summary,args.receipts)
    report={"schema":"uru.02f5.atlas-figures.v1","campaign_summary_digest":digest(load(args.summary)),
            "guided_sections":guide,"profiles":profiles,"section_receipt_bank_digest":digest(bank),
            "continuous_layers":{"ideal":"analytic ideal full-sphere boundary",
                                 "free":"directed shell containment and signed-yaw wedge",
                                 "finite":"only filled when a checked uniform profile theorem authorizes both sheets"}}
    draw_sections(guide,args.output/"guided-xy-xz.png")
    draw_parameters(profiles,args.output/"ordered-share-finger.png")
    with (args.output/"section-points.json.gz").open("xb") as stream:
        with gzip.GzipFile(filename="",fileobj=stream,mode="wb",mtime=0) as archive:
            archive.write(encoded(bank))
    (args.output/"atlas-figures.json").write_bytes(encoded(report))
    (args.output/"index.html").write_text(page(report),encoding="utf-8")
    print("Checked",len(guide),"guide pins and",len(profiles),"profiles")
    for condition in ("free","finite"):
        print(condition,dict(Counter(row["outcomes"][condition]["status"] for row in profiles)))


if __name__=="__main__":
    main()
