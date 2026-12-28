"""Scoped D–F local inequalities and exact matched-stop controls for C07."""
from fractions import Fraction as Q

from ..uru_02f._predicate_math import Interval as I,root,trig
from ..uru_02f5f import baseline as io
from ..uru_02f5g import disk_cover,domain,points
from ..uru_02f5g.scope import ARMS,admits,profile
from . import parameter_verify as certificate


N=I.point


def accessible_producer(model):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    m,M,_,_,h0=domain.dimensions(model.lengths)
    cos5,sin5=trig(180-V,True)
    # If both wrists are short, the exact outward heading at a fixed tip
    # must have s≥this root. Otherwise the geometric shell alone suffices.
    floor=root(N(a*a)-sin5.square().scale(b*b))-cos5.scale(b)
    basis=(m.lo,h0.lo-c) if 180 in (U,V) else (m.lo,h0.lo-c,floor.lo)
    return I(max(basis),M.hi)


def area(lengths,radial2):
    a,b,c=lengths
    return root(N((2*a*b)**2)-(radial2-N(a*a+b*b)).square())


def production_forward(model,box):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    cosine,sine=trig(180-S,True)
    radial2=box.square()
    product=(radial2+N(a*a-b*b))*cosine-area(model.lengths,radial2)*sine
    return product-N(2*a*c)


def halves(box):
    mid=(box.lo+box.hi)/2
    return I(box.lo,mid),I(mid,box.hi)


def proposed_partition(model,domain):
    pending=[(domain,0)]
    records=[]
    while pending:
        box,depth=pending.pop()
        if len(records)>25_000:
            return None
        try:
            margin=production_forward(model,box)
        except (ArithmeticError,ValueError):
            margin=None
        if margin is not None and margin.lo>0:
            records.append(".")
        elif depth<16:
            records.append("/")
            pending.extend((span,depth+1) for span in reversed(halves(box)))
        else:
            return None
    return "".join(records)


def extrema(model,interval):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    s2=interval.lo**2
    sin5=trig(180-V,True)[1]
    X=area(model.lengths,N(s2))
    diff=N(a*a+b*b-s2)
    # Up to e=120 degrees this positive ratio is decreasing as s² rises.
    damp=domain.ratio(diff,X)
    derivative=N(1)-(N(1)+sin5*damp).scale(c/b)
    root_sign=X.scale((b-c)/(2*a*b))-sin5.scale(c)
    return derivative,root_sign


def propose(model):
    U,V=model.half_ranges[1:]
    if 180 in (U,V):
        raise ValueError("D–F holds require both wrists below a full turn")
    working=accessible_producer(model)
    der,branch=extrema(model,working)
    proof=proposed_partition(model,working)
    return io.seal({"schema":"uru.02g1.c07.local-guard.v1","physical_id":model.identity,
        "radius":working.json(),"positive_root_derivative":der.lo>0,"positive_root_branch":branch.lo>0,
        "forward_partition":proof,"wholly_connected_band":"not-verified",
        "blocked_by":"coupled-failure-band-connectivity" if proof is not None and min(der.lo,branch.lo)>0
                  else "root-or-forward-guard"})


def read_domain(model):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    m,M,h0,_,_=certificate.shape(model)
    if 180 in (U,V):
        raise ValueError("full-turn input has its own proof")
    K=a*a-b*b
    bv=trig(180-V,True)[0].scale(b)
    fold=certificate.div(N(K),root(N(K)+bv.square())+bv)
    return I(max(m.lo,h0.lo-c,fold.lo),M.hi)


def reader_extent(model,domain):
    a,b,c=model.lengths
    _,_,V=model.half_ranges
    x=domain.lo**2
    H=a*a+b*b
    # Product of the two distances to the collinear triangle is used
    # independently of the producer's cosine law determinant.
    area=root(N(((a+b)**2-x)*(x-(a-b)**2)))
    if area.lo<=0:
        raise ValueError("unresolved signed triangle area")
    T=trig(180-V,True)[1]
    derivative=N(1-c/b)-T*certificate.div(N(c*(H-x)),area.scale(b))
    root_sign=area.scale((b-c)/(2*a*b))-T.scale(c)
    return derivative,root_sign


def read_projection(model,still):
    a,b,c=model.lengths
    S,U,V=model.half_ranges
    square=still.square()
    C=certificate.div(square+N(a*a-b*b),still.scale(2*a))
    # cos(gamma+eta)>c/s suffices by bounding the real cone angle
    # from the full sphere of c-length displacements at the wrist.
    gamma_sine=root(N(1)-C.square())
    Seta,Ceta=trig(S-90,True)
    return C*Ceta-gamma_sine*Seta-certificate.div(N(c),still)


