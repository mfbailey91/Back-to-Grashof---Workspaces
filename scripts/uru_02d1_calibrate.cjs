/* Mesh calibration against the exact W ±60° full-pointing shell. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const [root,out] = process.argv.slice(2);
const lab = path.join(root,"docs/paper/interactive/pointing_lab");
const E = require(path.join(lab,"uru_evidence.js")), M = require(path.join(lab,"uru_model.js"));
const lengths = [1,1,.25], limits = [null,null,null,null,[-60,60]], lo=1.25, hi=1.75;
const volume = 4*Math.PI/3 * (hi**3-lo**3);
const rows = [];
for(const n of [52,76]) {
  const estimate = E.build(lengths,limits,n,54);
  const name = "W_pitch60_full_analytical_tessellation_" + n + ".obj";
  const file = path.join(out,name);
  fs.writeFileSync(file,M.obj(estimate,"full_pointing"),{flag:"wx"});
  const payload = fs.readFileSync(file), vertices = [], faces = [];
  for(const line of payload.toString("utf8").split("\n")) {
    if(line.startsWith("v ")) vertices.push(line.slice(2).trim().split(/\s+/).map(Number));
    if(line.startsWith("f ")) faces.push(line.slice(2).trim().split(/\s+/).map(x=>Number(x)-1));
  }
  if(!faces.length) throw Error("W analytical calibration has no solid tessellation");
  let inside=0,outside=0,penetration=0,overshoot=0,oriented=0;
  for(const face of faces) {
    const [a,b,c] = face.map(i=>vertices[i]);
    const centroid = a.map((x,i)=>(x+b[i]+c[i])/3);
    const r = Math.hypot(...centroid);
    if(r<lo-1e-10) inside++;
    if(r>hi+1e-10) outside++;
    penetration=Math.max(penetration,lo-r);
    overshoot=Math.max(overshoot,r-hi);
    oriented+=(a[0]*(b[1]*c[2]-b[2]*c[1])+a[1]*(b[2]*c[0]-b[0]*c[2])+
      a[2]*(b[0]*c[1]-b[1]*c[0]))/6;
  }
  rows.push({name,n,sha256:crypto.createHash("sha256").update(payload).digest("hex"),
    analytic_volume:volume, model_mesh_volume:estimate.full_pointing.volume,
    serialized_mesh_volume:oriented, signed_volume_error:oriented-volume,
    inner_chord_penetration:penetration, penetration_over_S:penetration/2.25,
    outer_overshoot:overshoot, out_of_shell_inner_centers:inside, out_of_shell_outer_centers:outside,
    faces:faces.length, frame:"base_xyz", lengths, stops:limits, contacts:[lo,hi]});
}
if(!(rows[0].inner_chord_penetration>rows[1].inner_chord_penetration &&
     rows[1].out_of_shell_inner_centers>0)) throw Error("W chord calibration drift");
console.log(JSON.stringify({scope:"strict centroid violations and signed tessellation error",
  shell:[lo,hi],rows},null,2));
