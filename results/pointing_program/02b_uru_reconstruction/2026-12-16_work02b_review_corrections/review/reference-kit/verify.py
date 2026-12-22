"""Independent check for the five-stop fixture. Run with the reviewed src on PYTHONPATH."""
from pathlib import Path
import csv, math, json, sys
import numpy as np
from grashof_workspace.pointing_families.source import fk

root, out = Path(sys.argv[1]), Path(sys.argv[2])
rel = root/'results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_verified_release'
arms={t['id']:tuple(map(float,[t['a'],t['b'],t['c']])) for t in csv.DictReader((rel/'meshes/atlas.csv').open())}
results=[]
for line in (out/'evidence.jsonl').open():
    r=json.loads(line)
    flag={'excluded_distance':'excluded','recovered_yes':'wrist','excluded_refinement':'refine','unknown':'unknown'}[r['decision']]
    if flag=='refine':
        d=r['detail']
        assert d['verdict']=='no' and d['boxes']==2*(d['wristLeaves']+d['distanceLeaves'])-1
    assert flag!='unknown'
    results.append([r['id'],*r['indices'],flag,r['min'],r['max'],r['hit']['q'] if r['hit'] else None])
qlo,qhi=np.radians([[-60,-135,15,-165,-165],[60,120,145,165,165]])
# Independent relaxed distance via the polar image of the 2R patch. The closest
# point is in its interior or on a circular arc. q3 stays strictly between 0 and pi.
def closest(p,a,b):
    x,y,z=p.T
    def wrap(u):
        return (u+np.pi)%(2*np.pi)-np.pi
    def arc(dx,dy,r,lo,hi):
        u=wrap(np.arctan2(dy,dx)-(lo+hi)/2)
        gap=np.maximum(0.,np.abs(u)-(hi-lo)/2)
        D=np.hypot(dx,dy)
        return (D-r)**2+4*D*r*np.sin(gap/2)**2
    def planar(X,Y):
        e0,e1=qlo[2],qhi[2]
        s0,s1=qlo[1],qhi[1]
        def radius(e):return np.hypot(a+b*np.cos(e), b*np.sin(e))
        def offset(e):return np.arctan2(b*np.sin(e),a+b*np.cos(e))
        R=np.hypot(X,Y)
        q3=np.arccos(np.clip((R*R-a*a-b*b)/(2*a*b),-1,1))
        q2=wrap(np.arctan2(Y,X)-offset(q3))
        inside=(R>=radius(e1))&(R<=radius(e0))&(q2>=s0)&(q2<=s1)
        edges=[arc(X,Y,radius(e),s0+offset(e),s1+offset(e)) for e in [e0,e1]]
        edges.extend(arc(X-a*np.cos(s),Y-a*np.sin(s),b,s+e0,s+e1) for s in [s0,s1])
        return np.where(inside,0.,np.minimum.reduce(edges))
    # For fixed s,e the squared distance is affine in X. Both ends suffice.
    r=np.hypot(x,y)
    def extreme(x):
        return np.where(x>=r*.5,r,.5*x+np.sqrt(3)/2*abs(y))
    return np.sqrt(np.minimum.reduce([np.maximum(0.,r*r-X*X)+planar(X,-z) for X in (extreme(x),-extreme(-x))]))
def check_obj(path,lo):
    v=[];f=[]
    for line in path.open():
        if line.startswith("v "):v.append(list(map(float,line.split()[1:])))
        if line.startswith("f "):f.append(list(map(int,line.split()[1:])))
    p=np.array(v)[np.array(f)-1].mean(axis=1)
    radii=np.linalg.norm(p,axis=1)
    return dict(faces=len(f),impossible_centroids=int((radii<lo-1e-10).sum()),min_radius=float(radii.min()),face_number=int(radii.argmin()+1),center=p[radii.argmin()].tolist())
report={}; maxerr=0; gap=math.inf; min_discrep=0
for idd,l in arms.items():
    rows=[row for row in results if row[0]==idd]
    step=2*(sum(l)*1.035)/52
    p=np.array([r[1:4] for r in rows])*step
    ref=closest(p,*l[:2]); base=np.array([row[5] for row in rows])
    diff=float(np.max(abs(ref-base)))
    assert diff<1e-11, (idd,diff)
    min_discrep=max(min_discrep,diff)
    excluded=np.array([row[4]=='excluded' for row in rows])
    assert np.all(excluded==(ref>l[2]+1e-9))
    gap=min(gap,float(np.min(ref[excluded]-l[2])))
    excluded_count=int(excluded.sum()); recovered=0
    for i,r in enumerate(rows):
        if r[4] not in ('direction','wrist'):continue
        q=np.array(r[7]); assert np.all(q>=qlo) and np.all(q<=qhi), (idd,q)
        e=np.linalg.norm(fk('A',l,q).position-p[i]); assert e<1e-10
        maxerr=max(maxerr,float(e));recovered+=1
    report[idd]={'unknown':len(rows),'new_witnesses':recovered,'distance_exclusions':excluded_count,'remaining_for_subdivision':len(rows)-excluded_count-recovered}
L=2*math.cos(math.radians(23)); U=2*math.cos(math.radians(22.5))
report['control']={'thin_min_radius':L-.001,'thin_reach_lower_bound':2*math.pi/3*((U+.001)**3-(L-.001)**3)}
for name in ['thin_two_stop_full_pointing.obj','thin_two_stop_reachable_established.obj']:
    report['control'][name]=check_obj(rel/'meshes/meshes'/name,L-.001)
report['verification']={'max_FK_error':maxerr,'minimum_rejection_margin':gap,'max_distance_disagreement':min_discrep}
print(json.dumps(report,indent=2))
(out/'verification.json').write_text(json.dumps(report,indent=2))
