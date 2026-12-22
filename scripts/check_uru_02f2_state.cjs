"use strict";
const assert=require("node:assert/strict");
const path=require("node:path");
const M=require(path.resolve(process.argv[2],"uru_02f2/state.js"));
const stops=M.clone(M.defaults);
const profile=(stops,angles={})=>require("node:crypto").createHash("sha256").update(M.stable({stops,angles})).digest("hex");
const identity=(tag,i=0)=>"fixture-"+tag+"-"+i+"-0123456789abcdef";
function resultFor(body,index,grid){
  const q=body.request??body;
  const status=Number(q.stops[3][0])===-89?"NO":"YES";
  return {
    p:grid?M.position(grid,index):q.p,profile_id:profile(q.stops,q.angles),calculation_id:identity("calc",index),
    request_id:identity("p",index),evidence_hash:identity("proof",index),status,strict_status:status,pose_status:"NONE",
    coverage:"OPEN",method:"fixture",source_stage:"fixture",ideal:true
  };
}
function point(body){
  const receipt={schema:"fixture",exact:"0.0"};
  return {revision:body.revision,selection:body.selection,
    record:{...resultFor(body,0),receipt,receipt_json:JSON.stringify(receipt)}};
}
function grid(body){
  const total=body.n**2;
  const shape={axis:body.axis,offset:body.offset,n:body.n,abc:body.abc,stops:body.stops,angles:body.angles,
    profile_id:profile(body.stops,body.angles),total,grid_id:identity("grid"),ideal_id:identity("ideal")};
  return {revision:body.revision,job:body.job,grid:shape,start:body.start,
    rows:Array.from({length:body.count},(_,i)=>({...resultFor(body,body.start+i,shape), index:body.start+i})),
    complete:body.start+body.count===total};
}
function deferred(){
  let resolve;
  const promise=new Promise(done=>resolve=done);
  return {promise,resolve};
}
const tick=()=>new Promise(resolve=>setTimeout(resolve,3));
const next=async (f,description)=>{
  for(let i=0;i<100&&!f();i++)await tick();
  assert(f(),description);
};
async function main(){
  const calls=[];
  const send=(name,body,signal)=>{
    const wait=deferred();
    calls.push({name,body,signal,resolve:wait.resolve});
    if(name==="cancel")wait.resolve({canceled:true});
    return wait.promise;
  };
  const options={abc:[1,1,.25],p:[0,.5,1],stops};
  const state=M.create(options,send,()=>{});
  const a=state.refresh();
  const change=M.clone(stops);
  change[3]=[-89,89];
  const b=state.setProfile(change);
  const c=state.setProfile(stops);
  assert.deepEqual(calls.map(c=>c.name),["point","point","point"]);
  assert.equal(calls[0].signal.aborted,true);
  calls[2].resolve(point(calls[2].body));
  await next(()=>calls.some(c=>c.name==="grid"),"first grid starts after newest pin");
  const first=calls.find(c=>c.name==="grid");
  const p2=state.select([0,.4,1]);
  const p3=state.select([0,.3,1]);
  let pins=calls.filter(c=>c.name==="point");
  pins[4].resolve(point(pins[4].body));
  pins[3].resolve(point(pins[3].body));
  calls[0].resolve(point(calls[0].body));calls[1].resolve(point(calls[1].body));
  await Promise.all([a,b,p2,p3]);
  assert.deepEqual(state.view().p,[0,.3,1]);
  assert.deepEqual(state.view().record.p,[0,.3,1]);
  assert.equal(state.view().record.status,"YES");
  assert.equal(state.view().revision,2);
  first.resolve(grid(first.body));
  await next(()=>calls.filter(c=>c.name==="grid").length===2,"next grid chunk starts");
  const early=calls.filter(c=>c.name==="grid").at(-1);
  const available=state.view().section.rows.filter(Boolean).length;
  assert(available>0&&available<729);
  state.cancel();
  assert.equal(early.signal.aborted,true);
  assert(calls.some(c=>c.name==="cancel"&&c.body.job===early.body.job));
  early.resolve(grid(early.body));
  await c;
  assert.equal(state.view().gridState,"partial");
  assert.equal(M.counts(state.view().section).MISSING,729-available);
  assert.equal(M.counts(state.view().section).NO,0);
  const restart=state.resume();
  let nextGrid=calls.filter(x=>x.name==="grid").at(-1);
  assert.equal(nextGrid.body.start,available);
  for(let i=0;i<8;i++){
    nextGrid.resolve(grid(nextGrid.body));
    await tick();
    if(state.view().gridState==="ready")break;
    nextGrid=calls.filter(x=>x.name==="grid").at(-1);
  }
  await restart;
  assert.equal(state.view().gridState,"ready");
  assert.equal(M.counts(state.view().section).YES,729);
  assert.equal(M.counts(state.view().section).MISSING,0);
  const networkCalls=calls.length;
  await state.select([0,.2,1],{defer:true});
  assert.equal(calls.length,networkCalls,"draft point selection cannot enqueue prior profile");
  assert.deepEqual(state.view().p,[0,.2,1]);
  assert.equal(state.view().record,null);
  await assert.rejects(M.transport(()=>({points:[],grids:[]}),"file:")("grid",{}),/Calculation required/);
  assert.throws(()=>M.checkProfile([[-0.1,"-0.100000000000000001"],...stops.slice(1)]),/Lower stop/);
  console.log("PASS native revision, two delayed selections, cancel receipt, explicit resume, draft, and exact interval order");
}
main().catch(e=>{console.error(e);process.exitCode=1;});
