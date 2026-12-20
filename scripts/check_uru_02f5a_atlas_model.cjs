"use strict";
const assert=require("node:assert/strict");
const path=require("node:path");
const M=require(path.resolve(process.argv[2]??"docs/paper/interactive/pointing_lab/uru_02f5a/atlas/model.js"));
const g={id:"arm-detail",grid_id:"registration",profile:"arm",window:"detail",units:"model",denominator:10000,
  order:["x","y","z"],axes:{x:[-7200,0],y:[0,100],z:[0]},proof:"checked-shared-bank",
  fields:{ideal:"YYYU",free:"YYYU",finite:"NOYU",position:"UUYU",reason:"CGSF"}};
const p={id:"arm"};const registration={id:"arm-detail",proof:"checked-shared-bank"};
const verify=fixture=>M.validate(fixture,p,registration,"detail");
verify(g);
assert.equal(M.code(g,0,"finite"),"L");
assert.equal(M.code(g,1,"finite"),"O");
assert.equal(M.rows(g,[1])[0][8],"UNRESOLVED");
assert.equal(M.samePoint(g,["517/500","0","0"]),null);
assert.deepEqual(M.point(g,0),["-18/25","0","0"]);
assert.deepEqual(M.section(g,0,"xz").rows,[0,1]);
assert.deepEqual(M.section(g,2,"xz").rows,[2,3]);
for(const mutation of [{units:"metres"},{id:"other"},{window:"overview"},{order:["z","y","x"]},
  {proof:"fresh-looking-but-unregistered"},{fields:{...g.fields,finite:"Y"}}]){
  assert.throws(()=>verify({...g,...mutation}));
}
assert.throws(()=>verify({...g,fields:{...g.fields,position:"UUNU"}}),/Contradictory/);
console.log("PASS M28 proved-loss semantics, M29 off-grid identity, M30 slice and registry rejection");
