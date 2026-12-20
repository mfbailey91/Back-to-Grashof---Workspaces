"""Read transport using leaf addresses and source physical joint components."""
from fractions import Fraction as Q

from ..uru_02f.request import digest
from ..uru_02f3.directions import verify_heading
from ..uru_02f3.rays import parse_ray
from ..uru_02f5c import verify_disk


def leaves(tree):
    paths=[""]
    result={}
    for tag in tree:
        if not paths:
            raise ValueError("trailing transported leaf")
        path=paths.pop()
        if tag=="/":
            paths.extend(path+str(k) for k in (3,2,1,0))
        elif tag in ".abcdefghijkl":
            result[path]=tag
        else:
            raise ValueError("incomplete leaf used for proof transport")
    if paths:
        raise ValueError("partial transported tree")
    return result


def symmetry_axes(origin,target):
    if origin.query.exact_lengths!=target.query.exact_lengths or origin.physical_profile.key!=target.physical_profile.key:
        return None
    physical=target.physical_profile.record
    if (physical["units"]!="degrees" or any(v!=1 for v in physical["signs"])
            or any(Q(o["value"])!=0 for o in physical["offsets"])):
        return None
    for joint in physical["domains"]:
        if joint is None:
            return None
        components=[tuple(Q(v["value"]) for v in stops) for stops in joint]
        if set(components)!={(-hi,-lo) for lo,hi in components}:
            return None
    ox,oy,oz=origin.query.exact_target
    tx,ty,tz=target.query.exact_target
    if ox!=tx or oy*oy!=ty*ty or oz*oz!=tz*tz:
        return None
    return [1 if oy==ty else -1,1 if oz==tz else -1]


def verify(origin,target,item,base):
    signs=symmetry_axes(origin,target)
    if (signs is None or signs==[1,1] or item["reflections"]!=signs
            or item["source"]!=origin.identity or item["physical_id"]!=target.identity
            or item["source_proof"]!=digest(base["proof"]) or item["grade"]!=base["grade"]):
        return False
    if item["kind"]=="ray":
        origin_spec,_,_=parse_ray(base["ray"])
        target_spec,_,_=parse_ray(item["ray"])
        if "squares" not in origin_spec or "squares" not in target_spec:
            return False
        x,y,z=map(Q,origin_spec["squares"])
        return (item["grade"]=="NO" and list(map(Q,target_spec["squares"]))==[x,y*signs[0],z*signs[1]]
                and verify_heading(target,item["ray"],item["proof"])
                and item["proof"]["strict_status"]=="NO")
    if item["kind"]!="disk" or item["grade"]!="YES" or base["kind"]!="disk":
        return False
    expected=leaves(base["proof"]["tree"])
    if signs[1]<0:
        expected={''.join(str(int(d)^2) for d in address):("." if tag=="." else
                  chr(ord("a")+(ord(tag)-ord("a")+6)%12)) for address,tag in expected.items()}
    return (expected==leaves(item["proof"]["tree"]) and verify_disk.verify(target,item["proof"])
            and item["proof"]["strict_status"]=="YES")
