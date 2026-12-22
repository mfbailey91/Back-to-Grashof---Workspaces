/* Work 02C explorer. All controls and state live in this document. */
(()=>{
  "use strict";
  const $=id=>document.getElementById(id), M=UruModel, V=UruView, I=UruInverse,
    R=UruRequest, P=globalThis.UruPosition;
  const query=new URLSearchParams(location.search), profiles=M.profiles;
  let linkedRequest=null;
  try {if(query.has("uru02b"))linkedRequest=R.fromSearch(location.search);}
  catch {linkedRequest=null;}
  const names=["q₁ Yaw","q₂ Pitch","q₃ Elbow","q₄ Wrist Z","q₅ Wrist Y"];
  const fmt=x=>Number.isFinite(x)?Number(x.toPrecision(4)).toString():"—";
  const labels={FULL:"Full pointing",NONE:"Unreachable",PARTIAL:"Partial",YES:"Feasible",NO:"Excluded",UNKNOWN:"Unresolved"};
  const vec=(key,fallback)=>{
    const v=(query.get(key)||"").split(",").map(Number);
    return v.length===3&&v.every(Number.isFinite)?v:fallback;
  };
  const start=[1,1,.25],reset=()=>({azimuth:-1.19,elevation:.54,zoom:1});
  let camera=reset(),mode="combined",atlas=query.get("view")==="atlas",serial=0,rows=[];
  let L=linkedRequest?.lengths||vec("lengths",start),p=linkedRequest?.target||vec("target",[1,0,0]),
    d=linkedRequest?.direction||vec("direction",[1,0,0]),s=linkedRequest?.limits||profiles.sector;
  try {if(!linkedRequest&&query.has("stops"))s=JSON.parse(query.get("stops"));M.validate(L,s);}
  catch {s=profiles.sector;L=start;}
  if(!Math.hypot(...d))d=[1,0,0];
  let n=linkedRequest?.resolution||52,count=linkedRequest?.direction_count||126,
    ideal,limited,model,idealModel,pose,idealPose,committedRequest=null,pending=false,
    evidenceDirty=false,targetProvenance=linkedRequest?.target_provenance||"authored-decimal",
    directionProvenance=linkedRequest?.direction_provenance||"authored-decimal";
  const values=id=>Array.from($(id).querySelectorAll("input"),x=>x.valueAsNumber);
  function fill(id,v){$(id).querySelectorAll("input").forEach((el,i)=>el.value=v[i]);}
  function triple(id,labels,v) {
    $(id).innerHTML=labels.map((label,i)=>'<label>'+label+'<input type="number" step="any" required value="'+v[i]+'"></label>').join("");
  }
  function notice(text,isError=false){$("status").textContent=text;$("status").className=isError?"error":"";}
  function profileName(stops){return Object.keys(profiles).find(k=>JSON.stringify(profiles[k])===JSON.stringify(stops))||"custom";}
  function setStops(v){
    $("profile").value=profileName(v);
    v.forEach((pair,i)=>{
      $("enable"+i).checked=!!pair;
      $("low"+i).value=pair?pair[0]:-180;$("high"+i).value=pair?pair[1]:180;
    });
    updateStops();
  }
  function readStops(){return names.map((_,i)=>$("enable"+i).checked?[$("low"+i).valueAsNumber,$("high"+i).valueAsNumber]:null);}
  function updateStops(){
    for(let i=0;i<5;i++)$("low"+i).disabled=$("high"+i).disabled=!$("enable"+i).checked;
    $("count").disabled=![1,3,4].some(i=>$("enable"+i).checked&&$("high"+i).valueAsNumber-$("low"+i).valueAsNumber<360);
  }
  const findArm=l=>PointingCases.find(r=>r.lengths_decimal.every((a,i)=>Number(a)===l[i]))?.id||
    (l.join()==start.join()?"W":"custom");
  $("case").innerHTML='<option value="W">Work 02 · URU control</option>'+PointingCases.map(r=>'<option value="'+r.id+'">'+r.id+' · '+r.name+'</option>').join("")+'<option value="custom">Custom lengths</option>';
  $("case").value=findArm(L);
  triple("lengths",["a","b","c"],L);triple("target",["x","y","z"],p);triple("direction",["dx","dy","dz"],d);
  $("limits").innerHTML=names.map((name,i)=>'<div class="stop"><label><input type="checkbox" id="enable'+i+'">'+name+'</label>'+
    ["low","high"].map(end=>'<input id="'+end+i+'" type="number" step="any" required aria-label="'+name+' '+end+'">').join("")+'</div>').join("");
  setStops(s);
  function ensureChoice(id,value){
    if(!Array.from($(id).options).some(option=>+option.value===value))
      $(id).append(new Option(String(value),String(value)));
  }
  ensureChoice("res",n);ensureChoice("count",count);
  $("res").value=String(n);$("count").value=String(count);
  if(!linkedRequest&&["32","52","76","100"].includes(query.get("n")))$("res").value=query.get("n");
  if(!linkedRequest&&["18","54","126","254"].includes(query.get("count")))$("count").value=query.get("count");
  function save(name,data,type="text/plain"){
    const a=document.createElement("a");a.download=name;
    a.href=URL.createObjectURL(new Blob([data],{type}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  function setPending(value,message="Pending changes. Rebuild to apply."){
    pending=value;
    $("nextOpen").disabled=value;
    for(const id of ["download","save","csv"]){const el=$(id);if(el)el.disabled=value;}
    if(value)notice(message);
  }
  function requestFromControls(){
    const lengths=values("lengths"),target=values("target"),rawDirection=values("direction");
    const magnitude=Math.hypot(...rawDirection);
    if(!magnitude||!Number.isFinite(magnitude)||!target.every(Number.isFinite))
      throw Error("Enter finite coordinates and a nonzero direction.");
    const direction=rawDirection.map(value=>value/magnitude),stops=readStops();
    M.validate(lengths,stops);
    return R.create({geometry_id:findArm(lengths),lengths,target,direction,
      target_provenance:targetProvenance,
      direction_provenance:directionProvenance!=="authored-decimal"?directionProvenance:
        direction.filter(value=>Math.abs(value)===1).length===1&&
        direction.filter(value=>value===0).length===2?"authored-cardinal":"authored-decimal",
      profile:profileName(stops),limits:stops,frame:linkedRequest?.frame||"base_xyz",
      units:linkedRequest?.units||"common_length_and_degrees",resolution:+$("res").value,
      direction_count:+$("count").value,solver_version:R.SOLVER_VERSION,
      evidence_id:!evidenceDirty&&linkedRequest?.solver_version===R.SOLVER_VERSION&&
        linkedRequest?.evidence_id||"explorer-live-request"});
  }
  function badge(id,key,override){
    const el=$(id);el.dataset.kind=key;el.textContent=override||labels[key];
  }
  function canvas(el){
    const scale=Math.min(2,window.devicePixelRatio||1);
    const w=Math.max(1,Math.round(el.clientWidth*scale)),h=Math.max(1,Math.round(el.clientHeight*scale));
    if(el.width!==w)el.width=w;
    if(el.height!==h)el.height=h;
    return [el.getContext("2d"),w,h,scale];
  }
  function drawMesh(){
    if(atlas||!ideal)return;
    for(const id of ["ideal","pruned"]){
      const [g,w,h,ratio]=canvas($(id)),isIdeal=id==="ideal";
      V.render(g,w,h,isIdeal?ideal:limited,camera,{mode,cutaway:$("cut").checked,wire:$("wire").checked,
        target:p,direction:d,pose:$("arm").checked?(isIdeal?idealPose:pose):null,pixelRatio:ratio,
        extent:Math.max(ideal.meta.extent,Math.hypot(...p)*1.08),transparent:true});
    }
  }
  const plane=()=>({XY:[0,1,2],XZ:[0,2,1],YZ:[1,2,0]})[$("plane").value];
  // The section is a separate position census through the target. A change
  // in direction does not change the plane or justify resampling its points.
  let sliceCache=null;
  const number=x=>x.toLocaleString("en-US");
  function sectionSamples(i,j,k,extent){
    const name=$("plane").value,fixed=p[k];
    if(sliceCache?.model===model&&sliceCache.name===name&&sliceCache.fixed===fixed)
      return sliceCache;
    const samples=model.requireIK?158:288,spacing=extent/(.46*samples);
    const off=document.createElement("canvas");off.width=off.height=samples;
    const ctx=off.getContext("2d"),im=ctx.createImageData(samples,samples),q=p.slice();
    const open=[],summary={plane:name,axis:"xyz"[k],fixed,samples_per_axis:samples,
      spacing,inside_ideal:0,full:0,partial:0,unreachable:0,reach_unknown:0,coverage_unknown:0};
    const colors={full:[20,150,135,255],partial:[139,166,192,255],unreachable:[231,237,242,255],
      reach_unknown:[226,167,74,255],coverage_unknown:[150,119,191,255]};
    for(let y=0;y<samples;y++)for(let x=0;x<samples;x++){
      q[i]=(x+.5-samples/2)*spacing;q[j]=(samples/2-y-.5)*spacing;
      if(idealModel.reach(...q)<0)continue;
      summary.inside_ideal++;
      const status=limitedTargetStatus(q);
      const bucket=status.classification==="FULL"?"full":status.classification==="PARTIAL"?"partial":
        status.classification==="NONE"?"unreachable":
        status.position.decision==="YES"?"coverage_unknown":"reach_unknown";
      if(status.classification==="UNKNOWN")open.push(q.slice());
      summary[bucket]++;
      im.data.set(colors[bucket],4*(y*samples+x));
    }
    ctx.putImageData(im,0,0);
    sliceCache={model,name,fixed,off,summary,open,cursor:0};
    return sliceCache;
  }
  function section(){
    if(atlas||!model)return;
    const [g,w,h,ratio]=canvas($("slice")),[i,j,k]=plane(),extent=model.scale*1.06;
    const size=Math.min(w,h),unit=size*.46/extent;
    const {off,summary,open}=sectionSamples(i,j,k,extent);
    g.clearRect(0,0,w,h);g.imageSmoothingEnabled=false;
    g.drawImage(off,(w-size)/2,(h-size)/2,size,size);
    g.strokeStyle="#31496066";g.lineWidth=ratio;g.beginPath();
    g.moveTo(w/2-unit*extent,h/2);g.lineTo(w/2+unit*extent,h/2);
    g.moveTo(w/2,h/2-unit*extent);g.lineTo(w/2,h/2+unit*extent);g.stroke();
    g.setLineDash([3*ratio,3*ratio]);g.strokeStyle="#547180";
    for(const [lo,hi] of PointingMath.workspaceIntervals(...L).full){
      for(const r of new Set([lo,hi])){
        if(r<Math.abs(p[k])||(!r&&hi>0))continue;
        g.beginPath();g.arc(w/2,h/2,Math.max(1.6*ratio,unit*Math.sqrt(Math.max(0,r*r-p[k]*p[k]))),0,Math.PI*2);g.stroke();
      }
    }
    g.setLineDash([]);g.font="bold "+12*ratio+"px sans-serif";g.fillStyle="#1d3e55";
    g.fillText("xyz"[i],w/2+unit*extent+4*ratio,h/2);g.fillText("xyz"[j],w/2+6*ratio,15*ratio);
    g.beginPath();g.arc(w/2+unit*p[i],h/2-unit*p[j],4.5*ratio,0,Math.PI*2);
    g.fillStyle="#ed8d27";g.fill();g.strokeStyle="white";g.stroke();
    $("sectionCounts").textContent=number(summary.inside_ideal)+" section points · "+
      number(summary.reach_unknown)+" reach unresolved · "+number(summary.coverage_unknown)+" coverage open";
    $("nextOpen").hidden=!open.length;
    $("sectionText").textContent="Click to place a target at "+"xyz"[k]+" = "+fmt(p[k])+
      ". Dashes mark ideal full pointing. The direction test can add evidence at the target.";
  }
  $("nextOpen").onclick=()=>{
    if(pending||!sliceCache?.open.length)return;
    const row=sliceCache.open[sliceCache.cursor++%sliceCache.open.length];
    evidenceDirty=true;targetProvenance="derived-section";fill("target",row);rebuild();
  };
  function limitedTargetStatus(target,directionEvidence=null){
    // An exact two-stop class or the relaxed outer bound is sufficient for
    // an entire section sample. The selected request still records both paths.
    if(!directionEvidence){
      if(model.reach(...target)<-model.eps)
        return {classification:"NONE",position:{decision:"NO"}};
      if(!model.requireIK){
        const classification=model.classify(target);
        if(classification!=="UNKNOWN")return {classification,position:{
          decision:classification==="NONE"?"NO":"YES"}};
      }
    }
    const rawPosition=P?.decide?P.decide(L,target,s,{directionCount:count,inputProvenance:directionEvidence&&targetProvenance==="authored-decimal"?"authored-decimal":"computed"}):
      {decision:"UNKNOWN",reason:"Direct position solver unavailable"};
    let proof=null;
    if(model.fiveStopExclusion&&P?.fiveStopFullExclusion){try{proof=P.fiveStopFullExclusion(L,s,target);}catch{proof=null;}}
    const evidence=M.targetEvidence(model.classify(target,rawPosition),rawPosition,proof,directionEvidence);
    return {rawPosition,proof,...evidence};
  }
  function pointTest(){
    const mag=Math.hypot(...d);
    if(!mag||!Number.isFinite(mag)||!p.every(Number.isFinite)||!Number.isFinite(Math.hypot(...p)))throw Error("Enter finite coordinates and a nonzero direction.");
    if(Math.abs(mag-1)>2e-15)d=d.map(x=>x/mag);
    const solverOptions=R.solverOptions(committedRequest);
    pose=I.solve(L,p,d,s,solverOptions);idealPose=I.solve(L,p,d,profiles.free,solverOptions);
    const evidence=limitedTargetStatus(p,pose);
    const {position,proof,classification:decision}=evidence;
    badge("istate",idealModel.classify(p));
    badge("lstate",decision,decision==="UNKNOWN"?
      (position.decision==="YES"?"Reachable · coverage open":"Reach unresolved"):
      decision==="PARTIAL"&&proof?.full_pointing==="NO"?"Full pointing excluded":null);
    badge("answer",pose.status);
    $("witness").textContent=pose.reason+(pose.q?". Max residual "+pose.residual.toExponential(2)+".":"")+
      " Position "+position.decision+" ("+position.basis.replaceAll("_"," ")+
      (position.direct_decision!==position.decision?", direct search "+position.direct_decision:"")+"). "+
      R.enclosureReadout(evidence.rawPosition)+R.unresolvedReadout(evidence)+(proof?.full_pointing==="NO"?
        "Exact five-stop proof excludes full pointing. ":"")+"Ideal request "+idealPose.status+".";
    $("angles").innerHTML=pose.q?pose.q.map((v,i)=>'<span>q'+(i+1)+'<b>'+fmt(v*180/Math.PI)+'°</b></span>').join(""):"";
    $("idealLink").href="index.html"+R.toSearch(committedRequest)+"&lab=v2&workspace=limited";
    drawMesh();section();
  }
  function volume(x){return x>0?fmt(x):"0";}
  function metrics(id,b,ref){
    $(id).innerHTML=["reachable","full_pointing"].map((key,i)=>{
      const val=b[key].volume,base=ref[key].volume,relative=base>0?' <em>'+fmt(100*val/base)+'% kept</em>':"";
      const direct=b.meta.position_solver&&b.meta.position_solver!=="direction-sampling";
      const label=i
        ? b.meta.full_status==="PROVED_EMPTY"?"Full pointing · proved empty":
          ["UNKNOWN","SAMPLED_CANDIDATE"].includes(b.meta.full_status)?"Full pointing · unresolved":
          b.meta.directions?"Direction bounds":"Full pointing"
        : direct?"Reachable · direct position":"Reachable";
      return '<div><span>'+label+' · u³</span><b>'+volume(val)+(b===ref?"":relative)+'</b></div>';
    }).join("");
  }
  function reconstruct(){
    if(!ideal||ideal.meta.lengths.join()!==L.join()||ideal.meta.n!==n)ideal=M.build(L,profiles.free,n);
    limited=M.build(L,s,n,count);
    model=M.fields(L,s);idealModel=M.fields(L,profiles.free);
    const sampled=limited.meta.position_solver==="direction-sampling";
    const direct=limited.meta.position_solver&&limited.meta.position_solver!=="direction-sampling";
    metrics("istat",ideal,ideal);metrics("lstat",limited,ideal);
    $("sampleKey").hidden=!sampled;
    $("reachKey").textContent=direct?"Reachable / direct position":sampled?"Reachable / sampled hit":"Reachable";
    $("layers").lastElementChild.textContent=limited.meta.full_status==="PROVED_EMPTY"
      ?"Full / proved empty":["UNKNOWN","SAMPLED_CANDIDATE"].includes(limited.meta.full_status)
        ?"Full / unresolved":"Full pointing";
    $("summary").textContent="a, b, c = "+L.join(" · ")+"  ·  "+n+" divisions  ·  "+
      (sampled?count+" directions":"Wrist radii "+fmt(model.L)+"–"+fmt(model.U));
    const isolated=PointingMath.workspaceIntervals(...L).full.filter(([a,b])=>a===b);
    const contacts=limited.full_pointing.contacts||[];
    const extra=(contacts.length?" Limited full pointing includes zero-volume contact at radius "+contacts.map(fmt).join(", ")+".":"")+(isolated.length?" Ideal equality at ρ = "+isolated.map(x=>fmt(x[0])).join(", ")+" has zero volume. See dashed section.":"");
    $("caution").className=sampled||["UNKNOWN","SAMPLED_CANDIDATE"].includes(limited.meta.full_status)?"sample":"";
    $("caution").textContent=R.meshReadout(limited.meta)+(direct?"Position reach uses the direct joint-domain solver and is independent of direction count. ":"")+
      (limited.meta.full_status==="PROVED_EMPTY"?
        (limited.meta.full_exclusion||"An exact profile-scoped missing-direction proof excludes full pointing")+". ":
      ["UNKNOWN","SAMPLED_CANDIDATE"].includes(limited.meta.full_status)?"Full pointing remains unresolved where branch-complete patch evidence is absent. ":
      sampled?"Finite direction controls are diagnostic only and do not certify the sphere. ":
      "Analytical wrist test. Integrated full-pointing volume ≈ "+fmt(M.fullVolume(model))+" u³. ")+
      (limited.meta.reach_quantitative_status==="LOWER_BOUND_ONLY"?
        "Reach shows the radial-heading subset. The complete boundary is unresolved.":
        "Mesh volumes are estimates. Thin connections may be missed.")+extra;
    pointTest();
  }
  function rebuild(){
    try{
      const next=requestFromControls(),sameGeometry=committedRequest&&
        R.reconstructionKey(next)===R.reconstructionKey(committedRequest);
      committedRequest=next;L=next.lengths.slice();p=next.target.slice();d=next.direction.slice();
      s=next.limits.map(value=>value&&value.slice());n=next.resolution;count=next.direction_count;
      $("case").value=findArm(L);$("profile").value=profileName(s);
      fill("target",p);fill("direction",d);setPending(false);notice("");
      if(sameGeometry&&model)pointTest();else reconstruct();
      if(atlas)showAtlas();
    }catch(e){
      // A failed render can leave new controls over old geometry.
      committedRequest=null;setPending(true);notice(e.message,true);
    }
  }
  $("setup").onsubmit=e=>{e.preventDefault();rebuild();};
  $("case").onchange=()=>{
    const val=$("case").value;
    if(val==="custom")return;
    evidenceDirty=true;
    fill("lengths",val==="W"?start:PointingCases.find(r=>r.id===val).lengths_decimal);
    rebuild();
  };
  $("profile").onchange=()=>{const chosen=profiles[$("profile").value];if(chosen){evidenceDirty=true;setStops(chosen);rebuild();}};
  $("setup").oninput=e=>{
    if(e.target.tagName==="SELECT")return;
    if($("lengths").contains(e.target))$("case").value="custom";
    else {$("profile").value="custom";updateStops();}
    evidenceDirty=true;
    setPending(true);
  };
  $("res").onchange=$("count").onchange=()=>{evidenceDirty=true;rebuild();};
  $("probe").oninput=e=>{
    evidenceDirty=true;
    if($("target").contains(e.target))targetProvenance="authored-decimal";
    if($("direction").contains(e.target))directionProvenance="authored-decimal";
    setPending(true,"Pending target or direction. Rebuild or Test request to apply every visible field.");
  };
  $("probe").onsubmit=e=>{
    e.preventDefault();
    rebuild();
  };
  for(const b of $("presets").querySelectorAll("[data-to]"))b.onclick=()=>{
    evidenceDirty=true;targetProvenance="preset-control";
    fill("target",b.dataset.to.split(","));$("probe").requestSubmit();
  };
  $("slice").onclick=e=>{
    const box=$("slice").getBoundingClientRect(),[i,j]=plane();
    const scale=model.scale*1.06/(Math.min(box.width,box.height)*.46);
    const target=p.slice();
    target[i]=+(scale*(e.clientX-box.left-box.width/2)).toFixed(6);
    target[j]=+(scale*(box.top+box.height/2-e.clientY)).toFixed(6);
    evidenceDirty=true;targetProvenance="derived-canvas";fill("target",target);rebuild();
  };
  $("plane").onchange=section;
  for(const b of $("layers").children)b.onclick=()=>{
    mode=b.dataset.mode;
    for(const x of $("layers").children)x.setAttribute("aria-pressed",String(x===b));
    drawMesh();
  };
  $("cut").onchange=$("wire").onchange=$("arm").onchange=drawMesh;
  $("top").onclick=()=>{camera={azimuth:-Math.PI/2,elevation:Math.PI/2,zoom:1};drawMesh();};
  $("reset").onclick=()=>{camera=reset();drawMesh();};
  let raf=0;
  function redraw(){if(!raf)raf=requestAnimationFrame(()=>{raf=0;drawMesh();});}
  for(const c of [$("ideal"),$("pruned")]){
    let drag;
    c.onpointerdown=e=>{drag={x:e.clientX,y:e.clientY,...camera};c.setPointerCapture(e.pointerId);};
    c.onpointermove=e=>{
      if(!drag)return;
      camera.azimuth=drag.azimuth+(drag.x-e.clientX)*.011;
      camera.elevation=Math.max(-Math.PI/2,Math.min(Math.PI/2,drag.elevation+(e.clientY-drag.y)*.011));
      redraw();
    };
    c.onlostpointercapture=c.onpointercancel=c.onpointerup=()=>drag=null;
    c.addEventListener("wheel",e=>{e.preventDefault();camera.zoom=Math.min(4,Math.max(.5,camera.zoom*Math.exp(-.001*e.deltaY)));redraw();},{passive:false});
  }
  $("download").onclick=()=>{
    if(pending){notice("Rebuild before exporting; stale meshes are blocked.",true);return;}
    save("URU_"+findArm(L)+"_"+profileName(s)+"_"+mode+"_limited.obj",M.obj(limited,mode));
  };
  $("save").onclick=()=>{
    if(pending){notice("Rebuild before saving; stale query evidence is blocked.",true);return;}
    const evidence=limitedTargetStatus(p,pose);
    save("URU_query.json",JSON.stringify({request:committedRequest,...limited.meta,target:p,direction:d,solution:pose,
    section_samples:!atlas&&sliceCache?.model===model?sliceCache.summary:null,
    evidence_conflict:evidence.conflict||null,position_evidence:evidence.position,
    direct_position_result:evidence.rawPosition,direction_evidence:{decision:pose.status,
      reason:pose.reason,residual:pose.residual},full_pointing_proof:evidence.proof,
    ideal:idealModel.classify(p),limited:evidence.classification,integrated_full_volume:M.fullVolume(model),
    mesh_volumes:{ideal:[ideal.reachable.volume,ideal.full_pointing.volume],limited:[limited.reachable.volume,limited.full_pointing.volume]}},null,2),"application/json");
  };
  async function showAtlas(){
    const id=++serial;
    $("cards").replaceChildren();rows=[];$("csv").disabled=true;
    const sampled=limited.meta.position_solver==="direction-sampling";
    $("akey").hidden=!sampled;$("atlasMethod").className=sampled?"sample":"";
    const resolution=Math.min(n,40);
    $("atlasMethod").textContent="Left · ideal. Right · limited. Requested "+n+
      " divisions. Preview uses "+resolution+". Linked request "+n+" / "+count+". "+
      "Each card reports its own pointing status and unresolved reach count where available. "+
      "Preview volumes are numerical estimates.";
    for(const item of PointingCases){
      await new Promise(r=>requestAnimationFrame(r));
      if(id!==serial)return;
      const l=item.lengths_decimal.map(Number),a=M.build(l,profiles.free,resolution),b=M.build(l,s,resolution,count);
      const card=document.createElement("button");
      const direct=b.meta.position_solver&&b.meta.position_solver!=="direction-sampling";
      card.className="box";card.innerHTML='<span>'+item.id+' &nbsp;</span><strong>'+item.name+
        '</strong><p>'+l.join(" / ")+'</p><canvas></canvas><p>'+(direct?"Direct reach ":sampled?"Any hit ":"Reach ")+fmt(b.reachable.volume)+
        (b.meta.full_status==="PROVED_EMPTY"?" · Full proof-empty ":
          ["UNKNOWN","SAMPLED_CANDIDATE"].includes(b.meta.full_status)?" · Full unresolved ":" · Full ")+fmt(b.full_pointing.volume)+' u³'+
        (item.lower_dimensional_intervals.length?" · Ideal contact only":"")+'</p>'+
        (b.meta.position_ledger?'<p>'+R.meshReadout(b.meta)+'</p>':'');
      card.onclick=()=>{evidenceDirty=true;fill("lengths",l);setTab(false);rebuild();window.scrollTo(0,0);};
      $("cards").append(card);
      const [g,w,h]=canvas(card.querySelector("canvas"));
      for(const [idx,mesh] of [a,b].entries()){
        const half=Math.floor(w/2),off=document.createElement("canvas");off.width=half;off.height=h;
        V.render(off.getContext("2d"),half,h,mesh,reset(),{axes:false,cutaway:true});
        g.drawImage(off,idx*half,0);
      }
      rows.push([item.id,...l,n,resolution,count,b.meta.directions,...s.flatMap(t=>t||["free","free"]),a.reachable.volume,a.full_pointing.volume,b.reachable.volume,b.full_pointing.volume,
        b.meta.position_ledger?.yes??"",b.meta.position_ledger?.no??"",b.meta.position_ledger?.unknown??"",
        b.meta.full_status||"ANALYTICAL",b.meta.reach_quantitative_status||"ESTIMATE_ONLY",R.SOLVER_VERSION]);
    }
    $("csv").disabled=pending;
  }
  function setTab(active){
    atlas=active;$("atlas").hidden=!active;$("work").hidden=active;
    $("workTab").setAttribute("aria-pressed",String(!active));$("atlasTab").setAttribute("aria-pressed",String(active));
    if(active)showAtlas();else{serial++;drawMesh();section();}
  }
  $("csv").onclick=()=>{
    if(pending){notice("Rebuild before exporting the atlas; stale settings are blocked.",true);return;}
    save("URU_atlas.csv",["case,a,b,c,requested_cells,preview_cells,requested_directions,effective_directions,"+names.map((_,i)=>"q"+(i+1)+"_min_deg,q"+(i+1)+"_max_deg").join(",")+
    ",ideal_reach,ideal_full,limited_reach_mesh_estimate,limited_full_mesh_estimate,position_yes,position_no,position_unknown,full_status,reach_status,solver_version",...rows.map(r=>r.join(","))].join("\n"),"text/csv");
  };
  $("workTab").onclick=()=>setTab(false);$("atlasTab").onclick=()=>setTab(true);
  window.addEventListener("resize",()=>{if(!atlas){redraw();section();}});
  if(atlas){$("work").hidden=true;$("atlas").hidden=false;}
  rebuild();
  window.addEventListener("pageshow",()=>{
    if(!committedRequest)return;
    try{
      if(R.decisionKey(requestFromControls())!==R.decisionKey(committedRequest))
        setPending(true,"Restored browser controls differ from the rendered request. Rebuild to apply them.");
    }catch{
      setPending(true,"Restored browser controls are invalid. Correct them and rebuild before exporting.");
    }
  });
  $("workTab").setAttribute("aria-pressed",String(!atlas));$("atlasTab").setAttribute("aria-pressed",String(atlas));
})();
