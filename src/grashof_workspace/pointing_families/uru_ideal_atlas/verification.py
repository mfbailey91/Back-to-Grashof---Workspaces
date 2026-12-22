"""Independent fixture, transformation and physical source replay."""

from __future__ import annotations

import json
import math
from fractions import Fraction
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

from grashof_workspace.pointing_families.source import fk

from .arm import primary_lifts
from .atlas import angle_image, lift
from .circular import AngularPrecisionError
from .model import Angles, Inputs, Lift, Query, validate_lift
from .motion import fixture_path, replay
from .wrist import wrist_lifts, wrist_pair


def xyz(values: list[Any]) -> Inputs:
    return values[0],values[1],values[2]


def check_expected(row: dict[str,Any]) -> dict[str,Any]:
    query = Query(xyz(row["abc"]),xyz(row["p"]))
    images = {i:angle_image(query,i) for i in range(1,6)}
    expected = row["expect"]
    seen = []
    for field,value in expected.items():
        if field == "tool_full":
            actual: Any = query.tool_full
        elif field == "all_empty":
            actual = all(m.kind=="EMPTY" for m in images.values())
        elif field.startswith("q") and field[1].isdigit() and field[2:] == "_full":
            actual = images[int(field[1])].kind=="FULL"
        elif field == "q3_components":
            actual = images[3].pieces
        elif field == "q3_cos_interval":
            values = [math.cos(x) for arc in images[3].arcs for x in arc]
            actual = [min(values),max(values)]
        elif field.endswith("_points_pi_units"):
            idx = int(field[1])
            if images[idx].kind != "FINITE":
                raise AssertionError((row["id"],field,images[idx]))
            actual = sorted({round(x/math.pi,14)%2 for x,_ in images[idx].arcs})
        elif field == "q4q5_pairs_pi_units":
            actual = [[i,j] for i in (0,1) for j in (0,1)
                      if wrist_pair(query,i*math.pi,j*math.pi) is True]
        elif field == "q5_abs_cos_interval":
            radial = [abs(math.cos(x)) for arc in images[5].arcs for x in
                      (*arc,*(k*math.pi/2 for k in range(5) if arc[0] <= k*math.pi/2 <= arc[1]))]
            actual = [min(radial),max(radial)]
        elif field == "q2_zero":
            actual = images[2].contains(0)
        elif field == "q2_pi_over_2":
            actual = images[2].contains(math.pi/2)
        elif field == "q2_zero_aligned_yaw_exists":
            x,y,z = query.target
            a_float,b_float,c_float = query.lengths
            actual = any(abs(b_float-c_float)<=math.hypot(x-sign*a_float,y,z)<=b_float+c_float
                         for sign in (-1,1))
        elif field == "q4_pi_over_2_requires_pole":
            actual = query.r == 0 and query.c > 0 and images[4].contains(math.pi/2)
        elif field in {"q2_component_with_full_image","q2_nonzero_winding"}:
            a,b,c = query.exact_lengths
            r2 = query.r2_exact
            lower = query.rho2_exact+a*a
            separated = r2>c*c and ((b+c)**2<=lower
                                     or ((b+c)**2-lower)**2<4*a*a*(r2-c*c))
            actual = not separated
        else:
            raise ValueError(f"unknown case expectation {field}")
        if isinstance(value,list) and value and isinstance(value[0],(int,float)):
            assert len(actual)==len(value) and all(abs(x-y)<=2e-12
                                                  for x,y in zip(actual,value,strict=True)), (row["id"],field,actual)
        else:
            assert actual==value,(row["id"],field,actual,value)
        seen.append(field)
    if row["id"] == "A04":
        poses=lift(query,2,0.)
        assert poses and all(abs(math.sin(p.angles[0])) > .1 for p in poses)
    return {"id":row["id"],"checks":seen,"images":[i.kind for i in images.values()]}


def tool_parity(records: list[dict[str,Any]]) -> list[dict[str,Any]]:
    result = []
    for row in records:
        reach = [(Fraction(str(a)),Fraction(str(b))) for a,b in row["reachable_intervals"]]
        full = [(Fraction(str(a)),Fraction(str(b))) for a,b in row["full_pointing_intervals"]]
        edges = sorted({Fraction(0),*(x for interval in reach+full for x in interval)})
        probes = sorted(set(edges + [(a+b)/2 for a,b in pairwise(edges)] + [edges[-1]+1]))
        for p in probes:
            query = Query(xyz(row["lengths_decimal"]),(p,0,0))
            assert query.reachable == any(lo<=p<=hi for lo,hi in reach),(row["id"],p,"reach")
            assert query.tool_full == any(lo<=p<=hi for lo,hi in full),(row["id"],p,"full")
        result.append({"id":row["id"],"endpoint_checks":len(edges),"probe_count":len(probes)})
    return result


def as_angles(values: np.ndarray) -> Angles:
    return float(values[0]),float(values[1]),float(values[2]),float(values[3]),float(values[4])


