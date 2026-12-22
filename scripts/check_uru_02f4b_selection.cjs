"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const {createHash}=require("node:crypto");
const [lab,out,dataLab=lab]=process.argv.slice(2);
if(!out)throw Error("usage: check_uru_02f4b_selection.cjs LAB OUTPUT [ASSET_LAB]");
fs.mkdirSync(out);
global.window=globalThis;
global.location={protocol:"file:",search:"?lab=v2&family=A&workspace=limited&experiment=02f4"};
require(path.join(dataLab,"uru_02f4/atlas-data.js"));
global.Uru02F2State=require(path.join(lab,"uru_02f2/state.js"));
require(path.join(lab,"uru_02f4/atlas.js"));
const A=Uru02F4UI;
const ctx=new Proxy({}, {get:(t,k)=>t[k]??(()=>{})});
const csv=["dataset,width,index,x,expected,observed,status"];
const mismatches=[],lanes=[],edges=[];
let observations=0;
for(const dataset of ["w5-14-axial","w5-15-axial"]){
  const view=A.defaultView(dataset),grid=A.dataset(dataset),values=grid.axes.x.map(Uru02F2State.numeric);
  const bytes=Buffer.from(A.packed(dataset).packed,"base64");
  const full=values.flatMap((_,i)=>(bytes[i]&7)===3?[i]:[]);
  for(const width of [350,358,540,700,1440,3200]){
    const pick=A.draw(ctx,width,540,view,null,false);
    const pixels=i=>38+(values[i]-values[0])/(values.at(-1)-values[0])*(width-76);
    for(let i=0;i<values.length;i++){
      const actual=pick(pixels(i),270);
      const good=actual===i;
      observations++;
      csv.push([dataset,width,i,grid.axes.x[i],i,actual,good?"MATCH":"MISMATCH"].join(","));
      if(!good)mismatches.push({dataset,width,index:i,actual});
    }
    if(pick.choices){
      const matched=full.filter(i=>pick.choices(pixels(i),250).includes(i));
      const target=pick.choices(pixels(1250),270);
      const no=[1233,1250].filter(i=>(bytes[i]&7)!==3);
      assert.deepEqual(matched,full);
      assert.ok(target.includes(1250));
      for(const i of no)assert.equal(pick(pixels(i),270),i);
      lanes.push({dataset,width,visibleMarkers:full.length,matchingMarkers:matched.length,unitChoices:target});
    }
    const ends=[pick(34,270),pick(width-34,270)];
    const tie=pick((pixels(1250)+pixels(1251))/2,270);
    edges.push({dataset,width,ends,tie});
  }
}
const raw=csv.join("\n")+"\n";
fs.writeFileSync(path.join(out,"centers.csv"),raw);
const report={observations,mismatches:mismatches.length,examples:mismatches.slice(0,20),lanes,edges,
  csv_sha256:createHash("sha256").update(raw).digest("hex")};
fs.writeFileSync(path.join(out,"summary.json"),JSON.stringify(report,null,2)+"\n");
console.log(JSON.stringify({observations,mismatches:mismatches.length,lanes:lanes.length}));
assert.equal(observations,18012);
assert.deepEqual(mismatches,[],"Plotted centers changed physical index");
assert.equal(lanes.length,12,"The overlap selector did not expose both independent lanes");
assert.ok(edges.every(x=>x.ends[0]===0&&x.ends[1]===1500&&x.tie===1250));
