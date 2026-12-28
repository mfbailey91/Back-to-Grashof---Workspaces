/* Run with Node. Optional argument: trusted exported standalone HTML file.
 * Executes the actual application scripts with a minimal DOM and canvas.
 * The separate browser suite covers pointer interaction and layout.
 */
"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path"),vm=require("node:vm");
const R=require("./uru_request.js");
const html=path.resolve(process.argv[2]||path.join(__dirname,"uru.html"));
const page=fs.readFileSync(html,"utf8");
for(const id of ["sectionCounts","nextOpen","sectionKey","witness","caution","save"])
  assert(page.includes('id="'+id+'"'),"Missing control "+id);
const scripts=[...page.matchAll(/<script(?: src="([^"]+)")?>([\s\S]*?)<\/script>/g)]
  .map(([,src,inline])=>new vm.Script(src?fs.readFileSync(path.join(path.dirname(html),src),"utf8"):inline,
    {filename:src||html}));
assert(scripts.length>0,"Missing explorer scripts");

function launch(input) {
  const raster=new Proxy({
    createImageData:(w,h)=>({data:new Uint8ClampedArray(4*w*h)}),
  },{get:(obj,key)=>obj[key]??(()=>{})});
  class Element {
    value=""; inputs=[];children=[];dataset={};options=[];lastElementChild={};
    clientWidth=186;clientHeight=186;
    set innerHTML(markup){
      this.inputs=[...markup.matchAll(/input type="number" step="any" required value="(.*?)"/g)]
        .map(m=>Object.assign(new Element(),{value:m[1]}));
    }
    get valueAsNumber(){return Number(this.value);}
    querySelectorAll(){return this.inputs;}
    replaceChildren(...children){this.children=children;}
    contains(){return false;} append(){} setAttribute(){} getContext(){return raster;} addEventListener(){} click(){}
  }
  const el={plane:Object.assign(new Element(),{value:"XY"})};
  const document={getElementById:id=>el[id]??=new Element(),createElement:()=>new Element()};
  const previous=R.create({lengths:[1,1,.25],direction:[1,0,0],target:[1,0,0],
    resolution:12,direction_count:54,evidence_id:"review-fixture",...input});
  const search=R.toSearch(previous);
  assert.deepEqual(R.fromSearch(search),previous);
  let stored=null;
  const ctx=vm.createContext({Math,document,URLSearchParams,TextEncoder,location:{search},
    Option:class{},window:{addEventListener(){}},console,setTimeout(){},
    URL:{createObjectURL(){}},Blob:class {constructor(parts){stored=JSON.parse(parts.join(""));}}});
  for(const script of scripts)script.runInContext(ctx);
  assert(!el.status.textContent,el.status.textContent);
  function save(){
    stored=null;el.save.onclick();assert(stored,"No query payload");
    const info=stored.section_samples;
    assert.equal(info.inside_ideal,info.full+info.partial+info.unreachable+
      info.coverage_unknown+info.reach_unknown);
    assert.equal(el.nextOpen.hidden,info.reach_unknown+info.coverage_unknown===0);
    assert(el.sectionCounts.textContent.includes(info.inside_ideal.toLocaleString("en-US")+" section points"));
    assert.equal(stored.request.solver_version,R.SOLVER_VERSION);
    assert.deepEqual(stored.request,R.fromSearch(el.idealLink.href));
    return stored;
  }
  const initial=save();
  assert.deepEqual(initial.request.limits,previous.limits);
  assert.deepEqual(initial.request.target,previous.target);
  assert.equal(initial.request.evidence_id===previous.evidence_id,
    previous.solver_version===R.SOLVER_VERSION,"Historic evidence acquired a new solver label");
  return {el,save,initial};
}

const five=[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]];
const legacy=launch({limits:five,target:[.1,0,.5],direction:[-1,0,0],solver_version:"uru-02b-direct-position-v2"});
assert.equal(legacy.initial.limited,"PARTIAL");
assert.equal(legacy.initial.position_evidence.decision,"YES");
assert.equal(legacy.initial.solution.status,"YES");
assert(legacy.initial.position_ledger);
assert(legacy.el.caution.textContent.includes(R.meshReadout(legacy.initial)));
assert.equal(legacy.initial.section_samples.coverage_unknown,0);
// W axis sample from the legacy review. A complete exclusion tree must
// survive both the displayed point test and the serialized query.
const axial=launch({limits:five,target:[0,0,.9852403846153845]});
assert.equal(axial.initial.limited,"NONE");
const excluded=axial.initial.direct_position_result;
assert.equal(excluded.decision,"NO");
assert(excluded.enclosure?.wrist>0);
assert.equal(excluded.enclosure.boxes,2*(excluded.enclosure.distance+excluded.enclosure.wrist)-1);
assert(axial.el.witness.textContent.includes(R.enclosureReadout(excluded)));
const pitch=launch({limits:[null,null,null,null,[-87,84]]});
assert.equal(pitch.initial.section_samples.coverage_unknown,0);
const edit=launch({limits:[null,null,null,[-165,165],[-87,84]]});
const start=edit.initial.section_samples;
assert.equal(start.axis,"z");
assert.equal(start.fixed,0);
assert(start.coverage_unknown>0,"Check whether coupled wrist stops now have a complete coverage proof");
edit.el.nextOpen.onclick();
const inspected=edit.save();
assert.deepEqual(inspected.section_samples,start);
assert.equal(inspected.request.target_provenance,"derived-section");
assert.equal(inspected.request.target[2],start.fixed);
assert.notDeepEqual(inspected.request.target,edit.initial.request.target);
edit.el.plane.value="XZ";edit.el.plane.onchange();
const moved=edit.save();
assert.equal(moved.section_samples.axis,"y");
assert.equal(moved.section_samples.fixed,inspected.request.target[1]);
edit.el.probe.oninput({target:{}});
assert(edit.el.save.disabled&&edit.el.nextOpen.disabled,"Pending edits allowed stale evidence");
console.log("PASS Work 02C section counts, open-position selection, plane change, mesh ledger and solver identity.");
