"""Reopen D07 domain bounds, signs, stored witnesses and limited diagnostics."""
from fractions import Fraction as Q
from itertools import product

from ..uru_02f._predicate_math import Interval as I, root, trig
from ..uru_02f3.directions import verify_heading
from ..uru_02f5g import disk_cover, points
from ..uru_02f5g.reader import constants, quotient
from ..uru_02f5g.scope import ARMS, admits, profile
from ..uru_02g1 import parameter_experiments as earlier
from .topology_math import (
    COUPLED_SCHEMA, DISK_POLICY, EDGES, TERMS, WIRE_GRID, WRIST_PAIRS, WRIST_SCHEMA,
)


N = I.point


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fits(raw, bound):
    lo,hi=map(Q,raw)
    return raw==[str(lo),str(hi)] and lo<=bound.lo<=bound.hi<=hi and hi-lo<=bound.hi-bound.lo+Q(6,WIRE_GRID)


def Mbound(left,right):
    return I(max(left.lo,right.lo),max(left.hi,right.hi))


def backward(lengths, span):
    a,b,_=lengths
    return (quotient(N(a*a-b*b),span)-span).scale(1/(2*b))


def radial_root(lengths, cosine):
    a,b,_=lengths
    delta=a*a-b*b
    bd=cosine.scale(b)
    return quotient(N(delta),root(N(delta)+bd.square())+bd)


def admit_disk(model, tip, disk):
    require(disk["grade"]=="YES" and disk["work_budget"]==DISK_POLICY["budget"]
            and disk["depth_budget"]==DISK_POLICY["max_depth"] and disk_cover.verify(model,tip,disk),
            "unproved independent component witness")


def read_matched(observed):
    """C07's six controls require real affirmative disks under the archived policy."""
    required=earlier.comparison_inputs()
    require(set(observed)==set(required),"missing matched-stop controls")
    count=0
    for lane,(arm,stops,wire_tip) in required.items():
        p=tuple(map(Q,wire_tip))
        require(isinstance(observed[lane],list) and len(observed[lane])==len(stops)==2,
                "missing matched-stop pair")
        for q,row in zip(stops,observed[lane],strict=True):
            model=admits(profile(ARMS[arm],q))
            require(set(row)=={"physical","physical_id","tip","request","disk","heading"}
                    and row["physical"]==model.physical and row["physical_id"]==model.identity
                    and row["tip"]==list(map(str,p)) and row["request"]==model.key(p),
                    "matched-stop proof attached to the wrong physical request")
            require(row["disk"]["grade"]=="YES","matched-stop disk must prove full pointing")
            admit_disk(model,p,row["disk"])
            require(row["heading"]==points.blocked(model,p) and row["heading"]["grade"]=="OPEN",
                    "matched-stop complementary heading search changed or conflicts")
            count+=1
    return count


