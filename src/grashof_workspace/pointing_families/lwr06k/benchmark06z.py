"""Frozen directions, voxel centers and paired task geometry for the 06Z pilot."""

from fractions import Fraction as Q
from itertools import product
from math import cos, pi, sin, sqrt, tau
from random import Random

import numpy as np

from ..uru_02g2 import records
from . import model

STEP_MM = 50
SURFACE_MM = 25
N_DIRECTION = 200
ROLLS_DEG = tuple(range(0,360,30))
OFFSETS_MM = (118,40)
STRATA = ("inner-exclusion","outer-extent","directional-transition","interior")
SEEDS = (603011,603043,603071)
REPLICATES = ("center","surface")


def _exact_ray(x,y,z):
    if x == y == 0:
        return (Q(0),Q(0),Q(1 if z>0 else -1))
    pole = 1 if z >= 0 else -1
    quantize = 2**42
    u,v = (Q(round(quantize*d/(1+pole*z)),quantize) for d in (x,y))
    r2 = u*u+v*v
    return 2*u/(1+r2), 2*v/(1+r2), pole*(1-r2)/(1+r2)


def spiral(count, rotation="primary"):
    """Saff–Kuijlaars lattice with a small rational unit-sphere registration."""
    if count < 2 or rotation not in {"primary","quarter-x","cyclic"}:
        raise ValueError("invalid direction-grid registration")
    phi = 0.
    for i in range(count):
        z = -1+2*i/(count-1)
        h = sqrt(max(0.,1-z*z))
        if 0<i<count-1:
            phi = (phi+3.6/(sqrt(count)*h))%tau
        x,y,z = _exact_ray(h*cos(phi),h*sin(phi),z)
        if rotation == "quarter-x":
            y,z = -z,y
        elif rotation == "cyclic":
            x,y,z = z,x,y
        yield -x,-y,-z


def zero_roll(direction):
    d = np.asarray(direction,dtype=float)
    if d[0] == d[1] == 0:
        x = np.array((1.,0.,0.))
    else:
        x = np.array((0.,0.,1.))-d[2]*d
        x /= np.linalg.norm(x)
    return np.column_stack((x,np.cross(d,x),d))


def pose_frames(direction, rolls=ROLLS_DEG):
    base = zero_roll(direction)
    angle = np.asarray(rolls)*pi/180
    r = np.zeros((len(rolls),3,3))
    r[:,0,0] = r[:,1,1] = np.cos(angle)
    r[:,1,0] = np.sin(angle)
    r[:,0,1] = -r[:,1,0]
    r[:,2,2] = 1
    return base@r


def surface_tip(center, direction, task):
    if task not in REPLICATES:
        raise ValueError("unknown sphere registration")
    offset = SURFACE_MM if task == "surface" else 0
    return tuple(Q(g)-offset*d for g,d in zip(center,direction,strict=True))


def _groups(tool):
    floor = sqrt(400**2+390**2-400*390)
    groups = {label:[] for label in STRATA}
    for g in product(range(-900,901,STEP_MM),repeat=3):
        norm = sqrt(sum(v*v for v in g))
        if abs(norm-floor)<=65:
            groups["inner-exclusion"].append(g)
        elif 740<=norm<=790+tool+SURFACE_MM:
            groups["outer-extent"].append(g)
        elif 470<=norm<=680 and -.68<=g[2]/norm<=-.42:
            groups["directional-transition"].append(g)
        elif 470<=norm<=680 and g[2]>=0:
            groups["interior"].append(g)
    return groups


def centers(tool, seed=SEEDS[0]):
    """Select without reference grades, IK results or reach predicates."""
    if tool not in OFFSETS_MM or seed not in SEEDS:
        raise ValueError("unregistered benchmark design")
    random = Random(seed)
    rows = []
    populations = {}
    for label,group in _groups(tool).items():
        populations[label] = len(group)
        rows.extend({"stratum":label,"index":i,"center_mm":list(g)}
                    for i,g in enumerate(random.sample(group,min(len(group),12))))
    return rows,populations


def roster():
    records_by_tool = {}
    for tool in OFFSETS_MM:
        voxels,populations = centers(tool)
        records_by_tool[str(tool)] = {"grid":voxels,"population_counts":populations,
                                     "unvisited":sum(populations.values())-len(voxels)}
    return records.sealed({
        "schema":"pointing.06z.request-roster.v1",
        "stage":"06Z","physical_id":model.physical_id(),
        "length_unit":"mm","source_frame":"shoulder origin, no pedestal",
        "voxel_step_mm":STEP_MM,"voxel_registration":"integer multiples of 50 mm",
        "sphere_radius_mm":SURFACE_MM,"tasks":list(REPLICATES),
        "inward_exact_unit_directions":[list(map(str,d)) for d in spiral(N_DIRECTION)],
        "phase":"x points along projection of global +Z, at either pole x=+X. y=d cross x",
        "roll_deg":list(ROLLS_DEG),"seed":SEEDS[0],"alternative_seeds":list(SEEDS[1:]),
        "tools":records_by_tool,
        "auxiliary_centers":[{"stratum":"non-grid-axis","index":0,"center_mm":[0,0,"1805/4"]},
                             {"stratum":"non-grid-axis","index":1,"center_mm":[0,0,"1861/4"]}],
    })
