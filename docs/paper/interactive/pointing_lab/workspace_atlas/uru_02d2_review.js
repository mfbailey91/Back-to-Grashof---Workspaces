"use strict";
(() => {
  const D=window.Uru02D2Data,S=Uru02D2Sections,R=UruRequest;
  const elem=id=>document.getElementById(id);
  const names=["cut","method","resolution","phase","budget"];
  const layers=["ideal","limited","loss","open","contacts","full"];
  const commands=["obj-export","sidecar-export","reopen-obj"];
  const cuts=new Map(D.cuts.map(c=>[c.id,c]));
  const rows=new Map(D.products.map(row=>[row.id,row]));
  const stored=new Map();
  const round=value=>Number(value.toPrecision(7)).toString();
  const exact=vector=>vector.join(", ");
  const json=value=>JSON.stringify(value,null,2)+"\n";
  const initialCut=rows.get("B2-cut|09|52|0|4T");
  const pointState={cut:"09-gap",method:initialCut?.asset?"B2-cut":"B2",resolution:"52",phase:"0",budget:"4T",probe:0};
  const methods=["B2",...(D.products.some(row=>row.cut_only)?["B2-cut"]:[]),"C-seeded","A-refined"];
  const methodLabel=name=>({"B2-cut":"B2 · cut window","C-seeded":"C · seeded"}[name]||name);
  const token=location.hash.slice(1).split(":");
  if(token.length===6){
    for(const [i,field] of names.entries())pointState[field]=token[i];
    pointState.probe=Number(token[5]);
  }
  let renderId=0, current=null;
  window.Uru02D2Mesh=Object.create(null);
  function set(name,text){elem(name).textContent=text;}
  function create(tag,host,text){const node=document.createElement(tag);node.textContent=text;host.append(node);return node;}
  function dl(target,entries){
    target.replaceChildren();
    for(const [key,value] of entries){create("dt",target,key);create("dd",target,value??"—");}
  }
  function hash(){return names.map(name=>pointState[name]).concat(pointState.probe).join(":");}
  function saveState(){
    const value="#"+hash();
    if(location.hash!==value)history.replaceState(null,"",value);
  }
  function blobDownload(data,name,type){
    const url=URL.createObjectURL(new Blob([data],{type}));
    const a=Object.assign(document.createElement("a"),{href:url,download:name});
    document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),5000);
  }
  async function sha(bytes){
    const value=await crypto.subtle.digest("SHA-256",bytes);
    return Array.from(new Uint8Array(value),b=>b.toString(16).padStart(2,"0")).join("");
  }
  function load(row){
    if(!stored.has(row.id)){
      const promise=new Promise((resolve,reject)=>{
        const script=document.createElement("script");
        script.src=row.asset;
        script.addEventListener("load",()=>{script.remove();resolve(window.Uru02D2Mesh[row.id]);});
        script.addEventListener("error",()=>{script.remove();reject(Error("Local artifact could not be opened"));});
        document.head.append(script);
      });
      stored.set(row.id,promise);
    }
    return stored.get(row.id);
  }
  const probeRows=(cut,row)=>cut.points.map(probe=>row?.probes?.find(item=>
    Array.isArray(item.p)&&item.p.every((value,i)=>value===probe.request.target[i]))||{});
  function updateChart(){
    if(!current)return;
    const {cut,artifact,probes,row}=current;
    const show=Object.fromEntries(layers.map(layer=>[layer,elem(layer+"-layer").checked]));
    show.reach=show.limited;
    const common={zoom:elem("zoom").checked,show,active:pointState.probe,probes};
    S.draw(elem("reference-section"),cut,{...common,trial:false});
    S.draw(elem("trial-section"),cut,{...common,trial:true,segments:artifact?.segments,
      unavailable:cut.kind==="candidate"&&(!artifact||row?.method==="Physical")});
  }
  function showPoint(){
    const {cut,row,probes}=current, point=cut.points[pointState.probe], methodProbe=probes[pointState.probe];
    const {request,decision,pose}=point;
    const policy=point.missing_heading?.direction || point.missing_heading;
    dl(elem("point-detail"),[["Target (base XYZ)",exact(request.target)],
      ["Geometry",`${request.geometry_id} · ${exact(request.lengths)}`],
      ["Position",`${decision.position} · ${decision.reason}`],
      ["Requested heading",`${decision.heading} · ${exact(request.direction)}`],
      ["Full coverage",decision.classification],["Counterexample",Array.isArray(policy)?exact(policy):null],
      ["Target source",request.target_provenance],
      ["Selected method",methodLabel(pointState.method)],
      ["Method point reason",methodProbe.reason||methodProbe.partition_reason||(methodProbe.partition?
        `Partition ${methodProbe.partition}; reopened OBJ ${methodProbe.mesh}.` : row?.reason||
        (cut.kind==="candidate"?"No matching point receipt was included.":"Analytical / direct point result."))]]);
    const table=elem("pose").tBodies[0];
    table.replaceChildren();
    if(pose){
      const selected=point.selected_pose?"Requested-heading pose":"Position witness with a different heading";
      set("pose-reason",`${selected}. Independent FK position residual ${pose.independent_error.toExponential(2)}.`);
      for(const [i,q] of pose.angles_deg.entries()){
        const tr=table.insertRow(),margin=pose.margins_deg[i];
        for(const value of [`q${i+1}`,`${round(q)}°`,margin===null?"Free":`${round(margin)}°`])tr.insertCell().textContent=value;
      }
    }else set("pose-reason","No verified pose for this request.");
    const selected=`review02d2=${encodeURIComponent(hash())}&`+R.toSearch(request).slice(1);
    elem("lab-link").href="lab/index.html?lab=v2&family=A&workspace=limited&"+selected;
    elem("editor-link").href="lab/uru.html?"+selected;
  }
  function selectPoint(index){
    pointState.probe=index;
    saveState();
    for(const [i,row] of [...elem("cut-table").tBodies[0].rows].entries())
      row.querySelector("button").setAttribute("aria-pressed",String(index===i));
    showPoint();updateChart();
  }
  function fillTable(cut,probes){
    const body=elem("cut-table").tBodies[0];
    body.replaceChildren();
    for(const [i,point] of cut.points.entries()){
      const tr=body.insertRow(),probe=probes[i];
      const button=create("button",tr.insertCell(),point.label);
      button.type="button";button.onclick=()=>selectPoint(i);
      button.setAttribute("aria-pressed",String(i===pointState.probe));
      for(const value of [exact(point.request.target),point.decision.position,probe.partition||"—",probe.mesh||"UNAVAILABLE"])
        tr.insertCell().textContent=value;
    }
  }
  function display(){
    const {cut,row,probes}=current;
    set("cut-title",cut.title);set("cut-description",cut.description);
    const method=methodLabel(pointState.method);
    set("method-pane",cut.kind==="candidate"?method+" · selected trial":"Limited · analytical controls");
    const title=row?`${method} · ${row.status} · ${row.resolution} divisions · phase ${row.phase} · ${row.budget}`:
      `${method} · ${cut.kind==="candidate"?"UNAVAILABLE":"point evidence"}`;
    const reason=row?.reason||(cut.kind==="candidate"?"No audited product for this selection.":"Separate from the solid trial.");
    set("method-status",`${title}. ${reason}`);
    set("full-status",cut.kind==="candidate"
      ? "Limited FULL pointing is proved empty under the five-stop hypotheses. The position solid is assessed separately."
      : cut.analytical_bands ? "Limited FULL bands · "+cut.analytical_bands.full.map(exact).join(" · ") : "Limited FULL evidence is evaluated for the selected point.");
    const declared=cut.brackets?.map(([lo,hi,from,to])=>`[${round(lo)}, ${round(hi)}] ${from}→${to}`).join(" · ");
    set("crossings",declared?"Reference brackets · "+declared:"");
    const scored=D.products.filter(item=>item.arm===cut.arm&&item.selection===pointState.method&&
      item.probes?.length&&!item.cut_only).map(item=>({item,held:item.probes.filter(probe=>!probe.passed).length}));
    const worst=Math.max(-1,...scored.map(entry=>entry.held));
    const worstSlots=scored.filter(entry=>entry.held===worst);
    elem("worst-phase").hidden=!worstSlots.length;
    set("worst-phase",worstSlots.length?`Most held probes among available ${method} phases for this cut (${worst} of ${worstSlots[0].item.probes.length}) · `+
      worstSlots.map(({item})=>`phase ${item.phase}, n=${item.resolution}, ${item.budget}`).join(" · "):"");
    fillTable(cut,probes);showPoint();updateChart();
  }
  async function select(){
    const issued=++renderId;
    const cut=cuts.get(pointState.cut)||D.cuts[0];
    pointState.cut=cut.id;
    if(!Number.isInteger(pointState.probe)||pointState.probe<0||pointState.probe>=cut.points.length)pointState.probe=0;
    if(cut.kind!=="candidate")pointState.method="Physical";
    else if(!methods.includes(pointState.method))pointState.method="B2";
    for(const name of ["resolution","phase","budget"])
      if(![...elem(name).options].some(opt=>opt.value===pointState[name]))pointState[name]=elem(name).options[0].value;
    for(const name of names){elem(name).value=pointState[name];elem(name).disabled=name!=="cut"&&cut.kind!=="candidate";}
    const row=rows.get([pointState.method,cut.arm,pointState.resolution,pointState.phase,pointState.budget].join("|"));
    current={cut,row,probes:probeRows(cut,row),artifact:null};
    for(const id of commands)elem(id).disabled=true;
    elem("reopen-obj").value="";
    set("replay-status",row?.asset?"Checking selected OBJ and sidecar…":
      cut.kind==="candidate"?"No OBJ available for this selection.":"Use the URU explorer for this control's analytical mesh disposition.");
    saveState();display();
    if(!row?.asset)return;
    try{
      const raw=await load(row);
      if(issued!==renderId)return;
      if(!raw||raw.identity!==row.id||raw.sidecar.sha256!==row.sha256||
          await sha(new TextEncoder().encode(raw.obj))!==row.sha256)throw Error("OBJ or sidecar identity differs");
      if(issued!==renderId)return;
      const mesh=S.readObj(raw.obj);
      const segments=S.section(mesh,cut.plane);
      current.artifact={raw,segments};
      updateChart();
      for(const id of commands)elem(id).disabled=false;
      set("replay-status",`Selected ${row.method} OBJ SHA-256 ${row.sha256}. ${segments.length} segments on this physical plane.`);
    }catch(error){
      if(issued===renderId)set("replay-status","Selected OBJ unavailable. "+error.message);
    }
  }
  function evidence(){
    const {cut,row,probes}=current;
    return {schema:"uru02d2.review-cut.v1",selection:hash(),frame:D.frame,units:D.units,
      source_version:D.source_version,solver_version:D.solver_version,scope:cut.kind,
      plane:cut.plane,method:row||null,ideal:cut.reference_bands,analytical:cut.analytical_bands||null,
      reference_brackets:cut.brackets||[],selected_probe:pointState.probe,
      browser_replay:current.replayed||null,
      warnings:["Reference point decisions apply to the exact requests.","Trial mesh membership is numerical.",
        "Unresolved areas and contacts are separate from volume."],
      probes:cut.points.map((point,i)=>({...point,method_probe:probes[i]}))};
  }
  elem("obj-export").onclick=()=>{
    const {artifact,row}=current;
    if(artifact)blobDownload(artifact.raw.obj,row.filename,"text/plain");
  };
  elem("sidecar-export").onclick=()=>{
    const {artifact,row}=current;
    if(artifact)blobDownload(json(artifact.raw.sidecar),row.filename.replace(/\.obj$/, ".json"),"application/json");
  };
  const downloadStem=()=>hash().replaceAll(":","-");
  elem("section-export").onclick=()=>{
    const {probes,cut,row}=current;
    const table=[["method","arm","phase","budget","resolution","frame","units","probe","x","y","z","reference","partition","mesh","artifact_status","source","proof_scope"],
      ...cut.points.map((point,i)=>[row?.method||pointState.method,cut.arm,row?.phase??pointState.phase,row?.budget||pointState.budget,
        row?.resolution||pointState.resolution,D.frame,D.units,point.id,...point.request.target,
        point.decision.position,probes[i].partition||"UNAVAILABLE",probes[i].mesh||"UNAVAILABLE",
        row?.status||"UNAVAILABLE",row?.source||D.source_version,row?.proof_scope||"Point check"])];
    const field=value=>String(value).match(/[,"\n]/)?'"'+String(value).replaceAll('"','""')+'"':value;
    blobDownload(table.map(line=>line.map(field).join(",")).join("\n")+"\n",downloadStem()+"-section.csv","text/csv");
  };
  elem("evidence-export").onclick=()=>blobDownload(json(evidence()),downloadStem()+"-evidence.json","application/json");
  elem("reopen-obj").onchange=async event=>{
    const file=event.target.files[0], selection=current;
    if(!file||!selection.artifact)return;
    selection.replayed=null;
    try{
      const bytes=await file.arrayBuffer(),digest=await sha(bytes);
      if(selection!==current)return;
      if(digest!==selection.row.sha256)throw Error("SHA-256 differs from the selected slot");
      const mesh=S.readObj(new TextDecoder().decode(bytes));
      const labels=selection.cut.points.map(point=>S.membership(mesh,point.request.target));
      const segments=S.section(mesh,selection.cut.plane);
      const transitions=S.trace(mesh,selection.cut.plane.cursorLine);
      const vertical=selection.cut.id==="09-gap";
      const crossings=transitions.map(event=>({
        coordinate:vertical?event.distance+selection.cut.plane.cursorLine[0][2]:event.distance,sense:event.sense}));
      const crossingAxis=vertical?"z in base XYZ":"distance on selected ray";
      const cuts=crossings.length?` · crossings (${crossingAxis}) `+
        crossings.map(event=>`${round(event.coordinate)} ${event.sense}`).join(" / "):"";
      const mismatches=selection.probes.filter((p,i)=>["IN","OUT","AMBIGUOUS"].includes(p.mesh)&&p.mesh!==labels[i]);
      const status=elem("replay-status");
      status.dataset.replay=mismatches.length?"MISMATCH":"MATCH";
      selection.replayed={status:status.dataset.replay,sha256:digest,point_membership:labels,
        section_segments:segments.length,crossing_axis:crossingAxis,crossings};
      status.textContent=`Reopened exact OBJ · ${labels.join(" / ")} · ${segments.length} section segments`+cuts+
        (mismatches.length?" · browser and audit differ.":" · matched selected bytes.");
    }catch(error){
      if(selection===current){elem("replay-status").dataset.replay="REJECTED";set("replay-status","OBJ rejected. "+error.message);}
    }
  };
  for(const name of names)elem(name).onchange=()=>{
    pointState[name]=elem(name).value;
    if(name==="cut")pointState.probe=0;
    delete elem("replay-status").dataset.replay;
    select();
  };
  for(const id of ["zoom",...layers.map(layer=>layer+"-layer")])elem(id).onchange=updateChart;
  for(const id of ["reference-section","trial-section"])elem(id).onclick=event=>{
    const canvas=event.currentTarget,rect=canvas.getBoundingClientRect();
    const target=[(event.clientX-rect.left)*canvas.width/rect.width,(event.clientY-rect.top)*canvas.height/rect.height];
    const view=S.viewport(current.cut,canvas,elem("zoom").checked);
    const candidates=current.cut.points.map((point,i)=>{
      const screen=view.to(S.project(point.request.target,current.cut.plane));
      return [Math.hypot(target[0]-screen[0],target[1]-screen[1]),i];
    }).sort((a,b)=>a[0]-b[0]);
    if(candidates[0][0]<25)selectPoint(candidates[0][1]);
  };
  for(const cut of D.cuts)elem("cut").add(new Option(cut.title,cut.id));
  for(const name of [...methods,"Physical"])elem("method").add(new Option(methodLabel(name),name));
  set("disposition",D.disposition);
  select();
})();
