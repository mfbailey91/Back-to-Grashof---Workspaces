"""Read back a sealed section without inverse kinematics or scorer inputs."""
from __future__ import annotations

import bisect
import hashlib
import json
import math
from collections import Counter, defaultdict
from fractions import Fraction
from pathlib import Path
from typing import Any

from .bounds import Frame, Inner, exclusion, inside
from .section import (
    STOP_DEGREES,
    Rect,
    SectionSpec,
    canonical,
    children,
    physical_rect,
    root_cells,
    spatial_intervals,
)

STATES={"IN","OUT","OPEN"}


class SectionReadback:
    def __init__(self,data: dict[str,Any]) -> None:
        payload={k:v for k,v in data.items() if k!="sha256"}
        if (data.get("sha256")!=hashlib.sha256(canonical(payload)).hexdigest()
                or payload.get("schema")!="uru.02e.section.v1"
                or payload.get("units")!="model_length"
                or payload.get("frame")!="Family A base XYZ"
                or payload.get("algorithm")!="bounded-v1"):
            raise ValueError("payload hash, frame, units or revision changed")
        if [list(row) for row in payload["stops_deg"]]!=[list(row) for row in STOP_DEGREES]:
            raise ValueError("unsupported stop profile")
        self.spec=SectionSpec(**payload["spec"])
        self.grid=payload["grid"]
        self.cells={row["id"]:row for row in payload["cells"]}
        if len(self.cells)!=len(payload["cells"]):
            raise ValueError("duplicate cell ID")
        self.roots=dict(root_cells(self.spec))
        self.frame=Frame.make(self.spec.lengths,self.spec.bearing_xy)
        self.unit=self.spec.unit
        self.length=self.spec.length
        self.scale=self.length/self.unit
        self.row_bounds=sorted({y for _,y,_,_ in self.roots.values()})
        self.col_bounds=sorted({x for x,_,_,_ in self.roots.values()})
        self.row_bounds.append(self.unit)
        self.col_bounds.append(self.unit)
        self.branches:set[str]=set()
        for key in self.cells:
            parts=key.split("/")
            if (parts[0] not in self.roots or len(parts)-1>self.spec.depth
                    or any(part not in {"0","1","2","3"} for part in parts[1:])):
                raise ValueError("cell outside partition domain")
            self.branches.update("/".join(parts[:i+1]) for i in range(len(parts)-1))
        if (self.grid["unit"]!=self.unit or self.grid["step_physical"]!=str(self.scale)
                or list(self.grid["domain"])!=[0,-self.unit,self.unit,self.unit]):
            raise ValueError("unaccounted domain or transform")
        for key,bounds in self.roots.items():
            self.verify_leaf(key,bounds)
        area: Counter[str]=Counter()
        for cell in self.cells.values():
            x,y,u,v=cell["rect"]
            area[cell["state"]]+=(u-x)*(v-y)
        if dict(area)!=payload["area_units_squared"] or sum(area.values())!=2*self.unit**2:
            raise ValueError("partition area mismatch")
        if (set(payload["geometry"]["inner"])!={k for k,c in self.cells.items() if c["state"]=="IN"}
                or set(payload["geometry"]["outer"])!={k for k,c in self.cells.items() if c["state"]!="OUT"}
                or any(len(set(payload["geometry"][field]))!=len(payload["geometry"][field])
                       for field in ("inner","outer"))):
            raise ValueError("geometry mask contradicts certified partition")
        ideal=payload["ideal_shell"]
        if (ideal["outer"]!=float(self.length)
                or ideal["inner"]!=max(0.,2*max(self.spec.lengths)-float(self.length))):
            raise ValueError("ideal shell differs from geometry")
        self.area=area
        self.data=data
        self.edge_incidence = self.verify_edges()

    def verify_leaf(self,key: str,rect: Rect) -> None:
        cell=self.cells.get(key)
        if cell is None:
            if key not in self.branches:
                raise ValueError(f"unaccounted partition hole at {key}")
            for i,sub in enumerate(children(rect)):
                self.verify_leaf(f"{key}/{i}",sub)
            return
        if key in self.branches or tuple(cell["rect"])!=rect:
            raise ValueError(f"overlap or forged rectangle at {key}")
        if cell["state"] not in STATES:
            raise ValueError(f"invalid cell label {key}")
        if cell["state"]=="OPEN":
            if "proof" in cell or not cell.get("reason"):
                raise ValueError(f"invalid open-cell evidence at {key}")
            return
        actual=physical_rect(self.spec,rect)
        if cell["state"]=="IN":
            if not inside(self.frame,spatial_intervals(actual),Inner(**cell.get("proof",{}))):
                raise ValueError(f"inner rectangle lacks a covering witness {key}")
        else:
            saved=cell.get("proof",{})
            bound=exclusion(self.frame,actual,self.spec.angular)
            if bound is None or any(getattr(bound,field)!=saved.get(field) for field in (
                "kind","visits","shoulder_leaves","wrist_leaves","depth",
            )):
                raise ValueError(f"outer rectangle lacks a complete rejection {key}")

    def verify_edges(self) -> int:
        """Check internal faces, including T-junctions and shared corners."""
        edges: dict[tuple[int,int],list[list[tuple[int,int,str]]]]=defaultdict(lambda:[[],[]])
        vertices: dict[tuple[int,int],set[str]]=defaultdict(set)
        for cell in self.cells.values():
            x,y,u,v=cell["rect"]
            state=cell["state"]
            for point in ((x,y),(x,v),(u,y),(u,v)):
                vertices[point].add(state)
            for axis,a,b,left,right in ((0,x,u,y,v),(1,y,v,x,u)):
                edges[(axis,a)][0].append((left,right,state))
                edges[(axis,b)][1].append((left,right,state))
        if any({"IN","OUT"}<=states for states in vertices.values()):
            raise ValueError("inner and excluded rectangles meet at a corner")
        shared=0
        for (axis,coord),(outgoing,incoming) in edges.items():
            if coord in ((0,self.unit) if axis==0 else (-self.unit,self.unit)):
                continue
            a=sorted(outgoing)
            b=sorted(incoming)
            i=j=0
            # The union of the two edge partitions must coincide. A
            # fine rectangle may lie against a coarse rectangle.
            while i<len(a) and j<len(b):
                x,v,sa=a[i]
                y,w,sb=b[j]
                if x!=y:
                    raise ValueError("unpaired internal edge")
                if {sa,sb}=={"IN","OUT"}:
                    raise ValueError("inner and excluded rectangles meet along an edge")
                shared+=1
                if v<=w:
                    i+=1
                else:
                    a[i]=(w,v,sa)
                if w<=v:
                    j+=1
                else:
                    b[j]=(v,w,sb)
            if i<len(a) or j<len(b):
                raise ValueError("unpaired internal edge")
        return shared

    @classmethod
    def open(cls,path: Path) -> SectionReadback:
        return cls(json.loads(path.read_text()))

    @staticmethod
    def indexes(cuts: list[int],value: Fraction) -> set[int]:
        i=bisect.bisect_right(cuts,value)-1
        keys={i}
        if i>=0 and cuts[i]==value:
            keys.add(i-1)
        return {j for j in keys if 0<=j<len(cuts)-1}

    def cell_ids(self,r: float|Fraction,z: float|Fraction) -> list[str]:
        x,y=Fraction(r)/self.scale,Fraction(z)/self.scale
        initial=[f"{i}:{j}" for i in self.indexes(self.col_bounds,x) for j in self.indexes(self.row_bounds,y)]
        result=[]
        stack=[(key,self.roots[key]) for key in initial]
        while stack:
            key,rect=stack.pop()
            a,b,c,d=rect
            if not (a<=x<=c and b<=y<=d):
                continue
            if key in self.cells:
                result.append(key)
            else:
                stack.extend((f"{key}/{i}",row) for i,row in enumerate(children(rect)))
        return sorted(result)

    def classify(self,r: float|Fraction,z: float|Fraction) -> str:
        states={self.cells[key]["state"] for key in self.cell_ids(r,z)}
        if "IN" in states and "OUT" in states:
            raise ValueError("certificates contradict at a spatial boundary")
        if "IN" in states:
            return "IN"
        if "OUT" in states:
            return "OUT"
        return "OPEN" if states else "OUTSIDE_SECTION"

    def line_intervals(self,start: tuple[float|Fraction,float|Fraction],
                       end: tuple[float|Fraction,float|Fraction]) -> dict[str,list[list[float]]]:
        """Intersect a registered line with every reopened closed rectangle.

        Intervals are in the line parameter t in [0,1]. OPEN can overlap a
        certified interval at an incident edge. IN and OUT cannot intersect.
        """
        a,b=(Fraction(x)/self.scale for x in start)
        c,d=(Fraction(x)/self.scale for x in end)
        dr,dz=c-a,d-b
        intervals: dict[str,list[tuple[Fraction,Fraction]]]={s:[] for s in STATES}
        for cell in self.cells.values():
            x,y,v,w=cell["rect"]
            if not dr and not x<=a<=v or not dz and not y<=b<=w:
                continue
            lo,hi=Fraction(0),Fraction(1)
            for p,delta,p0,p1 in ((a,dr,x,v),(b,dz,y,w)):
                if delta:
                    p2,p3=sorted(((p0-p)/delta,(p1-p)/delta))
                    lo,hi=max(lo,p2),min(hi,p3)
            if lo<=hi:
                intervals[cell["state"]].append((lo,hi))
        merged={}
        for state,rows in intervals.items():
            pieces: list[tuple[Fraction,Fraction]]=[]
            for lo,hi in sorted(rows):
                if pieces and lo<=pieces[-1][1]:
                    pieces[-1]=(pieces[-1][0],max(pieces[-1][1],hi))
                else:
                    pieces.append((lo,hi))
            merged[state]=pieces
        for lo,hi in merged["IN"]:
            if any(max(lo,left)<=min(hi,right) for left,right in merged["OUT"]):
                raise ValueError("inner geometry crosses a certified exclusion on the line")
        coverage=sorted(piece for pieces in merged.values() for piece in pieces)
        if coverage and self.cell_ids(*start) and self.cell_ids(*end):
            seen=Fraction(0)
            for lo,hi in coverage:
                if lo>seen:
                    raise ValueError("gap in reconstructed line coverage")
                seen=max(seen,hi)
            if seen!=1:
                raise ValueError("line coverage ends before its endpoint")
        return {state:[[float(lo),float(hi)] for lo,hi in rows] for state,rows in merged.items()}

    @staticmethod
    def disk_overlap(radius: float,rect: tuple[float,float,float,float]) -> float:
        """Numerical circular-segment integration for reporting only."""
        if radius<=0.:
            return 0.
        r,z,s,w=rect
        r,s=min(r,radius),min(s,radius)

        def integral(x: float) -> float:
            return (x*math.sqrt(max(0.,radius*radius-x*x))+radius*radius*math.asin(x/radius))/2.

        def quadrant(height: float) -> float:
            height=max(0.,height)
            split=min(s,max(r,math.sqrt(max(0.,radius*radius-height*height))))
            return height*(split-r)+integral(s)-integral(split)

        return sum(max(0.,quadrant(hi)-quadrant(lo)) for lo,hi in ((z,w),(-w,-z)))

    def statistics(self) -> dict[str,int|float]:
        denominator=2*self.unit**2
        outer=self.data["ideal_shell"]["outer"]
        inner=self.data["ideal_shell"]["inner"]
        ideal_area=math.pi*(outer**2-inner**2)/2.
        overlaps=[]
        scale=float(self.scale)
        for cell in self.cells.values():
            if cell["state"]=="OPEN":
                x,y,u,v=(coord*scale for coord in cell["rect"])
                rect=(x,y,u,v)
                overlaps.append(self.disk_overlap(outer,rect)-self.disk_overlap(inner,rect))
        return {"open_fraction_domain":self.area["OPEN"]/denominator,
                "open_area":self.area["OPEN"]*scale**2,
                "open_area_over_ideal_upper_bound":self.area["OPEN"]*scale**2/ideal_area,
                "open_fraction_ideal_estimate":math.fsum(overlaps)/ideal_area,
                "ideal_section_area":ideal_area,
                "shared_edge_pieces":self.edge_incidence}
