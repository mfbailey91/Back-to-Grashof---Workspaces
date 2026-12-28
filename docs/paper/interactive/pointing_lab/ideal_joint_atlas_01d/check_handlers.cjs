/* Exercise the shipped handler code with minimal DOM scaffolding and download IO. */
"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const root=path.resolve(process.argv[2]),read=name=>fs.readFileSync(path.join(root,name),"utf8");
const data=JSON.parse(read("data.json")),elements={},defaults={observable:"tool",property:"image",chart:"yaw"};
function element(id){
  return {id,value:defaults[id]||"",style:{},dataset:{},setAttribute(){},replaceChildren(){},append(){},add(){},
    addEventListener(){},click(){},remove(){}};
}
let captured;
const context=vm.createContext({document:{body:element("body"),getElementById:id=>elements[id]??(elements[id]=element(id)),createElement:element},
  Option:class {},window:{uru01d:data},location:{search:""},URLSearchParams,Blob,
  IdealAtlasViews:{parameter:()=>[0,0,0],robot(){},dial(){},yawChart(){},wristChart(){},pitchChart(){},mechanism(){}},
  URL:{createObjectURL:blob=>{captured=blob;}},setTimeout(){}});
for(const name of ["pointing_math.js","exact_preview.js","exact_marginals.js","ideal_math.js","atlas.js"])vm.runInContext(read(name),context,{filename:name});
const $=id=>context.document.getElementById(id);
const select=id=>{$("case").value=id;$("case").onchange();};
async function exportSelection(){captured=null;$("export-query").onclick();assert(captured,"handler did not export");return JSON.parse(await captured.text());}
function seek(index){$("trace-seek").value=String(index);$("trace-seek").oninput();}
function request(joint,angle){$("joint").value=String(joint);$("joint").onchange();$("angle").value=String(angle);
  $("angle-form").onsubmit({preventDefault(){}});}