def projection_leaf(model,box):
    scan=[(box,0)]
    margin=None
    work=0
    while scan:
        cell,depth=scan.pop()
        work+=1
        try:
            candidate=read_projection(model,cell)
        except (ArithmeticError,ValueError):
            candidate=None
        if candidate is not None and candidate.lo>0:
            margin=candidate.lo if margin is None else min(margin,candidate.lo)
        elif depth<14 and work<30_000:
            scan.extend((half,depth+1) for half in halves(cell))
        else:
            return None
    return margin


def reopen(model,row):
    if (io.reopen(row)!=row or row["schema"]!="uru.02g1.c07.local-guard.v1"
            or row["physical_id"]!=model.identity or row["wholly_connected_band"]!="not-verified"):
        raise ValueError("detached held-profile diagnostic")
    needed=read_domain(model)
    span=I(*map(Q,row["radius"]))
    pad=Q(1,2**44)
    if span.lo>needed.lo+pad or span.hi<needed.hi-pad:
        raise ValueError("shrunk admissible wrist-radius interval")
    # Expand both for calculation so a roundoff-level endpoint is retained.
    joined=I(min(span.lo,needed.lo),max(span.hi,needed.hi))
    derivative,root_sign=reader_extent(model,joined)
    independently_positive=(derivative.lo>0,root_sign.lo>0)
    if independently_positive!=(row["positive_root_derivative"],row["positive_root_branch"]):
        raise ValueError("optimistic held root diagnostic")
    wire=row["forward_partition"]
    margin=None
    if wire is not None:
        if not isinstance(wire,str) or not 1<=len(wire)<=25_000:
            raise ValueError("missing or excessively large held-profile partition")
        todo=[(joined,0)]
        for token in wire:
            if not todo:
                raise ValueError("orphan held-profile forward leaf")
            box,dep=todo.pop()
            if token=="/" and dep<16:
                todo.extend((child,dep+1) for child in reversed(halves(box)))
            elif token==".":
                portion=projection_leaf(model,box)
                if portion is None:
                    raise ValueError("unsupported held profile projection inequality")
                margin=portion if margin is None else min(margin,portion)
            else:
                raise ValueError("invalid held profile projection partition")
        if todo:
            raise ValueError("omitted held-profile forward subinterval")
    expected=("coupled-failure-band-connectivity" if wire is not None and all(independently_positive)
              else "root-or-forward-guard")
    if row["blocked_by"]!=expected:
        raise ValueError("held topology marked promoted by a local proof")
    return {"root_derivative_lower":str(derivative.lo),"root_branch_lower":str(root_sign.lo),
            "projection_lower":None if margin is None else str(margin),"first_unsupported":expected}


def comparison_inputs():
    # Select matched physical probes by geometry and range. Earlier scores
    # are not consulted in producing these controls.
    return {
        "D":("02",[(170,165,150),(170,165,165)],["-.93",".005",".42"]),
        "E":("10",[(160,165,165),(170,165,165)],["-.90",".01",".30"]),
        "F":("10",[(170,150,165),(170,165,165)],["-.90",".01",".30"]),
    }


def comparisons():
    result={}
    for track,(arm,stops,tip) in comparison_inputs().items():
        explored=[]
        for limits in stops:
            model=admits(profile(ARMS[arm],limits))
            p=tuple(map(Q,tip))
            disk=disk_cover.propose(model,p,budget=4096,max_depth=22)
            if not disk_cover.verify(model,p,disk):
                raise ValueError("matched probe direction disk failed")
            ray=points.blocked(model,p)
            record={"physical":model.physical,"physical_id":model.identity,"tip":list(map(str,p)),
                    "request":model.key(p),"disk":disk,"heading":ray}
            # Their limits and request are identical, production order does
            # not depend on either proposed direction.
            if disk["grade"]=="YES" and ray["grade"]=="NO":
                raise ValueError("matched stop probe has contradictory proofs")
            explored.append(record)
        result[track]=explored
    return result


def verify_comparisons(observed):
    from ..uru_02f3.directions import verify_heading
    if observed.keys()!=comparison_inputs().keys():
        return False
    for key,(arm,stops,tip) in comparison_inputs().items():
        for limits,row in zip(stops,observed[key],strict=True):
            model=admits(profile(ARMS[arm],limits))
            p=tuple(map(Q,tip))
            ray=row["heading"]
            if (row["physical"]!=model.physical or row["physical_id"]!=model.identity
                    or row["tip"]!=list(map(str,p)) or row["request"]!=model.key(p)
                    or not disk_cover.verify(model,p,row["disk"])):
                return False
            if ray["grade"]=="NO":
                if (row["disk"]["grade"]=="YES" or ray["proof"]["strict_status"]!="NO"
                        or not verify_heading(model.query(p),ray["ray"],ray["proof"])):
                    return False
            elif ray["grade"]!="OPEN":
                return False
    return True
