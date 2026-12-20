"""Score frozen, reopened section geometry against independent control coordinates."""
from __future__ import annotations

import argparse
import json
import math
from fractions import Fraction
from pathlib import Path
from typing import Any

from grashof_workspace.pointing_families.uru_02e.readback import SectionReadback
from grashof_workspace.pointing_families.uru_02e.section import canonical

_ALLOWED_BOXES=((.11941,.11944),(.23883,.23886))
_GAP=("0.175","0.215")
_GAP_X=("-0.359","-0.358")
_GAP_Y=("-0.478","-0.477")


def spans(bands: list[list[float]],lo: float,hi: float) -> bool:
    return any(left<=lo<=hi<=right for left,right in bands)


def project(view: SectionReadback,p: list[float]) -> tuple[float,float,float]:
    x,y=view.spec.bearing_xy
    norm=math.hypot(x,y)
    dx,dy=x/norm,y/norm
    return p[0]*dx+p[1]*dy,p[2],-p[0]*dy+p[1]*dx


def overlap_excluded_box(view: SectionReadback) -> list[str]:
    axis_x,axis_y=Fraction("-0.6"),Fraction("-0.8")
    xlo,xhi=sorted(Fraction(x)/axis_x/view.scale for x in _GAP_X)
    ylo,yhi=sorted(Fraction(y)/axis_y/view.scale for y in _GAP_Y)
    zlo,zhi=(Fraction(z)/view.scale for z in _GAP)
    rlo,rhi=max(xlo,ylo),min(xhi,yhi)
    return [key for key,cell in view.cells.items() if cell["state"]=="IN"
            and max(cell["rect"][0],rlo)<=min(cell["rect"][2],rhi)
            and max(cell["rect"][1],zlo)<=min(cell["rect"][3],zhi)]


def score(path: Path,controls: dict[str,Any]) -> dict[str,Any]:
    view=SectionReadback.open(path)
    length=float(view.length)
    radial_offset=1e-6*length
    probes=[]
    for row in controls["probes"]:
        r,z,residual=project(view,row["p"])
        stencil=[]
        for dr in (-radial_offset,0.,radial_offset):
            for dz in (-radial_offset,0.,radial_offset):
                stencil.append({"dr":dr,"dz":dz,"status":view.classify(r+dr,z+dz)})
        probes.append({"name":row["name"],"canonical_xyz":row["p"],"radial":r,
                       "height":z,"projection_residual":residual,
                       "expected":row["expected"],"status":view.classify(r,z),
                       "cell_ids":view.cell_ids(r,z),"stencil":stencil,
                       "stencil_pass":all(s["status"]==row["expected"] for s in stencil)})
    evidence: dict[str,Any]={
        "phase":path.name,"section_sha256":view.data["sha256"],"probes":probes,
        "point_pass":all(row["expected"]==row["status"] and row["stencil_pass"] for row in probes),
        "statistics":view.statistics(),
    }
    if view.spec.name=="09":
        r=probes[0]["radial"]
        bands=view.line_intervals((r,0.),(r,length))
        physical={state:[[lo*length,hi*length] for lo,hi in rows] for state,rows in bands.items()}
        positives=[spans(physical["IN"],lo,hi) for lo,hi in _ALLOWED_BOXES]
        gap=spans(physical["OUT"],*map(float,_GAP))
        bridges=overlap_excluded_box(view)
        crossings=[band for band in physical["OPEN"] if band[1]>=.11941 and band[0]<=.23886]
        evidence.update(line_intervals_height=physical,open_transition_brackets=crossings,
                        positive_intervals=positives,gap_covered=gap,inner_bridges=bridges,
                        gate="PASS" if evidence["point_pass"] and all(positives) and gap and not bridges else "HELD")
    elif view.spec.name=="W":
        axis=controls["unit"]
        scale=math.hypot(axis[0],axis[1])
        bands=view.line_intervals((0.,0.),(length*scale,length*axis[2]))
        physical={state:[[lo*length,hi*length] for lo,hi in rows] for state,rows in bands.items()}
        checks=[]
        transition_limit=length/1000.
        for lo,hi,s0,s1 in controls["brackets"]:
            band=next((row for row in physical["OPEN"] if row[0]<=lo<=hi<=row[1]),None)
            before="IN" if s0=="YES" else "OUT"
            after="IN" if s1=="YES" else "OUT"
            nearby_left=band is not None and any(v==band[0] for _,v in physical[before])
            nearby_right=band is not None and any(v==band[1] for v,_ in physical[after])
            width=band[1]-band[0] if band is not None else None
            checks.append({"source_bracket":[lo,hi,s0,s1],"serialized_band":band,"width":width,
                           "sense_pass":nearby_left and nearby_right,
                           "width_pass":width is not None and width<=transition_limit})
        evidence.update(line_intervals_distance=physical,registered_transitions=checks,
                        gate="PASS" if evidence["point_pass"] and all(r["sense_pass"] and r["width_pass"] for r in checks) else "HELD")
    else:
        evidence["gate"]="PASS" if evidence["point_pass"] else "HELD"
    return evidence


def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sections",type=Path)
    parser.add_argument("--controls",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    controls=json.loads(args.controls.read_text())
    names=[p for p in sorted(args.sections.glob("*-n*-offset*-seam*.json")) if not p.name.endswith(".timing.json")]
    report={"phases":[score(path,controls[path.name.split("-")[0]]) for path in names]}
    report["gate"]="PASS" if len(names)==8 and all(r["gate"]=="PASS" for r in report["phases"]) else "HELD"
    with args.output.open("xb") as stream:
        stream.write(canonical(report))
    print(report["gate"],len(names))


if __name__=="__main__":
    main()
