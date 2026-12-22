#!/usr/bin/env node
/* Create the audited, offline atlas data from the actual serialized OBJ files.
 * Usage: node scripts/build_uru_02c_review.cjs path/to/Meshes fresh/data/path */
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const lab=path.resolve(__dirname,"../docs/paper/interactive/pointing_lab"),P=require(path.join(lab,"uru_position.js"));
if(!process.argv[2]||!process.argv[3])throw Error("Specify a mesh export and an empty output directory");
const root=path.resolve(process.argv[2]),out=path.resolve(process.argv[3]);
fs.mkdirSync(out);
const records=JSON.parse(fs.readFileSync(path.join(root,"data/atlas-records.json"),"utf8"));
const stats=[],csv=["arm,face_1_based,x,y,z,decision,reason"];
for(const row of records){
  const {id,name,lengths,profile_degrees:limits}=row;
  const file=path.join(root,"meshes",id+"_five_reachable.obj");
  const mesh={vertices:[],faces:[]},issues=[],audit={yes:0,no:0,unknown:0};
  const model=require(path.join(lab,"uru_model.js")).fields(lengths,limits);
  for(const line of fs.readFileSync(file,"utf8").split("\n")){
    if(line.startsWith("v "))mesh.vertices.push(line.slice(2).split(" ").map(Number));
    if(!line.startsWith("f "))continue;
    const face=line.slice(2).split(" ").map(x=>+x-1);mesh.faces.push(face);
    const p=[0,1,2].map(k=>face.reduce((sum,i)=>sum+mesh.vertices[i][k],0)/3);
    const r=P.decide(lengths,p,limits);
    audit[r.decision.toLowerCase()]++;
    if(r.decision==="YES")continue;
    const item={face:mesh.faces.length,p,decision:r.decision,reason:r.reason};
    issues.push(item);
    csv.push([id,item.face,...p,item.decision,JSON.stringify(item.reason)].join(","));
  }
  assert.deepEqual(audit,row.boundary_refinement.centroid_audit,"Mismatch in OBJ recheck "+id);
  const stat={id,name,lengths,limits,audit,positions:row.position_ledger,triangles:mesh.faces.length,
    negative_x:issues.filter(r=>r.p[0]<0).length,relaxed_outside:issues.filter(r=>model.reach(...r.p)<-model.eps).length,
    unknown_probes:row.boundary_refinement.unknown_probes,unknown_edges:row.boundary_refinement.unknown_edges};
  stats.push(stat);
  fs.writeFileSync(path.join(out,id+".js"),"loadMesh("+JSON.stringify({id,mesh,issues})+");\n");
}
fs.writeFileSync(path.join(out,"summary.js"),"const atlasRows="+JSON.stringify(stats)+";\n");
fs.writeFileSync(path.join(out,"centroids.csv"),csv.join("\n")+"\n");
console.log(JSON.stringify(stats,null,2));
