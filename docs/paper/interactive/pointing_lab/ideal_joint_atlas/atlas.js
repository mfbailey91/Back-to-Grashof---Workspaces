"use strict";
(() => {
  const M=IdealMath,V=IdealAtlasViews,D=window.uru01b;
  const $=id=>document.getElementById(id);
  const {pi,tau}=M,rad=pi/180;
  const names=["Shoulder yaw","Shoulder pitch","Elbow","Wrist yaw","Wrist pitch"];
  const family=["a","b","c"],xyz=["x","y","z"];
  const titles={component:"Component covers the circle",closed_winding:"Nonzero closed winding",one_turn:"One-turn closed loop",
    monotone:"Without reversal",regular:"Regular-only turn"};
  const rows=D.cases.map(row=>({...row,images:row.images.map((im,i)=>({...im,joint:im.joint??i+1,
    arcs:im.arcs||im.pieces?.arcs||[],motion:im.motion||{}}))}));
  const byId=new Map(rows.map(row=>[row.id,row]));
  const fmt=(value,precision=6)=>Number(value.toPrecision(precision)).toString();
  const angleText=(value,lift=false)=>`${fmt((lift?value:Math.atan2(Math.sin(value),Math.cos(value)))/rad,8)}°`;
  const statusText={YES:"YES",NO:"NO",UNKNOWN:"UNKNOWN",NOT_APPLICABLE:"N/A"};
  const prefix="01b-ideal-atlas";
  const guides={
    elbow:{key:"elbow",steps:["A01","A02"],joint:3,observable:"tool",chart:"yaw",notes:[
      "W at (1.5, 0, 0) has full tool pointing. Its elbow reaches only two narrow arcs.",
      "W now has the same radius on the z axis. The tool and elbow results are unchanged, and shoulder yaw becomes full."]},
    motion:{key:"motion",steps:["T2","A05"],joint:2,observable:"2",chart:"yaw",notes:[
      "T2 has full shoulder-pitch coverage and a closed turn. The elbow counter-rotates by one revolution.",
      "A05 also has full shoulder-pitch coverage. Its two separate yaw groups each omit a pitch, so no continuous pitch turn is possible."]},
    wrist:{key:"wrist",steps:["A06","A07"],joint:5,observable:"5",chart:"wrist",notes:[
      "A06 is on the z axis. Wrist yaw is full, but wrist pitch is restricted to |cos q₅| ≤ 23/32.",
      "A07 has the same lengths and radius at 0° elevation. Every wrist-pitch angle now occurs somewhere."]}
  };
  const defaults={azimuth:-.9,elevation:.39,zoom:1};
  let camera={...defaults},record,q,joint=3,angle=0,options=[],pose=null,retained=false,guide=null,guideStep=0;
  let targetBearing=0,chartPick,watchFrame=null,tick=0,elevFrame=null,playing=false,browserMotion=0,activePoseIndex=0;
  const dials=[];
  function node(tag,parent,text=""){
    const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
  }
  const state=(el,text)=>{el.dataset.state=text;el.textContent=statusText[text]||text;};
  const readMotion=im=>Object.fromEntries(Object.keys(titles).map(key=>[key,im.motion[key]||"UNKNOWN"]));
  const image=()=>record.images[joint-1];
  function dl(host,entries){
    host.replaceChildren();
    for(const [key,value] of entries){
      const parent=node("div",host);node("dt",parent,key);const dd=node("dd",parent);
      state(dd,value??"—");
    }
  }
  function authoredToken(value,number){
    return typeof value==="string"&&Number.isFinite(Number(value))?value:String(number);
  }
  function exactToken(text){
    const m=String(text).trim().match(/^([+-]?)(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?$/i);
    if(!m||!(m[2]||m[3]))return null;
    const f=m[3]||"",exponent=Number(m[4]||0)-f.length;
    if(!Number.isSafeInteger(exponent)||Math.abs(exponent)>4096)return null;
    let digits=(m[2]+f).replace(/^0+/,"");
    if(!digits)return "0";
    const trimmed=digits.replace(/0+$/,"");
    return (m[1]==="-"?"-":"")+trimmed+"e"+(exponent+digits.length-trimmed.length);
  }
  function tokens(row,which){
    const values=which==="lengths"?row.lengths:row.target;
    const source=which==="lengths"?row.exact_lengths:row.exact_target;
    return values.map((v,i)=>authoredToken(source?.[i],v));
  }
  function updateInputs(){
    for(const [i,name] of family.entries())$("length-"+name).value=tokens(record,"lengths")[i];
    for(const [i,name] of xyz.entries())$("target-"+name).value=tokens(record,"target")[i];
    const phi=Math.atan2(q.p[2],q.r)/rad;
    $("elevation").value=String(phi);
    $("query-radius").textContent=fmt(q.rho*q.scale);
    $("query-elevation").textContent=q.rho?`${fmt(phi,5)}°`:"Origin";
    state($("tool-status"),record.tool||"UNKNOWN");
    $("query-source").textContent=record.preview?
      "Browser preview · floating-point angle boundaries. Motion stays open without a reviewed path.":
      "Reviewed fixed-position result"+(q.r===0?" · yaw has no preferred azimuth.":".");
    $("case").value=record.id;
    $("query-error").hidden=true;
    $("export-query").disabled=false;
  }
  function phaseStart(im){
    const arcs=[...im.arcs].sort((a,b)=>(b[1]-b[0])-(a[1]-a[0]));
    const first=arcs[0];
    return im.kind==="FULL"||!first?0:(first[0]+first[1])/2;
  }
  function initialAngle(){
    if(record.path?.joint===joint&&record.path.samples?.length)return record.path.samples[0].angles[joint-1];
    if(record.id==="A04"&&joint===2)return 0;
    const known=record.poses?.find(item=>item.joint===joint&&item.alternatives?.length);
    return known?.angle??phaseStart(image());
  }
  function normalKind(raw){
    return {positive:"YES",negative:"NO",OPEN:"UNKNOWN"}[raw]||raw;
  }
  function fillImageMotion(){
    const motion=readMotion(image());
    dl($("angle-motion"),Object.entries(titles).map(([k,v])=>[v,normalKind(motion[k])]));
    $("component-note").hidden=record.id!=="A05";
    $("component-note").textContent=record.id==="A05"?
      "In A05 the two yaw strips stay disconnected. One excludes shoulder pitch 180° and the other excludes 0°. Fixing one assembly cannot recover the full pitch circle.":"";
  }
  function results(message,kind){
    $("angle-result").dataset.status=kind;
    $("angle-result").textContent=message;
  }
  function verified(solutions){
    return solutions.flatMap(item=>{
      const candidate=M.checked(q,item.angles,item);
      return candidate?[candidate]:[];
    });
  }
  function showOptions(solutions,remarks){
    options=solutions;activePoseIndex=0;
    const select=$("assembly");select.replaceChildren();
    solutions.forEach((row,i)=>select.add(new Option(`${i+1} · ${row.branch||row.chart||"verified assembly"}`,String(i))));
    select.disabled=solutions.length<2;
    if(!solutions.length)select.add(new Option("No new assembly", ""));
    if(solutions.length){pose=solutions[0];retained=false;}else retained=Boolean(pose);
    $("family-note").textContent=solutions.length?remarks||
      (pose.free?.length?"Free chart variables · "+pose.free.join(", "):
      "Displayed alternatives are verified representatives for this request."):"";
    renderPose();
  }
  function request(t){
    if(!Number.isFinite(t))return;
    stop();browserMotion=0;angle=t;
    $("angle").value=Number((t/rad).toPrecision(13));
    $("joint").value=String(joint);
    const im=image(),probably=M.includes(im,t),reason=im.reason||M.jointsReason[joint-1];
    if(record.tool==="EMPTY"||!probably&&!record.preview){
      results(`Excluded angle. ${reason}${pose?" The last verified pose is shown.":""}`,"excluded");
      showOptions([]);fillMotion();return;
    }
    const known=record.poses?.find(row=>row.joint===joint&&M.angleError(row.angle,t)<4e-14);
    const fromTrace=(record.path?.joint===joint&&record.path?.samples?.length)?
      record.path.samples.find(row=>Math.abs(row.angles[joint-1]-t)<4e-14):null;
    const stored=verified(known?.alternatives||[]).filter(row=>M.angleError(row.angles[joint-1],t)<=1e-10);
    const poses=stored.length?stored:fromTrace?verified([{...fromTrace,branch:"Reviewed path sample"}]):M.lift(q,joint,t);
    if(poses.length)results(record.preview?"Preview pose meets the browser FK tolerance.":"Verified pose at the pinned point.","accepted");
    else if(!probably)results(`Outside the preview angle image. ${reason}${pose?" The last verified pose is shown.":""}`,"excluded");
    else results(`No verified pose was reconstructed for this request.${pose?" The last verified pose is shown.":""}`,"open");
    showOptions(poses);fillMotion();
  }
  function setInputsFromCase(next,{customGuide=false,derive=false}={}){
    stop();browserMotion=0;pose=null;retained=false;record=next;
    if(!derive)stopElevation();
    if(!customGuide){guide=null;guideStep=0;setGuideText();}
    q=M.query(record.lengths,record.target);
    if(q.r||!derive)targetBearing=q.theta;
    if(record.path&&!customGuide&&!derive)joint=record.path.joint;
    updateInputs();fillImageMotion();request(initialAngle());renderParameters();
  }
  function setGuideText(){
    for(const key of Object.keys(guides))$("guide-"+key).setAttribute("aria-pressed",String(guide?.key===key));
    $("guide-note").textContent=guide?guide.notes[guideStep]:"Choose a comparison, or set the arm and fixed target directly.";
    $("guide-next").hidden=!guide;
    if(guide)$("guide-next").textContent=`Show ${guide.steps[1-guideStep]}`;
  }
  function enterGuide(key,step=0){
    const next=guides[key];
    const match=byId.get(next.steps[step])||byId.get("W");
    if(!match)return;
    guide=next;guideStep=step;joint=next.joint;
    $("chart").value=next.chart;$("observable").value=next.observable;$("property").value="image";
    setGuideText();setInputsFromCase(match,{customGuide:true});
  }
  function custom(lengthTokens,targetTokens){
    if([...lengthTokens,...targetTokens].some(t=>exactToken(t)===null))throw RangeError("Use finite decimal coordinates and lengths.");
    const lengths=lengthTokens.map(Number),target=targetTokens.map(Number);
    M.query(lengths,target);
    const known=rows.find(item=>[...tokens(item,"lengths"),...tokens(item,"target")].every((v,i)=>
      exactToken(v)===exactToken([...lengthTokens,...targetTokens][i])));
    if(known)return known;
    const active=M.query(lengths,target),result=M.analyze(lengths,target);
    const tool=PointingMath.directionCoverage(...lengthTokens,targetTokens).status.toUpperCase();
    const near=Math.min(active.rho+active.c-active.m,active.M-Math.abs(active.rho-active.c))<=64*Number.EPSILON;
    if(tool==="NONE"||near){
      const rejected=tool==="NONE";
      result.images=result.images.map(im=>({...im,kind:rejected?"EMPTY":"OPEN",arcs:[],pieces:0,measure:0,
        reason:rejected?"The exact authored target fails the closed radial reach test.":"A radial contact needs exact angle evidence.",
        motion:Object.fromEntries(Object.keys(titles).map(key=>[key,rejected?"NOT_APPLICABLE":"UNKNOWN"]))}));
    }
    return {id:"custom",label:"Custom target",lengths,target,exact_lengths:lengthTokens,exact_target:targetTokens,
      ...result,tool:tool==="NONE"?"EMPTY":tool,preview:true};
  }
  const currentTrace=()=>record.path?.joint===joint?record.path:null;
  const motionDifference=value=>Number.isFinite(value)?value<=1e-9?"Stationary":"Changes":"Not recorded";
  function fillMotion(){
    const trace=currentTrace(),seek=$("trace-seek"),frames=trace?.samples?.length||0;
    for(const node of [$("play"),$("rewind"),seek])node.disabled=!frames;
    seek.max=String(Math.max(0,frames-1));seek.value=String(Math.min(browserMotion,Math.max(0,frames-1)));
    $("frame-number").textContent=frames?`${+seek.value+1} / ${frames}`:"—";
    const selected=trace?.samples?.[+seek.value];
    const winding=trace?.winding||trace?.metrics?.winding;
    const fmtField=value=>value===true?"YES":value===false?"NO":value??"UNKNOWN";
    const facts=trace?[["Driven joint",`q${trace.joint}`],["Winding (q₁…q₅)",Array.isArray(winding)?winding.join(", "):"—"],
      ["Closed endpoint",fmtField(trace.closed)],["Monotone",fmtField(trace.monotone)],
      ["Dwell",fmtField(trace.dwell)],["Regular-only proof",fmtField(trace.regular)],
      ["Unwrapped driven angle",selected?angleText(selected.angles[joint-1],true):"—"],
      ["Direction changes",pathMotion(trace)],["Links in replay",motionDifference(trace.sampled_link_motion)],
      ["Tool frame in replay",motionDifference(trace.sampled_frame_motion)],
      ["Sampled rank loss",trace.observed_singular_samples?.length?`${trace.observed_singular_samples.length} samples`:"None observed"],
      ["Proof reference",typeof trace.proof==="string"?trace.proof:trace.proof?.id||"See proof register"]]:[];
    dl($("motion-facts"),facts);
    $("motion-reason").textContent=trace?"Reviewed continuous construction. Playback shows its verified samples.":
      (image().motion?.reason||"No reviewed continuous path is available for this angle image.")+
      " Choose a verified pose independently.";
    angles();
  }
  const motionCache=new WeakMap();
  function pathMotion(trace){
    if(motionCache.has(trace))return motionCache.get(trace);
    const first=trace.samples[0]?.direction;
    const direction=first?Math.max(...trace.samples.map(row=>M.norm(M.sub(row.direction,first)))):null;
    const frames=trace.samples.filter(row=>Array.isArray(row.frame));
    const frame=frames.length>1?Math.max(...frames.map(row=>M.norm(row.frame.flat().map((value,i)=>value-frames[0].frame.flat()[i])))):null;
    const desc=direction===null?"Not recorded":direction<1e-9?frame!==null&&frame>1e-9?
      "Stationary tool axis · changing frame":"Stationary tool axis":"Tool axis changes";
    motionCache.set(trace,desc);return desc;
  }
  function angles(){
    const table=$("angles-body");table.replaceChildren();
    for(const [i,name] of names.entries()){
      const tr=node("tr",table);
      const start=currentTrace()?.samples?.[0]?.angles[i];
      node("td",tr,`q${i+1} · ${name}`);
      node("td",tr,pose?angleText(pose.angles[i]):"—");
      node("td",tr,pose&&Number.isFinite(start)?angleText(pose.angles[i]-start,true):"—");
    }
  }
  function renderPose(){
    V.robot($("robot"),q,pose,camera,{axes:$("axes").checked,sphere:$("sphere").checked,
      toolFrame:$("tool-frame").checked,retained});
    $("robot").dataset.pose=pose?retained?"retained":"valid":"none";
    $("residual").textContent=pose?pose.residual.toExponential(2):"—";
    $("residual").dataset.value=pose?String(pose.residual):"";
    $("position-rank").textContent=pose?`${pose.rank}${pose.rank<3?" · singular position map":""}`:"—";
    $("pose-branch").textContent=pose?(retained?"Last verified · ":"")+(pose.branch||pose.chart||"Verified assembly"):"—";
    const pole=pose&&Math.abs(Math.cos(pose.angles[4]))<=1e-10;
    $("chart-rank").textContent=pose?(pole?"Wrist pole":pose.chart||"Regular chart sample")+
      (Number.isInteger(pose.pointing_sensitivity_rank)?` · pointing rank ${pose.pointing_sensitivity_rank}`:""):"—";
    renderDials();renderChart();angles();
  }
  function renderDials(){
    for(const [i,dial] of dials.entries()){
      const im=record.images[i],selected=i===joint-1;
      dial.card.setAttribute("aria-pressed",String(selected));dial.card.dataset.state=im.kind;
      const measure=im.measure??im.arcs.reduce((s,[a,b])=>s+b-a,0),pieces=typeof im.pieces==="number"?im.pieces:im.arcs.length;
      dial.summary.textContent=im.kind==="OPEN"?"OPEN · contact unresolved":
        `${im.kind} · ${pieces} ${pieces===1?"piece":"pieces"} · ${fmt(measure/rad,5)}°`;
      const list=im.kind==="FULL"?"All angles modulo 360°":im.arcs.map(([a,b])=>a===b?`{${fmt(a/rad,6)}°}`:
        `[${fmt(a/rad,6)}°, ${fmt(b/rad,6)}°]`).join(" ∪ ");
      dial.card.title=list||"Empty angle image";
      dial.card.setAttribute("aria-label",`q${i+1}. ${names[i]}. ${dial.summary.textContent}. ${list}`);
      V.dial(dial.canvas,im,pose?.angles[i],selected?angle:null);
    }
  }
  function renderChart(){
    const wrist=$("chart").value==="wrist";
    $("pair-form").hidden=!wrist;
    const overlay=$("trace-overlay").checked&&Boolean(currentTrace());
    chartPick=wrist?V.wristChart($("configuration"),q,pose,record,{overlay,joint,angle}):
      V.yawChart($("configuration"),q,pose,record,{overlay,alternative:options});
    $("chart-readout").textContent=wrist?
      (q.c===0?"Zero terminal offset. Both wrist angles are free at reachable positions.":
      "Teal is the feasible signed region. The two wrist angles share this geometry. Test a pair or click the disk to request an assembly."):
      "Teal shows projected elbow intervals at each yaw. The dashed seams duplicate the same physical angles. Alternative branch representatives are purple.";
  }
  function renderParameters(){
    const observable=$("observable").value,property=$("property").value;
    const coordinates=V.parameter($("parameters"),q,record,{observable,property,records:rows,design:D.design});
    const result=observable==="tool"?record.tool:property==="image"?record.images[+observable-1].kind:
      record.images[+observable-1].motion?.[property]||"UNKNOWN";
    const proof=property==="image"&&["tool","3"].includes(observable)?
      " Lines mark the analytical equality planes u=0, v=0 and w=0.":"";
    $("parameter-readout").textContent=`Active query · ${coordinates.map(t=>fmt(t)).join(", ")} · ${result}.`+proof;
    $("parameter-key").textContent=property==="image"?
      "Teal · full   Orange · partial or arcs   Plum · isolated   Gray · empty   Large marker · active query":
      "Teal · yes   Red · no   Hollow plum · unknown   Large marker · active query";
    $("property").disabled=observable==="tool";
  }
  function pair(t,s){
    if(record.tool==="EMPTY"){
      results("The authored target is unreachable, so there is no compatible wrist pair.","excluded");
      showOptions([]);return;
    }
    const poses=M.chartPair(q,t,s,true);
    if(!poses.length){
      const [X,Y]=M.wristXY(q,t,s),B=(q.rho*q.rho+q.a*q.a-q.b*q.b-q.c*q.c)/2;
      const inequalities=[[Math.hypot(X,Y),q.c,"terminal disk"],[Math.abs(Y),q.r,"lateral strip"],
        [Math.hypot(q.b*X-B,q.a*Y),q.a*q.rho,"closure ellipse"]];
      const failed=inequalities.find(([value,limit])=>value-limit>128*Number.EPSILON);
      const reason=failed?`Excluded wrist pair. Its signed point fails the ${failed[2]}.`:
        "No verified lift was found for the wrist pair.";
      results(reason+(pose?" The last verified pose is shown.":""),failed?"excluded":"open");showOptions([]);return;
    }
    angle=joint===4?t:joint===5?s:angle;
    if([4,5].includes(joint))$("angle").value=String(angle/rad);
    results("Verified wrist pair at the pinned point.","accepted");showOptions(poses);
  }
  function seek(index){
    const trace=currentTrace(),sample=trace?.samples?.[index];
    if(!sample)return;
    const verifiedPose=M.checked(q,sample.angles,{...sample,branch:"Reviewed path sample"});
    if(!verifiedPose){stop();results("This sample failed the browser FK check.","open");return;}
    pose=verifiedPose;retained=false;browserMotion=index;angle=sample.angles[joint-1];
    $("angle").value=String(Number((angle/rad).toPrecision(12)));
    results("Verified path sample at the pinned point.","accepted");
    renderPose();fillMotion();
  }
  function stop(){if(watchFrame!==null)cancelAnimationFrame(watchFrame);watchFrame=null;playing=false;$("play").textContent="Play path";}
  function stopElevation(){
    if(elevFrame!==null)cancelAnimationFrame(elevFrame);
    elevFrame=null;$("elev-sweep").textContent="Sweep elevation";
  }
  function elevationTo(value,derive=false){
    if(!q.rho)return;
    const r=q.rho*q.scale;
    const target=[r*Math.cos(value)*Math.cos(targetBearing),r*Math.cos(value)*Math.sin(targetBearing),r*Math.sin(value)]
      .map(t=>Math.abs(t)<4*Number.EPSILON*r?0:t);
    setInputsFromCase(custom(tokens(record,"lengths"),target.map(String)),{derive});
  }
  for(const key of Object.keys(guides))$("guide-"+key).onclick=()=>enterGuide(key,guide?.key===key?1-guideStep:0);
  $("guide-next").onclick=()=>{if(guide)enterGuide(guide.key,1-guideStep);};
  const catalog=$("case");
  for(const [label,filter] of [["Ideal Atlas arms",row=>/^\d{2}$/.test(row.id)||row.id==="W"],
    ["Point controls",row=>row.id.startsWith("A")],["Motion controls",row=>row.id.startsWith("T")]]){
    const group=document.createElement("optgroup");group.label=label;
    for(const row of rows.filter(filter))group.append(new Option(`${row.id} · ${row.label||"Pinned target"}`,row.id));
    catalog.append(group);
  }
  catalog.add(new Option("Custom arm or target","custom"));
  catalog.onchange=()=>{const next=byId.get(catalog.value);if(next)setInputsFromCase(next);};
  $("query-form").oninput=()=>{
    $("query-error").dataset.kind="pending";
    $("query-error").textContent="Edits pending. Apply them to change the pinned request.";
    $("query-error").hidden=false;
    $("export-query").disabled=true;
  };
  $("query-form").onsubmit=e=>{
    e.preventDefault();$("query-error").hidden=true;
    try{setInputsFromCase(custom(family.map(s=>$("length-"+s).value),xyz.map(s=>$("target-"+s).value)));}
    catch(error){$("query-error").dataset.kind="invalid";$("query-error").textContent=error.message;$("query-error").hidden=false;}
  };
  $("joint").onchange=()=>{joint=+$("joint").value;fillImageMotion();request(initialAngle());};
  $("angle-form").onsubmit=e=>{e.preventDefault();request(+$("angle").value*rad);};
  $("assembly").onchange=()=>{const i=+$("assembly").value;if(options[i]){activePoseIndex=i;pose=options[i];retained=false;renderPose();}};
  $("pair-form").onsubmit=e=>{e.preventDefault();stop();pair(+$("pair-q4").value*rad,+$("pair-q5").value*rad);};
  $("play").onclick=()=>{
    if(playing){stop();return;}
    const trace=currentTrace();if(!trace?.samples?.length)return;
    const last=trace.samples.length-1;if(browserMotion===last)seek(0);
    tick=performance.now()-browserMotion/last*6200;playing=true;$("play").textContent="Pause path";
    watchFrame=requestAnimationFrame(function step(now){
      const index=Math.min(last,Math.floor((now-tick)*last/6200));
      if(index>=0&&index!==browserMotion)seek(index);
      if(index===last||!playing)stop();else watchFrame=requestAnimationFrame(step);
    });
  };
  $("rewind").onclick=()=>{stop();seek(0);};
  $("trace-seek").oninput=()=>{stop();seek(+$("trace-seek").value);};
  $("chart").onchange=$("trace-overlay").onchange=renderChart;
  $("observable").onchange=()=>{if($("observable").value==="tool")$("property").value="image";renderParameters();};
  $("property").onchange=renderParameters;
  $("elevation").oninput=()=>elevationTo(+$("elevation").value*rad);
  $("elev-sweep").onclick=()=>{
    if(elevFrame!==null){stopElevation();return;}
    if(!q.rho)return;
    const start=performance.now();let last=0;
    $("elev-sweep").textContent="Pause elevation";
    elevFrame=requestAnimationFrame(function frame(now){
      const t=Math.min(1,(now-start)/5500);
      if(now-last>155){elevationTo(pi/2*Math.sin((2*t-1)*pi/2),true);last=now;}
      if(t<1)elevFrame=requestAnimationFrame(frame);else stopElevation();
    });
  };
  function canvasPoint(e,canvas){const rect=canvas.getBoundingClientRect();
    return {x:(e.clientX-rect.left)*canvas.width/rect.width,y:(e.clientY-rect.top)*canvas.height/rect.height};}
  $("configuration").onclick=e=>{
    if(!chartPick||record.tool==="EMPTY")return;
    const [a,b]=chartPick(canvasPoint(e,$("configuration")));
    stop();
    if($("chart").value==="wrist"){
      const r=Math.hypot(a,b);
      if(!q.c||r>q.c){results("Outside the terminal disk.","excluded");showOptions([]);return;}
      const yaw=Math.atan2(b,a),pitch=Math.acos(Math.min(1,r/q.c));
      $("pair-q4").value=String(yaw/rad);$("pair-q5").value=String(pitch/rad);pair(yaw,pitch);
    }else if(a>=0&&a<=tau&&b>=0&&b<=tau){
      const solutions=M.chartPair(q,a,b,false);
      results(solutions.length?"Verified yaw and elbow chart point.":"No verified assembly for that yaw and elbow pair.",
        solutions.length?"accepted":"open");showOptions(solutions);
    }
  };
  for(const [i,name] of names.entries()){
    const button=node("button",$("joint-circles"));button.id=`joint-q${i+1}`;button.type="button";button.className="circle-card";
    node("strong",button,`q${i+1} · ${name}`);
    const canvas=node("canvas",button);canvas.width=canvas.height=124;canvas.setAttribute("aria-hidden","true");
    const summary=node("small",button);
    button.onclick=e=>{
      const index=i+1,changed=joint!==index;joint=index;fillImageMotion();
      if(e.target===canvas){
        const {x,y}=canvasPoint(e,canvas),r=Math.hypot(x-62,y-62);
        if(r>27){request(M.wrap(Math.atan2(x-62,62-y)));return;}
      }
      if(changed)request(initialAngle());else request(angle);
    };
    dials.push({card:button,canvas,summary});
  }
  $("camera-reset").onclick=()=>{camera={...defaults};renderPose();};
  $("axes").onchange=$("sphere").onchange=$("tool-frame").onchange=renderPose;
  let drag=null;
  const canvas=$("robot");
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,{...camera}];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{
    if(!drag)return;
    const [x,y,initial]=drag;
    camera={...initial,azimuth:initial.azimuth+(e.clientX-x)*.012,
      elevation:Math.max(-1.4,Math.min(1.4,initial.elevation-(e.clientY-y)*.012))};
    V.robot(canvas,q,pose,camera,{axes:$("axes").checked,sphere:$("sphere").checked,toolFrame:$("tool-frame").checked,retained});
  };
  canvas.onlostpointercapture=()=>{drag=null;};
  canvas.addEventListener("wheel",e=>{
    e.preventDefault();camera.zoom=Math.max(.55,Math.min(3,camera.zoom*Math.exp(-e.deltaY/950)));
    V.robot(canvas,q,pose,camera,{axes:$("axes").checked,sphere:$("sphere").checked,toolFrame:$("tool-frame").checked,retained});
  },{passive:false});
  $("export-query").onclick=()=>{
    const data={schema:"uru01b.viewer-selection.v1",review_schema:D.schema,
      query_id:record.id,exact_lengths:record.exact_lengths||tokens(record,"lengths"),
      exact_target:record.exact_target||tokens(record,"target"),lengths:record.lengths,target:record.target,
      tool:record.tool,images:record.images,selected:{joint,angle,assembly:activePoseIndex,pose,retained},
      evidence_class:record.preview?"browser-preview":"review-record",path:currentTrace()};
    const link=node("a",document.body);link.download=`${prefix}-${record.id}-q${joint}.json`;
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}));
    link.href=url;link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),3000);
  };
  const incoming=new URLSearchParams(location.search).get("case");
  if(byId.has(incoming))setInputsFromCase(byId.get(incoming));else if(byId.has("A01"))enterGuide("elbow");
  else setInputsFromCase(byId.get("W")||rows[0]);
})();
