"""Variable-stop direction-disk evidence using the existing exact primitives."""
from fractions import Fraction as Q
from types import SimpleNamespace

from ..uru_02f._predicate_math import Interval as I, root
from ..uru_02f.request import digest
from ..uru_02f5c import disk
from ..uru_02f5c import verify_disk as cone
from .reader import constants


class VariableReader(cone.Reader):
    """Unit-vector readback independent of the producer's scaled determinants."""

    def __init__(self, model, tip):
        super().__init__({"abc":model.lengths,"p":tip,"sheet":1 if tip[0]>0 else -1})
        S,U,V=model.half_ranges
        self.s10=cone._trig(180-S)[1]
        self.c15,self.yaw_sine=cone._trig(180-U)
        self.s15=cone._trig(180-V)[1]

    def accepts(self,A,B,branch):
        sign, shoulder, wrist=branch
        lateral2=cone._clip(cone.ONE-A.square()-B.square(),0,1)
        ((ga,sa),(be,sb),diagonal)=self.triangle_data(A)
        radius2=I.point(self.r2)-lateral2.scale(self.c*self.c)
        axial=root(I.point(self.h2)-lateral2.scale(self.c*self.c))
        cw=cone._clip(cone._division(axial*diagonal+B.scale(self.c*self.z),radius2))
        sw=cone._clip(cone._division(diagonal.scale(self.z)-(axial*B).scale(self.c),radius2))
        sa,sb=sa.scale(sign),sb.scale(sign)
        if shoulder=="forward":
            legal=((cw*ga+sw*sa).scale(self.sheet)).lo>=0
        else:
            legal=cone._absolute_lower(sw*ga-cw*sa)>=self.s10.hi
        if not legal:
            return False
        forward=cone._clip(A*be+B*sb)
        if wrist=="forward":
            return forward.lo>=0
        if wrist=="pitch":
            return cone._absolute_lower(cone._clip(B*be-A*sb))>=self.s15.hi
        return (root(lateral2)*self.c15+forward*self.yaw_sine).lo>=0


def propose(model,tip,*,budget=768,max_depth=18):
    if not 4<=budget<=120000 or not 1<=max_depth<=24:
        raise ValueError("invalid parameter research disk limits")
    S,U,V=model.half_ranges
    static=SimpleNamespace(lengths=model.lengths,tip=tip,sheet=1 if tip[0]>0 else -1,
                           yaw=Q(13),band=(Q(120),Q(175)))
    cover=disk.Cover(static)
    cover.sin10=disk.constants(180-S)[1]
    cover.sin15=disk.constants(180-V)[1]
    cover.ss15=disk.constants(180-U)[1].square()
    cover.cc15=disk.constants(180-U)[0].square()
    frame={"method":"variable-direction-disk.v1","request":model.key(tip),
           "physical_id":model.identity,"work_budget":budget,"depth_budget":max_depth}
    if not all(cover.guards.values()):
        body={**frame,"grade":"OPEN","reason":"disk-guard-open","examined":0,"tree":""}
        return {**body,"sha256":digest(body)}
    pending=[(disk.AXIS,disk.AXIS,0)]
    tree=[]
    open_reason=None
    visited=0
    while pending:
        if visited==budget:
            open_reason="disk-work-budget"
            break
        A,B,level=pending.pop()
        visited+=1
        symbol,_=cover.classify(A,B)
        if symbol is not None:
            tree.append(symbol)
        elif level>=max_depth:
            open_reason="disk-depth-budget"
            break
        else:
            tree.append("/")
            pending.extend((a,b,level+1) for a,b in reversed(disk.split(A,B)))
    body={**frame,"grade":"YES" if open_reason is None else "OPEN","reason":open_reason,
          "examined":visited,"tree":"".join(tree) if open_reason is None else ""}
    return {**body,"sha256":digest(body)}


def verify(model,tip,packet):
    try:
        if (packet["sha256"]!=digest({k:v for k,v in packet.items() if k!="sha256"})
                or packet["physical_id"]!=model.identity or packet["request"]!=model.key(tip)
                or packet["method"]!="variable-direction-disk.v1"
                or not 4<=packet["work_budget"]<=120000 or not 1<=packet["depth_budget"]<=24
                or not 0<=packet["examined"]<=packet["work_budget"]):
            return False
        if packet["grade"]=="OPEN":
            return not packet["tree"] and packet["reason"] in (
                    "disk-work-budget","disk-depth-budget","disk-guard-open")
        if packet["grade"]!="YES" or packet["reason"] is not None or packet["examined"]!=len(packet["tree"]):
            return False
        m,M,sy,cy,_,_=constants(model)
        x,y,z=tip
        c=model.lengths[2]
        r=root(I.point(x*x+y*y+z*z))
        if ((sy.scale(abs(x))-cy.scale(abs(y))).lo<c or (r-I.point(c)).lo<m.hi
                or (r+I.point(c)).hi>M.lo):
            return False
        reader=VariableReader(model,tip)
        box=I(Q(-1),Q(1))
        pending=[(box,box,0)]
        for symbol in packet["tree"]:
            if not pending:
                return False
            A,B,depth=pending.pop()
            if symbol=="/" and depth<packet["depth_budget"]:
                pending.extend((a,b,depth+1) for a,b in reversed(cone._split(A,B)))
            elif symbol==".":
                if (A.square()+B.square()).lo<=1:
                    return False
            elif symbol in cone.BRANCH_TESTS:
                if not reader.checks_leaf(A,B,cone.BRANCH_TESTS[symbol]):
                    return False
            else:
                return False
        return not pending
    except (ArithmeticError,KeyError,TypeError,ValueError):
        return False