def read_wrist(model, packet):
    """Independently check a full-shoulder domain and both component witnesses."""
    S,U,V=model.half_ranges
    require(S==180 and (U,V) in WRIST_PAIRS,"only exact full shoulder permits this topology rule")
    require(set(packet)=={"schema","task","physical_id","method","bounds","endpoint","components",
                          "attainment","witnesses"} and packet["schema"]==WRIST_SCHEMA
            and packet["physical_id"]==model.identity and packet["task"]=="full-pointing"
            and packet["endpoint"]=="closed" and packet["components"]==2,
            "invalid continuous topology record")
    a,b,c=model.lengths
    require(a>b>c>0,"invalid asymmetric physical linkage")
    m,M,_,_,h0,_=constants(model)
    Z,C5=trig(V-90,True)
    _,C4=trig(U-90,True)
    threshold=C4*C5
    s0=radial_root(model.lengths,C5)
    outer=M-N(c)
    common={"elbow_inner":m,"elbow_outer":M,"yaw_floor":h0,"outward_wrist_floor":s0,
            "wrist_cosine_threshold":threshold,"r_outer":outer}
    radius_min=Mbound(Mbound(m+N(c),h0),s0+N(c))
    attained=False
    if model.lengths in (ARMS["02"],ARMS["10"]):
        lower=max(m.lo,h0.lo-c,s0.lo)
        require(a-b<lower<M.hi<a+b,"uncertain full-shoulder wrist interval")
        # t=(K/s-s)/(2b) strictly decreases for K>0.
        dif=threshold-Mbound(backward(model.lengths,N(lower)),-backward(model.lengths,N(M.hi)))
        require(dif.lo>0,"two-elbow wrist separation lacks a strict margin")
        common.update({"r_inner":radius_min,"wrist_separation":dif})
        method="uniform-wrist-separation"
        x=Q("1.2")
    else:
        require(model.lengths==ARMS["06"],"wrist strip outside its ordered arm")
        K=a*a-b*b
        H=a*a+b*b
        require(M.hi*M.hi<K and 0<Z.lo<Z.hi<1 and 0<C4.lo<C4.hi<1,
                "convex wrist strip prerequisite failed")
        # The positive-definite denominator verifies that t(s*)=L/sqrt(L²+Z²);
        # comparison below also establishes s0<s* before evaluating extrema.
        length=root(threshold.square()+Z.square())
        cap=radial_root(model.lengths,quotient(threshold,length))
        require(m.hi<s0.lo<s0.hi<cap.lo<cap.hi<M.lo and s0.lo+c>h0.hi,
                "the wrist-limited radius is not the active shell floor")
        require(cap.hi**2*H<K*K and cap.hi**2<H and 0<length.lo<length.hi<1,
                "the second radial bound has no convex endpoint proof")
        r0=s0+N(c)
        # Use the plane/lateral decomposition at equality to derive the
        # second radius independently of the producer's cosine-law sum.
        lateral=root(N(1)-length.square())
        r_star2=(cap+length.scale(c)).square()+lateral.square().scale(c*c)
        r_star=root(r_star2)
        gap=r_star2-r0.square()
        require(gap.lo>0 or gap.hi<0,"ordering of wrist endpoints is unproved")
        attained=gap.lo>0
        radius_min=r_star if attained else r0
        common.update({"r_inner":radius_min,"strip_rear_span":length,"strip_wrist_upper":cap,
                       "outward_radius":r0,"second_radius":r_star,"second_minus_outward_squared":gap})
        if attained:
            require(C4.hi<1 and Z.lo>0 and h0.lo>c,"strict attainment strip not established")
        method="double-wrist-strip" if attained else "outward-wrist-floor"
        x=Q("1.268") if attained else Q("1.267")
    require(packet["method"]==method and packet["attainment"]==(
            "connected-open-planar-shoulder-normal-strip" if attained else None),
            "scope, strict attainment or existence of the two components changed")
    require(set(packet["bounds"])==set(common)
            and all(fits(packet["bounds"][key], expected) for key,expected in common.items()),
            "analytical radius or its enclosures changed")
    require(radius_min.hi<x<outer.lo and x>h0.hi,"component witness outside verified radial shell or yaw wedge")
    require(isinstance(packet["witnesses"],list) and len(packet["witnesses"])==2,"expected both signed witnesses")
    for sign,row in zip((-1,1),packet["witnesses"],strict=True):
        tip=(sign*x,Q(0),Q(0))
        require(row["tip"]==list(map(str,tip)), "signed component witness changed")
        admit_disk(model,tip,row["disk"])
    return {"components":2,"method":method,"attainment":attained}


def read_heading_controls(rows):
    require(len(rows)==6,"incomplete near-contact directed controls")
    for pair,S in zip((rows[:2],rows[2:4],rows[4:]),(160,170,180),strict=True):
        model=admits(profile(ARMS["06"],(S,150,150)))
        tip=(Q("1.267"),Q(0),Q(0))
        for item,ray,grade in zip(pair,((1,0,0),(2419,900,0)),("YES","NO"),strict=True):
            require(item["physical_id"]==model.identity and item["tip"]==list(map(str,tip))
                    and item["ray"]==list(ray) and item["proof"]["strict_status"]==grade
                    and verify_heading(model.query(tip),ray,item["proof"]),
                    "outward alone does not admit the arm 06 near-contact case")