function apply(lengths,target){
  for(const [i,k] of ["a","b","c"].entries())$("length-"+k).value=String(lengths[i]);
  for(const [i,k] of ["x","y","z"].entries())$("target-"+k).value=String(target[i]);
  $("query-form").onsubmit({preventDefault(){}});
}
function agree(selection,frame){
  assert.equal(selection.selected.mode,"path");
  assert.equal(selection.selected.frame,frame);
  const expected=selection.path.samples[frame].angles;
  assert.deepEqual(selection.selected.pose.angles,expected);
  assert.equal(selection.selected.angle,expected[selection.selected.joint-1]);
  assert(selection.selected.pose.residual<=1e-10);
  assert.equal($("assembly").disabled,true);
}
async function main(){
  const report={schema:"uru01d.handlers.v1",source:"shipped JS handlers; no canvas or browser",tilts:[],starts:[],stale:null};
  let compared=0;
  const {E,M}=vm.runInContext('({E:IdealExact,M:IdealMath})',context);
  for(const section of data.design.sections){
    assert.equal(section.points.length,400);
    for(const row of section.points){
      const radius=row.weights[3]/16;
      const exact=E.geometry(row.lengths,row.target,E.elevation(E.encode(E.parse(radius**2)),section.elevation,0,radius));
      const preview=M.analyze(row.lengths,row.target,exact);
      assert.deepEqual([preview.tool,...preview.images.map(x=>x.kind)],row.labels,JSON.stringify({elevation:section.elevation,weights:row.weights}));
      compared+=6;
    }
  }
  assert.equal(compared,12000);report.preview_kind_comparisons=compared;
  const exact=data.design.sections.find(row=>row.elevation===0)?.points||[];
  for(const row of data.design.sections.filter(section=>Math.abs(section.elevation)===45)){
    const unexpected=row.points.filter((p,i)=>p.labels[0]!==exact[i].labels[0]||p.labels[3]!==exact[i].labels[3]).length;
    if(data.schema.includes("01c"))assert.equal(unexpected,0);
    report.tilts.push({elevation:row.elevation,records:row.points.length,unexpected});
  }
  for(const id of ["A08","A13","A14"]){
    select(id);const before=await exportSelection();
    $("elevation").value="45";$("elevation").oninput();
    const after=await exportSelection();
    assert.deepEqual([after.tool,after.images[2].kind],[before.tool,before.images[2].kind]);
    if(after.target_semantics.kind==="fixed-radius-elevation")assert.deepEqual(after.target_semantics.horizontal_squared,after.target_semantics.vertical_squared);
    else assert.equal(after.target_semantics.r2,after.target_semantics.z2);
    assert.equal(after.exact_target,null);
    report.tilts.push({id,tool:after.tool,elbow:after.images[2].kind,radius:$("query-radius").textContent,semantics:after.target_semantics});
  }
  for(const row of data.cases.filter(r=>r.path||r.paths?.length)){
    select(row.id);const initial=await exportSelection();
    if(!initial.path)continue;
    agree(initial,0);report.starts.push(row.id);
  }
  select("T2");seek(180);
  const midpoint=await exportSelection();agree(midpoint,180);
  $("assembly").value="1";$("assembly").onchange();
  const stale=await exportSelection();agree(stale,180);assert.deepEqual(stale.selected,midpoint.selected);
  seek(midpoint.path.samples.length-1);agree(await exportSelection(),midpoint.path.samples.length-1);
  $("rewind").onclick();agree(await exportSelection(),0);
  request(2,90);
  const independent=await exportSelection();assert.equal(independent.selected.mode,"independent");assert.equal(independent.selected.frame,null);
  report.stale={frame:stale.selected.frame,angle:stale.selected.angle,actual:stale.selected.pose.angles[1],disabled:true};
  apply([.3,.3,.4],[0,0,.8]);request(4,90);
  const pole=await exportSelection();assert.equal(pole.images[3].kind,"FULL");
  assert(Math.abs(Math.cos(pole.selected.pose.angles[4]))<=1e-10);
  report.authored_pole={wrist_yaw:pole.images[3].kind,angle:pole.selected.angle,residual:pole.selected.pose.residual};
  apply([1,1,.25],[.25,0,1e-8]);
  request(5,0);const narrow=await exportSelection();assert(narrow.selected.pose?.residual<=1e-10);
  $("pair-q4").value="90";$("pair-q5").value="0";$("pair-form").onsubmit({preventDefault(){}});
  const nearfold=await exportSelection();assert(Math.abs(nearfold.selected.pose.angles[3]-Math.PI/2)<=1e-10);
  assert(Math.abs(nearfold.selected.pose.angles[4])<=1e-10);
  report.near_fold={angles:nearfold.selected.pose.angles,residual:nearfold.selected.pose.residual};
  const seam=vm.runInContext(`(()=>{
    const L=[1.6,1.2,.2],p=[.001,0,.25],t=-.007007164123877518;
    const q=IdealMath.query(L,p,IdealExact.geometry(L,p));
    return [t,t+IdealMath.tau,t-1e-9,t+1e-9].map(a=>IdealMath.lift(q,4,a));
  })()`,context);
  assert.equal(seam[0].length,2);assert.equal(seam[1].length,2);assert.equal(seam[2].length,0);assert(seam[3].length>0);
  assert.equal(JSON.stringify(seam[0].map(row=>row.angles)),JSON.stringify(seam[1].map(row=>row.angles)));
  report.wrist_endpoint={same_witnesses:seam[0].length,excluded_outside:seam[2].length,accepted_inside:seam[3].length};
  report.authored_exclusions=[];
  for(const x of ["1.00000001","1.00000000000001"]){
    apply([1,1,1],[x,0,0]);request(3,180);
    const rejected=await exportSelection();assert.equal(rejected.images[2].kind,"ARCS");
    assert.match($("angle-result").textContent,/Excluded angle/);
    assert(rejected.selected.retained||!rejected.selected.pose);
    assert.equal(rejected.exact_target[0],x);
    report.authored_exclusions.push(x);
  }
  apply([1,1,8],[6,0,0]);request(1,.00002);
  const inner=await exportSelection();assert(inner.images.every(im=>im.kind==="FINITE"));
  assert.match($("angle-result").textContent,/Excluded angle/);
  report.inner_contact=inner.images.map(im=>im.kind);
  const available={playable:0,reasoned:0};
  for(const c of data.cases){
    for(const im of c.images){
      const m=im.motion;
      if(![m.one_turn,m.monotone_sweep].includes("YES"))continue;
      select(c.id);$("joint").value=String(im.joint);$("joint").onchange();
      const row=await exportSelection(), availability=row.availability;
      assert(availability?.reason||availability?.status);
      if(row.path)available.playable++;else available.reasoned++;
    }
  }
  report.availability=available;
  if(data.schema.includes("01d")){
    select("P-BLOCK");$("joint").value="2";$("joint").onchange();
    const start=await exportSelection();agree(start,0);
    assert.equal(start.endpoint.relation,"open");assert.equal(start.endpoint.winding,null);
    assert(Math.abs(start.endpoint.displacement_rad[1]-2*Math.PI)<=1e-9);
    assert(Math.abs(Math.abs(start.endpoint.displacement_rad[0])-Math.PI)<=1e-9);
    const finalIndex=start.path.samples.length-1;seek(finalIndex);
    const end=await exportSelection();agree(end,finalIndex);
    assert($("play").disabled);$("play").onclick();
    assert.deepEqual((await exportSelection()).selected,end.selected);
    $("rewind").onclick();agree(await exportSelection(),0);
    report.open_endpoint={frame:finalIndex,displacement:end.endpoint.displacement_rad,closed:end.endpoint.relation,
      maximum_wrapped_mismatch:Math.max(...end.endpoint.wrapped_endpoint_mismatch_rad.map(Math.abs))};
    select("P-SEPARATE");$("joint").value="2";$("joint").onchange();
    $("sheet-positive").onclick();const above=await exportSelection();
    $("sheet-negative").onclick();const below=await exportSelection();
    assert.equal(above.selected.sheet_jump.sheet,"positive");assert.equal(below.selected.sheet_jump.sheet,"negative");
    assert.equal(above.path,null);assert.equal(below.path,null);assert($("play").disabled);
    report.sheet_separator=[above.selected.sheet_jump,below.selected.sheet_jump];
  }
  report.status="PASS";
  console.log(JSON.stringify(report,null,2));
}
main().catch(error=>{console.error(error);process.exitCode=1;});
