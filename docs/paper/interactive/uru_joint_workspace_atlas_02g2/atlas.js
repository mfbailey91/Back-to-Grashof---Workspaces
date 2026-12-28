"use strict";
(() => {
  const $=id=>document.getElementById(id), G=window.UruGraphics;
  const color={R0:[.33,.49,.62],RL:[.28,.45,.60],F0:[.25,.65,.58],FL:[.03,.48,.42]};
  const labels={wide:"Wide",typical90:"Typical",narrow:"Narrow",typical180:"Open shoulder"};
  const roles={R0:"Ideal reach",F0:"Ideal pointing",RL:"Joint-limited reach",FL:"Joint-limited pointing"};
  const tags=["R0","F0","RL","FL"],classes=["wide","typical90","narrow"];
  const unavailable=new Map();
  const assets=new Map(),models=new Map(),lookup=new Map(),loaded=new Map(),downloads=new Map();
  let atlas,selected=null,mode="catalog",observer,entries=[],detailEntries=[],version=0,position=null,pose=[];
  let glbModel=null,queryEpoch=0, selectedRay=null, witnessed=[],pointExport=null;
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
  window.UruDownloads=(key,raw)=>downloads.set(key,raw);
  function settings(span,center=[0,0,0]){
    return {span,center,plane:$("plane").value,angle:Number($("angle").value),quarter:$("quarter").checked,
            offset:Number($("offset").value),query:null};
  }
  function extentFor(entry){
    const span=(entry.detail?1.06:1.02)*length(entry.row).reduce((sum,x)=>sum+x,0);
    const view=settings(span);
    if(entry.detail){
      view.query=position;view.ray=selectedRay;
      const layer=entry.row.layers[entry.tag||"FL"];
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
    const bound=entry.detail&&!entry.overlay?[[entry.tag,1]]:
      [["R0",$("r0").checked?.22:0],["F0",$("f0").checked?.32:0],
       ["RL",$("reach").checked?Number($("opacity").value):0],["FL",$("full").checked?1:0]];
    const prepared=await Promise.all(bound.filter(([,alpha])=>alpha>0).map(async ([key,alpha])=>({
      key,color:color[key],alpha,mesh:row.layers[key]?.mesh&&
        (row.layers[key].qualification!=="partial"||$("diagnostic").checked)?await mesh(row.layers[key]).catch(error=>{
        entry.canvas.dataset.missing=error.message;
        markMissing(row,key,error);
        if(selected?.case===row.case){
          for(const id of ["obj","mtl","obj-spec"]){
            $(id).hidden=true;
            $(id).removeAttribute("href");
          }
        }
        if(entry.detail)$("overlay-status").textContent=error.message+" · remaining geometry stays visible";
        return empty;
      }):empty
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
  function markMissing(row,key,error){
    if(!unavailable.has(row.case))unavailable.set(row.case,new Set());
    unavailable.get(row.case).add(key);
    if(selected===row){
      $("overlay-status").textContent=error.message+" · "+roles[key]+" unavailable";
      for(const id of ["obj","mtl","obj-spec"]){
        $(id).hidden=true;
        $(id).removeAttribute("href");
      }
    }
  }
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
    for(const name of ["catalog","control"])$(name).setAttribute("aria-pressed",String(mode===name));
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
    selected=row;++queryEpoch;position=null;selectedRay=null;pointExport=null;$("point-save").disabled=true;witnessed=[];glbModel=null;const tick=++version;
    if(history)location.hash="case="+encodeURIComponent(row.case);
    $("atlas-view").hidden=true;$("detail").hidden=false;
    $("case-title").textContent=(row.arm?"Arm "+row.arm+" · ":"")+(labels[row.profile]||row.case);
    $("case-class").textContent=status[row.existence]+" full pointing · "+row.cohort;
    const stops=node("dl",undefined,"stop-list");
    for(const [i,bands] of limitedStops(row).entries())stops.append(node("dt","J"+(i+1)),node("dd",rangeStops(bands)+"°"));
    $("stops").replaceChildren(node("p","a / b / c = "+row.physical.abc.join(" / ")+" model units"),stops);
    $("pose").replaceChildren(...row.poses.map((_,i)=>new Option(["Reference","Reflected reference","Displaced","Reflected displaced"][i],String(i))));
    $("joints").replaceChildren(...limitedStops(row).map((_,i)=>{
      const label=node("label","J"+(i+1)), input=node("input");input.type="number";input.step=".5";input.ariaLabel="Joint "+(i+1)+" degrees";
      input.addEventListener("change",()=>{
        const next=pose.slice();next[i]=Number(input.value);
        if(!Number.isFinite(next[i])||jointMargins(selected,next).some(v=>v===null)){
          input.value=pose[i];$("query").textContent="That angle is outside the closed joint components.";return;
        }
        writePose(next);
        if(pointExport){
          if(!$("pose").querySelector('option[value="adjusted"]'))$("pose").append(new Option("Adjusted pose","adjusted"));
          $("pose").value="adjusted";
          exportPose(next,"adjusted");
        }
      });label.append(input);return label;
    }));
    writePose(row.poses[0].q_deg);
    $("query").textContent="Enter shoulder coordinates or choose a verified query.";
    $("comparison").hidden=true;
    $("first-cut").hidden=!row.comparison;
    $("component").replaceChildren(...row.inspections.map((item,index)=>[item,index])
      .filter(([item])=>item.component).map(([item,index])=>new Option(item.component,String(index))));
    $("known").replaceChildren(new Option("Select a verified heading",""),...row.inspections.map((item,i)=>
      new Option(item.label ? `${item.label} · (${item.p.join(", ")})` : `(${item.p.join(", ")}) · ray (${item.ray.join(", ")}) · ${item.direction}`,String(i))));
    for(const [id,path] of [["obj",row.geometry],["mtl",row.geometry?.replace(".obj",".mtl")],["obj-spec",row.obj_manifest]]){
      $(id).hidden=!path||unavailable.has(row.case);
      if(path&&!unavailable.has(row.case))$(id).href=path;else $(id).removeAttribute("href");
    }
    $("proof").href=row.proofs||row.sections;
    $("overlay-status").textContent="Limited reach · "+row.layers.RL.mesh_status+" | Full pointing · "+row.layers.FL.mesh_status;
    if(["RL","FL"].some(key=>row.layers[key].qualification==="partial"))$("overlay-status").textContent+=" · Enable diagnostic meshes to view held contours.";
    $("formulation").textContent=row.profile==="narrow"?
      "Signed yaw walls use |x| sin 13° − |y| cos 13° ≥ c for full pointing. On negative X the checked mixed and simultaneous shoulder intervals remove heights. The corresponding elevation and radius appear when a tip is inspected.":
      "Tip reach is an existential question. Full pointing requires a legal assembly for each direction at that tip.";
    $("overlay").classList.toggle("unknown",["RL","FL"].some(key=>row.layers[key].mesh_status?.startsWith("partial")||row.layers[key].mesh_status==="withheld"));

    const pane=$("views");pane.replaceChildren();detailEntries=[{row,canvas:$("overlay"),detail:true,overlay:true}];
    for(const tag of tags){
      const data=row.layers[tag], title=node("h3",roles[tag]);
      const block=node("article",undefined,"pane"+(data.mesh_status?.startsWith("partial")||data.geometry==="unknown"?" unknown":""));
      const c=canvas(400,365,roles[tag]+" of "+row.case);
      const support=node("p",(status[data.region_status]||data.region_status||"Reference")+" · "+(data.proof_scope||data.authority));
      block.append(title,c,support);
      if(data.material_components!==null)block.append(node("p",data.material_components+(data.material_components===1?" material component":" material components")));
      if(data.volume_status==="numerical")block.append(node("p","Numerical volume "+fmt(data.numerical_volume)+" model units³"));
      if(data.unattempted)block.append(node("p",data.unattempted.toLocaleString()+" unattempted centers across the recorded grids"));
      if(data.reconstruction_evidence){
        const a=node("a","Checked reconstruction evidence");a.href=data.reconstruction_evidence;block.append(a);
      }
      if(data.unknown_mask){
        const a=node("a","Download historical grade mask");a.href=data.unknown_mask;a.download="";block.append(node("br"),a);
      }
      pane.append(block);detailEntries.push({row,tag,canvas:c,detail:true});
    }

    $("glb").hidden=!(row.model||row.arm&&atlas.order.includes(row.arm)&&atlas.arms[row.arm].abc.join()===row.physical.abc.join());
    if(!$("glb").hidden){
      const modelId=row.arm;$("glb").href="arms/"+modelId+".glb";
      await fetchScript("arms/"+modelId+".js");const parsed=await models.get(modelId);
      if(selected?.case===row.case){glbModel=parsed;redrawModel();}
    }
    if(selected?.case===row.case){refresh();if(history)$("case-title").focus({preventScroll:true});}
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
    const remembered=row.positions.find(record=>record.p.every((v,j)=>cmp(exact(v),exact(xyz[j]))===0));
    reach="OPEN";full="OPEN";
    const combine=(a,b)=>a==="OPEN"?b:b==="OPEN"||a===b?a:"CONFLICT";
    const sources=new Set();
    for(const key of ["RL","FL"]){
      const layer=row.layers[key];
      if(layer.physical_id!==row.physical_id||layer.task!==(key==="RL"?"reach":"full-pointing"))continue;
      let grade="OPEN";
      if(layer.qualification==="exact-empty"){
        grade="NO";sources.add("verified empty "+key);
      }else if(layer.intervals&&["analytic","lower-dimensional"].includes(layer.qualification)){
        grade=radial(xyz,layer.intervals);
        sources.add("closed radial intervals");
      }
      if(key==="RL")reach=grade;else full=grade;
    }
    if(remembered){
      reach=combine(reach,remembered.reach);
      full=combine(full,remembered.full);
      sources.add("verified exact-tip evidence");
    }
    if(sources.size)source=[...sources].join(" + ");
    if(!selected||selected.case!==row.case||tick!==queryEpoch)return;
    for(const [i,name] of ["x","y","z"].entries())$("tip-form").elements[name].value=xyz[i];
    const direction=item?.ray?` · Ray (${item.ray.join(", ")}) ${item.direction}`:"";
    $("query").textContent=`(${xyz.join(", ")}) · Reach ${reach} · Full pointing ${full}${direction} · ${source}`;
    if(item?.direction==="NO"&&item.proof?.reason)$("query").textContent+=" · "+item.proof.reason;
    $("query").dataset.proof=item?.proof?.sha256||"";
    if((reach==="CONFLICT"||full==="CONFLICT"))$("query").textContent+=" · Conflicting position evidence";
    if(!item&&full==="OPEN"&&reach==="OPEN"&&row.inspections.length){
      const distance=q=>Math.hypot(...q.p.map((v,i)=>norm(String(v))-p[i]));
      const nearby=row.inspections.reduce((a,b)=>distance(a)<=distance(b)?a:b);
      $("query").textContent+=" · Nearest stored tip ("+nearby.p.join(", ")+"), distance "+fmt(distance(nearby))+" model units.";
    }
    if(item?.section_view){
      const section=node("a","Open inspection evidence");
      section.href=item.section_view;section.target="_blank";section.rel="noopener";
      $("query").append(" · ",section);
    }
    if(item?.component)$("query").textContent+=" · "+item.component+" component witness";
    if(item?.cause)$("query").textContent+=" · verified "+item.cause;
    const fraction=Math.hypot(...p),h=Math.hypot(p[0],p[1]);
    if(row.profile==="narrow"){
      const c=length(row)[2],delta=h>=c?13-Math.asin(c/h)*180/Math.PI:NaN;
      $("formulation").textContent="Signed "+(p[0]<0?"negative":"positive")+" X · r "+fmt(fraction)+" · z "+fmt(p[2])+
        " · horizontal radius "+fmt(h)+" · yaw half-width "+(Number.isFinite(delta)&&delta>=0?fmt(delta)+"°":"outside the full-pointing yaw envelope")+
        (item?.full_proof?" · independent direction-disk receipt":"");
    }
    pointExport={schema:"uru.02g2.point.v1",case:row.case,physical_id:row.physical_id,physical:row.physical,
      units:"model",frame:"shoulder XYZ",p:remembered?.p||xyz,position_id:remembered?.id||null,
      reach,full,direction:item?.direction||"OPEN",ray:item?.ray||null,source,
      heading_proof:item?.ray?item?.proof||null:null,full_proof:remembered?.full_proof||null,pose:null};
    $("point-save").disabled=false;
    const wasWitness=$("pose").value.startsWith("witness")||$("pose").value==="adjusted";
    $("pose").querySelector('option[value="adjusted"]')?.remove();
    for(const option of $("pose").querySelectorAll('option[value^="witness"]'))option.remove();
    witnessed=item?.pose?[item.pose,...item.other_poses||[]]:[];
    for(const [i,value] of witnessed.entries()){
      const elbow=value.q_deg[2];
      $("pose").append(new Option("FK-verified witness · elbow "+(elbow<0?"−":elbow>0?"+":"0"),i?"witness"+i:"witness"));
    }
    if(witnessed.length){$("pose").value="witness";writePose(witnessed[0].q_deg);exportPose(witnessed[0].q_deg,"witness",0);}
    else if(wasWitness||item?.direction==="NO"){ $("pose").value="0"; writePose(row.poses[0].q_deg); }
    refresh();
  }
  function exportPose(angles,kind,index=null){
    if(!pointExport||!selected)return;
    const k=G.fk(length(selected),angles),tip=k.pivots.at(-1);
    const legal=jointMargins(selected,angles).every(v=>v!==null);
    const residual=Math.hypot(...tip.map((v,j)=>v-norm(String(pointExport.p[j]))));
    const ray=pointExport.ray,axis=k.tool_axis;
    const rayNorm=ray?Math.hypot(...ray):0;
    const axisResidual=rayNorm?Math.hypot(...axis.map((v,j)=>v-ray[j]/rayNorm)):null;
    const bound=kind==="witness"&&legal&&residual<=1e-7&&axisResidual!==null&&axisResidual<=1e-7;
    pointExport.pose={kind:bound?"verified-witness":kind==="reference"?"reference":"adjusted",
      witness_index:bound?index:null,q_deg:angles.slice(),tip,tool_axis:axis,legal,tip_residual:residual,axis_residual:axisResidual};
    if(kind==="witness"&&!bound)$("query").textContent+=" · Selected pose failed FK readback";
  }
  function componentCenter(){
    if(!selected)return;
    const item=$("component").value?selected.inspections[Number($("component").value)]:null;
    if(!item){
      $("overlay-status").textContent="No verified material component witness in this case.";
      return;
    }
    if($("plane").value==="orbit")$("plane").value="YZ";
    const axis={XY:2,XZ:1,YZ:0}[$("plane").value];
    $("offset").value=norm(String(item.p[axis]));$("offset").step=".00001";$("fit").checked=true;
    query(item.p,item).catch(report);
  }
  function openComparison(){
    if(!selected?.comparison)return;
    const data=selected.comparison;
    $("plane").value=data.plane;$("offset").value=norm(String(data.offset));
    $("comparison").hidden=false;$("comparison-label").textContent=data.title;
    $("comparison-figure").src=data.figure;$("comparison-proof").href=data.evidence;
    const item=selected.inspections.find(record=>record.section_view===data.figure);
    if(item)query(item.p,item).catch(report);else refresh();
  }
  function save(file,data){download(file,JSON.stringify(data,null,2)+"\n","application/json");}
  function download(file,data,type){
    const href=URL.createObjectURL(data instanceof Blob?data:new Blob([data],{type}));
    const a=node("a");a.href=href;a.download=file;a.hidden=true;document.body.append(a);a.click();
    setTimeout(()=>{a.remove();URL.revokeObjectURL(href);},2000);
  }
  async function sectionExport(csv=false){
    if(!selected)return;
    if($("plane").value==="orbit")$("plane").value="XY";
    const row=selected,plane=$("plane").value,axis={XY:2,XZ:1,YZ:0}[plane],raw=$("offset").value;
    const exactOffset=exact(raw),offset=norm(raw),sections={},epoch=queryEpoch;
    const basis=plane==="XY"?[[1,0,0],[0,1,0]]:plane==="XZ"?[[1,0,0],[0,0,1]]:[[0,1,0],[0,0,1]];
    for(const tag of tags){
      const layer=row.layers[tag], partial=layer.qualification==="partial";
      let available=layer.qualification==="exact-empty"?"exact-empty":layer.mesh?partial?"diagnostic":"available":"unavailable";
      let cut=available==="exact-empty"?{axis,offset,segments:[],points:[]}:null;
      if(layer.mesh){
        try{cut=G.cut(await mesh(layer),axis,offset);}
        catch(error){available="unavailable";markMissing(row,tag,error);}
      }
      if(cut&&layer.qualification==="lower-dimensional"&&layer.intervals){
        for(const interval of layer.intervals){
          if(interval.kind!=="sphere"||!interval.lo.rational)continue;
          const radius=exact(interval.lo.rational), absolute=exactOffset[0]<0n?[-exactOffset[0],exactOffset[1]]:exactOffset;
          if(cmp(radius,absolute)===0){
            const point=[0,0,0];point[axis]=offset;cut.segments=[];cut.points=[point];
          }
        }
      }
      sections[tag]={physical_id:row.physical_id,task:layer.task,source:layer.source_stage,
        availability:available,qualification:layer.qualification,dimension:cut?
          cut.segments.length?1:cut.points.length?0:null:null,mesh_sha256:layer.mesh_sha256,
        evidence:layer.reconstruction_evidence,geometry:cut};
    }
    if(selected!==row||epoch!==queryEpoch||$("plane").value!==plane||$("offset").value!==raw)return;
    const payload={schema:"uru.02g2.section.v1",case:row.case,physical_id:row.physical_id,
      plane,axis,basis,offset,exact_offset:raw,frame:"shoulder XYZ",units:"model",sections};
    const wire=new TextEncoder().encode(JSON.stringify(payload));
    const checksum=await crypto.subtle.digest("SHA-256",wire);
    payload.sha256=[...new Uint8Array(checksum)].map(v=>v.toString(16).padStart(2,"0")).join("");
    if(selected!==row||epoch!==queryEpoch||$("plane").value!==plane||$("offset").value!==raw)return;
    if(csv){
      const columns=["layer,availability,qualification,physical_id,task,plane,exact_offset,type,x0,y0,z0,x1,y1,z1"];
      for(const [tag,{geometry,availability,qualification,physical_id,task}] of Object.entries(sections)){
        const row=[tag,availability,qualification,physical_id,task,plane,raw];
        columns.push([...row,"status","","","","","",""].join(","));
        for(const [a,b] of geometry?.segments||[])columns.push([...row,"segment",...a,...b].join(","));
        for(const point of geometry?.points||[])columns.push([...row,"point",...point,...point].join(","));
      }
      download(row.case+"-"+plane+".csv",columns.join("\n")+"\n","text/csv");return;
    }
    refresh();save(row.case+"-"+plane+".json",payload);
  }
  function returnTo(modeChoice){
    history.replaceState(null,"",location.pathname+location.search);gallery(modeChoice);
  }
  function fromHash(){
    if(!atlas)return;
    const name=new URLSearchParams(location.hash.slice(1)).get("case");
    if(name){
      const row=[...atlas.cases,...atlas.references].find(v=>v.case===name);
      if(row&&selected!==row)open(row,false).catch(report);
    }else if(selected)gallery(mode);
  }
  for(const name of ["catalog","control"])$(name).addEventListener("click",()=>returnTo(name));
  $("close-case").addEventListener("click",()=>returnTo(mode));
  for(const name of ["plane","angle","offset","quarter","reach","full","r0","f0","fit","opacity","diagnostic"])$(name).addEventListener("input",()=>{
    refresh();if(name==="angle")redrawModel();
  });
  $("reset").addEventListener("click",()=>{$("angle").value=35;$("offset").value=0;$("offset").step=".01";
    $("plane").value="orbit";$("opacity").value=.42;$("fit").checked=false;$("quarter").checked=false;refresh();redrawModel();});
  $("known").addEventListener("change",()=>{
    const id=$("known").value;if(id==="")return;const item=selected.inspections[Number(id)];
    if(item.section){$("plane").value=item.section.plane;$("offset").value=norm(String(item.section.offset));}
    query(item.p,item).catch(report);
  });
  $("pose").addEventListener("change",()=>{
    const option=$("pose").value;
    if(option.startsWith("witness")){
      const i=Number(option.slice(7))||0, q=witnessed[i].q_deg;
      writePose(q);exportPose(q,"witness",i);
    }else{
      const q=selected.poses[Number(option)].q_deg;writePose(q);exportPose(q,"reference");
    }
  });
  $("tip-form").addEventListener("submit",event=>{event.preventDefault();const values=new FormData(event.currentTarget);
    query(["x","y","z"].map(k=>String(values.get(k)))).catch(report);});
  $("center-feature").addEventListener("click",componentCenter);
  $("first-cut").addEventListener("click",openComparison);
  $("section-save").addEventListener("click",()=>sectionExport().catch(report));
  for(const id of ["obj","mtl","obj-spec"])$(id).addEventListener("click",event=>{
    if(selected&&unavailable.has(selected.case)){event.preventDefault();return;}
    if(!selected?.export_payload)return;
    event.preventDefault();
    const row=selected;
    fetchScript(row.export_payload).then(async ()=>{
      const packed=downloads.get(row.case)?.[id];
      if(!packed)throw new Error("Missing offline export data");
      const filename=id==="mtl"?"workspace.mtl":row.case+(id==="obj-spec"?".json":".obj");
      const bytes=await unzip(packed);
      if(selected!==row||unavailable.has(row.case))return;
      download(filename,bytes,id==="obj-spec"?"application/json":"text/plain");
    }).catch(report);
  });
  $("section-csv").addEventListener("click",()=>sectionExport(true).catch(report));
  $("point-save").addEventListener("click",()=>{if(pointExport)save(pointExport.case+"-point.json",pointExport);});
  $("image-save").addEventListener("click",()=>{
    if(selected)$("overlay").toBlob(file=>{if(file&&selected)download(selected.case+".png",file,"image/png");},"image/png");
  });
  $("overlay").addEventListener("click",event=>{
    if(!selected)return;
    const plane=$("plane").value,axes={XY:[0,1,2],XZ:[0,2,1],YZ:[1,2,0]}[plane];
    if(!axes){$("query").textContent="Choose a section plane before picking a Cartesian tip.";return;}
    const c=$("overlay"),rect=c.getBoundingClientRect(),view=extentFor(detailEntries[0]);
    const scale=Math.min(c.width,c.height)/2/view.span,p=[...view.center];
    p[axes[0]]+=((event.clientX-rect.left)*c.width/rect.width-c.width/2)/scale;
    p[axes[1]]+=(c.height/2-(event.clientY-rect.top)*c.height/rect.height)/scale;
    p[axes[2]]=view.offset;query(p.map(v=>v.toFixed(8))).catch(report);
  });
  window.addEventListener("hashchange",fromHash);
  window.UruAtlas=data=>{
    atlas=data;document.body.dataset.renderer=G.mode;
    if(location.hash){gallery(mode);fromHash();}
    else open(atlas.cases.find(v=>v.case==="10-narrow"),false).catch(report);
  };
})();