def chord_area(model,x):
    a,b,_=model.lengths
    return root((N((a+b)**2)-x)*(x-N((a-b)**2)))


def radius_of_tip(model,wrist,p,t):
    a,b,c=model.lengths
    x=wrist.square()
    cosine=(x-N(a*a+b*b)).scale(1/(2*a*b))
    sine=chord_area(model,x).scale(1/(2*a*b))
    # The original elbow-angle equation is affine in the two wrist
    # coordinates, so its extrema on their rectangle are at the corners.
    values=[N(a*a+b*b+c*c-2*b*c*P)+(cosine.scale(b-c*P)+sine.scale(c*T)).scale(2*a)
            for P,T in product((p.lo,p.hi),(t.lo,t.hi))]
    return I(min(v.lo for v in values),max(v.hi for v in values))


def read_edge(model,name,j):
    _,U,V=model.half_ranges
    sv,cv=trig(V-90,True)
    _,cu=trig(U-90,True)
    if name in ("lower-bend","upper-bend"):
        return cv*(cu+(N(1)-cu)*j), -sv if name=="lower-bend" else sv
    t=(j-N(Q(1,2)))*sv.scale(2)
    p=root(N(1)-t*t) if t.lo*t.hi>0 else root(N(1)-t.square())
    return p if name=="planar" else cu*p,t


def reopen_heights(model,s,P,T):
    a,b,c=model.lengths
    S,_,_=model.half_ranges
    sine,cosine=trig(S-90,True)
    ranges=[[],[]]
    # Cover the entire inverse root enclosure, then evaluate the affine
    # dependence on the two wrist coordinates by its four exact corners.
    # This avoids reusing the producer's propagated height calculation.
    step=(s.hi-s.lo)/16
    for i in range(16):
        piece=I(s.lo+step*i,s.lo+step*(i+1))
        x=piece.square()
        g=quotient(x+N(a*a-b*b),piece.scale(2*a))
        d=quotient(chord_area(model,x),piece)
        k=quotient(N(a*a-b*b)-x,piece.scale(2*b))
        for p,t in product((P.lo,P.hi),(T.lo,T.hi)):
            axial=piece+(k.scale(p)+d.scale(t/(2*b))).scale(c)
            meridian=(d.scale(p/(2*b))-k.scale(t)).scale(c)
            z_center=axial*d.scale(1/(2*a))+meridian*g
            z_delta=axial*g-meridian*d.scale(1/(2*a))
            for j,sign in enumerate((-1,1)):
                ranges[j].append(z_center*cosine+z_delta*sine.scale(sign))
    return [I(min(z.lo for z in values),max(z.hi for z in values)) for values in ranges]


def backward_probe_read(model, row, tip_radius, h0):
    require(set(row)=={"radius","shoulder_offset_deg","wrist_radius","absolute_height",
                       "yaw_maximum_height","outside_yaw_wedge"}
            and row["radius"]==str(tip_radius) and row["shoulder_offset_deg"]=="-5",
            "foreign planar backward diagnostic")
    a,b,c=model.lengths
    r=N(tip_radius)
    # The plane-root equation for a backward tool is the ordinary
    # two-link triangle with the last link shortened by c.
    e_cos=(r.square()-N(a*a+(b-c)**2)).scale(1/(2*a*(b-c)))
    e_sin=root(N(1)-e_cos.square())
    s=root(N(a*a+b*b)+e_cos.scale(2*a*b))
    cg=quotient(N(a)+e_cos.scale(b),s)
    sg=quotient(e_sin.scale(b),s)
    c2=cg.square()-sg.square()
    s2=(cg*sg).scale(2)
    cm,sm=trig(-Q(5),True)
    pitch_s=s2*cm+c2*sm
    pitch_c=c2*cm-s2*sm
    # The five-degree offset is on the other elbow's shoulder. The
    # constructed wrist's shoulder therefore has the extra 2 gamma.
    height=(N(a)+e_cos.scale(b-c))*pitch_s-e_sin.scale(b-c)*pitch_c
    cap=root(r.square()-h0.square())
    require(fits(row["absolute_height"],height) and fits(row["yaw_maximum_height"],cap)
            and fits(row["wrist_radius"],s) and row["outside_yaw_wedge"]==(height.lo>cap.hi),
            "plane-root witness or yaw lift changed")


