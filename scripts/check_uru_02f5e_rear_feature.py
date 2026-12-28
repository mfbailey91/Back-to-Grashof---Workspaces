#!/usr/bin/env python3
"""Reopen local Typical rear equatorial features under successive exact pitches."""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

import numpy as np

from grashof_workspace.pointing_families.uru_02f5d.reconstruct.sampling import Cartesian
from grashof_workspace.pointing_families.uru_02f5e.typical_verify_grid import read_grid
from uru_02f5c_disk import read,sealed,store_json


DEN=10_000_000


def grades(profile,points,den):
    R,F=read_grid(profile,points,den)
    return R.tobytes().decode("ascii"),F.tobytes().decode("ascii")


def diagonal_line(profile,axis,den,yz=0):
    ticks=np.column_stack((axis,np.full(len(axis),yz),np.full(len(axis),yz))).astype(np.int64)
    R,F=grades(profile,ticks,den)
    return {"x_ticks":axis.tolist(),"y_tick":int(yz),"z_tick":int(yz),"denominator":den,"RL":R,"FL":F,
            "spacings":sorted({str(Q(int(v),den)) for v in np.diff(axis)}),"counts":dict(Counter(R))}


def local_feature(row,levels):
    profile=row["physical"]
    rear=row["proof"]["controls"]["rear_equator"]
    if rear["status"]!="CLOSED_REAR_REACH_INTERVAL":
        return None
    if Q(rear["clearance"][1]) >= Q(1,100):
        return None
    inner,outer=(tuple(map(Q,rear["contacts"][direction]["bracket"])) for direction in ("lower","upper"))
    low,high=-outer[1],-inner[0]
    outer_reach=sum(map(Q,profile["abc"]))
    broad=[]
    for n in levels:
        grid=Cartesian.enclosed(((-float(outer_reach),float(outer_reach)),)*3,(n,)*3)
        ticks=grid.ticks[0]
        within=(ticks>int((low-Q(1,20))*grid.denominator))&(ticks<int((high+Q(1,20))*grid.denominator))
        node=ticks[np.argmin(np.abs(ticks))]
        broad.append({"intervals":n,"pitch":str(Q(int(ticks[1]-ticks[0]),grid.denominator)),
                      "exact_xy_axis":diagonal_line(profile,ticks[within],grid.denominator),
                      "closest_actual_lattice_line":diagonal_line(profile,ticks[within],grid.denominator,node)})
    refinement=[]
    for pitch_ticks in (50_000,12_500,3_125):
        left=(int((low-Q(1,50))*DEN)//pitch_ticks)*pitch_ticks
        right=(int((high+Q(1,50))*DEN)//pitch_ticks+1)*pitch_ticks
        axis=np.arange(left,right+1,pitch_ticks,dtype=np.int64)
        line=diagonal_line(profile,axis,DEN)
        inside=[Q(int(t),DEN) for t,code in zip(axis,line["RL"]) if code=="Y"]
        if not inside or "O" in line["RL"] or "Y" in line["FL"]:
            raise ValueError("rear feature lost its independently verified band under local refinement")
        gaps=[inside[0]+outer[1],-inner[0]-inside[-1]]
        if any(not 0<=error<=Q(pitch_ticks,DEN) for error in gaps):
            raise ValueError("local meridian endpoints do not converge within one pitch")
        line["resolved_interval_samples"]=[str(inside[0]),str(inside[-1])]
        line["endpoint_errors_upper"]=list(map(str,gaps))
        refinement.append(line)
    return {"case":row["case"],"authority":"directed interval readback of registered centers",
            "continuous_authority":rear["contacts"],"whole_box_grids":broad,"local_axis_refinements":refinement,
            "limitation":"This local line study does not establish the topology of a three-dimensional contour."}


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("--science",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--levels",type=int,nargs="+",default=(32,52,72))
    a=p.parse_args()
    previous=read(a.science)
    if previous!=sealed({k:v for k,v in previous.items() if k!="sha256"}):
        raise ValueError("invalid sealed physical science")
    found=[]
    for row in previous["rows"]:
        if row["method"]=="Typical-90" and (test:=local_feature(row,a.levels)):
            found.append(test)
    store_json(a.out,sealed({"source":previous["sha256"],"cases":found}))
    for row in found:
        print(row["case"], [(grid["intervals"],grid["closest_actual_lattice_line"]["counts"])
                            for grid in row["whole_box_grids"]],
              [(grid["spacings"],grid["counts"]) for grid in row["local_axis_refinements"]])


if __name__=="__main__":
    main()
