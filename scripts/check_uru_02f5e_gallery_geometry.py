#!/usr/bin/env python3
"""Independently reopen 02F.5E physical layer evidence and exported topology."""
from argparse import ArgumentParser
from base64 import b64decode
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from csv import DictWriter
from fractions import Fraction as Q
from gzip import decompress
from hashlib import sha256
from itertools import product
from math import isclose
from pathlib import Path
import json

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from grashof_workspace.pointing_families.uru_02f.request import Profile, digest, encoded
from grashof_workspace.pointing_families.uru_02f1.request import physical_input
from grashof_workspace.pointing_families.uru_02f5c import disk, reach, verify_reach, verify_disk
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.isosurface import contour
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.sampling import Cartesian
from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import Mesh
from grashof_workspace.pointing_families.uru_02f5e import narrow, radial_admission, typical, typical_verify
from grashof_workspace.pointing_families.uru_02f5e.contour_study import study
from grashof_workspace.pointing_families.uru_02f5e.registration import lattice_surface
from grashof_workspace.pointing_families.uru_02f5e.registry import load
from grashof_workspace.pointing_families.uru_02f5e.typical_verify_grid import read_grid


TAGS=("R0","F0","RL","FL")
RELATIONS=(("F0","R0"),("RL","R0"),("FL","F0"),("FL","RL"))
CORNERS=tuple(product((0,1),repeat=3))
BINARY_GRADES=frozenset("YNO")
LAYER_FIELDS=("authority","proof_scope","region_status","geometry","dimensions","sample_counts",
              "bounds","topology","volume_status","evidence","mesh_sha256","proof_links")

def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path,value):
    with path.open("xb") as stream:
        stream.write(encoded(value))


def script_args(path,method):
    data=path.read_text()
    if not data.startswith(method+"(") or not data.endswith(");\n"):
        raise ValueError(f"{path.name} does not carry the expected offline wire record")
    return json.loads("["+data[len(method)+1:-3]+"]")


def decode(wire,dtype):
    return np.frombuffer(decompress(b64decode(wire,validate=True)),dtype=dtype).reshape(-1,3)


def read_obj(path):
    groups={}
    master=[]
    active=None
    material=None
    for line in path.read_text().splitlines():
        words=line.split()
        if not words or words[0]=="#":
            continue
        kind,*args=words
        if kind=="mtllib":
            if material is not None or args!=[path.with_suffix(".mtl").name]:
                raise ValueError("OBJ material path is detached")
            material=path.with_suffix(".mtl")
        elif kind=="g":
            if len(args)!=1 or args[0] not in TAGS or args[0] in groups:
                raise ValueError("unexpected OBJ group")
            active=args[0]
            groups[active]={"start":len(master),"vertices":[],"faces":[],"points":[],"material":False}
        elif kind=="usemtl":
            if args!=[active] or groups[active]["material"]:
                raise ValueError("group lost its original palette assignment")
            groups[active]["material"]=True
        elif kind=="v":
            point=tuple(float(v) for v in args)
            if len(point)!=3 or not np.isfinite(point).all():
                raise ValueError("invalid grouped vertex coordinates")
            master.append(point)
            groups[active]["vertices"].append(point)
        elif kind in ("f","p"):
            indices=tuple(int(v)-1-groups[active]["start"] for v in args)
            if len(indices)!=(3 if kind=="f" else 1):
                raise ValueError("invalid OBJ primitive arity")
            name="faces" if kind=="f" else "points"
            groups[active][name].append(indices)
        else:
            raise ValueError(f"unsupported OBJ token {kind}")
    if material is None or not material.is_file() or set(groups)!=set(TAGS):
        raise ValueError("missing four-layer OBJ and materials")
    colors={line.split()[1] for line in material.read_text().splitlines() if line.startswith("newmtl ")}
    if colors!=set(TAGS):
        raise ValueError("unbound layer material palette")
    result={}
    for name,row in groups.items():
        total=len(row["vertices"])
        edge=total-len(row["points"])
        f=np.asarray(row["faces"],dtype=np.int64).reshape(-1,3)
        p=np.asarray(row["points"],dtype=np.int64).ravel()
        v=np.asarray(row["vertices"],dtype=np.float64).reshape(-1,3)
        if (not row["material"] or not np.array_equal(p,np.arange(edge,total))
                or len(f) and (f.min()<0 or f.max()>=edge)
                or len(np.unique(f))!=edge):
            raise ValueError("OBJ components leaked or contain unused indexed coordinates")
        result[name]=Mesh(v[:edge],f,v[edge:])
    return result


