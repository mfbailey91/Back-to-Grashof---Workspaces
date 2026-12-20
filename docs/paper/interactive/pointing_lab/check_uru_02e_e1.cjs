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
async function main(){
  context.performance={now:()=>0};
  context.requestAnimationFrame=()=>42;
  context.cancelAnimationFrame=()=>{};
  select("P-BLOCK");$("joint").value="2";$("joint").onchange();seek(180);
  const before=await exportSelection();
  assert.equal(before.selected.mode,"path");
  $("chart").value="wrist";$("chart").onchange();
  $("pair-q4").value="90";$("pair-q5").value="0";$("pair-form").onsubmit({preventDefault(){}});
  const after=await exportSelection();
  assert.match($("angle-result").textContent,/Excluded wrist pair/);
  assert.deepEqual(after.selected,before.selected);
  assert.equal($("play").disabled,false);
  $("play").onclick();
  assert.deepEqual((await exportSelection()).selected,before.selected);

  const chart=vm.createContext({});
  for(const name of ["pointing_math.js","exact_preview.js","exact_marginals.js","ideal_math.js","atlas_views.js"]){
    vm.runInContext(read(name),chart,{filename:name});
  }
  const {M,V}=vm.runInContext("({M:IdealMath,V:IdealAtlasViews})",chart);
  const paint=new Proxy({}, {get:(obj,key)=>obj[key]??(()=>{}),set:(obj,key,value)=>(obj[key]=value,true)});
  const center=data.cases.find(row=>row.id==="P-CENTER");
  const plot=V.qGraph({width:420,height:300,getContext:()=>paint},M.query(center.lengths,center.target),
    center.connectivity);
  assert.ok(Math.abs(plot.selected.g-1)<=1e-12);
  assert.ok(Math.abs(plot.selected.q-3)<=1e-12);
  assert.equal(plot.roots,center.connectivity.quadratic.roots.length);

  for(const [A,P] of [[[1,1,3],[3,0,4]],[[.2,.2,.6],[.6,0,.8]],[[2,2,6],[6,0,-8]]]){
    const E=vm.runInContext("IdealExact",chart);
    const q=M.query(A,P,E.geometry(A,P));
    const angle=-Math.atan2(P[2],P[0]);
    const expected=M.analyze(A,P,q.exact).images[1];
    assert.ok(M.includes(expected,angle));
    assert.ok(M.includes(expected,angle+Math.PI*2));
    assert.ok(M.lift(q,2,angle).length);
  }
  console.log(JSON.stringify({status:"PASS",preserved_frame:before.selected.frame,
    q_plot:plot,scale_reflection_and_seam_cases:3}));
}
main().catch(e=>{console.error(e);process.exit(1);});
