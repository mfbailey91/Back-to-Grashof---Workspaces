#!/usr/bin/env python3
"""Generate and replay the registered 02F.5A Pointing Workspace Atlas."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from fractions import Fraction as Q
from functools import cache
import gzip
from itertools import product
import json
from pathlib import Path

from grashof_workspace.pointing_families.uru_02f._predicate_math import Interval, trig
from grashof_workspace.pointing_families.uru_02f.request import Request, digest, encoded
from grashof_workspace.pointing_families.uru_02f3.bridge import reopen_point
from grashof_workspace.pointing_families.uru_02f3.circles import circle, verify_circle
from grashof_workspace.pointing_families.uru_02f3.rays import sqrt_interval
from grashof_workspace.pointing_families.uru_02f4.spatial import cube, verify_cube
from grashof_workspace.pointing_families.uru_02f5.spatial import evaluate, profile_theorem
from grashof_workspace.pointing_families.uru_02f5.verify import verify, verify_profile
from grashof_workspace.pointing_families.uru_02f5a import axial, boundary, reversal
from grashof_workspace.pointing_families.uru_02f5a.independent import verify_axial, verify_cut, verify_reversal
from serve_uru_02f3 import canonical, point_wire
from serve_uru_02f5a import SuccessorPointwise

SCHEMA="uru.02f5a.workspace.v1"
DEN=10000
ORDER=("x","y","z")
PAIRS={"P046":"P154","P047":"P155","P001":"P163"}
PAIRS.update({other:key for key,other in tuple(PAIRS.items())})
PRESETS={"P046":((30,12,28),(400,200,400)), "P047":((100,8,20),(100,25,200)),
         "P001":((45,10,45),(400,400,400)), "W5":((84,10,20),(125,20,200))}
FEATURED=tuple(PAIRS)+("W5-13","W5-14","W5-15")
METHODS={"Y":"Wrist disk fails yaw containment","I":"Inside the elbow shell",
         "E":"Outside the elbow shell","R":"Verified reversal obstruction",
         "F":"Finite two-elbow proof","G":"Finite guards are inconclusive",
         "D":"Directed contact unresolved","C":"Verified coupled exclusion",
         "S":"Checked full-sphere solve","L":"Verified thin local region",
         "B":"Checked point exclusion","U":"Position not independently computed"}
ORDERED_CODES={"yaw-wedge-excluded":"Y","inner-shell-excluded":"I","outer-shell-excluded":"E",
               "profile-shell-empty":"I","profile-yaw-empty":"Y","finite-two-elbow-containment":"F",
               "finite-guard-open":"G","directed-bound-open":"D"}
W_STOPS=[[-170,170],[[-140,-100],[100,140]],[-165,165],[-165,165]]
GUIDE_DIRECTIONS={"A01":[-1,0,0],"A02":[-1,0,0],"A03":[-1,0,0],"A04":[-1,0,0],
                  "A05":[-1,0,0],"A06":[-1,0,0],"B01":[1,0,0]}


def read(path):
    return json.loads(path.read_bytes())


def exact(row):
    return {name:row[name] for name in ("abc","p","stops")}


def physical(raw):
    return Request.create(tuple(raw["abc"]),tuple(raw["p"]),stops=raw["stops"],units="degrees")


def rational_point(row):
    return tuple(map(Q,row["p"]))


def boxes(profile,window):
    if window=="lens" and profile["id"]=="W5-14":
        return {"x":list(range(10320,10361,2)),"y":list(range(-6,7)),"z":list(range(-6,7))}
    if window=="overview":
        return {axis:list(range(-20000,20001,1000)) for axis in ORDER}
    registration=profile["id"]
    key="W5" if registration.startswith("W5-") else PAIRS.get(registration,registration)
    if registration in PRESETS:
        key=registration
    radii,spacing=PRESETS.get(key,((30,12,28),(400,200,400)))
    return {axis:[step*i for i in range(-radius,radius+1)]
            for axis,radius,step in zip(ORDER,radii,spacing,strict=True)}


def grade(code):
    return {"YES":"Y","NO":"N","OPEN":"O","UNCOMPUTED":"U","CONFLICT":"X"}[code]


def registered(profile,window):
    return {"schema":SCHEMA,"profile":profile["id"],"abc":profile["abc"],"stops":profile["stops"],
            "window":window,"units":"model","denominator":DEN,"axes":boxes(profile,window),
            "order":list(ORDER),"policy":"5A-directed-at-centers-v1"}


def prepare(profile):
    abc=tuple(map(Q,profile["abc"]))
    stops=profile["stops"]
    finite=physical({"abc":profile["abc"],"p":["0","0","0"],"stops":stops})
    free=physical({"abc":profile["abc"],"p":["0","0","0"],"stops":[stops[0],None,stops[2],None,None]})
    a,b,c=abc
    yaw=Q(stops[0][1])
    elbow_low,elbow_high=map(Q,stops[2][-1])
    # Dimensional shell independently reconstructed from the cosine law.
    m=sqrt_interval(Interval.point(a*a+b*b)+trig(elbow_high,True)[0].scale(2*a*b))
    M=sqrt_interval(Interval.point(a*a+b*b)+trig(elbow_low,True)[0].scale(2*a*b))
    cos_yaw,sin_yaw=trig(yaw,True)
    obstruction=reversal.profile(finite)
    if obstruction is not None and not verify_reversal(finite,obstruction):
        raise ValueError("shared reversal profile certificate did not reopen")
    return abc,finite,free,m,M,cos_yaw,sin_yaw,obstruction


def grid_fields(profile,registration,inspections):
    abc,finite,free,m,M,co,si,reversed_profile=prepare(profile)
    _,_,c=abc
    axes=registration["axes"]
    squared={v:Q(v*v,DEN*DEN) for values in axes.values() for v in values}
    low,high=(m.lo+c)**2,(M.hi-c)**2
    yaw={(x,y):abs(x)*si.hi-abs(y)*co.lo<c*DEN for x in axes["x"] for y in axes["y"]}
    checked={rational_point(row["input"]):row for row in inspections}

    @cache
    def ideal(r2):
        a,b,c=abc
        edge=a+b-c
        gap=abs(a-b)
        return "Y" if edge>=0 and r2<=edge*edge and (
            r2>=(c+gap)**2 or c>=gap and r2<=(c-gap)**2
        ) else "N"

    names=("ideal","free","finite","position","reason","ideal_loss","free_loss")
    region=None
    if registration["window"]=="lens":
        center=Request.from_profile(abc,(Q(517,500),Q(0),Q(0)),finite.physical_profile)
        region=cube(center,Q(1,10000))
        if region is None or not verify_cube(center,region):
            raise ValueError("W5 thin-region proof did not reopen")
    fields={name:[] for name in names}
    samples={}
    exact_calls=0
    for index,(z,y,x) in enumerate(product(axes["z"],axes["y"],axes["x"])):
        r2=squared[x]+squared[y]+squared[z]
        unlimited=ideal(r2)
        point=(Q(x,DEN),Q(y,DEN),Q(z,DEN))
        position="U"
        excluded="Y" if yaw[x,y] else "I" if r2<low else "E" if M.hi<c or r2>high else None
        if excluded is not None:
            free_grade=finite_grade="N"
            reason=excluded
        else:
            exact_calls+=1
            q_free=Request.from_profile(abc,point,free.physical_profile)
            free_proof=evaluate(q_free)
            if not verify(q_free,free_proof):
                raise ValueError(f"{profile['id']}/{index}: free proof did not reopen")
            free_grade=grade(free_proof["strict_status"])
            if reversed_profile is not None:
                finite_grade,reason="N","R"
            elif free_grade=="N":
                finite_grade,reason="N",ORDERED_CODES[free_proof["method"]]
            else:
                q_finite=Request.from_profile(abc,point,finite.physical_profile)
                proof=evaluate(q_finite)
                if not verify(q_finite,proof):
                    raise ValueError(f"{profile['id']}/{index}: finite guard proof did not reopen")
                finite_grade,reason=grade(proof["strict_status"]),ORDERED_CODES[proof["method"]]
        if region is not None and all(abs(v-target)<=Q(1,10000)
                                      for v,target in zip(point,(Q(517,500),0,0),strict=True)):
            if finite_grade=="N" or free_grade=="N":
                raise ValueError("lens guard contradicts the certified closed cube")
            finite_grade,reason="Y","L"
        sample=checked.get(point)
        if sample is not None:
            selected=grade(sample["full"])
            if {finite_grade,selected}=={"Y","N"}:
                raise ValueError(f"{profile['id']}/{index}: checked point contradicts its spatial proof")
            if selected in {"Y","N"}:
                finite_grade=selected
                reason={"contact-ray-exclusion":"C","reversal-obstruction":"R"}.get(sample["method"],"S" if selected=="Y" else "B")
            position=grade(sample["position"])
            samples[str(index)]=sample
        if ((finite_grade=="Y" and (free_grade=="N" or position=="N"))
                or free_grade=="Y" and unlimited=="N"):
            raise ValueError(f"{profile['id']}/{index}: proof contradicts its relaxed layer")
        ideal_loss=loss(unlimited,finite_grade)
        free_loss=loss(free_grade,finite_grade)
        for name,v in zip(names,(unlimited,free_grade,finite_grade,position,reason,ideal_loss,free_loss),strict=True):
            fields[name].append(v)
    packed={k:"".join(v) for k,v in fields.items()}
    proof_scope={"ideal":"exact squared radial flags","free":"directed dimensional shell and signed yaw",
                 "finite":"directed exclusions, exact ordered guards, and exact inspected points",
                 "position":"only the independently queried, exact inspected centers",
                 "unshared":"A center never grades the volume between centers","certified_region":region}
    return packed,samples,{"centers":len(packed["finite"]),"directed_center_queries":exact_calls,
                           "shared_fast_exclusion":len(packed["finite"])-exact_calls,
                           "count":{name:Counter(value) for name,value in packed.items()}},proof_scope


def loss(reference,finite):
    return {"N":"L","O":"?","U":"?","Y":"K"}[finite] if reference=="Y" else "-"


def javascript_bytes(expression,record):
    return expression+encoded(record).replace(b"<",b"\\u003c")+b";\n"


def expression_for(slug):
    return ('window.uru5aAtlasGrids??={}; window.uru5aAtlasGrids['+json.dumps(slug)+']=').encode()


def javascript(path,expression,record):
    path.write_bytes(javascript_bytes(expression,record))


def grid_job(job):
    output,profile,window,inspections=job
    registration=registered(profile,window)
    slug=profile["id"]+"-"+window
    fields,samples,stats,scope=grid_fields(profile,registration,inspections)
    record={**registration,"id":slug,"grid_id":digest(registration),"fields":fields,
            "inspections":samples,"stats":stats,"proof_scope":scope}
    record["proof"]=digest(record)
    folder=output/"data"
    (folder/(slug+".json")).write_bytes(encoded(record))
    javascript(folder/(slug+".js"),expression_for(slug),record)
    print(slug,stats,flush=True)
    return profile["id"],window,{"id":slug,"json":"data/"+slug+".json","script":"data/"+slug+".js",
                                "proof":record["proof"],"stats":stats}


def proof_view(checked,raw,q):
    full=checked["effective_full"]
    heading=checked["heading"]
    base=full["base"]
    certificate=base["certificate"]
    if base["method"]=="contact-ray-exclusion":
        exclusion=certificate["heading"]["certificate"]
        branches=exclusion.get("branches",[])
    elif base["method"]=="reversal-obstruction":
        branches=[{"all_inverse_families":True,"failed_joints":["Q4","Q5"],"inequality":certificate["proof"]["proof"]}]
    elif heading is not None and heading["strict_status"]=="NO":
        branches=heading["checked_heading"]["certificate"].get("branches",[])
    else:
        branches=[]
    return {"input":raw,"physical_id":q.identity,"full":full["strict_status"],
            "position":checked["position_evidence"]["strict_status"],
            "base_position":checked["checked_position"]["strict_status"],
            "selected":heading and heading["strict_status"],"witness":heading and heading["witness"],
            "missing_ray":full["missing_ray"],"method":full["method"],"reason":base["reason"],
            "proof":full["sha256"],"excluded_branches":branches}


def inspect(label,raw,rays):
    engine=SuccessorPointwise()
    result,_=engine.point(raw,True)
    result=reopen_point(raw,result,binary64=True)
    _,q=engine.problem(raw,True)
    suggested=result["effective_full"]["missing_ray"]
    if suggested is not None and not rays:
        rays=[suggested]
    directions=[None,*rays]
    outputs=[]
    stories=[]
    for selected in directions:
        request=raw if selected is None else {**raw,"heading":selected}
        active=SuccessorPointwise()
        checked,retained=active.point(request,True)
        checked=reopen_point(request,checked,binary64=True)
        e=checked["effective_full"]
        heading=checked["heading"]
        circles={}
        for angle in (0,90,180,270):
            proof=circle(q,angle,e)
            if not verify_circle(q,angle,proof,e):
                raise ValueError(f"{label}: inspected section did not reopen")
            circles[str(angle)]={**proof,"record_json":canonical(proof)}
        outputs.append({"request":request,"record":point_wire(checked),"bare":point_wire(retained) if retained else None,
                        "circles":circles,"maps":{}})
        stories.append(proof_view(checked,request,q))
    picked=(stories[1] if len(stories)>1 else stories[0])
    return {"id":label,"label":label,**picked,"choices":stories,"offline":True},outputs


def story_jobs(inputs,profiles):
    by_id={p["id"]:p for p in profiles}
    for row in read(inputs/"pin_queries.json"):
        if row["id"] in GUIDE_DIRECTIONS:
            yield row["id"],exact(row),[GUIDE_DIRECTIONS[row["id"]]]
    for label in ("P046","P154"):
        row=by_id[label]
        yield label+"-swap",{**exact({**row,"p":["-18/25","0","0"]})},[[1,0,0],[-1,0,0]]
    for row in read(inputs/"tips.json"):
        if row["id"] in {"P155-NZ","P158-NZ","P161-NZ","P046-PY","P046-NY","P001-PX","P163-PX","P047-PX","P155-PX"}:
            yield row["id"],exact({**by_id[row["profile"]],"p":row["p"]}),[]
    for name,x in (("W5-13","1"),("W5-14","1"),("W5-15","1"),("W5-15","-1"),("W5-14","517/500")):
        row=by_id[name]
        yield name+" | "+x,exact({**row,"p":[x,"0","0"]}),[[1,0,0]]
    boundaries=read(inputs/"boundary_profiles.json")
    for key,share in (("boundary-0.360",Q("0.36")),("boundary-0.364",Q("0.364")),("boundary-0.370",Q("0.37"))):
        guides=[row for row in boundaries if Q(row["abc"][0])/(Q(row["abc"][0])+Q(row["abc"][1]))==share
                and Q(row["abc"][2])==Q(31,125) and row["stops"][0][1]==13]
        if not guides:
            raise ValueError(f"{key}: exact authored profile is absent")
        guide=guides[0]
        a,b,c=map(Q,guide["abc"])
        low=guide["stops"][2][-1][0]
        outer=sqrt_interval(Interval.point(a*a+b*b)+trig(Q(low),True)[0].scale(2*a*b))
        # A nearby exact rational point is an inspection sample. Symbolic existence is separate.
        x=((outer.lo-c)*10**9)//1
        yield key,exact({**guide,"p":[str(Q(x,10**9)),"0","0"]}),[[1,0,0]]


def inspect_job(task):
    return inspect(*task)


def verify_stories(stories,packets):
    registry={encoded(packet["request"]):packet for packet in packets}
    for story in stories:
        selected=None
        for choice in story["choices"]:
            raw=choice["input"]
            packet=registry[encoded(raw)]
            point={key:value for key,value in packet["record"].items() if key not in
                   {"point_record_json","effective_full_json","study_point_json"}}
            checked=reopen_point(raw,point,binary64=True)
            _,q=SuccessorPointwise.problem(raw,True)
            full=checked["effective_full"]
            derived=proof_view(checked,raw,q)
            if encoded(derived)!=encoded(choice):
                raise ValueError(f"{story['id']}: inspected story disagrees with reopened receipts")
            if raw==story["input"]:
                selected=derived
            if set(packet["circles"])!={"0","90","180","270"}:
                raise ValueError("inspection circle inventory changed")
            for angle,checked_circle in packet["circles"].items():
                direction={k:v for k,v in checked_circle.items() if k!="record_json"}
                if canonical(direction)!=checked_circle["record_json"] or not verify_circle(q,angle,direction,full):
                    raise ValueError("inspection circle changed")
        if selected is None or any(story[name]!=value for name,value in selected.items()):
            raise ValueError("inspection changed its selected direction or physical identity")


def profile_row(profile,observed,stories):
    raw=exact({**profile,"p":["0","0","0"]})
    q=physical(raw)
    proof=reversal.profile(q)
    if proof is not None:
        if not verify_reversal(q,proof):
            raise ValueError("profile reversal did not reopen")
    else:
        proof=axial.profile(q)
        if proof is not None and not verify_axial(q,proof):
            raise ValueError("profile axial proof did not reopen")
    if proof is None:
        proof=profile_theorem(q)
        if not verify_profile(q,proof):
            raise ValueError("inherited profile theorem did not reopen")
    count=Counter(r["native"] for r in observed)
    sheets=sorted({"positive" if Q(r["xyz"][0])>0 else "negative" if Q(r["xyz"][0])<0 else "axis"
                   for r in observed if r["native"]=="YES"})
    direct=next((story for story in stories if story["input"]["abc"]==profile["abc"]
                 and story["input"]["stops"]==profile["stops"] and story["full"]=="YES"),None)
    if proof["status"]=="EMPTY" and (count["YES"] or direct is not None):
        raise ValueError(f"{profile['id']}: profile proof contradicts a checked tip")
    status="NONEMPTY" if count["YES"] or direct is not None else proof["status"]
    return {**profile,"status":status,"method":proof.get("method",proof["schema"]),
            "proof":proof["sha256"],"profile_packet":proof,"sheets":sheets,"observed":count,"grids":{}}


def boundary_view(path,inputs):
    if path is None:
        return {"status":"UNCOMPUTED"}
    packet=read(path)
    cells={r["id"]:r for r in read(inputs/"cells.json")}
    rows=[]
    disappearing=[]
    for key,cell in cells.items():
        source=packet["cells"][key]
        cuts=packet["boundaries"].get(key,[])
        if any(not verify_cut(cell,cut) for cut in cuts):
            raise ValueError(f"{key}: parameter cut did not reopen")
        share=tuple(map(Q,cell["share"]))
        if (cell["stops"][0][1]==13 and cell["stops"][2][-1]==[100,140]
                and share in {(Q(1,3),Q(4,9)),(Q(5,9),Q(2,3))}
                and Q(cell["finger"][0])<=Q(249,1000)<=Q(cell["finger"][1])):
            absent=boundary.cut(cell,"249/1000")
            if not verify_cut(cell,absent) or absent["status"]!="EMPTY":
                raise ValueError("benchmark disappearing cut did not reopen")
            disappearing.append({"id":key,"status":absent["status"],"included":absent["included_closed_share"],
                                 "possible":absent["possible_closed_share"],"proof":absent["sha256"]})
        rows.append({**cell,"status":source["conditions"]["finite"]["status"],
                     "free":source["conditions"]["free"]["status"],"proof":source["sha256"],
                     "cuts":[{"finger":cut["finger"],"included":cut["included_closed_share"],
                              "possible":cut["possible_closed_share"],"status":cut["status"],
                              "proof":cut["sha256"]} for cut in cuts]})
    if len(disappearing)!=2:
        raise ValueError("missing mirrored disappearance control")
    return {"status":"VERIFIED","cells":rows,"traced":sum(bool(cell["cuts"]) for cell in rows),
            "benchmark":{"finger":"31/125","disappearing":"249/1000","disappearing_cuts":disappearing,
                         "stories":["boundary-0.360","boundary-0.364","boundary-0.370"]}}


def reopen_grid(task):
    directory,profile,window,info,stories=task
    slug=profile["id"]+"-"+window
    if info["id"]!=slug or info["json"]!=f"data/{slug}.json" or info["script"]!=f"data/{slug}.js":
        raise ValueError(f"{slug}: atlas grid path or identity changed")
    grid=read(directory/info["json"])
    registration=registered(profile,window)
    if grid["id"]!=slug or grid["grid_id"]!=digest(registration) or any(grid[k]!=v for k,v in registration.items()):
        raise ValueError(f"{slug}: atlas data belongs to a different registration")
    if digest({k:v for k,v in grid.items() if k!="proof"})!=info["proof"] or grid["proof"]!=info["proof"]:
        raise ValueError(f"{slug}: atlas grid fields have changed")
    if (directory/info["script"]).read_bytes()!=javascript_bytes(expression_for(slug),grid):
        raise ValueError(f"{slug}: browser grid disagrees with the checked JSON")
    matching=[s for s in stories if s["input"]["abc"]==profile["abc"] and s["input"]["stops"]==profile["stops"]]
    fields,inspections,stats,scope=grid_fields(profile,registration,matching)
    if fields!=grid["fields"] or inspections!=grid["inspections"] or stats!=grid["stats"] or scope!=grid["proof_scope"]:
        raise ValueError(f"{slug}: atlas registration replay disagrees")
    return slug,stats["centers"]


def campaign_index(summary,inputs):
    verified=read(summary)
    if verified["gate"]!="PASS" or "5a" not in verified["runs"]:
        raise ValueError("atlas requires an independently accepted 02F.5A campaign")
    with gzip.open(summary.parent/"reconstructed.json.gz","rt") as stream:
        source=json.load(stream)["5a"]
    tips={row["id"]:row["p"] for row in read(inputs/"tips.json")}
    observed={}
    for row in source:
        if row["condition"]=="finite":
            observed.setdefault(row["profile"],[]).append({**row,"xyz":tips[row["id"]]})
    return verified, observed


def windows(name):
    return ("detail","overview","lens") if name=="W5-14" else ("detail","overview")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","verified","out"):
        parser.add_argument("--"+name,type=Path,required=True)
    parser.add_argument("--profile",action="append")
    parser.add_argument("--workers",type=int,default=6)
    parser.add_argument("--boundary",type=Path)
    parser.add_argument("--verify",action="store_true")
    parser.add_argument("--prepare-only",action="store_true",help="write checked Lab replay seeds before building grids")
    args=parser.parse_args()
    profiles=read(args.inputs/"profiles.json")
    profiles.extend({"id":"W5-"+str(yaw),"abc":["1","1","1/4"],"stops":[[-yaw,yaw],*W_STOPS]}
                    for yaw in (13,14,15))
    by_id={p["id"]:p for p in profiles}
    if args.verify:
        atlas=read(args.out/"manifest.json")
        if digest({k:v for k,v in atlas.items() if k!="sha256"})!=atlas["sha256"]:
            raise ValueError("atlas manifest has changed")
        verify_stories(atlas["stories"],read(args.out/"atlas-replay.json"))
        verified,observed=campaign_index(args.verified,args.inputs)
        if (atlas["verified_campaign"]!=digest(verified) or list(by_id)!=[r["id"] for r in atlas["profiles"]]
                or (args.out/"atlas-data.js").read_bytes()!=javascript_bytes(b"window.uru5aAtlasIndex=",atlas)
                or atlas["boundary"]!=boundary_view(args.boundary,args.inputs)):
            raise ValueError("atlas profile, browser, campaign or boundary inventory changed")
        jobs=[]
        for row in atlas["profiles"]:
            profile=by_id[row["id"]]
            reconstructed=profile_row(profile,observed.get(row["id"],[]),atlas["stories"])
            if {**row,"grids":{}}!=reconstructed:
                raise ValueError(f"{row['id']}: profile index changed")
            if row["grids"] and set(row["grids"])!=set(windows(row["id"])):
                raise ValueError(f"{row['id']}: incomplete view registration")
            jobs.extend((args.out,profile,window,info,atlas["stories"]) for window,info in row["grids"].items())
        if not jobs or len({job[1]["id"] for job in jobs})!=atlas["sampled_profiles"]:
            raise ValueError("incomplete spatial roster")
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            results=tuple(pool.map(reopen_grid,jobs))
        print(f"PASS: {len(results)} views and {sum(n for _,n in results)} voxel centers independently reopened.")
        return
    names=args.profile or list(FEATURED)
    if not names or set(names)-by_id.keys() or len(names)!=len(set(names)):
        parser.error("unknown or duplicate profile")
    verified,observed=campaign_index(args.verified,args.inputs)
    args.out.mkdir(exist_ok=True)
    (args.out/"data").mkdir(exist_ok=True)
    seed=args.out/"atlas-replay.json"
    if not seed.exists():
        with ProcessPoolExecutor(max_workers=args.workers) as pool:
            responses=list(pool.map(inspect_job,story_jobs(args.inputs,profiles)))
        stories=[pair[0] for pair in responses]
        seed.write_bytes(encoded([check for _,pairs in responses for check in pairs]))
        (args.out/"stories.json").write_bytes(encoded(stories))
    else:
        stories=read(args.out/"stories.json")
    if args.prepare_only:
        print(f"Prepared {len(stories)} exact stories with checked V2 offline replay.")
        return
    catalogue={p["id"]:profile_row(p,observed.get(p["id"],[]),stories) for p in profiles}
    jobs=[(args.out,by_id[name],window,
           [s for s in stories if s["input"]["abc"]==by_id[name]["abc"] and s["input"]["stops"]==by_id[name]["stops"]])
          for name in names for window in windows(name)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for name,window,description in pool.map(grid_job,jobs):
            catalogue[name]["grids"][window]=description
    boundary=boundary_view(args.boundary,args.inputs)
    inventory={"schema":SCHEMA,"profiles":list(catalogue.values()),"stories":stories,"pairs":PAIRS,
               "reasons":METHODS,"boundary":boundary,"verified_campaign":digest(verified),
               "sampled_profiles":len(names),"registered_profile_count":189}
    inventory["sha256"]=digest(inventory)
    (args.out/"manifest.json").write_bytes(encoded(inventory))
    javascript(args.out/"atlas-data.js",b"window.uru5aAtlasIndex=",inventory)


if __name__=="__main__":
    main()