def incidence(mesh):
    faces=mesh.faces
    if not len(faces):
        return [],[]
    edges=faces[:,[0,1,1,2,2,0]].reshape(-1,2)
    a,b=edges.T
    graph=coo_matrix((np.ones(len(a)),(a,b)),shape=(len(mesh.vertices),)*2)
    n,labels=connected_components(graph,directed=False)
    parts=[np.flatnonzero(labels[faces[:,0]]==i) for i in range(n)]
    records=[]
    for group in parts:
        indices=faces[group]
        v=np.unique(indices)
        e=indices[:,[0,1,1,2,2,0]].reshape(-1,2)
        keys,which,multiplicity=np.unique(np.sort(e,axis=1),axis=0,return_inverse=True,return_counts=True)
        direction=np.bincount(which,weights=np.sign(e[:,1]-e[:,0]))
        border=int((multiplicity==1).sum())
        nonmanifold=int((multiplicity>2).sum())
        inconsistent=int(((multiplicity==2)&(direction!=0)).sum())
        xyz=mesh.vertices[indices]
        cross=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
        flat=int((np.linalg.norm(cross,axis=1)==0).sum())
        volume=float(np.einsum("ij,ij->",xyz[:,0],cross)/6) if not (border or nonmanifold or inconsistent) else None
        winding="undefined on open component" if volume is None else ("outward" if volume>0 else "inward")
        records.append({"faces":len(indices),"vertices":len(v),"boundary_edges":border,
                        "nonmanifold_edges":nonmanifold,"inconsistent_edges":inconsistent,
                        "degenerate_faces":flat,"euler":len(v)-len(keys)+len(indices),"winding":winding})
    return parts,records


def compare_mesh(root,tag,layer,mesh):
    if sha(root/layer["mesh"])!=layer["mesh_sha256"]:
        raise ValueError("browser mesh detached from layer hash")
    key,wire=script_args(root/layer["mesh"],"UruMesh")
    if key!=layer["key"] or set(wire)!={"vertices","faces","points"}:
        raise ValueError("wrong browser mesh group")
    for name,dtype in (("vertices","<f4"),("faces","<u4"),("points","<f4")):
        if not np.array_equal(decode(wire[name],dtype),np.asarray(getattr(mesh,name),dtype=dtype)):
            raise ValueError("browser and export differ in winding, scale or primitive inventory")
    claimed=layer["topology"]
    parts,details=incidence(mesh)
    declared=claimed["components"]
    keys=tuple(details[0]) if details else ()
    dims=(len(mesh.vertices),len(mesh.faces),len(mesh.points))
    if (tuple(claimed[k] for k in ("vertices","triangles","points"))!=dims
            or Counter(tuple(r[key] for key in keys) for r in declared)!=
               Counter(tuple(r[key] for key in keys) for r in details)):
        raise ValueError("independent connectivity differs from published topology")
    if any(r["degenerate_faces"] or r["nonmanifold_edges"] or r["inconsistent_edges"] for r in details):
        raise ValueError("published surface has invalid incidence or winding")
    combined=np.concatenate((mesh.vertices,mesh.points))
    bounds=None if not len(combined) else [combined.min(axis=0).tolist(),combined.max(axis=0).tolist()]
    if bounds!=layer["bounds"] or bounds!=claimed["bounds"]:
        raise ValueError("layer bounds do not match actual geometry")
    return parts,details


def radial_reference(row):
    abc=row["physical"]["abc"]
    R0,F0=radial_admission.shell_layers(abc)
    result=dict(R0=R0,F0=F0)
    if row["profile"]=="wide":
        elbow=row["physical"]["stops_deg"][2][1]
        RL,FL=radial_admission.shell_layers(abc,elbow)
        result.update(RL=RL,FL=FL)
    return result


