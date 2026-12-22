"use strict";
(() => {
  const $=id=>document.getElementById(id), G=window.UruGraphics;
  const color={R0:[.33,.49,.62],RL:[.28,.45,.60],F0:[.25,.65,.58],FL:[.03,.48,.42]};
  const labels={wide:"Wide",typical90:"Typical",narrow:"Narrow",typical180:"Open shoulder"};
  const roles={R0:"Ideal reach",F0:"Ideal pointing",RL:"Joint-limited reach",FL:"Joint-limited pointing"};
  const tags=["R0","F0","RL","FL"],classes=["wide","typical90","narrow"];
  const assets=new Map(),models=new Map(),lookup=new Map(),loaded=new Map();
  let atlas,selected=null,mode="catalog",observer,entries=[],detailEntries=[],version=0,position=null,pose=[];
  let glbModel=null,queryEpoch=0, selectedRay=null, witnessed=[];
  const norm=x=>x.split("/").reduce((a,v,i)=>i?a/Number(v):Number(v),0);
  const length=row=>row.physical.abc.map(norm);
  const limitedStops=row=>row.physical.stops_deg.map(s=>Array.isArray(s[0])?s:[s]);
  const status={NONEMPTY:"Nonempty",EMPTY:"Empty",OPEN:"Open",REFERENCE:"Reference"};
  const fmt=n=>Number(n).toPrecision(5).replace(/(\.\d*?[1-9])0+$|\.0+$/,"$1");
  const empty={vertices:new Float32Array(),faces:new Uint32Array(),points:new Float32Array()};
  function node(tag,text,cls){
    const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;
  }
  function canvas(w,h,label){const e=node("canvas");e.width=w;e.height=h;e.setAttribute("aria-label",label);return e;}
  function fetchScript(path){
    if(!loaded.has(path))loaded.set(path,new Promise((resolve,reject)=>{
      const el=node("script");el.src=path;el.onload=resolve;el.onerror=()=>reject(new Error("Missing offline asset "+path));document.head.append(el);
    }));
    return loaded.get(path);
  }
  async function unzip(encoded){
    const bytes=Uint8Array.from(atob(encoded),v=>v.charCodeAt(0));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  }
  async function mesh(layer){
    await fetchScript(layer.mesh);
    const asset=assets.get(layer.key);
    if(!asset)throw new Error("Missing geometry "+layer.key);return asset;
  }
  window.UruMesh=(key,raw)=>assets.set(key,Promise.all([unzip(raw.vertices),unzip(raw.faces),unzip(raw.points)]).then(
    ([v,f,p])=>({vertices:new Float32Array(v),faces:new Uint32Array(f),points:new Float32Array(p)})));
  window.UruModel=(key,raw)=>models.set(key,unzip(raw).then(G.parseGLB));
  window.UruLookup=(key,raw)=>lookup.set(key,Promise.all(Object.entries(raw.fields).map(async ([tag,data])=>[tag,new Uint8Array(await unzip(data))])).then(
    values=>({...raw,fields:Object.fromEntries(values)})));
  function settings(span,center=[0,0,0]){
    return {span,center,plane:$("plane").value,angle:Number($("angle").value),quarter:$("quarter").checked,
            offset:Number($("offset").value),query:null};
  }
  function extentFor(entry){
    const span=(entry.detail?1.06:1.02)*length(entry.row).reduce((sum,x)=>sum+x,0);
    const view=settings(span);
    if(entry.detail){
      view.query=position;view.ray=selectedRay;
      const layer=entry.row.layers[entry.tag];
      let bounds=layer.bounds;
      if(bounds&&layer.signed_sheet_diagnostics){
        const sign=view.offset<0?"negative":"positive";
        const pitch=layer.signed_sheet_diagnostics[sign]?.two_pitch.at(-1);
        if(pitch?.topology.bounds)bounds=pitch.topology.bounds;
      }
      if($("fit").checked && bounds){
        view.center=bounds[0].map((v,i)=>(v+bounds[1][i])/2);
        view.span=Math.max(.002, ...bounds[0].map((v,i)=>(bounds[1][i]-v)/1.8));
        if(view.plane!=="orbit")view.center[{XY:2,XZ:1,YZ:0}[view.plane]]=view.offset;
      }
    }
    return view;
  }
  async function layersFor(entry, paintVersion=version){
    const row=entry.row;
    const bound=entry.detail?[[entry.tag,1]]:
      [["R0",$("r0").checked?.22:0],["F0",$("f0").checked?.32:0],
       ["RL",$("reach").checked?.42:0],["FL",$("full").checked?1:0]];
    const prepared=await Promise.all(bound.filter(([,alpha])=>alpha>0).map(async ([key,alpha])=>({
      key,color:color[key],alpha,mesh:row.layers[key]?await mesh(row.layers[key]):empty
    })));
    return paintVersion===version?prepared:null;
  }
  async function paint(entry,ticket=version){
    const layers=await layersFor(entry,ticket);
    if(!layers||!entry.canvas.isConnected)return;
    G.draw(entry.canvas,layers,extentFor(entry));
    entry.canvas.dataset.loaded="yes";
  }
  function refresh(){
    const tick=++version;
    const list=selected?detailEntries:entries.filter(e=>e.visible);
    for(const entry of list)paint(entry,tick).catch(report);
  }
  function report(error){console.error(error);$("query").textContent=error.message;}
  function columns(kinds){
    const header=node("div",undefined,"column-head");header.append(node("div","Arm and linkage"));
    const titles={wide:"±175° elbow",typical90:"±90° shoulder",narrow:"Split ±120–175° elbow",typical180:"±180° shoulder"};
    for(const kind of kinds){
      const div=node("div");
      const rows=atlas.cases.filter(row=>row.profile===kind),yes=rows.filter(row=>row.existence==="NONEMPTY").length;
      div.append(node("b",labels[kind]),node("small",titles[kind]),node("strong",yes+" of "+rows.length+" nonempty"));
      header.append(div);
    }
    return header;
  }
  function gallery(active){
    mode=active;selected=null;position=null;selectedRay=null;$("detail").hidden=true;$("atlas-view").hidden=false;
    $("atlas-view").replaceChildren();entries=[];if(observer)observer.disconnect();
    for(const name of ["catalog","control","history"])$(name).setAttribute("aria-pressed",String(mode===name));
    if(active==="history"){
      const root=node("div",undefined,"reference-grid");
      for(const row of atlas.references){
        const link=node("button",row.case+" · "+row.cohort,"reference-item");link.type="button";
        link.addEventListener("click",()=>open(row));root.append(link);
      }
      if(!atlas.references.length)root.append(node("p","No historical reference bundle in this pilot."));
      $("atlas-view").append(root);return;
    }
    const trio=active==="control"?["typical90","typical180","wide"]:classes;
    $("atlas-view").append(columns(trio));
    observer=new IntersectionObserver(records=>{
      for(const record of records){
        const entry=entries.find(v=>v.canvas===record.target);
        if(entry){entry.visible=record.isIntersecting;if(entry.visible)paint(entry).catch(report);}
      }
    },{rootMargin:"150px"});
    for(const arm of atlas.order){
      const section=node("article",undefined,"atlas-row");section.dataset.arm=arm;
      const label=node("div",undefined,"arm-cell"),title=node("div",arm,"arm-id");
      title.append(node("small",atlas.arms[arm].abc.map(v=>String(norm(v))).join(" / ")));
      const picture=node("img");picture.src="thumbs/"+arm+".png";picture.alt="Arm "+arm+" in its shared legal comparison pose";
      const stick=canvas(154,95,"Arm "+arm+" ordered linkage");
      label.append(title,picture,stick);section.append(label);
      const sample=atlas.cases.find(r=>r.arm===arm);
      G.diagram(stick,sample.poses[0].pivots);
      for(const kind of trio){
        const row=atlas.cases.find(r=>r.arm===arm&&r.profile===kind);
        const c=canvas(380,160,"Arm "+arm+" "+labels[kind]+" workspace");
        const flag=row.layers.FL.mesh_status?.startsWith("partial")||row.layers.RL.mesh_status?.startsWith("partial");
        const summary=row.existence==="EMPTY"?"Continuous full-pointing obstruction":
          row.layers.FL.geometry==="radial"?"Exact radial intervals":
          flag?"Witness and partial contour":"Full-direction witness";
        const box=node("button",undefined,"case "+row.existence.toLowerCase()+(flag?" unknown":""));
        box.type="button";box.dataset.case=row.case;
        box.append(node("strong",status[row.existence]),c,node("span",summary));
        box.addEventListener("click",()=>open(row));section.append(box);
        const entry={row,canvas:c,detail:false,visible:false};entries.push(entry);observer.observe(c);
      }
      $("atlas-view").append(section);
    }
  }
  function jointMargins(row,angles){
    return limitedStops(row).map((ranges,i)=>{
      const q=angles[i],part=ranges.find(([lo,hi])=>q>=Number(lo)-1e-10&&q<=Number(hi)+1e-10);
      return part?Math.max(0,Math.min(q-Number(part[0]),Number(part[1])-q)):null;
    });
  }
  function redrawModel(){
    if(!selected)return;
    const kinematics=G.fk(length(selected),pose);
    const canvas=$("model"),stops=jointMargins(selected,pose);
    if(stops.some(v=>v===null)){canvas.dataset.illegal="yes";return;}
    canvas.dataset.illegal="no";
    let error=0;
    const model=glbModel?G.articulated(glbModel,pose):null;
    const bounds=length(selected).reduce((s,v)=>s+v,0);
    const modelView={...settings(bounds*.58,[bounds*.23,0,bounds*.24]),plane:"orbit",quarter:false,query:null,transient:true};
    if(model){
      error=Math.max(...model.pivots.map((p,j)=>Math.hypot(...p.map((v,k)=>v-kinematics.pivots[j][k]))));
      G.draw(canvas,model.parts,modelView);
    }else{G.draw(canvas,G.schematic(kinematics.pivots),modelView);}
    G.diagram($("linkage"),kinematics.pivots);
    canvas.dataset.pivots=JSON.stringify(kinematics.pivots);canvas.dataset.axis=JSON.stringify(kinematics.tool_axis);
    canvas.dataset.pivotError=String(error);canvas.dataset.mode=model?G.mode:"kinematic";
    $("fk").textContent="Tool axis ("+kinematics.tool_axis.map(fmt).join(", ")+") · nearest stop margin "+fmt(Math.min(...stops))+"°";
  }
  function writePose(angles){
    pose=angles.slice();
    for(const [i,input] of [...$("joints").querySelectorAll("input")].entries())input.value=Number(pose[i].toFixed(10));
    redrawModel();
  }
  function rangeStops(text){return text.map(([lo,hi])=>"["+lo+", "+hi+"]").join(" or ");}
  async function open(row,history=true){
    selected=row;position=null;selectedRay=null;witnessed=[];glbModel=null;const tick=++version;
    if(history)location.hash="case="+encodeURIComponent(row.case);
    $("atlas-view").hidden=true;$("detail").hidden=false;
    $("case-title").textContent=(row.arm?"Arm "+row.arm+" · ":"")+(labels[row.profile]||row.case);
    $("case-class").textContent=status[row.existence]+" full pointing · "+row.cohort;
    $("stops").textContent="Ordered lengths "+row.physical.abc.join(" / ")+" model units. "+limitedStops(row).map((s,i)=>"J"+(i+1)+" "+rangeStops(s)+"°").join(" · ");
    $("pose").replaceChildren(...row.poses.map((_,i)=>new Option(["Reference","Reflected reference","Displaced","Reflected displaced"][i],String(i))));
    $("joints").replaceChildren(...limitedStops(row).map((_,i)=>{
      const label=node("label","J"+(i+1)), input=node("input");input.type="number";input.step=".5";input.ariaLabel="Joint "+(i+1)+" degrees";
      input.addEventListener("change",()=>{
        const next=pose.slice();next[i]=Number(input.value);
        if(!Number.isFinite(next[i])||jointMargins(selected,next).some(v=>v===null)){
          input.value=pose[i];$("query").textContent="That angle is outside the closed joint components.";return;
        }
        writePose(next);
      });label.append(input);return label;
    }));
    writePose(row.poses[0].q_deg);
    $("query").textContent="Enter shoulder coordinates or choose a verified query.";
    $("known").replaceChildren(new Option("Select a verified heading",""),...row.inspections.map((item,i)=>
      new Option(`(${item.p.join(", ")}) · ray (${item.ray.join(", ")}) · ${item.direction}`,String(i))));
    $("obj").href=row.geometry;$("mtl").href=row.geometry.replace(".obj",".mtl");$("proof").href=row.proofs||row.sections;
    const pane=$("views");pane.replaceChildren();detailEntries=[];
    for(const tag of tags){
      const data=row.layers[tag], title=node("h3",roles[tag]);
      const block=node("article",undefined,"pane"+(data.mesh_status?.startsWith("partial")||data.geometry==="unknown"?" unknown":""));
      const c=canvas(400,365,roles[tag]+" of "+row.case);
      const support=node("p",(status[data.region_status]||data.region_status||"Reference")+" · "+(data.proof_scope||data.authority));
      block.append(title,c,support);pane.append(block);detailEntries.push({row,tag,canvas:c,detail:true});
    }
    if(row.cohort!=="primary"&&row.cohort!=="control"&&row.arm&&atlas.arms[row.arm]?.abc.join()!==row.physical.abc.join())row={...row,model:null};
    $("glb").hidden=!(row.model||row.arm&&atlas.order.includes(row.arm)&&atlas.arms[row.arm].abc.join()===row.physical.abc.join());
    if(!$("glb").hidden){
      const modelId=row.arm;$("glb").href="arms/"+modelId+".glb";
      await fetchScript("arms/"+modelId+".js");const parsed=await models.get(modelId);
      if(selected?.case===row.case){glbModel=parsed;redrawModel();}
    }
    if(selected?.case===row.case){refresh();$("case-title").focus({preventScroll:true});}
  }
  function asNumber(raw){
    if(!/^-?(?:\d+(?:\.\d*)?|\.\d+)(?:\/\d+)?$/.test(raw.trim()))throw new Error("Enter decimal or rational coordinates.");
    const n=norm(raw.trim());if(!Number.isFinite(n))throw new Error("Coordinates must be finite.");return n;
  }
  function exact(text){
    const parts=String(text).trim().split("/");
    const [whole,decimal=""]=parts[0].split(".");
    const negative=whole.startsWith("-");
    const raw=whole.replace(/^-/,"")+decimal;
    const n=BigInt(raw||"0")*(negative?-1n:1n);
    const d=10n**BigInt(decimal.length) * (parts.length===2?BigInt(parts[1]):1n);
    if(d<=0n)throw new Error("Coordinates must be finite.");
    return [n,d];
  }
  function cmp([n,d],[a,b]){
    const delta=n*b-a*d;
    return delta<0n?-1:delta>0n?1:0;
  }
  function square([n,d]){return [n*n,d*d];}
  function radial(point,intervals){
    const r2=point.map(exact).map(square).reduce(([a,b],[n,d])=>[a*d+b*n,b*d],[0n,1n]);
    let grade="NO";
    for(const part of intervals){
      const bounds=value=>typeof value==="object"?value.bounds.map(exact):[exact(value),exact(value)];
      const [lo,u]=bounds(part.lo),[l,hi]=bounds(part.hi);
      if(cmp(r2,square(u))>=0&&cmp(r2,square(l))<=0)return "YES";
      if(cmp(r2,square(lo))>=0&&cmp(r2,square(hi))<=0)grade="OPEN";
    }
    return grade;
  }
  async function query(xyz,item=null){
    const row=selected,tick=++queryEpoch;
    const p=xyz.map(asNumber);
    position=p;selectedRay=item?.ray||null;let reach=item?.reach||"OPEN",full=item?.full||"OPEN",source=item?"independent direction packet":"outside a recorded exact query";
    if(!item){
      const remembered=row.inspections.find(record=>record.p.every((v,j)=>cmp(exact(v),exact(xyz[j]))===0));
      if(remembered){reach=remembered.reach;full=remembered.full;source="same physical tip in inspected packets";}
      for(const key of ["RL","FL"])if(row.layers[key].intervals){
        const grade=radial(xyz,row.layers[key].intervals);
        if(key==="RL")reach=grade;else full=grade;source="closed radial intervals";
      }
      if(row.lookup){
        await fetchScript(row.lookup);const grid=await lookup.get(row.case);
        const ids=grid.xyz.ticks.map((axis,i)=>axis.findIndex(value=>cmp([BigInt(value),BigInt(grid.xyz.denominator)],exact(xyz[i]))===0));
        if(ids.every(i=>i>=0)){
          const index=(ids[0]*grid.shape[1]+ids[1])*grid.shape[2]+ids[2];
          const grade={89:"YES",78:"NO",79:"OPEN"};
          if(grid.fields.RL)reach=grade[grid.fields.RL[index]];
          if(grid.fields.FL)full=grade[grid.fields.FL[index]];
          source="registered exact center";
        }
      }
    }
    if(!selected||selected.case!==row.case||tick!==queryEpoch)return;
    for(const [i,name] of ["x","y","z"].entries())$("tip-form").elements[name].value=xyz[i];
    const direction=item?` · Ray (${item.ray.join(", ")}) ${item.direction}`:"";
    $("query").textContent=`(${xyz.join(", ")}) · Reach ${reach} · Full pointing ${full}${direction} · ${source}`;
    if(item?.direction==="NO"&&item.proof?.reason)$("query").textContent+=" · "+item.proof.reason;
    $("query").dataset.proof=item?.proof?.sha256||"";
    const wasWitness=$("pose").value.startsWith("witness");
    for(const option of $("pose").querySelectorAll('option[value^="witness"]'))option.remove();
    witnessed=item?.pose?[item.pose,...item.other_poses||[]]:[];
    for(const [i,value] of witnessed.entries()){
      const elbow=value.q_deg[2];
      $("pose").append(new Option("FK-verified witness · elbow "+(elbow<0?"−":elbow>0?"+":"0"),i?"witness"+i:"witness"));
    }
    if(witnessed.length){$("pose").value="witness";writePose(witnessed[0].q_deg);}
    else if(wasWitness||item?.direction==="NO"){ $("pose").value="0"; writePose(row.poses[0].q_deg); }
    refresh();
  }
  function componentCenter(){
    if(!selected)return;
    const axis={XY:2,XZ:1,YZ:0}[$("plane").value];if(axis===undefined){$("plane").value="YZ";componentCenter();return;}
    const info=selected.layers.FL;
    const radius=info.signed_sheet_diagnostics;
    const bounds=info.bounds;
    if(!bounds)return;
    let location=(bounds[0][axis]+bounds[1][axis])/2;
    if(axis===0&&radius&&bounds[0][0]<0&&bounds[1][0]>0){
      const k=Number($("offset").value);const sign=k>0?-1:1;
      const sides=Object.values(radius).map(t=>t.two_pitch.at(-1).topology.bounds).filter(Boolean);
      const part=sides.find(b=>sign*(b[0][0]+b[1][0])>0);
      if(part)location=(part[0][0]+part[1][0])/2;
    }
    $("offset").value=location.toFixed(10);$("offset").step=".0001";$("fit").checked=true;refresh();
  }
  function save(file,data){
    const href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}));
    const a=node("a");a.href=href;a.download=file;a.click();setTimeout(()=>URL.revokeObjectURL(href),2000);
  }
  async function sectionExport(){
    if(!selected)return;
    if($("plane").value==="orbit")$("plane").value="XY";
    const row=selected,plane=$("plane").value,axis={XY:2,XZ:1,YZ:0}[plane],offset=Number($("offset").value);
    const sections={};
    for(const tag of tags)sections[tag]=G.cut(await mesh(row.layers[tag]),axis,offset);
    if(selected!==row)return;
    refresh();save(row.case+"-"+plane+".json",{case:row.case,plane,offset,units:"model",frame:"shoulder XYZ",
      scale:$("fit").checked?"component fit, original coordinates":"common physical scale",sections});
  }
  function returnTo(modeChoice){
    history.replaceState(null,"",location.pathname+location.search);gallery(modeChoice);
  }
  function fromHash(){
    const name=new URLSearchParams(location.hash.slice(1)).get("case");
    if(name){
      const row=[...atlas.cases,...atlas.references].find(v=>v.case===name);
      if(row&&selected!==row)open(row,false).catch(report);
    }else if(selected)gallery(mode);
  }
  for(const name of ["catalog","control","history"])$(name).addEventListener("click",()=>returnTo(name));
  $("close-case").addEventListener("click",()=>returnTo(mode));
  for(const name of ["plane","angle","offset","quarter","reach","full","r0","f0","fit"])$(name).addEventListener("input",()=>{
    refresh();if(name==="angle")redrawModel();
  });
  $("reset").addEventListener("click",()=>{$("angle").value=35;$("offset").value=0;$("offset").step=".01";
    $("plane").value="orbit";$("fit").checked=false;$("quarter").checked=false;refresh();redrawModel();});
  $("known").addEventListener("change",()=>{
    const id=$("known").value;if(id==="")return;const item=selected.inspections[Number(id)];query(item.p,item).catch(report);
  });
  $("pose").addEventListener("change",()=>{const option=$("pose").value;if(option.startsWith("witness"))writePose(witnessed[Number(option.slice(7))||0].q_deg);else writePose(selected.poses[Number(option)].q_deg);});
  $("tip-form").addEventListener("submit",event=>{event.preventDefault();const values=new FormData(event.currentTarget);
    query(["x","y","z"].map(k=>String(values.get(k)))).catch(report);});
  $("center-feature").addEventListener("click",componentCenter);
  $("section-save").addEventListener("click",()=>sectionExport().catch(report));
  window.addEventListener("hashchange",fromHash);
  window.UruAtlas=data=>{atlas=data;document.body.dataset.renderer=G.mode;gallery(mode);fromHash();};
})();
