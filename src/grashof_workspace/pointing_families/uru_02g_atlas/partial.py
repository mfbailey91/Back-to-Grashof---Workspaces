"""Targeted Typical aperture and Narrow reach-circle recovery experiments."""
from collections import Counter
from fractions import Fraction as Q
from gzip import GzipFile,decompress
from math import sqrt

import numpy as np

from ..uru_02f.request import Profile,Request
from ..uru_02f3.inner_alignment import BoundaryEngine
from ..uru_02f3.directions import heading,verify_heading
from ..uru_02f5c import reach,verify_reach
from ..uru_02f5d.reconstruct.sampling import Cartesian
from ..uru_02f5e import typical,typical_verify,typical_verify_grid
from ..uru_02f5e.contour_study import study
from ..uru_02f5e.reach_replay import record_for,verify_record
from ..uru_02f5e.registry import write
from . import reach_contact


LEVELS=(44,60,80)
SPARSE_PER_LEVEL=128
TARGETS=(("01-typical90","FL"),("01-typical90","RL"),("02-typical90","RL"),
         ("06-typical90","RL"),("01-narrow","RL"),("06-narrow","RL"),
         ("07-narrow","RL"),("08-narrow","RL"))


def bracket(profile,a,b,y,z,interval):
    def grade(r):
        return typical_verify.read_point(profile,(-r,y,z))[0]
    a,b=map(Q,(a,b))
    first,last=grade(a),grade(b)
    if (first,last) not in (("YES","NO"),("NO","YES")):
        return None
    for _ in range(40):
        if b-a<=interval:
            break
        middle=(a+b)/2
        actual=grade(middle)
        if actual=="OPEN":
            break
        if actual==first:
            a=middle
        else:
            b=middle
    return {"x_bracket":list(map(str,(-b,-a))),"grades":[last,first],"y":str(y),"z":str(z),
            "width":str(b-a),"task":"reach","side":"negative X"}


def aperture(profile):
    result=[]
    for y,z in ((0,0),(0,"1/1000"),(0,"1/100"),("1/1000",0),("-1/1000",0),("1/500","1/100")):
        y,z=map(Q,(y,z))
        low=bracket(profile,"1.03","1.12",y,z,Q(1,10**10))
        upper=bracket(profile,"1.12","1.18",y,z,Q(1,10**10))
        points=[]
        for x in map(Q,("-1.03","-1.12","-1.18")):
            pt=(x,y,z)
            packet=typical_verify.receipt(profile,pt)
            if not typical_verify.verify(profile,pt,packet):
                raise ValueError("independent reach aperture receipt did not reopen")
            points.append({"tip":list(map(str,pt)),"proof":packet})
        result.append({"y":str(y),"z":str(z),"first":low,"last":upper,"controls":points})
    return result


def coordinates(physics,mode,case,n):
    a,b,c=map(Q,physics["abc"])
    outer=float(a+b+c) if mode=="typical" else sqrt(float(a*a+b*b-a*b))+float(c)
    axes=[(-outer,outer)]*3
    if mode=="narrow":
        width=(outer-float(c))*0.225+float(c)
        axes[1]=(-width,width)
    grid=Cartesian.enclosed(axes,(n,)*3,denominator=1_000_000,padding=2)
    if case=="02-typical90":
        # Retain the full parent shell, adding local points across the measured
        # equatorial window and the nearby transverse corridor.
        level=LEVELS.index(n)
        local=(12_000,8_000,6_000)[level]
        extra=(np.arange(-1_202_000,-1_017_999,local),np.arange(-42_000,42_001,local),
               np.arange(-78_000,78_001,2*local))
        grid=Cartesian(tuple(np.unique(np.concatenate((tick,add,[0]))) for tick,add in zip(grid.ticks,extra,strict=True)),
                       grid.denominator)
    return grid


