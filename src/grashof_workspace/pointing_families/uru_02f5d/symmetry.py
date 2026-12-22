"""Transport complete disk trees and actual directed exclusions in two signed reflections."""
from fractions import Fraction

from ..uru_02f.request import digest
from ..uru_02f3.directions import heading
from ..uru_02f3.rays import SCHEMA as SQUARED_RAY
from ..uru_02f5c.disk_geometry import geometry
from ..uru_02f.request import FULL_POINTING
from .scope import centered, receipt

SWAP=str.maketrans("abcdefghijkl","ghijklabcdef")


def configuration(source,target):
    left,right=centered(source),centered(target)
    if left is None or left!=right:
        return None
    a,b,c=source.query.exact_target
    x,y,z=target.query.exact_target
    if a!=x or abs(b)!=abs(y) or abs(c)!=abs(z):
        return None
    return (-1 if b!=y else 1,-1 if c!=z else 1)


def flip_tree(values):
    def read(iterator):
        node=next(iterator)
        if node!="/":
            return node.translate(SWAP)
        children=[read(iterator) for _ in range(4)]
        return "/"+children[2]+children[3]+children[0]+children[1]
    nodes=iter(values)
    answer=read(nodes)
    if next(nodes,None) is not None:
        raise ValueError("disk tree has trailing symbols")
    return answer


def transport(source,target,evidence):
    signs=configuration(source,target)
    if signs is None or signs==(1,1):
        return None
    y,z=signs
    if evidence["kind"]=="disk" and evidence["grade"]=="YES":
        packet=evidence["proof"]
        model=geometry(target)
        if not model or packet["unresolved"] or any(c in "?_" for c in packet["tree"]):
            return None
        body={**{k:v for k,v in packet.items() if k!="sha256"},"physical_id":target.identity,
              "geometry":model.wire(),"tree":flip_tree(packet["tree"]) if z<0 else packet["tree"]}
        proof={**body,"sha256":digest(body)}
        result={"kind":"disk","grade":"YES","proof":proof}
    else:
        ray=evidence.get("ray")
        if evidence["kind"] not in ("ray","fallback") or evidence["grade"]!="NO" or ray is None:
            return None
        if isinstance(ray,dict):
            if ray.get("schema")!=SQUARED_RAY:
                return None
            sx,sy,sz=map(Fraction,ray["squares"])
            new_ray={"schema":SQUARED_RAY,"squares":[str(sx),str(sy*y),str(sz*z)]}
        else:
            rx,ry,rz=map(Fraction,ray)
            new_ray=[str(rx),str(ry*y),str(rz*z)]
        proof=heading(target,new_ray)
        if proof["strict_status"]!="NO":
            return None
        result={"kind":"ray","grade":"NO","proof":proof,"ray":new_ray}
    return receipt(target,{**result,"method":"signed-reflection","source":source.identity,
                   "source_query":source.task_id(FULL_POINTING),"reflections":[y,z],
                   "source_proof":digest(evidence["proof"]),"source_receipt":digest(evidence)})
