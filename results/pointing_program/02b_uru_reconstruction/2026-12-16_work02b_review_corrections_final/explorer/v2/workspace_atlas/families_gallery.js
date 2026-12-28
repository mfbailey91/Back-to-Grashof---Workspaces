/* Family-specific controls and printable comparison plates, all loaded locally. */
(() => {
  "use strict";
  const query=new URLSearchParams(location.search);
  const requested=query.get("family")?.toUpperCase();
  const family=["B","C","D","F","G"].includes(requested)?requested:"B";
  const extended=family==="F" || family==="G";
  const S=PointingFamiliesSource, W=PointingFamiliesWorkspace;
  const workspace=W.create(family,{cacheSize:14,gridSize:81});
  const oracle=globalThis["PointingFamilies"+family];
  const examples=[...W.examples[family]];
  const initialCamera={yaw:.92,pitch:.37,zoom:1};
  const vectors=name=>(query.get(name)||"").split(",").map(Number);
  const validVector=x=>x.length===3 && x.every(Number.isFinite);
  const target=vectors("target"), lengths=vectors("lengths"), direction=vectors("direction");
  if (validVector(lengths) && (extended?lengths[0]>=0:lengths[0]>0) &&
    lengths[1]>0 && lengths[2]>=0 && validVector(target)) {
    examples.unshift({id:"lab-query",name:"Current lab query",lengths,p:target,
      d:validVector(direction)&&S.norm(direction)?S.unit(direction):[1,0,0]});
  }
  const extent=1.12*Math.max(...examples.map(e=>Math.max(e.lengths.reduce((a,b)=>a+b,0),S.norm(e.p))));
  const $=id=>document.getElementById(id);
  const rounded=x=>Number(x.toPrecision(5)).toString();
  const headings=["Physical five-R arm","Reachable workspace",
    family==="G"?"Full-pointing strata":"Full-pointing workspace","Combined cutaway"];
  const modes=["arm","reachable","full_pointing","combined"];
  const state=new Map();
  let requestedFrame=0,built=false,building=false,buildError=null;
  const isSampled=()=> $("route").value==="sampled";

  function make(tag,parent,text=null,className=null) {
    const el=document.createElement(tag);
    if (text!==null) el.textContent=text;
    if (className) el.className=className;
    parent.append(el);
    return el;
  }

  function canvas(parent,label) {
    const el=make("canvas",parent,null,"orbit");
    el.width=el.height=query.get("raster")==="2"?512:256;
    el.role="img";
    el.setAttribute("aria-label",label);
    return el;
  }

  function labLink(data) {
    const url=new URL("../index.html",location.href);
    url.search=new URLSearchParams({lab:"v2",family,lengths:data.lengths.join(","),
      target:data.p.join(","),direction:data.d.join(",")});
    return url.href;
  }

  function invalidate() {
    if (requestedFrame) return;
    requestedFrame=requestAnimationFrame(()=>{
      requestedFrame=0;
      render();
    });
  }

  function attachOrbit(el,item) {
    let drag;
    el.addEventListener("pointerdown",event=>{
      if ($("route").value==="section" && el.dataset.workspace) return;
      el.setPointerCapture(event.pointerId);
      drag={x:event.clientX,y:event.clientY,...item.cam};
    });
    el.addEventListener("pointermove",event=>{
      if (!drag) return;
      camera(item,{yaw:drag.yaw+(event.clientX-drag.x)*.01,
        pitch:Math.max(-1.5,Math.min(1.5,drag.pitch+(event.clientY-drag.y)*.01)),zoom:drag.zoom});
    });
    el.addEventListener("pointerup",()=>{ drag=null; });
    el.addEventListener("pointercancel",()=>{ drag=null; });
    el.addEventListener("wheel",event=>{
      if ($("route").value==="section" && el.dataset.workspace) return;
      event.preventDefault();
      camera(item,{...item.cam,zoom:Math.max(.55,Math.min(2.2,item.cam.zoom*(event.deltaY>0?.93:1.07)))});
    },{passive:false});
    el.tabIndex=0;
    el.addEventListener("keydown",event=>{
      if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(event.key)) return;
      if ($("route").value==="section" && el.dataset.workspace) return;
      event.preventDefault();
      const dx=event.key==="ArrowLeft"?-.1:event.key==="ArrowRight"?.1:0;
      const dy=event.key==="ArrowUp"?.1:event.key==="ArrowDown"?-.1:0;
      camera(item,{...item.cam,yaw:item.cam.yaw+dx,
        pitch:Math.max(-1.5,Math.min(1.5,item.cam.pitch+dy))});
    });
  }

  function camera(item,value) {
    if ($("link-cameras").checked) for (const row of state.values()) row.cam={...value};
    else item.cam=value;
    $("zoom").value=state.get($("example").value).cam.zoom;
    invalidate();
  }

  function createRow(data,plate) {
    const row=make("article",plate,null,"case-row");
    row.id="case-"+data.id;
    const head=make("header",row,null,"case-head");
    make("h3",head,data.name);
    const verdict=make("span",head);
    const views=make("div",row,null,"view-grid");
    let armCaption;
    const canvases=modes.map((mode,i)=>{
      const figure=make("figure",views,null,mode.replace("_","-"));
      const el=canvas(figure,data.name+" · "+headings[i]);
      if (i) el.dataset.workspace="true";
      const caption=make("figcaption",figure);
      make("span",caption,headings[i],"compact-heading");
      if (!i) {
        make("div",caption,"a / b / c = "+data.lengths.map(rounded).join(" / "));
        armCaption=make("div",caption,null,"pose-caption");
      } else {
        const methods={
          B:["Finite-extrema solid","Finite-extrema region","Pointwise analytical test"],
          C:["Exact position shell","Certified subset + unresolved","Certified bounds"],
          D:["Exact radial shell","Exact radial intervals","Pointwise analytical test"],
          F:["Finite-extrema solid","Finite-extrema region","Exact B/F output equivalence"],
          G:["Ordinary position set","Zero-volume strata","Exact point and surface cases"]
        };
        const method=make("span",caption,methods[family][i-1]);
        method.dataset.method=i;
      }
      return el;
    });
    const controls=make("div",row,null,"query");
    const label=make("label",controls,"Tool radius");
    const slider=make("input",label);
    Object.assign(slider,{type:"range",min:0,max:extent,value:S.norm(data.p),step:"any"});
    const radius=make("output",label);
    const poseText=make("span",controls);
    poseText.dataset.pose="";
    const open=make("a",controls,"Open in lab");
    const section=make("figure",$("family-sections"));
    make("h3",section,data.name);
    const sectionCanvas=canvas(section,data.name+" · vertical central meridian");
    sectionCanvas.classList.remove("orbit");
    const item={data:{...data},cam:{...initialCamera},canvases,sectionCanvas,verdict,radius,poseText,armCaption,open};
    state.set(data.id,item);
    const ray=S.norm(data.p)?S.unit(data.p):[1,0,0];
    slider.addEventListener("input",()=>{
      item.data.p=S.scale(ray,Number(slider.value));
      updateQuery(item);
      invalidate();
    });
    canvases.forEach(c=>attachOrbit(c,item));
    updateQuery(item);
  }

  function solve(data) {
    const {lengths,p,d}=data;
    const requested=oracle.direction(lengths,p,d);
    function validate(witness,aim) {
      if (witness?.feasible!==true || !Array.isArray(witness.q)) return null;
      const pose=S.fk(family,lengths,witness.q);
      if (S.norm(S.sub(pose.position,p))>4e-8*Math.max(...lengths,S.norm(p)) ||
          S.norm(S.sub(pose.direction,aim))>4e-8) return null;
      return {...pose,q:[...witness.q],kind:aim===d?"requested":"alternate"};
    }
    const exact=validate(requested,d);
    if (exact) return {pose:exact,requested:true};
    const known=oracle.witness?.(lengths,p);
    const witness=known && validate(known,known.d);
    if (witness) return {pose:witness,requested:false};
    const radial=S.norm(p)?S.unit(p):[1,0,0];
    for (const alternative of [radial,S.scale(radial,-1),[0,0,1],[0,0,-1]]) {
      const pose=validate(oracle.direction(lengths,p,alternative),alternative);
      if (pose) return {pose,requested:false};
    }
    return {pose:null,requested:false,unresolved:requested.feasible===null};
  }

  function updateQuery(item) {
    const {data}=item;
    item.solved=solve(data);
    item.verdict.textContent=oracle.classify(data.lengths,data.p).kind+
      " · P = ("+data.p.map(rounded).join(", ")+")";
    item.poseText.textContent=item.solved.requested?"Verified requested pose":
      item.solved.pose?"Verified alternative at P":
      item.solved.unresolved?"Requested heading unresolved":"No verified pose for this request";
    item.armCaption.textContent=item.solved.requested?"Requested pose":
      item.solved.pose?"Alternate heading at P":"No verified pose";
    if (family==="G") {
      item.canvases[2].parentElement.querySelector("[data-method]").dataset.analytical={
        empty:"Exact empty full-pointing set",
        singleton:"Full pointing only at the origin",
        surface:"Full pointing on wrist surface only"
      }[oracle.fullWorkspace(data.lengths).kind];
    }
    item.radius.value=rounded(S.norm(data.p));
    item.open.href=labLink(data);
  }

  function drawArm(el,item) {
    const {cam,data,solved}=item;
    PointingFamiliesRobot.draw(el,{family,...data,lambda:0},cam,solved.pose,{
      stage:$("robot").checked?"robot":"axes",showAxes:true,showLabels:false,
      housingScale:1,compact:false,physicalExtent:extent
    });
  }

  function method() {
    const item=state.get($("example").value);
    return workspace.readout(item.data.lengths,$("route").value);
  }

  function render() {
    const route=$("route").value, active=state.get($("example").value);
    $("route-status").textContent=building?"Building the Cartesian sampled solids…":(buildError && isSampled()?buildError:method());
    $("open-current").href=labLink(active.data);
    $("wire").disabled=$("cutaway").disabled=route==="section";
    $("download").disabled=isSampled()&&!workspace.ready(active.data.lengths);
    for (const item of state.values()) {
      drawArm(item.canvases[0],item);
      for (let i=1;i<modes.length;i++) {
        workspace.draw(item.canvases[i],item.data,item.cam,{route,mode:modes[i],
          cutaway:$("cutaway").checked,wire:$("wire").checked,extent});
        const method=item.canvases[i].parentElement.querySelector("[data-method]");
        if (!method.dataset.analytical) method.dataset.analytical=method.textContent;
        method.textContent=family==="G" && i===2?method.dataset.analytical:
          route==="sampled"?"Cartesian sampled boundary":
          route==="section"?"Meridional section":method.dataset.analytical;
      }
      if (!item.sectionDrawn || item.sectionPoint!==item.data.p) {
        workspace.draw(item.sectionCanvas,item.data,item.cam,{route:"section",extent});
        item.sectionPoint=item.data.p;
        item.sectionDrawn=true;
      }
    }
    document.body.dataset.ready="true";
  }

  function generateSampled() {
    if (built || building || !isSampled()) {invalidate();return;}
    building=true;
    buildError=null;
    invalidate();
    setTimeout(()=>{
      try {
        for (const item of state.values()) workspace.generate(item.data.lengths);
        built=true;
      } catch (error) {
        buildError="Sampled mesh unavailable: "+error.message;
      } finally {
        building=false;
        invalidate();
      }
    },30);
  }

  document.title="Pointing workspace atlas · Family "+family;
  document.querySelector('[data-family="'+family+'"]').setAttribute("aria-current","page");
  $("family-summary").textContent="Family "+family+" · "+S.spec[family].groups.split("").join("–")+
    " · All views on each plate use a common physical scale.";
  for (let start=0;start<examples.length;start+=5) {
    const plate=make("section",$("family-plates"),null,"plate");
    plate.id="family-plate-"+(start/5+1);
    const head=make("header",plate,null,"plate-heading");
    make("h2",head,"Family "+family+" · Plate "+(start/5+1)+" of "+Math.ceil(examples.length/5));
    const column=make("div",plate,null,"columns");
    headings.forEach(name=>make("div",column,name));
    for (const example of examples.slice(start,start+5)) {
      const option=make("option",$("example"),example.name);
      option.value=example.id;
      createRow(example,plate);
    }
    const legend=family==="G"
      ?"Gray · reachable   /   Teal · full-pointing strata only   /   Amber · tool target"
      :"Gray · reachable   /   Teal · full pointing   /   Purple · unresolved   /   Amber · tool target";
    make("p",plate,legend,"plate-legend");
  }
  $("route").addEventListener("change",generateSampled);
  for (const id of ["wire","cutaway","robot"]) $(id).addEventListener("change",invalidate);
  $("example").addEventListener("change",()=>{
    $("zoom").value=state.get($("example").value).cam.zoom;
    invalidate();
  });
  $("link-cameras").addEventListener("change",()=>{
    if ($("link-cameras").checked) {
      const item=state.get($("example").value);
      camera(item,item.cam);
    }
  });
  $("zoom").addEventListener("input",()=>{
    const item=state.get($("example").value);
    camera(item,{...item.cam,zoom:Number($("zoom").value)});
  });
  const presets={home:initialCamera,front:{yaw:-Math.PI/2,pitch:0,zoom:1},
    side:{yaw:0,pitch:0,zoom:1},top:{yaw:-Math.PI/2,pitch:Math.PI/2,zoom:1}};
  for (const button of document.querySelectorAll("[data-gallery-camera]")) {
    button.addEventListener("click",()=>camera(state.get($("example").value),presets[button.dataset.galleryCamera]));
  }
  $("show-case").addEventListener("click",()=>{
    document.getElementById("case-"+$("example").value).scrollIntoView({block:"start"});
  });
  $("download").addEventListener("click",()=>{
    workspace.download(state.get($("example").value).data.lengths,$("route").value,$("group").value);
  });
  $("materials").addEventListener("click",()=>W.save("pointing-family-workspace.mtl",W.material()));
  $("provenance").addEventListener("click",()=>{
    const route=$("route").value;
    const provenance={schema:"pointing-family-workspace-v1",family,source:"offline family oracle and physical FK",
      common_extent:extent,entries:[...state.values()].map(({data})=>({id:data.id,name:data.name,
        target:data.p,direction:data.d,classification:oracle.classify(data.lengths,data.p),
        ...workspace.manifest(data.lengths,route)}))};
    W.save("pointing-"+family.toLowerCase()+"-workspace.json",JSON.stringify(provenance,null,2)+"\n","application/json");
  });
  for (const [id,suffix] of [
    ["pdf-plates","comparison.pdf"],["png-plate-1","plate-1.png"],
    ["png-plate-2","plate-2.png"],["png-sections","cross-sections.png"]
  ]) $(id).href=(extended?"family_plates_six/":"family_plates/")+family+"-"+suffix;
  $("print-plates").addEventListener("click",()=>window.print());
  invalidate();
})();