def recover_sparse(raw,physical,data,grid):
    engine=BoundaryEngine()
    indices=np.flatnonzero(data==ord("O"))
    chosen=indices[np.linspace(0,len(indices)-1,min(len(indices),SPARSE_PER_LEVEL),dtype=int)] if len(indices) else []
    proofs=[]
    one_sided=[]
    profile=Profile.create(physical["stops_deg"][:5],units="degrees")
    lengths=tuple(map(Q,physical["abc"]))
    for j in chosen:
        p=tuple(Q(int(i),grid.denominator) for i in raw[j])
        request=Request.from_profile(lengths,p,profile)
        sample={"abc":physical["abc"],"stops":physical["stops_deg"][:5],"p":list(map(str,p))}
        record=reach_contact.propose(physical,request,int(j))
        if record is not None:
            code=reach_contact.independently_read(physical,request,int(j),record)
        else:
            record=record_for(int(j),sample,request,engine)
            if record["grade"]=="O":
                for ray in reach_contact.one_sided_rays(physical,request):
                    heading_packet=heading(request,ray)
                    if heading_packet["strict_status"]=="YES" and verify_heading(request,ray,heading_packet):
                        record={**record,"grade":"Y","proof":{"ray":ray,"heading":heading_packet}}
                        one_sided.append(int(j))
                        break
            code=verify_record(record,int(j),sample,request)
        data[j]=ord(code)
        proofs.append(record)
    return {"recorded":len(proofs),"unattempted":len(indices)-len(proofs),
            "attempted_open":sum(row["grade"]=="O" for row in proofs),
            "strict_one_sided_indices":one_sided,
            "outer_contact_cases":sum(isinstance(row["proof"],dict) and "outer_contact" in row["proof"]
                                      for row in proofs),"rows":proofs}


def write_bytes(path,data):
    with path.open("xb") as stream,GzipFile(filename="",mode="wb",fileobj=stream,mtime=0) as blob:
        blob.write(data)


def compute(job):
    case,tag,physical,path=job
    path.mkdir()
    mode="narrow" if case.endswith("narrow") else "typical"
    levels={}
    def builder(level):
        grid=coordinates(physical,mode,case,level)
        shape=tuple(map(len,grid.ticks))
        raw=grid.coordinates()
        if mode=="typical":
            codes=typical_verify_grid.read_grid(physical,raw,grid.denominator)
            i=0 if tag=="RL" else 1
            grade=codes[i].reshape(shape)
            estimate=np.broadcast_to(typical.margins(physical,*grid.matrices())[i],shape)
            field=grade==ord("Y")
            known=grade!=ord("O")
            # The continuous rule is independently verified at each center.
            # Roundoff in its separate plotting margin must not punch holes.
            # The binary contour is reported as a numerical level approximation.
            extras={"float_sign_conflicts":int((known&((estimate>=0)!=field)).sum()),
                    "interpolation":"binary sign centers"}
        else:
            jobs=(tuple(map(Q,physical["abc"])),Profile.create(physical["stops_deg"][:5],units="degrees"),
                  raw,grid.denominator)
            proposals=reach.candidate_codes(*jobs)
            codes=verify_reach.read_codes(*jobs,proposals)
            extras=recover_sparse(raw,physical,codes,grid)
            grade=codes.reshape(shape)
            field=grade==ord("Y")
            known=grade!=ord("O")
            write_bytes(path/f"L{level}-circle-choices.u16.gz",proposals.astype("<u2").tobytes())
        counts=dict(Counter(map(chr,grade.flatten())))
        codefile=f"L{level}-grades.txt.gz"
        write_bytes(path/codefile,grade.tobytes())
        levels[str(level)]={"coordinates":grid.wire(),"shape":shape,"counts":counts,
                            "known":int(known.sum()),"code_file":codefile,"targeted":extras}
        return grid,field,known
    mesh,info=study(builder,LEVELS,binary=True)
    contacts=aperture(physical) if case=="02-typical90" else None
    report={"mode":mode,"stage_levels":levels,"chart_analysis":info,"reach_aperture":contacts,
            "counts":{"queries":sum(sum(x["counts"].values()) for x in levels.values()),
                      "open":sum(x["counts"].get("O",0) for x in levels.values())}}
    write(path/"study.json",report)
    return mesh,report


