"""Physical-only inputs and six-axis registration for the 02F.5E arm study."""
from copy import deepcopy
from fractions import Fraction as Q
from hashlib import sha256
import json
from functools import lru_cache
from pathlib import Path
from typing import Sequence

from ..uru_02f.request import Profile, digest, encoded
from ..uru_02f5d.balanced import AXES, COAXIAL, SLOTS, TASK, five_axis


def symmetric(*travel):
    return [[-v, v] for v in travel]


CLASSES = {
    "wide": symmetric(180,180,175,180,165,360),
    "typical90": symmetric(170,90,135,180,120,360),
    "narrow": [[-13,13], [-170,170], [[-175,-120],[120,175]], [-165,165], [-165,165], [-360,360]],
    "typical180": symmetric(170,180,135,180,120,360),
}
REST = (0,-70,125,0,-55,0)


def load(path):
    def unique(pairs):
        result = dict(pairs)
        if len(result)!=len(pairs):
            raise ValueError(f"duplicate key in {path}")
        return result

    return json.loads(Path(path).read_bytes(), object_pairs_hook=unique)


def write(path, value):
    Path(path).write_bytes(encoded(value))


def make_profile(abc, stops):
    return {"family":"A", "abc":[str(Q(v)) for v in abc], "axes":list(AXES), "slots":list(SLOTS),
            "flange":COAXIAL, "task":TASK, "stops_deg":deepcopy(stops)}


def stop_components(stop):
    return [stop] if len(stop)==2 and not isinstance(stop[0], (list, tuple)) else list(stop)


def calibration(physical):
    """Bind all physical terms before reducing the coaxial geometry."""
    record = deepcopy(physical)
    record["abc"] = [str(Q(v)) for v in physical["abc"]]
    record["stops_deg"] = [[[str(Q(lo)),str(Q(hi))] for lo,hi in stop_components(stop)]
                           for stop in physical["stops_deg"]]
    return {"schema":"uru.02f5e.calibration.v1", "length_units":"model", "angles":"degrees",
            "frame":"shoulder XYZ", "closed":True, "axis_sign":[1]*6, "zero_deg":[0]*6, "physical":record}


def physical_id(physical):
    return digest(calibration(physical))


@lru_cache(maxsize=512)
def _profile_key(payload):
    reduced = five_axis(json.loads(payload))
    profile=Profile.create(reduced["stops"],units="degrees")
    return digest({"abc":reduced["abc"],"limits":profile.key,"task":TASK,"length_units":"model"})


def reduced_key(physical):
    return _profile_key(encoded(physical))


def legal(stops: Sequence, angles: Sequence, *, strict=False):
    if len(stops)!=len(angles):
        return False
    return all(any((Q(lo) < Q(q) < Q(hi)) if strict else (Q(lo) <= Q(q) <= Q(hi))
                   for lo,hi in stop_components(stop)) for q,stop in zip(angles,stops,strict=True))


def choose_pose(stops):
    """Use the standard pose when available or choose an interior representative."""
    if legal(stops,REST,strict=True):
        return REST
    values=[]
    for preferred,stop in zip(REST,stops,strict=True):
        choices=stop_components(stop)
        if any(Q(lo)<preferred<Q(hi) for lo,hi in choices):
            values.append(preferred)
            continue
        center=min(((Q(lo)+Q(hi))/2 for lo,hi in choices), key=lambda center:abs(center-preferred))
        values.append(float(center))
    if not legal(stops,values,strict=True):
        raise ValueError("no interior reference pose in the calibrated domain")
    return tuple(values)


def build(raw):
    arms=json.loads(raw)
    expected=[f"{i:02d}" for i in range(1,11)]
    if [row["id"] for row in arms]!=expected or any(set(row)!={"id","abc"} for row in arms):
        raise ValueError("invalid original ordered arm roster")
    members=[]
    shapes={}
    for row in arms:
        arm=row["id"]
        abc=tuple(map(Q,row["abc"]))
        if len(abc)!=3 or min(abc)<=0:
            raise ValueError("original link lengths must be strictly positive")
        geometry=digest({"family":"A", "ordered_abc":[str(v) for v in abc], "length_units":"model",
                         "axes":AXES,"slots":SLOTS,"flange":COAXIAL})
        shapes[arm]={"abc":[str(v) for v in abc],"geometry":geometry, "model":f"arms/{arm}.glb"}
        for kind,stops in CLASSES.items():
            limits=make_profile(abc,stops)
            joints=choose_pose(stops)
            if not legal(stops,[-v for v in joints],strict=True):
                raise ValueError("reference pose does not have a legal reflected representative")
            members.append({"case":arm+"-"+kind, "arm":arm, "profile":kind,
                            "cohort":"control" if kind=="typical180" else "primary", "physical":limits,
                            "geometry":geometry, "physical_id":physical_id(limits),
                            "reduced_key":reduced_key(limits), "model":shapes[arm]["model"]})
    if len({row["physical_id"] for row in members})!=40:
        raise ValueError("repeated complete physical profile")
    return {"schema":"uru.02f5e.registry.v1","length_source_sha256":sha256(raw).hexdigest(),
            "arms":shapes,"members":members}


def compare_frozen(registry, proposal):
    """Check the independently generated roster against a separate physical-only input."""
    keys=("case","arm","profile","cohort","physical","model")
    if registry["length_source_sha256"]!=proposal["length_source_sha256"] or (
        [{key:row[key] for key in keys} for row in registry["members"]]
        != [{key:row[key] for key in keys} for row in proposal["members"]]
    ):
        raise ValueError("primary matrix differs from frozen physical inputs")


def read_registry(path):
    document=load(path)
    if document["schema"]!="uru.02f5e.registry.v1":
        raise ValueError("wrong study registry schema")
    if document["sha256"]!=digest({key:value for key,value in document.items() if key!="sha256"}):
        raise ValueError("detached physical study registry")
    for row in document["members"]:
        if row["physical_id"]!=physical_id(row["physical"]) or row["reduced_key"]!=reduced_key(row["physical"]):
            raise ValueError("mismatched physical scope in registry")
    return document
