"""Build geometry-led complete partitions of all four mixed-failure edges."""
from fractions import Fraction as Q

from ..uru_02f.request import digest
from .edge_math import NAMES, UNIT, coordinate, model, radius_terms
from .mixed import leaf


SCHEMA = "uru.02f5f.mixed-edge-partition.v1"
MAX_BUDGET = 4096
MAX_DEPTH = 26
TOLERANCE = UNIT//10_000_000


def _evaluate(lengths,radii,name,address):
    try:
        return leaf(lengths,radii,name,*coordinate(address))
    except ArithmeticError:
        # An overwide producer formula is only a refinement signal.
        return None


def _extrema(work):
    evaluated=[leaf for row in work.values() for leaf in row.values() if leaf is not None]
    if len(evaluated) != sum(map(len,work.values())):
        return None
    return (min(v[0][0].lo for v in evaluated),min(v[1][0] for v in evaluated),
            max(v[1][1] for v in evaluated),max(v[0][1].hi for v in evaluated))


def _ready(enclosure,height):
    if enclosure is None:
        return False
    Llo,Lhi,Ulo,Uhi=enclosure
    if max(Lhi-Llo,Uhi-Ulo)<=TOLERANCE:
        return True
    if height is None:
        return False
    # Height is only a deterministic budget priority. The producer issues no grade.
    threshold=height*UNIT
    return all(z <= Llo or z >= Uhi or Lhi < z < Ulo for z in (threshold,-threshold))


def _pick(work,enclosure):
    best=None
    for name,index in work.items():
        for address,values in index.items():
            if len(address)>=MAX_DEPTH:
                continue
            if values is None:
                weight=4*UNIT
            elif enclosure is None:
                weight=0
            else:
                score_l=enclosure[1]-values[0][0].lo
                score_u=values[0][1].hi-enclosure[2]
                weight=max(0,score_l,score_u)
            record=weight,-len(address),name,address
            if best is None or record>best:
                best=record
    return None if best is None or best[0]==0 else best[2:]


def produce(lengths,r2,*,height=None,budget=96):
    """Freeze four whole-edge covers. A checked reader supplies the bounds."""
    lengths=tuple(map(Q,lengths))
    radii=radius_terms(r2)
    model(lengths,radii)
    if type(budget) is not int or not 4<=budget<=MAX_BUDGET:
        raise ValueError("unsupported whole-edge leaf budget")
    height=Q(height) if height is not None else None
    work={name:{"":_evaluate(lengths,radii,name,"")} for name in NAMES}
    for _ in range(budget-len(NAMES)):
        envelope=_extrema(work)
        if _ready(envelope,height):
            break
        picked=_pick(work,envelope)
        if picked is None:
            break
        name,address=picked
        del work[name][address]
        for part in (address+"0",address+"1"):
            work[name][part]=_evaluate(lengths,radii,name,part)
    body={"schema":SCHEMA,"ordered_lengths":list(map(str,lengths)),
          "radius_squared":list(map(str,radii)),"height_priority":str(height) if height is not None else None,
          "leaf_budget":budget,"edges":{name:sorted(part) for name,part in work.items()}}
    return {**body,"sha256":digest(body)}