def recheck_lattices(case,tag,physical,directory,study):
    mode="narrow" if case.endswith("narrow") else "typical"
    if set(study["stage_levels"])!=set(map(str,LEVELS)) or study["mode"]!=mode:
        raise ValueError("targeted reconstruction lost a programmed level")
    for level in LEVELS:
        registered=study["stage_levels"][str(level)]
        xyz=coordinates(physical,mode,case,level)
        shape=tuple(map(len,xyz.ticks))
        if registered["coordinates"]!=xyz.wire() or registered["shape"]!=list(shape):
            raise ValueError("targeted reconstruction lattice changed")
        points=xyz.coordinates()
        if mode=="typical":
            i=0 if tag=="RL" else 1
            grade=typical_verify_grid.read_grid(physical,points,xyz.denominator)[i]
        else:
            profile=Profile.create(physical["stops_deg"][:5],units="degrees")
            lengths=tuple(map(Q,physical["abc"]))
            choices=np.frombuffer(decompress((directory/f"L{level}-circle-choices.u16.gz").read_bytes()),dtype="<u2")
            if len(choices)!=len(points):
                raise ValueError("misaddressed position certificate roster")
            grade=verify_reach.read_codes(lengths,profile,points,xyz.denominator,choices)
            unresolved=np.flatnonzero(grade==ord("O"))
            expected=(unresolved[np.linspace(0,len(unresolved)-1,min(len(unresolved),SPARSE_PER_LEVEL),
                           dtype=int)] if len(unresolved) else [])
            rows=registered["targeted"]["rows"]
            if (registered["targeted"]["recorded"]!=len(rows) or
                registered["targeted"]["unattempted"]!=len(unresolved)-len(rows) or
                registered["targeted"]["attempted_open"]!=sum(r["grade"]=="O" for r in rows)):
                raise ValueError("targeted position attempt count moved")
            marked=registered["targeted"]["strict_one_sided_indices"]
            if len(set(marked))!=len(marked) or not set(marked)<={r["index"] for r in rows}:
                raise ValueError("misaddressed near-contact directed discovery")
            for i,record in zip(expected,rows,strict=True):
                p=tuple(Q(int(v),xyz.denominator) for v in points[i])
                q=Request.from_profile(lengths,p,profile)
                raw={"abc":physical["abc"],"stops":physical["stops_deg"][:5],"p":list(map(str,p))}
                if isinstance(record["proof"],dict) and "outer_contact" in record["proof"]:
                    grade[i]=ord(reach_contact.independently_read(physical,q,int(i),record))
                else:
                    if i in marked and (record["grade"]!="Y" or "ray" not in record["proof"]
                        or record["proof"]["ray"] not in reach_contact.one_sided_rays(physical,q)):
                        raise ValueError("one-sided reach search claim detached from geometry")
                    grade[i]=ord(verify_record(record,int(i),raw,q))
            if registered["targeted"]["outer_contact_cases"]!=sum(
                isinstance(row["proof"],dict) and "outer_contact" in row["proof"] for row in rows):
                raise ValueError("outer contact proof denominator changed")
        actual=decompress((directory/registered["code_file"]).read_bytes())
        if actual!=grade.tobytes() or Counter(map(chr,actual))!=Counter(registered["counts"]):
            raise ValueError("targeted lattice receipts or grades changed")
    if study["reach_aperture"] is not None and (case!="02-typical90" or study["reach_aperture"]!=aperture(physical)):
        raise ValueError("Typical aperture lost exact reach bracket")
