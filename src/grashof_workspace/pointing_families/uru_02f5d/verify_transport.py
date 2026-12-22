"""Reopen both exact requests and the proof payload of a signed Y/Z transport."""
from collections import OrderedDict
from fractions import Fraction as Q

from ..uru_02f.request import FULL_POINTING, digest
from ..uru_02f3.directions import verify_heading
from ..uru_02f3.rays import parse_ray
from ..uru_02f5c import verify_disk

READER="uru.02f5e.transport-reader.v1"
TRANSPORT={"schema","task","query_id","physical_id","grade","kind","method","proof",
           "source","source_query","source_proof","source_receipt","reflections"}


class SourceAdmission:
    """A bounded cache of admitted complete immutable wire records."""

    def __init__(self,limit=16384):
        self.limit=limit
        self.records=OrderedDict()

    def verify(self,q,base):
        from .dispatch import verify_direct

        key=(READER,q.task_id(FULL_POINTING),digest(base))
        if key in self.records:
            self.records.move_to_end(key)
            return True
        if not verify_direct(q,base):
            return False
        self.records[key]=True
        if len(self.records)>self.limit:
            self.records.popitem(last=False)
        return True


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
    if (origin.requested_heading is not None or target.requested_heading is not None
            or origin.query.exact_lengths!=target.query.exact_lengths
            or origin.physical_profile.key!=target.physical_profile.key):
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


def verify(origin,target,item,base,*,source_cache=None):
    from .dispatch import verified_identity

    try:
        signs=symmetry_axes(origin,target)
        if (signs is None or signs==[1,1] or not verified_identity(target,item) or item["task"]!=FULL_POINTING
                or item["reflections"]!=signs or item["method"]!="signed-reflection"
                or item["source"]!=origin.identity or item["source_query"]!=origin.task_id(FULL_POINTING)
                or item["source_receipt"]!=digest(base) or item["source_proof"]!=digest(base["proof"])
                or item["grade"]!=base["grade"]):
            return False
        cache=SourceAdmission() if source_cache is None else source_cache
        if not cache.verify(origin,base):
            return False
        if item["kind"]=="ray":
            if item.keys()!=TRANSPORT|{"ray"} or base["kind"] not in ("ray","fallback"):
                return False
            origin_spec,_,_=parse_ray(base["ray"])
            target_spec,_,_=parse_ray(item["ray"])
            if "squares" not in origin_spec or "squares" not in target_spec:
                return False
            x,y,z=map(Q,origin_spec["squares"])
            return (item["grade"]==item["proof"]["strict_status"]=="NO"
                    and list(map(Q,target_spec["squares"]))==[x,y*signs[0],z*signs[1]]
                    and verify_heading(target,item["ray"],item["proof"]))
        if item.keys()!=TRANSPORT or item["kind"]!="disk" or item["grade"]!="YES" or base["kind"]!="disk":
            return False
        original,transported=base["proof"],item["proof"]
        carried=original.keys()-{"physical_id","geometry","tree","sha256"}
        if any(original[k]!=transported[k] for k in carried):
            return False
        expected=leaves(original["tree"])
        if signs[1]<0:
            expected={''.join(str(int(d)^2) for d in address):("." if tag=="." else
                      chr(ord("a")+(ord(tag)-ord("a")+6)%12)) for address,tag in expected.items()}
        return (expected==leaves(transported["tree"]) and transported["strict_status"]=="YES"
                and verify_disk.verify(target,transported))
    except (ArithmeticError,AttributeError,KeyError,TypeError,ValueError):
        return False
