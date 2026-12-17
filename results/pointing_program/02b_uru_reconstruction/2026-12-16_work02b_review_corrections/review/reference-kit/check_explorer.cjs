// Local release only. Runs embedded scripts with DOM and drawing stubs, with no live browser.
const {pathToFileURL,fileURLToPath}=require("node:url"),fs=require("node:fs"),path=require("node:path"),root=process.cwd(),lab=path.resolve(process.argv[2]),release=path.resolve(process.argv[3]);
const M=require(lab+'/uru_model.js'),P=require(lab+'/uru_position.js'),R=require(lab+'/uru_request.js'),I=require(lab+'/uru_inverse.js'),C=require(lab+'/uru_02b_controls.json'),L=[1,1,.25],s=M.profiles.five;
const stand=pathToFileURL(release+'/explorer/uru-02b.html').href;
const examples=[
 ...C.boundary_requests.map(t=>({name:t.id,lengths:t.lengths,target:t.position,direction:t.direction,limits:M.profiles[t.profile],expected:t.expected})),
 {name:'good-request-unknown-pos',lengths:L,target:[.1,0,.5],direction:[-1,0,0],limits:s},
 {name:'invalid-missing',lengths:L,target:[-1,0,0],direction:P.fiveStopFullExclusion(L,s,[-1,0,0]).missing_direction,limits:s},
 {name:'tightened-1',lengths:L,target:[1,0,0],direction:[1,0,0],limits:[[-60,59],...s.slice(1)]},
 {name:'locked',lengths:L,target:[1.25,0,-1],direction:[1,0,0],limits:[null,null,null,null,[0,0]]}
];
const vm=require('node:vm');
const scripts=Array.from(fs.readFileSync(fileURLToPath(stand),'utf8').matchAll(/<script>([\s\S]*?)<\/script>/g),m=>m[1]);
for(const t of examples){
const ctx=new Proxy({createImageData:(w,h)=>({data:new Uint8ClampedArray(4*w*h)})},{get:(o,k)=>o[k]??(()=>{})});
class Element{
 value='';inputs=[];children=[];dataset={};options=[];clientWidth=10;clientHeight=10;lastElementChild={};
 set innerHTML(s){this.html=s;this.inputs=[...s.matchAll(/input type="number" step="any" required value="(.*?)"/g)].map(m=>Object.assign(new Element,{value:m[1]}));}
 get valueAsNumber(){return Number(this.value)}
 querySelectorAll(){return this.inputs}
 append(){} setAttribute(){} getContext(){return ctx} addEventListener(){} click(){}
}
const elements={plane:Object.assign(new Element,{value:'XY'})};
const getElementById=id=>elements[id]??=new Element;
let content=null;
const document={createElement:()=>new Element,getElementById};
const context=vm.createContext({document,URLSearchParams, TextEncoder,location:{search:R.toSearch(R.create({...t,resolution:52,direction_count:126}))},Option:class{},window:{addEventListener(){}},console,setTimeout(){},URL:{createObjectURL(){}},Blob:class {constructor(a){content=JSON.parse(a[0])}}});
for(let js of scripts)vm.runInContext(js,context);
if(elements.status.textContent)console.log(elements.status.textContent);
elements.save.onclick();
console.log(JSON.stringify({name:t.name,expected:t.expected,witness:elements.witness.textContent,badge:elements.lstate.textContent,answer:elements.answer.textContent,limited:content.limited,position:content.position_evidence.decision,full_proof:content.full_pointing_proof,full_status:content.full_status,metrics:elements.lstat.html,pose:content.solution.q,relativeLinkValid:fs.existsSync(fileURLToPath(new URL(elements.idealLink.href,stand)))}));
}
