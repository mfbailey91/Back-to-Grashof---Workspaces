"""Checked localization of the remaining Arm 06 mixed-limit holds."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f3.directions import heading, verify_heading
from ..uru_02f5g.reader import constants
from ..uru_02g2 import records, topology_math, topology_reader
from ..uru_02g4 import coupled, coupled_bounds
from . import topology_bounds as bounds

SCHEMA = "uru.02g5.coupled-held-cells.v1"
N = I.point
OUTWARD = [-1,0,0]
INWARD = [1,0,0]


def interval_geometry(model, radial, radii):
    a,b,c = model.lengths
    S,U,V = model.half_ranges
    m,M,*_ = constants(model)
    low = max(radial.lo-c,radii[0].lo-c,m.lo)
    high = min(radial.hi+c,M.hi)
    if not 0<low<=high:
        raise ValueError("empty necessary local wrist interval")
    K = a*a-b*b
    # Convex maximum in s for gamma, monotone extrema in s for t.
    gamma = max((s+K/s)/(2*a) for s in (low,high))
    tmax = max((K/low-low)/(2*b),(high-K/high)/(2*b))
    left = trig(180-S,True)[0].lo-gamma
    right = trig(180-U,True)[0].lo*trig(180-V,True)[0].lo-tmax
    return {
        "tip_radius": radial.json(), "wrist_radius": I(low,high).json(),
        "shoulder_margin_lower": str(left), "wrist_margin_lower": str(right),
        "separate_exclusions": [name for name,margin in (("shoulder-shoulder",left),("wrist-wrist",right)) if margin>0],
        "remaining_mixed_pairs": ["shoulder-positive-wrist-negative","wrist-positive-shoulder-negative"],
    }


def radial_events(model):
    a,b,c = model.lengths
    S,U,V = model.half_ranges
    second = (U,V)==(150,150)
    radii = bounds.radial_floor(model,second=second,independent=True)
    fold, M, _, _, yaw, projected = constants(model)
    cos_eta,sin_eta = trig(180-S,True)
    discriminant = root(N(b*b)-sin_eta.square().scale(a*a))
    low, high = cos_eta.scale(a)-discriminant,cos_eta.scale(a)+discriminant
    candidates = {
        "fold-plus-tool": fold+N(c), "yaw-meridian": yaw,
        "outward-wrist-plus-tool": projected+N(c), "active-inner": radii[0],
        "elbow-outer": M-N(c), "low-shoulder-minus-tool": low-N(c),
        "low-shoulder-plus-tool": low+N(c), "high-shoulder-minus-tool": high-N(c),
        "high-shoulder-plus-tool": high+N(c),
    }
    if second:
        opened = coupled.open_shoulder(model)
        proof = topology_math.full_shoulder(opened)
        topology_reader.require(topology_reader.read_wrist(opened,proof)["method"]=="double-wrist-strip",
                                "unverified lower wrist prerequisite")
    return radii,candidates


def events_and_cells(model):
    radii, events = radial_events(model)
    near_outer = topology_math.radial_cell(model)
    event = events["low-shoulder-plus-tool"]
    require = topology_reader.require
    require(radii[0].hi<event.lo<event.hi<radii[1].lo, "local shoulder guard did not bracket an internal transition")
    center = round((event.lo+event.hi)*10**6/2)
    crossing = I(Q(center-1,10**6),Q(center+1,10**6))
    require(crossing.lo<event.lo<=event.hi<crossing.hi, "failed to isolate equatorial shoulder transition")
    ordered = sorted((key,value) for key,value in events.items())
    applicable = sorted([radii[0],radii[1]] + [q for _,q in ordered
                       if radii[0].hi<q.lo<=q.hi<radii[1].lo], key=lambda value:value.lo)
    distinct = list(dict.fromkeys(applicable))
    cells = [
        interval_geometry(model,I(left.lo,right.hi),radii)
        for left,right in zip(distinct,distinct[1:])
    ]
    return radii,events,{
        "historical_outer": interval_geometry(model,near_outer,radii),
        "partition": cells,
        "tightest_scanned_transition": interval_geometry(model,crossing,radii),
        "failed_inequality": "strict uniform double-shoulder separation on the inner shell",
        "remaining_obstacle": "connectivity across the inner double-shoulder gap and the clipped mixed bands",
    }


def requests(model,radii,events):
    # Construct a tip inside the low-shoulder patch, away from all thresholds.
    near = radii[0].hi
    cut = events["low-shoulder-plus-tool"].lo
    r = Q(round((near+cut)*10**5/2),10**5)
    topology_reader.require(near<r<cut, "equatorial probe misses its double-shoulder interval")

    # A second, independent parameter choice locates the mixed obstruction
    # on the old outer cell, where both separate pair tests are strict.
    outer = topology_math.radial_cell(model)
    r_star = (outer.lo+outer.hi)/2
    a,b,c = model.lengths
    w = (b*(r_star**2-c*c)-c*(a*a-b*b))/(b-c)
    s = root(N(w))
    cg,sg,t,u = coupled_bounds.coordinates(model,s)
    x = -cg*s+(-t*cg+u*sg).scale(c)
    z = sg*s+(t*sg+u*cg).scale(c)
    dx,dz = -t*cg+u*sg,t*sg+u*cg

    def tick(i):
        return round((i.lo+i.hi)*10**9/2)

    return [
        ((-r,Q(0),Q(0)), OUTWARD, "inner-equatorial-double-shoulder"),
        *[((Q(tick(x),10**9),Q(0),sign*Q(tick(z),10**9)),[tick(dx),0,sign*tick(dz)],name)
          for sign,name in ((-1,"outer-lower-mixed"),(1,"outer-upper-mixed"))],
    ]


def wire_checks(model,radii,events):
    rows = []
    for tip,ray,reason in requests(model,radii,events):
        query = model.query(tip)
        rows.append({"tip":list(map(str,tip)),"request":model.key(tip),"ray":ray,"region":reason,
                     "missing":heading(query,ray),"reach":heading(query,INWARD)})
    return rows


def propose(trial):
    model = trial.model
    radii,events,cells = events_and_cells(model)
    return records.sealed({"schema":SCHEMA,"physical":model.physical,"physical_id":model.identity,
         "profile":trial.label,"task":"full-pointing","decision":"PARTIAL","component_count":None,
         "event_bounds": {key:topology_math.outward(v) for key,v in events.items()},
         "cells":cells,"witnesses":wire_checks(model,radii,events)})


def reopen(trial,wire):
    model = trial.model
    packet = records.unseal(wire)
    require = topology_reader.require
    keys = {"schema","physical","physical_id","profile","task","decision","component_count",
            "event_bounds","cells","witnesses"}
    require(set(packet)==keys and trial.batch=="T4" and packet["schema"]==SCHEMA
            and packet["physical"]==model.physical and packet["physical_id"]==model.identity
            and packet["profile"]==trial.label and packet["task"]=="full-pointing"
            and packet["decision"]=="PARTIAL" and packet["component_count"] is None,
            "unsupported promotion or mismatched held cell")
    radii,events,cells = events_and_cells(model)
    require(set(packet["event_bounds"])==set(events)
            and all(topology_reader.fits(packet["event_bounds"][k],v) for k,v in events.items())
            and packet["cells"]==cells,"held cells or physical threshold changed")
    expected = requests(model,radii,events)
    controls = []
    for (tip,ray,reason),obs in zip(expected,packet["witnesses"],strict=True):
        query = model.query(tip)
        require(obs["tip"]==list(map(str,tip)) and obs["request"]==model.key(tip)
                and obs["ray"]==ray and obs["region"]==reason
                and obs["missing"]["strict_status"]=="NO" and verify_heading(query,ray,obs["missing"])
                and obs["reach"]["strict_status"]=="YES" and verify_heading(query,INWARD,obs["reach"]),
                "held case does not have verified same-tip reach and full loss")
        branches = obs["missing"]["certificate"]["branches"]
        blocking = {str(sign): sorted(gate for branch in branches if branch["bearing_sign"]==-1
                                     and branch.get("elbow_sign")==sign for gate in branch["excluded"])
                    for sign in (1,-1)}
        expected_blocking = {
            "inner-equatorial-double-shoulder": {"1":[2],"-1":[2]},
            "outer-lower-mixed": {"1":[4,5],"-1":[2]},
            "outer-upper-mixed": {"1":[2],"-1":[4,5]},
        }
        require(blocking==expected_blocking[reason], "unexpected branches in localized obstruction")
        controls.append({"tip":obs["tip"],"ray":ray,"region":reason,"reach":"YES","full":"NO",
                         "negative_bearing_excluded_joints_by_elbow_sign":blocking})
    return {"profile":trial.label,"physical_id":model.identity,"batch":trial.batch,"decision":"PARTIAL",
            "evidence_of_new_component":False,"cells":cells,"controls":controls}