def radial_shape(row,tag,intervals,layer,mesh,parts,details):
    submitted=layer["intervals"]
    if len(submitted)!=len(intervals):
        raise ValueError("closed radial interval inventory disagrees with independent boundaries")
    scale=max(sum(map(Q,row["physical"]["abc"])),Q(1))
    dimensional=[]
    features=[]
    points=0
    volume=0.
    for received,(lo,hi) in zip(submitted,intervals,strict=True):
        for endpoint,physical in ((received["lo"],lo),(received["hi"],hi)):
            radial_admission.check_endpoint(endpoint,physical,scale,f"{tag} region")
        dim=radial_admission.dimension(lo,hi)
        if received["kind"]!=dim:
            raise ValueError("radial feature dimension shifted")
        dimensional.append(dim)
        left,right=(float((bound.lo+bound.hi)/2) for bound in (lo,hi))
        points+=dim=="point"
        if dim!="point":
            features.append((right,"outward"))
        if dim=="solid":
            volume+=4*np.pi/3*(right**3-left**3)
            if left:
                features.append((left,"inward"))
    if (layer["dimensions"]!=dimensional
            or layer["region_status"]!=("NONEMPTY" if intervals else "EMPTY")
            or layer["geometry"]!=("radial" if intervals else "empty")
            or layer["volume_status"]!="analytic"
            or not isclose(layer["analytic_volume"],volume,rel_tol=1e-11,abs_tol=1e-12)):
        raise ValueError("radial metadata does not match closed exact dimensions")
    if len(mesh.points)!=points or np.any(mesh.points!=0):
        raise ValueError("exact radial singleton lost or duplicated")
    observed=[]
    tolerance=1e-12*float(scale)
    for group,record in zip(parts,details,strict=True):
        coordinate=np.linalg.norm(mesh.vertices[np.unique(mesh.faces[group])],axis=1)
        if (record["euler"]!=2 or record["boundary_edges"] or coordinate.max()-coordinate.min()>tolerance):
            raise ValueError("radial sphere or cavity failed registration")
        observed.append((float(coordinate.mean()),record["winding"]))
    if len(observed)!=len(features):
        raise ValueError("radial component multiplicity differs from independent physical region")
    for (a,orientation),(b,expected) in zip(sorted(observed),sorted(features),strict=True):
        if abs(a-b)>tolerance or orientation!=expected:
            raise ValueError("radial component radius or cavity orientation changed")
    return len(features)+points


def grid_from(data):
    ticks=tuple(np.asarray(v,dtype=np.int64) for v in data["ticks"])
    grid=Cartesian(ticks,data["denominator"])
    if grid.wire()!=data or any(len(v)<2 or np.any(np.diff(v)<=0) for v in ticks):
        raise ValueError("incorrect signed lattice registration")
    return grid


def shape_of(grid):
    return tuple(map(len,grid.ticks))


def grade_codes(physical,grid,kind):
    if kind=="typical90":
        return dict(zip(("RL","FL"),read_grid(physical,grid.coordinates(),grid.denominator),strict=True))
    stops=Profile.create(physical["stops_deg"][:5],units="degrees")
    args=(tuple(map(Q,physical["abc"])),stops,grid.coordinates(),grid.denominator)
    return {"RL":verify_reach.read_codes(*args,reach.candidate_codes(*args))}


def lookup_read(root,row):
    if not row["lookup"]:
        return None, {}
    name,wire=script_args(root/row["lookup"],"UruLookup")
    grid=grid_from(wire["xyz"])
    shape=shape_of(grid)
    if name!=row["case"] or tuple(wire["shape"])!=shape or set(wire["fields"])-{"RL","FL"}:
        raise ValueError("a registered lookup changed physical axes or task")
    actual={tag:decompress(b64decode(blob,validate=True)).decode("ascii") for tag,blob in wire["fields"].items()}
    reference=grade_codes(row["physical"],grid,row["profile"])
    if "RL" not in actual:
        raise ValueError("registered lookup omitted its reach field")
    for tag,value in actual.items():
        if set(value)-BINARY_GRADES or value!=reference[tag].tobytes().decode("ascii"):
            raise ValueError(f"registered {tag} grades differ from independent physical readback")
    return grid,actual


