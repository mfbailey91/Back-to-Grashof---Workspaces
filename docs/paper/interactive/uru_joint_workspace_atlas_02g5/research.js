"use strict";
(() => {
  const el=id=>document.getElementById(id), A=window.UruAnalysis, G=window.UruGraphics, Inv=window.UruInverse;
  const canvas=el("section"), ctx=canvas.getContext("2d");
  const axes={XY:[0,1,2],XZ:[0,2,1],YZ:[1,2,0]}, names="XYZ";
  const promises=new Map(), models=new Map(), meshes=new Map();
  let data,row,tip,tipNumbers,pose,plane="XZ",offset=0,offsetExact="0",receipt,cut,epoch=0;
  const fmt=value=>String(Number(Number(value).toPrecision(5)));
  const coords=t=>t.map(value=>A.number(A.exact(value)));
  const form=el("point-form");
  function element(tag,text){const node=document.createElement(tag);node.textContent=text;return node;}
  function fail(error){el("display-status").textContent=error.message;}
  function load(path){
    if(!promises.has(path)){
      promises.set(path,new Promise((resolve,reject)=>{
        const script=document.createElement("script");
        script.src=path;script.onload=resolve;
        script.onerror=()=>reject(Error("Offline asset unavailable. Analytical results remain available."));
        document.head.append(script);
      }));
    }
    return promises.get(path);
  }
  function packed(raw){
    const bytes=Uint8Array.from(atob(raw),c=>c.charCodeAt(0));
    return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
  }
  const wirePath=key=>document.currentScript?.getAttribute("src")||key;
  window.UruMesh=(key,raw)=>meshes.set(wirePath(key),Promise.all([packed(raw.vertices),packed(raw.faces),packed(raw.points)])
    .then(([v,f,p])=>({vertices:new Float32Array(v),faces:new Uint32Array(f),points:new Float32Array(p)})));
  window.UruObj=(key,raw)=>meshes.set(wirePath(key),Promise.all([packed(raw.vertices),packed(raw.faces),packed(raw.points)])
    .then(([v,f,p])=>({vertices:new Float64Array(v),faces:new Uint32Array(f),points:new Float64Array(p)})));
  window.UruModel=(key,raw)=>models.set(key,packed(raw).then(G.parseGLB));
  function view(){
    const basis=axes[plane], scale=(canvas.height-62)/(2*row.span), center=[canvas.width/2,canvas.height/2-2];
    const project=p=>[center[0]+scale*p[basis[0]],center[1]-scale*p[basis[1]]];
    return {basis,scale,center,project};
  }
  function dot(p,color,size,project,fill=true){
    const [x,y]=project(p);ctx.beginPath();ctx.arc(x,y,size,0,Math.PI*2);
    ctx.fillStyle=color;ctx.strokeStyle=color;if(fill)ctx.fill();else ctx.stroke();
  }
  function drawSection(){
    const ticket=++epoch;
    const v=view(), {basis,scale,center,project}=v, shrink=4;
    const W=Math.ceil(canvas.width/shrink),H=Math.ceil(canvas.height/shrink);
    const bitmap=document.createElement("canvas");bitmap.width=W;bitmap.height=H;
    const mini=bitmap.getContext("2d"), pixels=mini.createImageData(W,H);
    let open=0;
    const hasReach=el("reach").checked, hasFull=el("full").checked;
    for(let j=0;j<H;j++)for(let i=0;i<W;i++){
      const p=[0,0,0];
      p[basis[0]]=((i+.5)*shrink-center[0])/scale;
      p[basis[1]]=(center[1]-(j+.5)*shrink)/scale;
      p[basis[2]]=offset;
      const [reach,full]=A.sample(row.chart,p);
      let color=[252,254,255];
      if(hasReach&&reach)color=[202,222,234];
      if(hasFull&&full==="YES")color=[5,126,114];
      if(hasFull&&full==="OPEN"){
        open++;
        if(el("uncertainty").checked&&(i+j)%4===0)color=[125,145,161];
      }
      pixels.data.set([...color,255],(j*W+i)*4);
    }
    mini.putImageData(pixels,0,0);
    ctx.imageSmoothingEnabled=false;ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
    ctx.fillStyle="#496479";ctx.strokeStyle="#a2b4c2";ctx.lineWidth=1;ctx.font="12px system-ui";
    ctx.beginPath();ctx.moveTo(24,center[1]);ctx.lineTo(canvas.width-24,center[1]);ctx.moveTo(center[0],16);ctx.lineTo(center[0],canvas.height-20);ctx.stroke();
    ctx.fillText(names[basis[0]],canvas.width-20,center[1]+5);ctx.fillText(names[basis[1]],center[0]+8,18);
    for(let u=Math.ceil(-row.span*2)/2;u<=row.span;u+=.5){
      if(!u)continue;
      const x=center[0]+scale*u, y=center[1]-scale*u;
      ctx.fillText(String(u),x-8,center[1]+17);ctx.fillText(String(u),center[0]+7,y+4);
    }
    canvas.dataset.openPixels=String(open);
    canvas.dataset.diagnostic="off";
    const marker=()=>{
      if(cut&&cut.start[basis[2]]===offsetExact&&cut.finish[basis[2]]===offsetExact){
        const start=coords(cut.start), end=coords(cut.finish), at=t=>start.map((a,i)=>a+(end[i]-a)*t);
        const middle=b=>at(b.map(value=>A.number(A.evidenceExact(value))).reduce((s,u)=>s+u,0)/2);
        if(el("trace").checked){
          for(const r of cut.intervals){
            for(const b of [r.start,r.finish])dot(middle(b),"#7246b2",4,project,false);
            ctx.beginPath();ctx.moveTo(...project(middle(r.start)));ctx.lineTo(...project(middle(r.finish)));
            ctx.lineWidth=2;ctx.strokeStyle="#087e72";ctx.stroke();
          }
        }
        if(el("contacts").checked)for(const r of cut.contacts)dot(middle(r.parameter),"#7246b2",4,project);
      }
      if(tipNumbers&&tipNumbers[basis[2]]===offset)dot(tipNumbers,"#182e48",7,project,false);
    };
    marker();
    el("section-title").textContent=plane+" · "+names[basis[2]]+" = "+offsetExact;
    const status="Section pixels sample admitted analytical predicates."+(open?" Hatched pixels retain OPEN full pointing.":"");
    el("display-status").textContent=status;
    if(!el("diagnostic").checked)return;
    const current=row, diagnostic=displayedMesh();
    if(!diagnostic){canvas.dataset.diagnostic="unavailable";el("display-status").textContent=status+" This wire format is unavailable.";return;}
    load(diagnostic.path).then(()=>meshes.get(diagnostic.path)).then(mesh=>{
      if(ticket!==epoch||current!==row||!mesh)return;
      const outlines=G.cut(mesh,basis[2],offset);
      ctx.beginPath();
      for(const [p,q] of outlines.segments){ctx.moveTo(...project(p));ctx.lineTo(...project(q));}
      ctx.strokeStyle="#b15218";ctx.lineWidth=1.6;ctx.setLineDash([5,3]);ctx.stroke();ctx.setLineDash([]);
      marker();
      canvas.dataset.diagnostic="drawn";
      el("display-status").textContent=status+" Dashed contour · "+diagnostic.format+" · "+diagnostic.scope+".";
    }).catch(error=>{if(ticket===epoch){canvas.dataset.diagnostic="unavailable";el("display-status").textContent=status+" "+error.message;}});
  }
  function displayedMesh(){
    const format=el("wire").value;
    if(el("variant").value==="refined")return row.refined?.[format];
    return format==="OBJ"?row.obj_diagnostic:row.diagnostic;
  }
  function stops(){
    const dl=el("stops"), physical=row.physical;
    dl.replaceChildren(element("dt","a / b / c"),element("dd",physical.abc.join(" / ")));
    physical.stops_deg.forEach((stop,i)=>{
      const bands=Array.isArray(stop[0])?stop:[stop];
      dl.append(element("dt","J"+(i+1)),element("dd",bands.map(([lo,hi])=>"["+lo+", "+hi+"]°").join(" or ")));
    });
  }
  function robot(){
    const current=row, q=pose||row.reference_q, aa=coords(row.physical.abc), k=G.fk(aa,q);
    const c=el("robot"), layout={center:[row.span*.18,0,row.span*.23],span:row.span*.62,plane:"orbit",angle:35,quarter:false,query:null};
    G.draw(c,G.schematic(k.pivots),layout);
    load("arms/"+row.arm+".js").then(()=>models.get(current.arm)).then(model=>{
      if(row===current&&(pose||row.reference_q)===q&&model)G.draw(c,G.articulated(model,q).parts,layout);
    }).catch(()=>{});
    el("pose-caption").textContent=pose?"FK-checked position witness":"Reference pose";
  }
  function candidateDirections(p){
    const values=[];
    if(Math.hypot(...p)>0)values.push(p,p.map(x=>-x));
    for(const v of [[-1,0,0],[1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]])values.push(v);
    for(let i=0;i<64;i++){
      const z=1-2*(i+.5)/64, a=i*Math.PI*(3-Math.sqrt(5)), r=Math.sqrt(1-z*z);
      values.push([r*Math.cos(a),r*Math.sin(a),z]);
    }
    return values.map(v=>{const norm=Math.hypot(...v);return v.map(x=>x/norm);});
  }
  function witness(p){
    const lengths=coords(row.physical.abc), stop6=row.physical.stops_deg.map(r=>(Array.isArray(r[0])?r:[r]).map(pair=>coords(pair)));
    let cases=[[]];
    for(const bands of stop6.slice(0,5))cases=cases.flatMap(chosen=>bands.map(band=>[...chosen,band]));
    if(!stop6[5].some(([lo,hi])=>lo<=0&&0<=hi))return null;
    const radToDeg=180/Math.PI;
    const withinStops=q=>q.every((angle,i)=>stop6[i].some(([lo,hi])=>lo<=angle&&angle<=hi));
    function verify(q_deg,direction){
      if(!withinStops(q_deg))return null;
      const fk=G.fk(lengths,q_deg);
      const pe=Math.hypot(...p.map((v,i)=>v-fk.tip[i]));
      const de=Math.hypot(...direction.map((v,i)=>v-fk.tool_axis[i]));
      if(pe>2e-10*lengths.reduce((a,b)=>a+b,0)||de>2e-10)return null;
      return {q_deg,direction,tip:fk.tip,axis:fk.tool_axis,position_error:pe,direction_error:de,
        verification:"Closed joint components and independent FK readback at binary64 precision"};
    }
    const horizontal=Math.hypot(p[0],p[1]), radial=Math.hypot(...p);
    if(radial>0){
      const outward=p.map(value=>value/radial);
      const extended=[Math.atan2(p[1],p[0])*radToDeg,-Math.atan2(p[2],horizontal)*radToDeg,0,0,0,0];
      const direct=verify(extended,outward);
      if(direct)return direct;
    }
    for(const direction of candidateDirections(p))for(const limits of cases){
      const attempt=Inv.solve(lengths,p,direction,limits);
      if(attempt.status!=="YES")continue;
      const hit=verify([...attempt.q.map(a=>a*radToDeg),0],direction);
      if(hit)return hit;
    }
    return null;
  }
  function checkTip(values){
    tip=values.map(v=>A.canonical(A.exact(v)));tipNumbers=coords(tip);
    const grades=A.rangeDecision(row.chart,tip);
    const stored=row.blocked.find(p=>p.tip.every((q,i)=>q===tip[i]))||null;
    if(stored&&grades.full==="YES")throw Error("A directed exclusion conflicts with the analytical full-pointing grade.");
    const hit=grades.reach==="NO"?null:witness(tipNumbers);
    pose=hit?.q_deg??null;
    receipt={schema:"uru.02g5.atlas-point.v1",case:row.case,physical_id:row.physical_id,physical:row.physical,tip,
      task:"full-pointing",frame:"shoulder-xyz",units:"model",reach:grades.reach,full_pointing:grades.full,
      active_chart:grades.active_chart,clearance:grades.clearance,
      source:"outward arithmetic on admitted physical chart",reason:grades.scope,
      full_certificate:grades.full==="YES"?row.chart_evidence:null,
      missing_heading:stored,position_witness:hit};
    const verdict=el("verdict");
    verdict.dataset.reach=grades.reach;verdict.dataset.full=grades.full;
    verdict.replaceChildren(element("strong","Reach "+grades.reach+" · Full pointing "+grades.full),element("p",grades.scope));
    if(grades.full==="YES")verdict.append(element("p","Full-direction certificate · "+row.chart_label));
    if(grades.active_chart&&grades.clearance)verdict.append(element("p",
      grades.active_chart+" · clearance enclosure "+grades.clearance.map(q=>fmt(A.number(A.exact(q)))).join(" to ")));
    if(stored){
      const unit=stored.proof.normalized, c=coords(row.physical.abc)[2];
      const radius=Math.hypot(...tipNumbers.map((value,i)=>value-c*unit[i]));
      verdict.append(element("p","Verified missing heading ("+stored.ray.join(", ")+") · wrist radius "+fmt(radius)+"."));
    }
    else if(grades.full==="NO")verdict.append(element("p","The chart excludes full pointing. This tip has no saved directional exclusion packet."));
    const note=el("witness");
    note.replaceChildren(element("p",hit?"Legal pose · tip residual "+fmt(hit.position_error)+" model units":"No legal pose was recovered by the offline witness search."));
    el("point-json").disabled=false;
    for(const [i,k] of Object.entries(["x","y","z"]))form.elements[k].value=tip[i];
    robot();drawSection();
  }
  function cutLabel(value){
    if(value[0]===value[1])return value[0];
    return "["+value.join(", ")+"]";
  }
  function showCut(item, movePlane){
    cut=item?.packet??null;
    const out=el("cut-result");
    el("section-json").disabled=!cut;el("section-csv").disabled=!cut;
    out.replaceChildren();
    if(!cut){out.append(element("p","No admitted line packet for this mechanism."));return;}
    out.dataset.status=cut.status;
    out.append(element("p",cut.start.join(", ")+" → "+cut.finish.join(", ")+" · parameter t from 0 to 1"));
    const list=element("ul","");
    if(!cut.intervals.length&&!cut.contacts.length&&!cut.unresolved.length)
      list.append(element("li","Exact empty line segment."));
    for(const p of cut.intervals)list.append(element("li","Closed interval "+cutLabel(p.start)+" to "+cutLabel(p.finish)+" · dimension 1"));
    for(const p of cut.contacts)list.append(element("li","Closed singleton at t = "+cutLabel(p.parameter)+" · dimension 0"));
    for(const p of cut.unresolved)list.append(element("li","OPEN "+p.range.join(" to ")+" · "+p.reason));
    out.append(list);
    if(movePlane){
      const current=axes[plane][2];
      const constant=[current,2,1,0].find(axis=>cut.start[axis]===cut.finish[axis]);
      if(constant!==undefined){
        plane=["YZ","XZ","XY"][constant];el("plane").value=plane;
        offsetExact=cut.start[constant];el("offset").value=offsetExact;offset=coords([offsetExact])[0];
      }
    }
    drawSection();
  }
  function copyDownload(name,data,type){
    const url=URL.createObjectURL(new Blob([data],{type}));
    const a=document.createElement("a");
    a.href=url;a.download=name;a.hidden=true;document.body.append(a);a.click();
    setTimeout(()=>{a.remove();URL.revokeObjectURL(url);},2000);
  }
  function cutExport(){
    if(!cut)return null;
    const diagnostic=displayedMesh();
    return {schema:"uru.02g5.atlas-section.v1",case:row.case,physical_id:row.physical_id,physical:row.physical,
      task:"full-pointing",units:"model",frame:"shoulder-xyz",analytic_cut:cut,
      displayed_mesh:diagnostic?{sha256:diagnostic.sha256,format:diagnostic.format,status:"diagnostic",variant:el("variant").value,engineering_export:false}:
        {format:el("wire").value,status:"unavailable",engineering_export:false}};
  }
  function selectCase(id, history){
    row=data.cases.find(item=>item.case===id)||data.cases[0];el("case").value=row.case;
    if(history)location.hash="case="+row.case;
    el("mesh-view").href="mesh-atlas.html#case="+row.case;
    pose=null;stops();el("wire").value="JS";el("variant").value="control";el("variant").disabled=!row.refined;
    const links=el("section-links");links.replaceChildren();
    for(const item of data.figures||[]){
      if(links.childNodes.length)links.append(document.createTextNode(" · "));
      const link=element("a",item.label);link.href=item.path;links.append(link);
    }
    el("cut-choice").replaceChildren(...(row.cuts.length?row.cuts.map((v,i)=>new Option(v.label,String(i))):[new Option("Unavailable","")]));
    el("cut-choice").disabled=!row.cuts.length;
    showCut(row.cuts[0],false);checkTip(row.initial_tip);
  }
  el("plane").addEventListener("change",()=>{plane=el("plane").value;drawSection();});
  el("apply-offset").addEventListener("click",()=>{
    try{offsetExact=A.canonical(A.exact(el("offset").value));offset=coords([offsetExact])[0];drawSection();}
    catch(error){fail(error);}
  });
  for(const id of ["reach","full","diagnostic","wire","variant","uncertainty","contacts","trace"])el(id).addEventListener("change",drawSection);
  el("case").addEventListener("change",()=>selectCase(el("case").value,true));
  el("cut-choice").addEventListener("change",()=>showCut(row.cuts[Number(el("cut-choice").value)],true));
  form.addEventListener("submit",event=>{
    event.preventDefault();
    try{checkTip(["x","y","z"].map(k=>form.elements[k].value));}catch(error){
      receipt=null;tip=null;tipNumbers=null;pose=null;el("point-json").disabled=true;
      const verdict=el("verdict");delete verdict.dataset.full;delete verdict.dataset.reach;
      verdict.replaceChildren(element("p",error.message));
      el("witness").replaceChildren();robot();drawSection();
    }
  });
  canvas.addEventListener("click",event=>{
    const {basis,center,scale}=view(), box=canvas.getBoundingClientRect(), p=["0","0","0"];
    p[basis[0]]=(((event.clientX-box.left)*canvas.width/box.width-center[0])/scale).toFixed(8);
    p[basis[1]]=((center[1]-(event.clientY-box.top)*canvas.height/box.height)/scale).toFixed(8);
    p[basis[2]]=offsetExact;checkTip(p);
  });
  el("point-json").addEventListener("click",()=>{
    if(receipt)copyDownload(row.case+"-point.json",JSON.stringify(receipt,null,2)+"\n","application/json");
  });
  el("section-json").addEventListener("click",()=>{
    const report=cutExport();if(report)copyDownload(row.case+"-section.json",JSON.stringify(report,null,2)+"\n","application/json");
  });
  el("section-csv").addEventListener("click",()=>{
    if(!cut)return;
    const lines=[["status","physical_id","dimension","closed","t_start_lo","t_start_hi","t_finish_lo","t_finish_hi"]];
    for(const p of cut.intervals)lines.push(["INTERVAL",row.physical_id,1,true,...p.start,...p.finish]);
    for(const p of cut.contacts)lines.push(["CONTACT",row.physical_id,0,true,...p.parameter,...p.parameter]);
    for(const p of cut.unresolved)lines.push(["OPEN",row.physical_id,"","",p.range[0],p.range[0],p.range[1],p.range[1]]);
    if(lines.length===1)lines.push(["EMPTY",row.physical_id,"","","","","",""]);
    copyDownload(row.case+"-section.csv",lines.map(x=>x.join(",")).join("\n")+"\n","text/csv");
  });
  const route=()=>new URLSearchParams(location.hash.slice(1)).get("case");
  window.addEventListener("hashchange",()=>{const id=route();if(data&&id!==row?.case)selectCase(id,false);});
  window.UruResearch=doc=>{data=doc;selectCase(route()||data.cases[0].case,false);};
})();