def branch_error(seed: Angles, candidates: tuple[Lift, ...]) -> float:
    return min((max(abs(math.remainder(a-b,math.tau)) for a,b in zip(seed,k.angles,strict=True))
                for k in candidates),default=math.inf)


def random_replay(records: list[dict[str,Any]], seed:int, count:int=256) -> dict[str,Any]:
    rng = np.random.default_rng(seed)
    rows: list[dict[str,Any]] = []
    unresolved = []
    conflicts = []
    for geom in records:
        arm = Query(xyz(geom["lengths_decimal"]),(0,0,0))
        arm_count = 0
        chart_peak = [0.,0.]
        for index, values in enumerate(rng.uniform(-math.pi,math.pi,(count,5))):
            angles = as_angles(values)
            source = fk("A",arm.lengths,angles)
            target = (float(source.position[0]),float(source.position[1]),float(source.position[2]))
            query = Query(xyz(geom["lengths_decimal"]),target)
            assert validate_lift(query,Lift(angles,"source","seed")) is not None
            for joint,value in enumerate(angles,1):
                try:
                    image = angle_image(query,joint)
                except AngularPrecisionError as exc:
                    unresolved.append({"arm":geom["id"],"index":index,"joint":joint,"reason":str(exc),
                                       "lengths":query.length_strings,"target":target,"angles":angles})
                    continue
                if not image.contains(value,tolerance=1e-10):
                    conflicts.append({"arm":geom["id"],"index":index,"joint":joint,"target":target,
                                      "angles":angles,"arcs":image.arcs})
            chart_a=primary_lifts(query,angles[0],angles[2],shoulder=angles[1],wrist_yaw=angles[3])
            chart_w=wrist_lifts(query,angles[3],angles[4])
            errors=(branch_error(angles,chart_a),branch_error(angles,chart_w))
            for i,error in enumerate(errors):
                if error>1e-10:
                    conflicts.append({"arm":geom["id"],"index":index,"chart":i+1,
                                      "error":error if math.isfinite(error) else None,"target":target,
                                      "angles":angles,"alternatives":[a.angles for a in (chart_a,chart_w)[i]]})
                else:
                    chart_peak[i]=max(chart_peak[i],error)
            arm_count+=1
        rows.append({"arm":geom["id"],"source_poses":arm_count,
                     "max_wrapped_chart_error_rad":chart_peak})
    return {"generator":"NumPy Generator PCG64","seed":seed,"samples":sum(x["source_poses"] for x in rows),
            "rows":rows,"unresolved":unresolved,"conflicts":conflicts,
            "angular_membership_replay_tolerance":1e-10}


def transform_replay(controls: list[dict[str,Any]]) -> dict[str,int]:
    checks=0
    def equiv(left: Any,right: Any) -> bool:
        if left.kind!=right.kind or left.pieces!=right.pieces or abs(left.measure-right.measure)>1e-10:
            return False
        return all(other.contains(x,1e-10) for image,other in ((left,right),(right,left))
                   for arc in image.arcs for x in (*arc,sum(arc)/2))
    for row in controls:
        query=Query(xyz(row["abc"]),xyz(row["p"]))
        x,y,z=query.exact_target
        targets = [
            (query.exact_lengths,(-y,x,z),"rotated"),
            (query.exact_lengths,(x,y,-z),"reflected"),
            *((tuple(s*t for t in query.exact_lengths),(s*x,s*y,s*z),"scaled")
              for s in (Fraction("1e-6"),Fraction("1e6"))),
        ]
        for lengths,target,mode in targets:
            changed=Query(xyz(list(lengths)),xyz(list(target)))
            assert query.tool_full==changed.tool_full and query.reachable==changed.reachable
            for i in range(1,6):
                image=angle_image(query,i)
                if mode=="rotated" and i==1 and query.r:
                    image=image.translated(math.pi/2)
                elif mode=="reflected" and i in (2,3,5):
                    image=image.reflected()
                actual=angle_image(changed,i)
                assert equiv(image,actual),(row["id"],mode,i,image,actual)
                checks+=1
    return {"joint_image_transform_checks":checks}


def run_checks(controls: dict[str,Any], arms: list[dict[str,Any]], seed:int) -> dict[str,Any]:
    cases=[check_expected(row) for row in controls["cases"]]
    paths=[]
    for row in controls["turns"]:
        query=Query(xyz(row["abc"]),xyz(row["p"]))
        path=fixture_path(row["id"],query)
        assert angle_image(query,row["joint"]).kind==row["expect"]["image"]
        paths.append({"id":row["id"],"replays":[replay(query,path,n) for n in (360,720,1440)]})
    return {
        "named":cases,"paths":paths,
        "old_tool_reference":tool_parity(arms),
        "random":random_replay([*arms,{"id":"W","lengths_decimal":["1","1",".25"]}],seed),
        "transform":transform_replay(controls["cases"]),
    }


def load_controls(path: Path) -> dict[str,Any]:
    data: dict[str,Any] = json.loads(path.read_text())
    if len(data["cases"])!=16 or len(data["turns"])!=5:
        raise ValueError("unexpected 01B fixture inventory")
    return data
