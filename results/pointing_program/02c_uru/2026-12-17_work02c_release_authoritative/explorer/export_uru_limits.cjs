// Run with Node from the lab directory. Uses no packages or browser.
"use strict";
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const M=require("./uru_model"),{cases}=require("./workspace_cases.json");
const out=process.argv[2];if(!out)throw Error("Specify a fresh output directory");
fs.mkdirSync(out);
const table=["case,profile,a,b,c,resolution,directions,reachable_mesh_or_any_hit,full_mesh_or_all_tested,integrated_full,reachable_triangles,full_triangles"];
function check(mesh){
  const count=mesh.vertices.length,edges=new Map();
  for(const [a,b,c] of mesh.faces){
    assert(a!==b&&a!==c&&b!==c);
    for(const [i,j] of [[a,b],[b,c],[c,a]]){
      assert(i>=0&&i<count);
      const k=Math.min(i,j)*count+Math.max(i,j);
      const state=edges.get(k)||0;
      if(state===0)edges.set(k,i<j?1:2);
      else{assert.equal(state,i<j?2:1);edges.set(k,3);}
    }
  }
  for(const v of edges.values())assert.equal(v,3);
  assert(mesh.volume>=0&&Number.isFinite(mesh.area));
}
function record(id,l,name,n,count,write=true){
  const limits=M.profiles[name],m=M.fields(l,limits),bundle=M.build(l,limits,n,count);
  const {reachable:r,full_pointing:f}=bundle;
  if(write){
    check(r);check(f);
    fs.writeFileSync(path.join(out,id+"_"+name+(m.requireIK?"_sampled":"")+".obj"),M.obj(bundle));
  }
  table.push([id,name,...l,n,bundle.meta.directions,r.volume,f.volume,M.fullVolume(m),r.faces.length,f.faces.length].join(","));
}
for(const arm of cases){
  const l=arm.lengths_decimal.map(Number);
  for(const name of ["free","sector","five"])record(arm.id,l,name,52,126);
}
for(const name of ["free","sector","worked"]){
  for(const n of [32,52,76,100])record("W",[1,1,.25],name,n,54,n===76);
}
for(const count of [18,54,126,254])record("W",[1,1,.25],"five",52,count,count===126);
fs.writeFileSync(path.join(out,"volumes.csv"),table.join("\n")+"\n");
fs.writeFileSync(path.join(out,"profiles.json"),JSON.stringify({degrees:M.profiles,version:M.version,free:"null means unrestricted",lengths:"Common arbitrary units"},null,2)+"\n");
console.log("34 paired-layer OBJ files validated, all exported triangle edges have two opposite incidences.");