def radial_membership(grid,intervals):
    xyz=grid.coordinates()
    if abs(xyz).max(initial=0)>=2**26:
        raise ValueError("sampled radius exceeds exact integer arithmetic range")
    r2=np.sum(xyz*xyz,axis=1)
    d2=grid.denominator**2
    available=np.zeros(len(r2),dtype=bool)
    possible=np.zeros(len(r2),dtype=bool)
    for lo,hi in intervals:
        available|=(r2>=int(-(-(lo.hi*lo.hi*d2)//1)))&(r2<=int(hi.lo*hi.lo*d2//1))
        possible|=(r2>=int(-(-(lo.lo*lo.lo*d2)//1)))&(r2<=int(hi.hi*hi.hi*d2//1))
    return np.where(available,ord("Y"),np.where(possible,ord("O"),ord("N")))


def radial_subset(left,right):
    # Every connected closed child interval needs one covering parent interval.
    return all(any((a==lo or a.hi<=lo.lo) and (hi==b or hi.hi<=b.lo)
                   for a,b in right) for lo,hi in left)


def verify_subsets(fields,relations=RELATIONS):
    counts={}
    for child,parent in relations:
        if child not in fields or parent not in fields:
            continue
        a,b=fields[child],fields[parent]
        conflict=np.flatnonzero((a==ord("Y"))&(b==ord("N")))
        if len(conflict):
            raise ValueError(f"{child} subset of {parent} fails at registered flat index {conflict[0]}")
        counts[child+" in "+parent]={"positions":len(a),"child_positive":int((a==ord("Y")).sum()),
                                     "unresolved_parent_at_positive_child":int(((a==ord("Y"))&(b==ord("O"))).sum())}
    return counts


def cost_gate(layer,mesh):
    payment=layer["volume_status"]
    volume=layer["topology"]["signed_volume_estimate"]
    if payment=="withheld":
        if volume is not None:
            raise ValueError("a partial contour has a published enclosed volume")
    elif payment=="numerical estimate":
        records=layer.get("resolutions",[])
        transitions=layer.get("transitions",[])
        xyz=mesh.vertices[mesh.faces]
        measured=float(np.einsum("ij,ij->",xyz[:,0],np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0]))/6)
        if not isclose(volume or 0,measured,rel_tol=1e-10,abs_tol=1e-12):
            raise ValueError("numerical volume does not reimport from the actual faces")
        if (volume is None or not np.isfinite(volume) or volume<=0 or len(records)<3
                or len(transitions)!=len(records)-1 or layer["mesh_status"]!="qualified sampled contour"
                or not all(r["safe_closed_border"] and r["unknown_cells_omitted"]==0
                           and r["topology"]["valid_winding"] and len(r["topology"]["components"])>0
                           and all(not v["boundary_edges"] for v in r["topology"]["components"])
                           for r in records)):
            raise ValueError("numerical volume lacks a two-transition support enclosure")
        for change,record in zip(transitions,records[:-1],strict=True):
            diag=np.linalg.norm(record["pitch"])
            if (change["previous_cell_diagonal"]!=diag or not change["match"]["bijection"]
                    or any(not change[key] or change[key]["max"]>diag for key in
                           ("coarse_to_fine_triangles","fine_to_coarse_triangles"))):
                raise ValueError("published volume does not survive its contour transition")
    elif payment!="analytic":
        raise ValueError("unrecognized volume authority")


def masks_from_codes(row,tag,grid,codes):
    shape=shape_of(grid)
    known=(codes[tag]!=ord("O")).reshape(shape)
    hit=(codes[tag]==ord("Y")).reshape(shape)
    if row["profile"]=="typical90":
        margin=typical.margins(row["physical"],*grid.matrices())
        field=np.broadcast_to(margin[("RL","FL").index(tag)],shape)
        return field,known & ((field>=0)==hit),False
    return hit,known,True


def same_geometry(left,right):
    return all(np.array_equal(getattr(left,name),getattr(right,name)) for name in ("vertices","faces","points"))


def compare_pitch(row,tag,layer,mesh):
    recovered=[]
    for record,(pitch,declared) in zip(layer["resolutions"],sorted(layer["sample_counts"].items(),key=lambda item:int(item[0])),strict=True):
        grid=grid_from(record["grid"])
        codes=grade_codes(row["physical"],grid,row["profile"])
        expected={k:dict(Counter(a.tobytes().decode("ascii"))) for k,a in codes.items()}
        if expected!=declared:
            raise ValueError(f"source grade counts changed for {row['case']} {tag} pitch {pitch}")
        field,known,binary=masks_from_codes(row,tag,grid,codes)
        if int((~known).sum())!=record["unknown_vertices"]:
            raise ValueError("scientifically ambiguous and numerical disagreement masks changed")
        complete=np.ones(tuple(v-1 for v in shape_of(grid)),dtype=bool)
        for corner in CORNERS:
            complete&=known[tuple(slice(i,i+n) for i,n in zip(corner,complete.shape,strict=True))]
        if int((~complete).sum())!=record["unknown_cells_omitted"]:
            raise ValueError("reported omitted cells contradict physical lattice")
        outside=known & (~field if binary else field<0)
        guard=[bool(np.take(outside,side,axis=axis).all()) for axis in range(3) for side in (0,-1)]
        if record["faces_all_known_outside"]!=guard or record["safe_closed_border"]!=all(guard):
            raise ValueError("declared exterior guard contradicts the verified lattice")
        recovered.append({"resolution":pitch, "shape":shape_of(grid),"withheld_vertices":int((~known).sum()),
                          "grade_digests":{k:sha256(v.tobytes()).hexdigest() for k,v in codes.items()}})
    reopened, _=contour(grid,field,known,binary=binary)
    if not same_geometry(mesh,reopened):
        raise ValueError("export contour differs from its independently verified finest cells")
    if binary:
        lattice_surface(mesh,grid,field,known)
    return recovered


def section_check(root,row,meshes):
    wire=load(root/row["sections"])
    if wire["case"]!=row["case"] or wire["units"]!="model" or wire["frame"]!="shoulder XYZ":
        raise ValueError("section export does not bind model coordinates")
    if set(wire["sections"])!=set(TAGS):
        raise ValueError("layer missing section record")
    for tag,sections in wire["sections"].items():
        if set(sections)!={"YZ","XZ","XY"}:
            raise ValueError("section export has wrong plane roster")
        for axis,name in enumerate(("YZ","XZ","XY")):
            record=sections[name]
            if record["axis"]!=axis or record["offset"]!=0:
                raise ValueError("section moved away from its declared origin plane")
            projected=meshes[tag].points.copy()
            projected=projected[np.isclose(projected[:,axis],0,atol=1e-10,rtol=0)]
            projected[:,axis]=0
            if not np.array_equal(np.asarray(record["points"]).reshape(-1,3),projected):
                raise ValueError("section lost or added an exact isolated point")
            seen=set()
            for a,b in record["segments"]:
                if a==b or a[axis]!=0 or b[axis]!=0:
                    raise ValueError("exported section contains a zero edge or off-plane point")
                key=tuple(sorted((tuple(a),tuple(b))))
                if key in seen:
                    raise ValueError("section contains a duplicate triangle line")
                seen.add(key)


def admitted_narrow(row,layer,mesh,root,radial):
    physical=row["physical"]
    doc=load(root/"evidence"/row["case"]/"narrow-samples.json")
    if doc["schema"]!="uru.02f5e.narrow-samples.v1" or doc["registrations"]!=layer["resolution_records"]:
        raise ValueError("Narrow partial mesh detached from both signed study rosters")
    regs=doc["registrations"]
    if sorted(set(r["sheet"] for r in regs))!=[-1,1] or any(len([r for r in regs if r["sheet"]==s])<3 for s in (-1,1)):
        raise ValueError("Narrow contour omitted a signed sheet or refinement")
    counts=[]
    subsets=[]
    for sign in (-1,1):
        history={}
        for record in [r for r in regs if r["sheet"]==sign]:
            lattice=grid_from(record["grid"])
            codes=np.full(len(lattice.coordinates()),ord("O"),dtype=np.uint8)
            remaining=[]
            for index,ticks in enumerate(lattice.coordinates()):
                tip=tuple(Q(int(v),lattice.denominator) for v in ticks)
                if tip in history:
                    codes[index]=history[tip]
                else:
                    packet=narrow.necessary(physical,tip)
                    if packet["full"]=="NO":
                        if not narrow.read_necessary(physical,tip,packet):
                            raise ValueError("signed-sector strict rejection failed independent readback")
                        codes[index]=history[tip]=ord("N")
                    else:
                        remaining.append((index,tip))
            for selected in np.linspace(0,len(remaining)-1,min(160,len(remaining)),dtype=int):
                index,tip=remaining[selected]
                q=physical_input({"abc":physical["abc"],"stops":physical["stops_deg"][:5],"p":list(map(str,tip))})
                proof=disk.produce(q,budget=384)
                if not verify_disk.verify(q,proof):
                    raise ValueError("signed Narrow local disk packet failed independence")
                codes[index]=history[tip]=ord(proof["strict_status"][0])
            tally=dict(Counter(codes.tobytes().decode("ascii")))
            if record["counts"]!=tally:
                raise ValueError("signed Narrow lattice counts disagree by physical registration")
            counts.append({"sign":sign,"resolution":record["pitch"],"counts":tally,
                           "mask_sha256":sha256(codes.tobytes()).hexdigest()})
            if "contour_assessment" in record:
                allowed=(mesh.vertices[:,0]*sign)>0
                faces=mesh.faces[allowed[mesh.faces].all(axis=1)]
                selected,inverse=np.unique(faces,return_inverse=True)
                portion=Mesh(mesh.vertices[selected],inverse.reshape(-1,3),np.empty((0,3)))
                lattice_surface(portion,lattice,(codes==ord("Y")).reshape(shape_of(lattice)),
                                (codes!=ord("O")).reshape(shape_of(lattice)))
            reference={k:radial_membership(lattice,region) for k,region in radial.items()}
            reference["RL"]=grade_codes(physical,lattice,"narrow")["RL"]
            reference["FL"]=codes
            subsets.append({"sign":sign,"resolution":record["pitch"],"registered":verify_subsets(reference)})
    if len(mesh.faces) and np.any(np.min(mesh.vertices[mesh.faces][:,:,0],axis=1)*np.max(mesh.vertices[mesh.faces][:,:,0],axis=1)<=0):
        raise ValueError("a Narrow reconstructed bridge crosses the two signed sectors")
    for packet in doc["packets"]:
        q=physical_input(packet["physical"])
        if (packet["full"]["grade"]!="YES" or packet["request"]!=q.identity
                or packet["physical"]["abc"]!=physical["abc"] or packet["physical"]["stops"]!=physical["stops_deg"][:5]
                or not verify_disk.verify(q,packet["full"]["proof"])):
            raise ValueError("Narrow nonempty witness does not support the declared case")
    if bool(doc["packets"])!=(layer["region_status"]=="NONEMPTY"):
        raise ValueError("Narrow witness existence changed")
    return {"lattices":counts,"subset_checks":subsets,"proof_ledger":sha(root/"evidence"/row["case"]/"narrow-samples.json")}


def source_empty(row,layer,mesh,existence):
    if any(map(len,(mesh.vertices,mesh.faces,mesh.points))) or layer["region_status"]!="EMPTY":
        raise ValueError("an exact empty set carries visible geometry")
    if layer["volume_status"]!="analytic" or layer["analytic_volume"]!=0 or layer["dimensions"]:
        raise ValueError("empty profile has inconsistent dimension or volume")
    profile=row["physical"]
    if row["profile"]=="typical90":
        truth=typical_verify.classification(profile)
        okay=truth is not None and truth==existence and truth["existence"]=="EMPTY" and truth["sha256"]==layer["proof"]
    elif row["profile"]=="narrow":
        packet=existence["necessary"]
        okay=packet["existence"]=="EMPTY" and packet["sha256"]==layer["proof"] and narrow.read_necessary(profile,None,packet)
    else:
        okay=False
    if not okay:
        raise ValueError("claimed analytic obstruction failed independent physical guard")


def verify_row(args):
    root,row,registered=args
    name=row["case"]
    if any(row[key]!=registered[key] for key in ("case","profile","arm","cohort","physical","physical_id","reduced_key")):
        raise ValueError("a primary row is detached from the original physical registry")
    if set(row["layers"])!=set(TAGS):
        raise ValueError("primary case contains something other than the four required predicates")
    proofs=load(root/row["proofs"])
    if proofs["source"]!=row["physical_id"] or proofs["inspections"]!=row["inspections"]:
        raise ValueError("case points and layer evidence do not share the physical identity")
    meshes=read_obj(root/row["geometry"])
    radial=radial_reference(row)
    grid,grids=lookup_read(root,row)
    layer_types=[]
    sampling={}
    for tag in TAGS:
        data=row["layers"][tag]
        mesh=meshes[tag]
        if (any(key not in data for key in LAYER_FIELDS) or not data["authority"] or not data["proof_scope"]
                or not data["evidence"] or data["physical_id"]!=row["physical_id"]
                or data["proof_links"]!=[row["proofs"]]
                or data["task"]!=("reach" if tag.startswith("R") else "full-pointing")):
            raise ValueError("layer omitted physical, dimension, task or proof authority")
        if any(data[field]!=proofs["layers"][tag][field] for field in
               ("region_status","geometry","dimensions","proof_scope","volume_status","sample_counts")):
            raise ValueError("displayed and proof layer differ in scientific scope")
        parts,details=compare_mesh(root,tag,data,mesh)
        if tag not in radial and data["geometry"]!="empty" and data["volume_status"]=="analytic":
            raise ValueError("a sampled layer used analytic volume authority")
        cost_gate(data,mesh)
        if tag in radial:
            radial_shape(row,tag,radial[tag],data,mesh,parts,details)
        elif data["geometry"]=="empty":
            source_empty(row,data,mesh,proofs["existence"])
        elif row["profile"]=="narrow" and tag=="FL":
            sampling[tag]=admitted_narrow(row,data,mesh,root,radial)
        else:
            sampling[tag]=compare_pitch(row,tag,data,mesh)
        if bool(len(mesh.faces))!=(data["geometry"] in ("mesh","radial") and bool(parts)):
            raise ValueError("surface type disagrees with the primitives on disk")
        layer_types.append({"case":name,"layer":tag,"query":data["task"],"physical_id":data["physical_id"],
                            "geometry":data["geometry"],"dimensions":";".join(data["dimensions"]),
                            "region":data["region_status"],"authority":data["authority"],
                            "evidence":";".join(data["evidence"]),"volume_status":data["volume_status"],
                            "proof":data["proof_links"][0],"faces":len(mesh.faces),"points":len(mesh.points),
                            "status":data.get("mesh_status","analytic empty" if data["geometry"]=="empty" else "exact analytic")})
    section_check(root,row,meshes)
    exact=[f"{a} in {b}" for a,b in RELATIONS if a in radial and b in radial and radial_subset(radial[a],radial[b])]
    if len(exact)!=sum(a in radial and b in radial for a,b in RELATIONS):
        raise ValueError("declared exact radial child does not fit its parent workspace")
    if grid is not None:
        fields={key:np.frombuffer(val.encode("ascii"),dtype=np.uint8) for key,val in grids.items()}
        fields.update({k:radial_membership(grid,limits) for k,limits in radial.items()})
        if row["layers"]["FL"]["geometry"]=="empty":
            fields["FL"]=np.full(len(fields["RL"]),ord("N"),dtype=np.uint8)
        subset=verify_subsets(fields)
    else:
        subset={}
    return layer_types,{"case":name,"exact":exact,"registered":subset,"independent_sample_masks":sampling}


def read_release(root,registry_path):
    manifest=load(root/"manifest.json")
    index=load(root/"atlas.json")
    files={p.relative_to(root).as_posix():sha(p) for p in root.rglob("*") if p.is_file() and p!=root/"manifest.json"}
    if files!=manifest["files"] or manifest["atlas"]!=digest(index):
        raise ValueError("atlas file inventory changed")
    if script_args(root/"atlas-data.js","UruAtlas")!=[index]:
        raise ValueError("browser atlas payload differs from checked JSON")
    registry=load(registry_path)
    if registry["sha256"]!=digest({k:v for k,v in registry.items() if k!="sha256"}) or registry["sha256"]!=index["registry"]:
        raise ValueError("authority is a different physical arm registry")
    primary={m["case"]:m for m in registry["members"] if m["cohort"]=="primary"}
    cases=[row for row in index["cases"] if row["cohort"]=="primary"]
    names=[row["case"] for row in cases]
    if index["pilot"]:
        expected={name for name in primary if primary[name]["arm"] in index["order"]}
    else:
        expected=primary.keys()
        if len(index["arms"])!=10 or len(cases)!=30:
            raise ValueError("production requires ten arms and all thirty primary cases")
    if len(names)!=len(set(names)) or set(names)!=expected:
        raise ValueError("primary registration roster changed")
    return cases,primary,manifest


def resealed_radial_mutation(out,row,tag,label,original,changed,intervals):
    from grashof_workspace.pointing_families.uru_02f5d.reconstruct.mesh_manifest import write_obj
    from grashof_workspace.pointing_families.uru_02f5d.reconstruct.topology import audit
    from grashof_workspace.pointing_families.uru_02f5e.gallery_build import mesh_asset
    folder=out/label
    folder.mkdir()
    (folder/"mesh").mkdir()
    write_obj(folder/"case.obj",{**original,tag:changed})
    source=row["layers"][tag]
    path=folder/source["mesh"]
    mesh_asset(path,source["key"],changed)
    topology=audit(changed)
    metadata={**source,"mesh_sha256":sha(path),"bounds":topology["bounds"],"topology":topology}
    body={"physical":row["physical_id"],"layer":metadata,"objective":label,"registration":row["case"]}
    save(folder/"manifest.json",{**body,"sha256":digest(body)})
    actual=read_obj(folder/"case.obj")[tag]
    parts,details=compare_mesh(folder,tag,metadata,actual)
    try:
        radial_shape(row,tag,intervals,metadata,actual,parts,details)
    except ValueError as failure:
        if "multiplicity" not in str(failure):
            raise
        return {"exercise":label,"physical":row["physical_id"],"tag":tag,"case":row["case"],
                "actual_faces_changed":len(changed.faces)-len(original[tag].faces),
                "manifest":sha(folder/"manifest.json"),"semantic_rejection":str(failure)}
    raise ValueError("resealed radial deformations passed independent physical readback")


def mutations(root,cases,out):
    candidates=[]
    for row in cases:
        if row["profile"]!="wide":
            continue
        original=read_obj(root/row["geometry"])
        for tag in ("F0","FL"):
            shape=original[tag]
            parts,details=incidence(shape)
            outward=[p for p,d in zip(parts,details,strict=True) if d["winding"]=="outward"]
            if len(outward)<2:
                continue
            for part in outward:
                centers=shape.vertices[np.unique(shape.faces[part])]
                candidates.append((np.linalg.norm(centers,axis=1).mean(),row,tag,original,part))
    if not candidates:
        raise ValueError("published gallery lacked a true multicomponent physical island")
    radius,row,tag,original,part=min(candidates,key=lambda r:r[0])
    shape=original[tag]
    cleared=np.delete(shape.faces,part,axis=0)
    remain,reverse=np.unique(cleared,return_inverse=True)
    removed=Mesh(shape.vertices[remain],reverse.reshape(-1,3),shape.points)
    replica,reverse=np.unique(shape.faces[part],return_inverse=True)
    duplicate=Mesh(np.concatenate((shape.vertices,shape.vertices[replica])),
                   np.concatenate((shape.faces,reverse.reshape(-1,3)+len(shape.vertices))),shape.points)
    reference=radial_reference(row)[tag]
    removed_report=resealed_radial_mutation(out,row,tag,"dropped-island",original,removed,reference)
    dup_report=resealed_radial_mutation(out,row,tag,"duplicated-island",original,duplicate,reference)
    return {"gate":"PASS","island_radius":float(radius),"changes":[removed_report,dup_report]}


def mask_mutation(root,cases):
    row=next(r for r in cases if r["profile"]=="narrow" and r["layers"]["RL"]["volume_status"]=="numerical estimate")
    mesh=read_obj(root/row["geometry"])["RL"]
    grid,lookup=lookup_read(root,row)
    values=np.frombuffer(lookup["RL"].encode("ascii"),dtype=np.uint8).reshape(shape_of(grid))
    hit=values==ord("Y")
    known=values!=ord("O")
    initial=lattice_surface(mesh,grid,hit,known)
    centroid=mesh.vertices[mesh.faces[0]].mean(axis=0)
    index=tuple(max(0,int(np.searchsorted(axis,c))-1) for axis,c in zip(grid.axes,centroid,strict=True))
    altered=known.copy()
    altered[index]=False
    try:
        lattice_surface(mesh,grid,hit,altered)
    except ValueError as failure:
        if "omission" not in str(failure) and "omitted" not in str(failure):
            raise
        blocked=str(failure)
    else:
        raise ValueError("an injected OPEN cell did not block the old surface")
    result,control=study(lambda _:(grid,hit,altered),(0,1,2),binary=True)
    proof=lattice_surface(result,grid,hit,altered)
    if control["volume_status"]!="withheld" or control["topology"]["signed_volume_estimate"] is not None:
        raise ValueError("a formerly complete workspace retained an unsupported volume")
    return {"gate":"PASS","case":row["case"],"index":index,
            "tip":[str(Q(int(v[i]),grid.denominator)) for v,i in zip(grid.ticks,index,strict=True)],
            "semantic_rejection":blocked,"before":initial,"after":proof,
            "volume_status":control["volume_status"],"unknown_cells":control["resolutions"][-1]["unknown_cells_omitted"]}


def main():
    cli=ArgumentParser(description=__doc__)
    cli.add_argument("--atlas",type=Path,required=True)
    cli.add_argument("--registry",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--workers",type=int,default=4)
    args=cli.parse_args()
    args.out.mkdir()
    cases,primary,manifest=read_release(args.atlas,args.registry)
    subsets=[]
    coverage=[]
    with ProcessPoolExecutor(args.workers) as pool:
        for rows,proof in pool.map(verify_row,((args.atlas,r,primary[r["case"]]) for r in cases)):
            coverage.extend(rows)
            subsets.append(proof)
            print(proof["case"],"four source layers reopened",flush=True)
    save(args.out/"subsets.json",{"gate":"PASS","atlas":manifest["atlas"],"rows":subsets})
    with (args.out/"coverage.csv").open("x",newline="") as stream:
        writer=DictWriter(stream,fieldnames=list(coverage[0]))
        writer.writeheader()
        writer.writerows(coverage)
    save(args.out/"topology_mutation.json",mutations(args.atlas,cases,args.out))
    save(args.out/"mask.json",mask_mutation(args.atlas,cases))
    census={
        "analytic_regions_including_empty":sum(r["volume_status"]=="analytic" for r in coverage),
        "analytically_characterized_numerical_meshes":sum(r["geometry"]=="mesh" and "meridian" in r["authority"] for r in coverage),
        "verified_sampled_geometry":sum(r["volume_status"]=="numerical estimate" for r in coverage),
        "exact_empty":sum(r["geometry"]=="empty" for r in coverage),
        "lower_dimensional":sum("point" in r["dimensions"] or "sphere" in r["dimensions"] for r in coverage),
        "partial":sum(r["geometry"]=="mesh" and r["volume_status"]=="withheld" for r in coverage),
        "unavailable":sum(r["geometry"]=="unknown" for r in coverage)}
    result={"gate":"PASS","atlas":manifest["atlas"],"rows":len(cases),"layers":len(coverage),"counts":census,
            "status_counts":dict(Counter(r["status"] for r in coverage)),"source_representation":"OBJ64 and browser float32 agree"}
    save(args.out/"result.json",result)
    print(result,flush=True)


if __name__=="__main__":
    main()
