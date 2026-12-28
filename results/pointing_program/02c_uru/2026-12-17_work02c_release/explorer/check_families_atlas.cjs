"use strict";
const assert=require("node:assert/strict");
const math=require("./pointing_math.js");
require("./families_source.js");
const {PointingFamiliesB:B,PointingFamiliesD:D}=require("./families_bd.js");
require("./families_c.js");
const atlas=require("./families_atlas.js");
const near=(a,b,tol=3e-10)=>assert(Math.abs(a-b)<tol,`${a} differs from ${b}`);
const point3=([a,b,c,r])=>[a-b,c-r,a+b-c-r];

for (const lengths of [[1,1,.5],[.5,1,.2],[1.2,1,.6],[1.75,.6,.2],[1,1,0]]) {
  for (const p of [[.05,0,0],[1.4944,.0664,0],[0,0,1.2],[0,0,0],[8,0,0],[.2,.5,-.9]]) {
    for (const [family,oracle] of [["B",B],["C",PointingFamiliesC],["D",D]]) {
      const model=atlas.build({family,lengths,p},oracle);
      const expected=math.atlas(...lengths,Math.hypot(...p));
      assert.equal(model.assembly,expected.assembly);
      assert.equal(model.classification.kind,oracle.classify(lengths,p).kind);
      assert.equal(model.trajectory.pieces[0].a.length,3);
      expected.x.forEach((n,i)=>near(atlas.inverse(model.point)[i],n));
      point3(expected.x).forEach((v,i)=>near(v,model.point[i]));
      near(model.plane.signedDistance,0);
      const arm=atlas.build({family,lengths,p},oracle,{mode:"armline"});
      near(arm.plane.signedDistance,0);
      for (const loc of arm.plane.outline) assert(atlas.envelope(loc));
      assert(arm.section.length>0);
      const off=atlas.build({family,lengths,p},oracle,{mode:"horizontal",follow:false,height:.25,planes:true});
      near(off.plane.signedDistance,off.point[2]-.25);
      assert.equal(off.plane.outline.length,4);
      off.plane.outline.forEach(vertex=>near(vertex[2],.25));
      if (family==="D" && expected.assembly) assert.equal(model.classification.kind==="FULL",expected.full);
    }
  }
}

const lengths=[1,1,.5];
const p=[1.99-56/113,7.5/113,0];
const point=point3(math.atlas(...lengths,Math.hypot(...p)).x);
assert.equal(atlas.classifyAt(point,0,PointingFamiliesC),"PARTIAL");
assert.equal(atlas.classifyAt(point,0,D),"FULL");
const polarPoint=point3(math.atlas(1,1,.5,1.2).x);
assert.equal(atlas.classifyAt(polarPoint,Math.PI/2,PointingFamiliesC),"FULL");
const equality=atlas.build({family:"D",lengths,p},D,{follow:false,height:0});
assert.deepEqual(equality.section.map(x=>x.kind),["FULL","EQUALITY","FULL","EQUALITY"]);
assert.equal(atlas.build({family:"D",lengths,p},D,{follow:false,height:1}).plane.outline.length,1);
assert.equal(atlas.classifyAt([0,-1,-1],0,D),"OUTSIDE");
console.log("Ordered ratio round-trips, assembled envelopes, both planes, vertical C, and exact D equality sectors passed.");