def read_coupled(model,row):
    S,U,V=model.half_ranges
    require(set(row)=={"schema","physical_id","derivative_guard","radius_of_wrist","cosine_separation",
                       "eliminated","remaining","radial_cell","directed_assembly_pair","tracked_cells",
                       "angle_bounds","angle_screen","planar_five_degree"} and S in (160,170) and U in (150,165) and V in (150,165)
            and row["schema"]==COUPLED_SCHEMA and row["physical_id"]==model.identity,
            "coupled evidence for the wrong physical task")
    derivation=earlier.reopen(model,row["derivative_guard"])
    m,M,_,_,h0,needed=constants(model)
    a,b,c=model.lengths
    K=a*a-b*b
    lo,hi=map(Q,row["radius_of_wrist"])
    expected=max(needed.lo,h0.lo-c)
    require(abs(lo-expected)<Q(1,2**51) and abs(hi-M.hi)<Q(1,2**51),
            "changed full accessible wrist interval")
    ends=(min(lo,expected),max(hi,M.hi))
    cos_eta=trig(180-S,True)[0]
    # Multiply by positive s. The residual s²−2a cos(eta)s+K is
    # convex and maximized at an endpoint, independently of the producer.
    should=max(s*s-2*a*cos_eta.lo*s+K for s in ends)<0
    gap=cos_eta-N(max((s+K/s)/(2*a) for s in ends))
    require(fits(row["cosine_separation"],gap),"unsupported shoulder separation margin")
    # Recheck the inherited sufficient wrist proof via the reader's
    # exact endpoint and padded-derivative forms.
    bound=trig(180-U,True)[0]*trig(180-V,True)[0]
    no_wrist=max(backward(model.lengths,N(ends[0])).hi,-backward(model.lengths,N(ends[1])).lo)<bound.lo
    if not no_wrist and model.lengths==ARMS["06"] and min(U,V)>=165:
        cut=Q("1.05")
        A=quotient((needed+N(c)).square()-N(c*c+cut**2),N(2*c*cut))
        no_wrist=(backward(model.lengths,N(cut)).hi<bound.lo
                  and backward(model.lengths,N(ends[1])).lo>0 and needed.hi<cut
                  and A.lo>Q(".70") and 1/c+1/needed.lo<6 and bound.lo>Q(".93")
                  and (1+K/cut**2)/(2*b)>Q("1.9")
                  and Q(".70")*Q(".93")*Q("1.9")>6*(1-Q(".93")**2))
    allowed=[key for key,permit in (("shoulder-shoulder",should),("wrist-wrist",no_wrist)) if permit]
    remaining=[key for key in TERMS if key not in allowed]
    require(row["eliminated"]==allowed and row["remaining"]==remaining,
            "insufficient guard to remove a paired obstruction")
    r=I(*map(Q,row["radial_cell"]))
    far=(M.lo-c)*1000//1
    require(r==I(Q(far-2,1000),Q(far-1,1000)) and r.lo>max(h0.hi,needed.hi+c),
            "changed event radial cell or incorrectly admitted shell")
    require(row["directed_assembly_pair"]==["positive-elbow-shoulder","negative-elbow-wrist"],
            "unbound mixed assembly pair")
    cap=root(r.square()-h0.square())
    positive_derivative=Q(derivation["root_derivative_lower"])>0
    require(positive_derivative and Q(derivation["root_branch_lower"])>0,
            "inverse wrist root is not unique on the stated domain")
    inner=max(needed.hi,h0.hi-c)
    require(len(row["tracked_cells"])==len(EDGES),"incomplete family of wrist edge cells")
    for name,cell in zip(EDGES,row["tracked_cells"],strict=True):
        require(set(cell)=={"edge","parameter","inverse_root","contact_heights","cap_order","first_limit"}
                and name==cell["edge"] and cell["parameter"]==["7/16","9/16"],"wrong physical wrist edge cell")
        P,T=read_edge(model,name,I(Q(7,16),Q(9,16)))
        room="lower-endpoint-overlap" if radius_of_tip(model,N(inner),P,T).hi>=r.lo*r.lo else (
             "upper-endpoint-overlap" if radius_of_tip(model,N(M.lo),P,T).lo<=r.hi*r.hi else None)
        require(room==cell["first_limit"],"changed radial endpoint inequality")
        if room:
            require(cell["inverse_root"] is None and cell["contact_heights"] is None and cell["cap_order"] is None,
                    "root claimed despite the absent endpoint enclosure")
        else:
            wrist=I(*map(Q,cell["inverse_root"]))
            require(lo<wrist.lo<wrist.hi<hi
                    and radius_of_tip(model,N(wrist.lo),P,T).hi<r.lo*r.lo
                    and radius_of_tip(model,N(wrist.hi),P,T).lo>r.hi*r.hi,
                    "inverse elbow root not bracketed for the full parameter cell")
            orders=[]
            for raw,value in zip(cell["contact_heights"],reopen_heights(model,wrist,P,T),strict=True):
                lower,upper=map(Q,raw)
                require(lower<=value.lo<=value.hi<=upper,"wrong mixed shoulder height bound")
                order=("above-yaw-cap" if lower>cap.hi else "below-yaw-cap" if upper < -cap.hi else
                       "within-yaw-height-range" if max(abs(lower),abs(upper))<=cap.lo else "yaw-crossing-unisolated")
                orders.append(order)
            require(orders==cell["cap_order"],"unsupported local order against the yaw height")
    planar=row["planar_five_degree"]
    if model.lengths==ARMS["02"]:
        backward_probe_read(model,planar,r.hi,h0)
    else:
        require(planar is None,"planar shortcut outside its research domain")
    cosmin=root(N(K)).scale(1/a)
    latitude=quotient(cap,r)
    # Reopen every displayed bound with the same declared physical radius endpoint.
    def cosine(v):
        return N((v+K/v)/(2*a))
    near=min(hi,max(lo,root(N(K)).lo))
    checks={"cosine_at_radius_min":cosine(lo),"cosine_at_radius_max":cosine(hi),
            "cosine_near_stationary_symmetry":cosine(near),"cosine_global_lower":cosmin,
            "sin_latitude_cap":latitude}
    require(set(checks)==set(row["angle_bounds"]) and all(fits(row["angle_bounds"][key],v) for key,v in checks.items()),
            "changed shoulder-angle or latitude evidence")
    angle_screen={"gamma_strictly_between_43_and_49":trig(Q(49),True)[0].hi<cosmin.lo and
                  max(cosine(v).hi for v in ends)<trig(Q(43),True)[0].lo,
                  "latitude_strictly_below_45":(M.hi-c)*trig(Q(45),True)[0].hi<h0.lo}
    require(row["angle_screen"]==angle_screen,"unsupported shoulder-angle or latitude screen")
    return {"eliminated":allowed,"remaining":remaining,"root_derivative":derivation["root_derivative_lower"],
            "angle_screen":angle_screen,
            "first_unsupported":"same-direction mixed-band event extrema and clipped incidence",
            "radial_cell":r.json(),"assembly_pair":row["directed_assembly_pair"]}
