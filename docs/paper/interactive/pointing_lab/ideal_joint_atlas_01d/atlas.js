"use strict";
(() => {
  const M=IdealMath,V=IdealAtlasViews,E=IdealExact,D=window.uru01d||window.uru01c||window.uru01b;
  const $=id=>document.getElementById(id);
  const {pi,tau}=M,rad=pi/180;
  const names=["Shoulder yaw","Shoulder pitch","Elbow","Wrist yaw","Wrist pitch"];
  const family=["a","b","c"],xyz=["x","y","z"];
  const titles={component:"Component covers the circle",monotone_sweep:"360° monotone sweep",closed_winding:"Nonzero closed winding",
    one_turn:"One-turn closed loop",monotone:"Closed turn without reversal",regular:"Regular-only turn"};
  const rows=D.cases.map(row=>({...row,images:row.images.map((im,i)=>({...im,joint:im.joint??i+1,
    arcs:im.arcs||im.pieces?.arcs||[],motion:im.motion||{}}))}));
  const byId=new Map(rows.map(row=>[row.id,row]));
  const fmt=(value,precision=6)=>Number(value.toPrecision(precision)).toString();
  const angleText=(value,lift=false)=>`${fmt((lift?value:Math.atan2(Math.sin(value),Math.cos(value)))/rad,8)}°`;
  const statusText={YES:"YES",NO:"NO",UNKNOWN:"UNKNOWN",NOT_APPLICABLE:"N/A"};
  const prefix="01d-ideal-atlas";
  const guides={
    elbow:{key:"elbow",steps:["A01","A02"],joint:3,observable:"tool",chart:"yaw",notes:[
      "W at (1.5, 0, 0) has full tool pointing. Its elbow reaches only two narrow arcs.",
      "W now has the same radius on the z axis. The tool and elbow results are unchanged, and shoulder yaw becomes full."]},
    motion:{key:"motion",steps:["T2","A05"],joint:2,observable:"2",chart:"yaw",notes:[
      "T2 has full shoulder-pitch coverage and a closed turn. The elbow counter-rotates by one revolution.",
      "A05 also has full shoulder-pitch coverage. Its two separate yaw groups each omit a pitch, so no continuous pitch turn is possible."]},
    wrist:{key:"wrist",steps:["A06","A07"],joint:5,observable:"5",chart:"wrist",notes:[
      "A06 is on the z axis. Wrist yaw is full, but wrist pitch is restricted to |cos q₅| ≤ 23/32.",
      "A07 has the same lengths and radius at 0° elevation. Every wrist-pitch angle now occurs somewhere."]},
    contact:{key:"contact",steps:["A08","A08-45"],joint:3,observable:"3",chart:"yaw",notes:[
      "The straight arm reaches radius 3 at an equality. The elbow has one isolated angle.",
      "At 45° the authored squared radius remains 9. The exact straight-arm contact stays in the angle image."]},
    height:{key:"height",steps:["P-T01","P-MT","P-BLOCK","P-M"],joint:2,observable:"2",chart:"pitch",notes:[
      "The transverse plane supplies a closed shoulder-pitch turn at nonzero height.",
      "At z = 0.9 the two fixed-yaw mechanisms meet their exact boundary. Inspect either recorded construction.",
      "At z = 1 the shoulder pitch still has a full image. The moving forbidden angle blocks winding.",
      "This different arm is a meridian-only control. Its distal four-bar stays in the target meridian."]},
    dwell:{key:"dwell",steps:["P-FOLD"],joint:2,observable:"2",chart:"pitch",notes:[
      "At the folded distal contact, shoulder pitch pauses as a free coordinate changes assembly."]},
    yawturn:{key:"yawturn",steps:["Y-POLE"],joint:1,observable:"1",chart:"yaw",notes:[
      "The yaw path keeps a single wrist-center diagonal. At a pole, yaw dwells while the free wrist coordinate moves."]},
    nearfold:{key:"nearfold",steps:["W-NEAR-FOLD"],joint:5,observable:"5",chart:"wrist",notes:[
      "W at tiny nonzero height. Check the signed wrist pair and replay the fixed-tip pitch turn."]},
    tilted:{key:"tilted",steps:["P-45-T","P-45-B1","P-45-B2","P-45-B3"],joint:2,observable:"2",chart:"pitch",notes:[
      "Exact +45° section. The transverse-only design has a replayable pitch turn.",
      "First tilted obstruction. The full angular union alone leaves the turn undecided.",
      "Second tilted obstruction. Use the separate winding decision.",
      "Third tilted obstruction. The yaw–pitch chart shows the forbidden direction."]}
  };
  const defaults={azimuth:-.9,elevation:.39,zoom:1};
  let camera={...defaults},record,q,joint=3,angle=0,options=[],pose=null,retained=false,guide=null,guideStep=0;
  let targetBearing=0,chartPick,watchFrame=null,tick=0,elevFrame=null,playing=false,browserMotion=0,activePoseIndex=0;
  let poseMode="independent",selectedRoute="auto",activeExact=null,selectedEvent=null,sheetJump=null;
  const comparison=new Map();
  const lead=[["T2","Closed turn","compare-t2"],["P-BLOCK","Open 360° sweep","compare-open"],
    ["P-SEPARATE","Separated assemblies","compare-separate"]];
  const dials=[];
  const pathRows=()=>{
    const candidates=Array.isArray(record.paths)?record.paths:Object.values(record.paths||{}).flat();
    const all=[...(record.path?[record.path]:[]),...candidates].map(path=>path?.path||path);
    return all.filter(path=>path?.samples?.length&&path.joint===joint&&
      !["OPEN","HELD","UNAVAILABLE","NO"].includes(path.status));
  };
  const routeOf=path=>path?.route||path?.method||"recorded";
  const currentTrace=()=>{
    const available=pathRows();
    if(selectedRoute==="both")return null;
    return selectedRoute==="auto"?available[0]||null:available.find(path=>routeOf(path)===selectedRoute)||null;
  };
  function node(tag,parent,text=""){
    const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;
  }
  const state=(el,text)=>{el.dataset.state=text;el.textContent=statusText[text]||text;};
  const answer=value=>typeof value==="object"&&value?value.status||value.decision||"UNKNOWN":value||"UNKNOWN";
  function readMotion(im){
    const m=im.motion;
    return {component:answer(m.component_full??m.component),
      monotone_sweep:answer(m.monotone_sweep??m.open_monotone_sweep??(answer(m.monotone_turn??m.monotone)==="YES"?"YES":"UNKNOWN")),
      closed_winding:answer(m.nonzero_winding??m.closed_winding),one_turn:answer(m.one_turn),
      monotone:answer(m.monotone_turn??m.monotone),regular:answer(m.regular_turn??m.regular)};
  }
  const connectivityOf=item=>item.connectivity||item.pitch_connectivity||item.pitch_component||null;
  const wrapped=x=>Math.atan2(Math.sin(x),Math.cos(x));
  const recordedPath=(item,which)=>[item.path,...(Array.isArray(item.paths)?item.paths:Object.values(item.paths||{}).flat())]
    .map(path=>path?.path||path).find(path=>path?.joint===which&&path.samples?.length&&!['OPEN','HELD'].includes(path.status));
  function endpointData(trace){
    if(!trace?.samples?.length)return null;
    const start=trace.samples[0],end=trace.samples.at(-1),delta=end.angles.map((v,i)=>v-start.angles[i]);
    const mismatch=delta.map(wrapped),error=Math.max(...mismatch.map(Math.abs));
    const declared=trace.closed??trace.closed_loop??trace.endpoint_relation==="closed";
    return {start,end,displacement_rad:delta,wrapped_endpoint_mismatch_rad:mismatch,max_mismatch_rad:error,
      relation:declared&&error<=1e-9?"closed":!declared&&error>1e-9?"open":"unresolved",
      winding:declared&&error<=1e-9?trace.winding||delta.map(v=>Math.round(v/tau)):null};
  }
  function pathIdentity(trace){return trace?.id||trace?.path_id||`${record.id}/q${trace?.joint}/${routeOf(trace)}`;}
  function exactFor(item){return E.geometry(tokens(item,"lengths"),tokens(item,"target"),importedConstruction(item));}
  const relativeSheet=(record,pose)=>{
    if(!pose)return null;
    const [x,y,z]=record.target,r=Math.hypot(x,y),theta=Math.atan2(y,x);
    const H=r*Math.cos(pose.angles[0]-theta),omega=pose.angles[1]-Math.atan2(-z,H);
    return Math.abs(Math.sin(omega))<=1e-10?"contact":Math.sin(omega)>0?"positive":"negative";
  };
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
    const phi=Number(record.target_semantics?.elevation_deg??record.target_semantics?.elevation_degrees??Math.atan2(q.p[2],q.r)/rad);
    $("elevation").value=String(phi);
    $("query-radius").textContent=fmt(record.target_semantics?.display_radius??q.rho*q.scale);
    $("query-elevation").textContent=q.rho?`${fmt(phi,5)}°`:"Origin";
    state($("tool-status"),record.tool||"UNKNOWN");
    $("query-source").textContent=(record.preview?
      "Browser preview · unreviewed motion remains open.":"Reviewed fixed-position result.")+
      (importedConstruction(record)?" Radius is kept exact through elevation changes.":"")+
      (q.r===0?" Yaw has no preferred azimuth.":"");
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
    $("sheet-actions").hidden=record.id!=="P-SEPARATE"||joint!==2;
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
    independentMode();angle=t;
    $("angle").value=Number((t/rad).toPrecision(13));
    $("joint").value=String(joint);
    const im=image(),probably=M.includes(im,t),reason=im.reason||M.jointsReason[joint-1];
    const resolvedImage=!['OPEN','UNKNOWN'].includes(im.kind);
    if(record.tool==="EMPTY"||M.cardinalExcluded?.(q,joint,t)||!probably&&resolvedImage){
      results(`Excluded angle. ${reason}${pose?" The last verified pose is shown.":""}`,"excluded");
      showOptions([]);fillMotion();return;
    }
    const known=record.poses?.find(row=>row.joint===joint&&M.angleError(row.angle,t)<4e-14);
    const fromTrace=currentTrace()?.samples.find(row=>Math.abs(row.angles[joint-1]-t)<4e-14);
    const stored=verified(known?.alternatives||[]).filter(row=>M.angleError(row.angles[joint-1],t)<=1e-10);
    const poses=stored.length?stored:fromTrace?verified([{...fromTrace,branch:"Reviewed path sample"}]):M.lift(q,joint,t);
    if(poses.length)results(record.preview?"Preview pose meets the browser FK tolerance.":"Verified pose at the pinned point.","accepted");
    else if(!probably&&im.kind!=="OPEN")results(`Outside the preview angle image. ${reason}${pose?" The last verified pose is shown.":""}`,"excluded");
    else results(`No verified pose was reconstructed for this request.${pose?" The last verified pose is shown.":""}`,"open");
    showOptions(poses);fillMotion();
  }
  function importedConstruction(row){
    const semantics=row.target_semantics;
    if(!semantics)return null;
    if(semantics.radius_squared)return semantics;
    if(!["radius_elevation","fixed-radius-elevation"].includes(semantics.kind))return null;
    const radius=String(semantics.radius);
    const radial=E.geometry(tokens(row,"lengths"),[radius,"0","0"]).rho2;
    return E.elevation(radial,semantics.elevation_deg,semantics.azimuth_rad||0,E.toNumber(E.parse(radius)));
  }
  function beginJoint(){
    $("joint").value=String(joint);
    updateRoutes();fillImageMotion();
    if(currentTrace())seek(0);else request(initialAngle());
  }
  function setInputsFromCase(next,{customGuide=false,derive=false,keepJoint=false}={}){
    independentMode();pose=null;retained=false;record=next;selectedRoute="auto";
    if(!derive)stopElevation();
    if(!customGuide){guide=null;guideStep=0;setGuideText();}
    activeExact=E.geometry(tokens(record,"lengths"),tokens(record,"target"),importedConstruction(record));
    q=M.query(record.lengths,record.target,activeExact);
    if(q.r||!derive)targetBearing=q.theta;
    const defaultPath=record.path||[...((Array.isArray(record.paths)?record.paths:Object.values(record.paths||{})).flat())].at(0);
    if(defaultPath&&!customGuide&&!derive&&!keepJoint)joint=(defaultPath.path||defaultPath).joint||joint;
    updateInputs();beginJoint();renderParameters();renderComparison();
  }
  function setGuideText(){
    for(const key of Object.keys(guides))$("guide-"+key).setAttribute("aria-pressed",String(guide?.key===key));
    $("guide-note").textContent=guide?guide.notes[guideStep]:"Choose a comparison, or set the arm and fixed target directly.";
    $("guide-next").hidden=!guide||guide.steps.length<2;
    if(guide)$("guide-next").textContent=`Show ${guide.steps[(guideStep+1)%guide.steps.length]}`;
    $("tilted-controls").hidden=guide?.key!=="tilted";
  }
  function enterGuide(key,step=0){
    const next=guides[key];
    const chosen=next.steps[step];
    const match=byId.get(chosen)||(chosen==="A08-45"&&byId.get("A08"));
    if(!match)return;
    guide=next;guideStep=step;joint=next.joint;
    $("chart").value=next.chart;$("observable").value=next.observable;$("property").value="image";
    $("property").value=["height","tilted","yawturn"].includes(next.key)?"closed_winding":"image";
    setGuideText();setInputsFromCase(match,{customGuide:true});
    if(chosen==="A08-45"&&match.id!==chosen)elevationTo(45,false,true);
  }
  function custom(lengthTokens,targetTokens,construction=null){
    if([...lengthTokens,...targetTokens].some(t=>exactToken(t)===null))throw RangeError("Use finite decimal coordinates and lengths.");
    const lengths=lengthTokens.map(Number),target=targetTokens.map(Number);
    const exact=E.geometry(lengthTokens,targetTokens,construction);
    M.query(lengths,target,exact);
    const sameLengths=item=>tokens(item,"lengths").every((v,i)=>exactToken(v)===exactToken(lengthTokens[i]));
    if(construction){
      const candidate=rows.find(item=>{
        if(!sameLengths(item)||!item.target_semantics)return false;
        const saved=importedConstruction(item);
        return saved&&JSON.stringify(saved.radius_squared)===JSON.stringify(construction.radius_squared)&&
          Number(saved.elevation_degrees)===Number(construction.elevation_degrees)&&
          M.angleError(saved.azimuth_radians,construction.azimuth_radians)<1e-12;
      });
      if(candidate)return candidate;
    }else{
      const known=rows.find(item=>!importedConstruction(item)&&sameLengths(item)&&tokens(item,"target").every((v,i)=>
        exactToken(v)===exactToken(targetTokens[i])));
      if(known)return known;
    }
    return {id:"custom",label:"Custom target",lengths,target,exact_lengths:lengthTokens,
      exact_target:construction?null:targetTokens,display_target:targetTokens,target_semantics:construction,
      ...M.analyze(lengths,target,exact),preview:true};
  }
  function updateRoutes(){
    const select=$("path-route");select.replaceChildren();
    const pitch=joint===2&&record.pitch_turn, yaw=joint===1&&record.yaw_turn;
    const options=[["auto","Recorded construction"]];
    if(pitch)options.push(["M","Meridian M"],["T","Transverse T"],["both","Compare M and T"]);
    if(yaw)options.push(["Y","Constant diagonal Y"]);
    for(const [key,label] of options)select.add(new Option(label,key));
    select.value=selectedRoute;select.disabled=options.length<2;
  }
  function activeEvent(){
    const trace=currentTrace();
    if(poseMode!=="path"||!trace?.samples)return null;
    const sample=trace.samples[browserMotion],previous=trace.samples[browserMotion-1],next=trace.samples[browserMotion+1];
    const neighbor=[previous,next].find(other=>other&&Math.abs(other.angles[joint-1]-sample.angles[joint-1])<1e-10&&
      other.angles.some((angleAt,i)=>i!==joint-1&&Math.abs(angleAt-sample.angles[i])>1e-8));
    const matches=event=>[event.sample,event.sample_index,event.index,event.frame].includes(browserMotion)||
      (Array.isArray(event.sample_indices)&&browserMotion>=event.sample_indices[0]&&browserMotion<=event.sample_indices[1]);
    const events=(trace.events||[]).filter(matches);
    const explicit=events.find(event=>event.dwell===true||event.kind?.includes("dwell"))||events[0];
    const free=explicit?.free_joint??explicit?.free?.[0]??explicit?.joint??(neighbor?.angles.findIndex((value,i)=>
      i!==joint-1&&Math.abs(value-sample.angles[i])>1e-8)+1);
    if(!neighbor&&!explicit)return null;
    const reason=explicit?.reason||explicit?.kind||(joint===1?"Wrist pole; turn the free wrist angle":"Folded closure; move along the free family");
    return {id:explicit?.id||explicit?.event_key||null,kind:explicit?.kind||"verified-free-motion",reason,
      dwell:explicit?.dwell===true||explicit?.kind?.includes("dwell")||Boolean(neighbor),
      freeJoint:Number.isInteger(free)&&free>0?free:null,sample_indices:explicit?.sample_indices||null};
  }
  function mechanismOverlay(){
    if(!record)return {};
    const route=selectedRoute==="auto"?routeOf(currentTrace()):selectedRoute;
    const yaw=joint===1&&Boolean(record.yaw_turn)&&Boolean(currentTrace());
    const pitch=joint===2&&Boolean(record.pitch_turn)&&Boolean(currentTrace());
    const event=activeEvent();
    return {plane:poseMode==="path"&&(yaw||pitch),diagonal:yaw&&poseMode==="path",axial:pitch&&route==="T"&&q.p[2]===0&&poseMode==="path",
      freeJoint:event?.freeJoint};
  }
  function renderMechanism(){
    const pitch=joint===2?record.pitch_turn:null,yaw=joint===1?record.yaw_turn:null;
    $("mechanism-card").hidden=!pitch&&!yaw;
    if(!pitch&&!yaw)return;
    const rawRoute=selectedRoute==="auto"?routeOf(currentTrace()):selectedRoute;
    const route=rawRoute==="recorded"&&pitch?pitch.meridian?.passes?"M":pitch.transverse?.passes?"T":"both":rawRoute;
    $("mechanism-title").textContent=pitch?"Two fixed-yaw pitch mechanisms":"Constant-diagonal yaw mechanism";
    const routeLabel=route==="M"?"Meridian M":route==="T"?"Transverse T":route==="Y"?"Constant diagonal Y":"M and T";
    const item=route==="M"?pitch?.meridian:route==="T"?pitch?.transverse:null;
    const desc=result=>result?.passes?result.contact?"Pass · equality contact":"Pass":"Fails";
    const clearance=result=>Number.isFinite(result?.clearance)?fmt(result.clearance,7):result?.clearance??"—";
    const fixed=item&&Number.isFinite(item.yaw)?angleText(item.yaw):"—";
    if(pitch){
      dl($("turn-predicates"),[["Meridian · D + aρ ≤ bc",desc(pitch.meridian)],
        ["Meridian scaled clearance",clearance(pitch.meridian)],
        ["Transverse · r ≤ c; D + a|z| ≤ bℓ",desc(pitch.transverse)],
        ["Transverse scaled clearance",clearance(pitch.transverse)],["Selected yaw",fixed]]);
      const obstruction=typeof pitch.obstruction==="string"?pitch.obstruction:pitch.obstruction?.reason;
      const reason=obstruction?record.images[1].motion?.reason||obstruction:null;
      $("route-evidence").textContent=reason||
        `${routeLabel} · ${currentTrace()?"reviewed construction and recorded replay":item?.passes?"predicate passes; replay unavailable":"inspect both geometric predicates"}.`;
    }else{
      const diagonal=Number.isFinite(yaw.diagonal)?fmt(yaw.diagonal*q.scale):"—";
      const interval=Array.isArray(yaw.interval)?yaw.interval.map(v=>Number.isFinite(v)?fmt(v*q.scale):v).join(" to "):"—";
      dl($("turn-predicates"),[["Closed turn",answer(yaw.status)],["Physical diagonal R",diagonal],
        ["Worst-yaw diagonal interval",interval],["Seam",typeof yaw.seam==="string"?yaw.seam:"Periodic, modulo 360°"]]);
      $("route-evidence").textContent=typeof yaw.reason==="string"?yaw.reason:
        "The replay changes yaw with one fixed shoulder-to-wrist diagonal.";
    }
    const event=activeEvent();
    $("route-event").textContent=event?
      `${event.dwell?"Dwell":"Chart event"} · ${event.reason.replace(/\.$/,"")}.${event.dwell&&event.freeJoint?` Free q${event.freeJoint} is moving.`:""}`:
      currentTrace()?.dwell?"This path includes a dwell. Scrub the samples to inspect the free-coordinate transition.":"";
    V.mechanism?.($("projected"),q,poseMode==="path"?pose:null,{pitch,yaw,route,both:route==="both"||!!pitch&&!currentTrace(),
      axial:mechanismOverlay().axial,freeJoint:event?.freeJoint});
  }
  function availabilityFor(which){
    const im=record.images[which-1],motion=readMotion(im),path=recordedPath(record,which);
    const listing=record.motion_availability||record.path_availability;
    const named=Array.isArray(listing)?listing.find(x=>x?.joint===which)||listing[which-1]:listing?.[which];
    if(path)return {status:"PLAYABLE",reason:"Verified samples available",path:routeOf(path)};
    if(named)return typeof named==="string"?{status:"UNAVAILABLE",reason:named}:named;
    if(motion.one_turn==="YES"||motion.monotone_sweep==="YES"){
      return {status:"NOT_PACKAGED",reason:"Existence is established. This release has no verified replay for this joint."};
    }
    if(motion.one_turn==="NO"&&motion.monotone_sweep==="NO")return {status:"EXCLUDED",reason:im.motion.reason||"The recorded evidence excludes a turn and a full sweep."};
    return {status:"OPEN",reason:im.motion.reason||"No proved motion or verified replay is available."};
  }
  function renderAvailability(){
    const host=$("availability-records");host.replaceChildren();
    for(const [i,name] of names.entries()){
      const row=node("div",host),answer=availabilityFor(i+1);
      node("strong",row,`q${i+1} · ${name}`);node("span",row,answer.reason||answer.status||"No verified replay available.");
    }
  }
  function selectedStart(trace,endpoint){
    if(!trace?.samples?.length)return {status:"NOT_APPLICABLE",reason:"No verified path sample is attached."};
    if(poseMode==="path"){
      if(browserMotion===0)return {status:"YES",reason:"This pose is the recorded start of the complete motion."};
      if(browserMotion===trace.samples.length-1){
        if(endpoint?.relation==="closed")return {status:"YES",reason:"The reviewed closed motion returns to its recorded start modulo whole turns."};
        return {status:"UNKNOWN",reason:"A complete motion starting at this final pose remains unverified."};
      }
      return {status:"UNKNOWN",reason:"Playback can continue from this sample. A complete motion starting here remains unverified."};
    }
    if(pose?.coordinate_identity?.status==="OPEN"){
      return {status:"UNKNOWN",reason:"The archived assembly is a static FK witness with unresolved inverse identity."};
    }
    if(!retained&&pose?.angles?.every((t,i)=>M.angleError(t,trace.samples[0].angles[i])<=1e-10)){
      return {status:"YES",reason:"The selected pose is the recorded start modulo whole turns."};
    }
    return {status:"UNKNOWN",reason:"No verified connector from this selected assembly to the recorded start."};
  }
  function renderConnectivity(){
    const info=connectivityOf(record),visible=joint===2&&Boolean(info);
    $("connectivity-card").hidden=!visible;
    if(!visible)return;
    const mt=record.pitch_turn||{};
    const result=readMotion(record.images[1]),status=(value,fallback)=>value===true?"YES":value===false?"NO":
      value?.passes===true?"YES":value?.passes===false?"NO":answer(value?.status??value??fallback);
    const margins=record.connectivity?.margins||record.pitch_connectivity?.margins||info.margins||{};
    const test=(name,route)=>info.tests?.[name]??info[name]??info[name.toLowerCase()]??route;
    const display=v=>Number.isFinite(v)?fmt(v,7):v??"—";
    const Mtest=test("M",mt.meridian),Ttest=test("T",mt.transverse),Ytest=test("Y",record.yaw_turn),Vtest=test("V",null);
    const quadratic=info.quadratic||info.q||info;
    const rows=[["M · meridian",status(Mtest)],["M signed margin",display(Mtest?.margin??Mtest?.clearance??margins.M)],
      ["T · transverse",status(Ttest)],["T signed margin",display(Ttest?.margin??Ttest?.clearance??margins.T)],
      ["Y · full yaw",status(Ytest)],["Y signed margin",display(Ytest?.margin??Ytest?.clearance??margins.Y)],
      ["V · vertical pitch",status(Vtest)],["V signed margin",display(Vtest?.margin??Vtest?.clearance??margins.V)],
      ["Component covers full pitch",result.component],["Monotone sweep",result.monotone_sweep],
      ["Closed winding",result.closed_winding],
      ["Maximum Q",display(quadratic.max_value??quadratic.maximum??info.maximum_q)],
      ["Selected contact",display(quadratic.contact?.g??quadratic.contact??info.contact_g)],
      ["Proof",info.proof_id||info.proof||image().motion.proof||"—"]];
    dl($("connectivity-conditions"),rows.map(([name,v])=>[name,typeof v==="object"?JSON.stringify(v):v]));
    const separator=typeof info.separator==="string"?info.separator:info.separator?.reason||info.separator?.invariant;
    $("connectivity-reason").textContent=separator||info.reason||info.category||image().motion.reason||"";
    const plot=V.qGraph?.($("quadratic"),q,info);
    $("quadratic-note").textContent=plot?.roots?"Orange diamonds mark equality roots. A plum ring marks the chosen meeting on the curve.":
      "The curve is a numerical display of the quadratic. The recorded sign decision remains explicit above.";
  }
  function updateComparison(calculate=false,t=null){
    for(const [id,entry] of comparison){
      const record=byId.get(id);if(!record)continue;
      entry.article.dataset.selected=String(record.id===qRecordId());
      if(!calculate)continue;
      const q=M.query(record.lengths,record.target,exactFor(record));
      const trace=recordedPath(record,2),endpoints=endpointData(trace);
      const im=record.images[1];
      const stored=record.poses?.find(row=>row.joint===2&&M.angleError(row.angle,t)<1e-13);
      const choices=M.includes(im,t)?(stored?.alternatives?.length?stored.alternatives:M.lift(q,2,t)):[];
      const pose=choices.map(x=>M.checked(q,x.angles,x)).find(Boolean);
      const sheet=relativeSheet(record,pose);
      V.pitchChart?.(entry.canvas,q,pose,{...record,path:trace},{overlay:true,compact:true});
      const result=readMotion(im);
      entry.outcome.textContent=endpoints?.relation==="closed"?"360° · same endpoint pose":endpoints?.relation==="open"?
        "360° · different endpoint pose":result.component==="NO"?"No component covers the circle":
        "Playback unavailable for this case";
      entry.bar.style.setProperty?.("--known-advance",endpoints?"100%":"0%");
      const shortAdvance=endpoints?M.wrap(t-endpoints.start.angles[1])/tau*100:0;
      entry.bar.style.setProperty?.("--advance",`${shortAdvance}%`);
      entry.branch.textContent=pose?`Pitch ${fmt(t/rad,5)}° · ${sheet} projected sheet`:
        `Pitch ${fmt(t/rad,5)}° · no verified witness for this request`;
    }
  }
  const qRecordId=()=>record?.id;
  function renderComparison(){updateComparison(false);}
  const motionDifference=value=>Number.isFinite(value)?value<=1e-9?"Stationary":"Changes":"Not recorded";
  function fillMotion(){
    const trace=currentTrace(),seek=$("trace-seek"),frames=trace?.samples?.length||0;
    const endpoint=endpointData(trace),from=selectedStart(trace,endpoint),openEnd=endpoint?.relation==="open"&&
      poseMode==="path"&&browserMotion===frames-1;
    const canContinue=poseMode==="path"&&browserMotion<frames-1;
    $("play").disabled=frames<2||(!canContinue&&from.status!=="YES");
    $("rewind").disabled=$("show-end").disabled=seek.disabled=!frames;
    $("rewind").textContent=endpoint?.relation==="open"?"Reset to start pose":"Show path start";
    seek.max=String(Math.max(0,frames-1));seek.value=String(Math.min(browserMotion,Math.max(0,frames-1)));
    const selected=poseMode==="path"?trace?.samples?.[+seek.value]:null;
    $("frame-number").textContent=frames?selected?
      `${+seek.value+1} / ${frames}`:"Independent pose": "—";
    $("pose-authority").textContent=selected?from.reason:
      frames?from.reason+" Select the path start explicitly to change assembly.":"";
    $("endpoint-relation").textContent=endpoint?
      `${endpoint.relation==="closed"?"Closed endpoint":endpoint.relation==="open"?"Distinct endpoint poses":"Endpoint relation unresolved"} · `+
      `net yaw ${angleText(endpoint.displacement_rad[0],true)} · pitch ${angleText(endpoint.displacement_rad[1],true)} · `+
      `maximum wrapped mismatch ${angleText(endpoint.max_mismatch_rad,true)}.`+
      (openEnd?" The sweep stops here. Reset explicitly to see the start again.":""): "";
    const winding=trace?.winding||trace?.metrics?.winding;
    const fmtField=value=>value===true?"YES":value===false?"NO":value??"UNKNOWN";
    const facts=trace?[["Driven joint",`q${trace.joint}`],["Winding (q₁…q₅)",Array.isArray(winding)?winding.join(", "):"—"],
      ["Closed endpoint",fmtField(trace.closed)],["Monotone",fmtField(trace.monotone)],
      ["Dwell",fmtField(trace.dwell)],["Regular-only proof",fmtField(trace.regular)],
      ["Unwrapped driven angle",selected?angleText(selected.angles[joint-1],true):"—"],
      ["Direction changes",pathMotion(trace)],["Links in replay",motionDifference(trace.sampled_link_motion)],
      ["Tool frame in replay",motionDifference(trace.sampled_frame_motion)],
      ["Sampled rank loss",trace.observed_singular_samples?.length?`${trace.observed_singular_samples.length} samples`:"None observed"],
      ["Proof reference",typeof trace.proof==="string"?trace.proof:trace.proof?.id||"See proof register"],
      ["Complete motion from selected pose",from.status],["Other joints moving in replay",otherTravel(trace)]]:[];
    dl($("motion-facts"),facts);
    $("motion-reason").textContent=trace?"Reviewed continuous construction. Playback shows its verified samples.":
      (availabilityFor(joint).reason||"No verified replay is available.")+" Choose an angle independently.";
    angles();renderMechanism();renderConnectivity();renderAvailability();
  }
  const travelCache=new WeakMap();
  function otherTravel(trace){
    if(!travelCache.has(trace)){
      const first=trace.samples[0].angles;
      const changes=names.flatMap((name,i)=>i+1!==trace.joint&&trace.samples.some(row=>Math.abs(row.angles[i]-first[i])>1e-9)?[`q${i+1}`]:[]);
      travelCache.set(trace,changes.join(", ")||"None observed");
    }
    return travelCache.get(trace);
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
      const start=poseMode==="path"?currentTrace()?.samples?.[0]?.angles[i]:null;
      node("td",tr,`q${i+1} · ${name}`);
      node("td",tr,pose?angleText(pose.angles[i]):"—");
      node("td",tr,pose&&Number.isFinite(start)?angleText(pose.angles[i]-start,true):"—");
    }
  }
  function drawRobot(){
    const recorded=$("endpoint-overlay").checked?endpointData(currentTrace()):null;
    const endpoints=recorded?{...recorded,start:M.checked(q,recorded.start.angles,recorded.start),
      end:M.checked(q,recorded.end.angles,recorded.end)}:null;
    V.robot($("robot"),q,pose,camera,{axes:$("axes").checked,sphere:$("sphere").checked,
      toolFrame:$("tool-frame").checked,retained,mechanism:mechanismOverlay(),endpoints});
  }
  function renderPose(){
    drawRobot();
    $("robot").dataset.pose=pose?retained?"retained":"valid":"none";
    $("robot").dataset.mode=poseMode;
    $("residual").textContent=pose?pose.residual.toExponential(2):"—";
    $("residual").dataset.value=pose?String(pose.residual):"";
    $("position-rank").textContent=pose?`${pose.rank}${pose.rank<3?" · singular position map":""}`:"—";
    const sheet=joint===2?relativeSheet(record,pose):null;
    $("pose-branch").textContent=pose?(retained?"Last verified · ":"")+(pose.branch||pose.chart||"Verified assembly")+
      (sheet?` · ${sheet} sheet`:""):"—";
    $("pose-branch").dataset.sheet=sheet||"";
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
    const view=$("chart").value,wrist=view==="wrist",pitch=view==="pitch";
    $("pair-form").hidden=!wrist;
    const trace=currentTrace(),overlay=$("trace-overlay").checked&&Boolean(trace);
    const at={...record,path:trace};
    chartPick=wrist?V.wristChart($("configuration"),q,pose,at,{overlay,joint,angle}):pitch?
      V.pitchChart?.($("configuration"),q,pose,at,{overlay}):
      V.yawChart($("configuration"),q,pose,at,{overlay,alternative:options});
    $("chart-readout").textContent=wrist?
      (q.c===0?"Zero terminal offset. Both wrist angles are free at reachable positions.":
      "Teal is the feasible signed region. The two wrist angles share this geometry. Test a pair or click the disk to request an assembly."):
      pitch?"Teal and plum distinguish the projected sheet signs. The dark line follows the verified samples of one recorded path. Dashed edges repeat the periodic seam.":
      "Teal shows projected elbow intervals at each yaw. The dashed seams duplicate the same physical angles. Alternative branch representatives are purple.";
  }
  function renderParameters(){
    const observable=$("observable").value,property=$("property").value;
    const coordinates=V.parameter($("parameters"),q,record,{observable,property,records:rows,design:D.design});
    const result=observable==="tool"?record.tool:property==="image"?record.images[+observable-1].kind:
      readMotion(record.images[+observable-1])[property]||"UNKNOWN";
    const proof=property==="image"&&["tool","3"].includes(observable)?
      " Lines mark the analytical equality planes u=0, v=0 and w=0.":"";
    $("parameter-readout").textContent=`Active query · ${coordinates.map(t=>fmt(t)).join(", ")} · ${result}.`+proof;
    $("parameter-key").textContent=property==="image"?
      "Circle · full   Triangle · partial   Diamond · isolated   Cross · empty   Hollow ring · open":
      "Circle · established   Red square · blocked   Hollow ring · open   Cross · inapplicable";
    $("property").disabled=observable==="tool";
  }
  function pair(t,s){
    const keepPath=poseMode==="path";
    if(!keepPath)independentMode();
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
      results(reason+(keepPath?" The recorded playback frame is unchanged.":pose?
        " The last verified pose is shown.":""),failed?"excluded":"open");
      if(!keepPath)showOptions([]);
      return;
    }
    independentMode();
    angle=poses[0].angles[joint-1];$("angle").value=String(angle/rad);
    results("Verified wrist pair at the pinned point.","accepted");showOptions(poses);fillMotion();
  }
  function seek(index){
    const trace=currentTrace(),sample=trace?.samples?.[index];
    if(!sample)return;
    const verifiedPose=M.checked(q,sample.angles,{...sample,branch:"Reviewed path sample"});
    if(!verifiedPose){stop();results("This sample failed the browser FK check.","open");return;}
    poseMode="path";pose=verifiedPose;retained=false;browserMotion=index;angle=sample.angles[joint-1];
    selectedEvent=activeEvent();
    options=[];activePoseIndex=0;
    const assembly=$("assembly");assembly.replaceChildren();assembly.add(new Option("Recorded path assembly","0"));assembly.disabled=true;
    $("family-note").textContent="Use an independent angle request to inspect a different assembly.";
    $("angle").value=String(Number((angle/rad).toPrecision(12)));
    results("Verified path sample at the pinned point.","accepted");
    renderPose();fillMotion();
  }
  function independentMode(){stop();poseMode="independent";browserMotion=0;selectedEvent=null;sheetJump=null;}
  function stop(){if(watchFrame!==null)cancelAnimationFrame(watchFrame);watchFrame=null;playing=false;$("play").textContent="Play path";}
  function stopElevation(){
    if(elevFrame!==null)cancelAnimationFrame(elevFrame);
    elevFrame=null;$("elev-sweep").textContent="Sweep elevation";
  }
  function elevationTo(degrees,derive=false,keepGuide=false){
    if(!q.rho)return;
    const radius=record.target_semantics?.display_radius??q.rho*q.scale;
    const bearing=targetBearing,value=Number(degrees)*rad;
    const height=Math.abs(Number(degrees))===45?Math.sign(value)*radius/Math.sqrt(2):radius*Math.sin(value);
    const reach=Math.abs(Number(degrees))===45?radius/Math.sqrt(2):radius*Math.cos(value);
    const target=[reach*Math.cos(bearing),reach*Math.sin(bearing),height].map(t=>Math.abs(t)<4*Number.EPSILON*radius?0:t);
    const exact=E.elevation(activeExact.rho2,degrees,bearing,radius);
    setInputsFromCase(custom(tokens(record,"lengths"),target.map(String),exact),{derive,customGuide:keepGuide});
    targetBearing=bearing;
  }
  for(const key of Object.keys(guides))$("guide-"+key).onclick=()=>enterGuide(key,guide?.key===key?(guideStep+1)%guide.steps.length:0);
  $("guide-next").onclick=()=>{if(guide)enterGuide(guide.key,(guideStep+1)%guide.steps.length);};
  guides.tilted.steps.forEach((id,i)=>{
    const row=byId.get(id);if(!row)return;
    const button=node("button",$("tilted-controls"));button.type="button";button.onclick=()=>enterGuide("tilted",i);
    button.setAttribute("aria-label",id);
    node("strong",button,id);
    node("span",button,`Pitch image · ${row.images[1].kind}`);
    const turn=node("span",button);
    turn.dataset.state=answer(row.images[1].motion.one_turn);
    turn.textContent=`Closed turn · ${turn.dataset.state}`;
  });
  const catalog=$("case");
  for(const [label,filter] of [["Ideal Atlas arms",row=>/^\d{2}$/.test(row.id)||row.id==="W"],
    ["Point controls",row=>row.id.startsWith("A")],["Motion controls",row=>/^(T|P-|Y-|W-)/.test(row.id)]]){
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
  $("joint").onchange=()=>{independentMode();joint=+$("joint").value;selectedRoute="auto";beginJoint();};
  $("angle-form").onsubmit=e=>{e.preventDefault();request(+$("angle").value*rad);};
  $("assembly").onchange=()=>{
    const i=+$("assembly").value;
    if(poseMode==="path"||$("assembly").disabled||!options[i])return;
    activePoseIndex=i;pose=options[i];retained=false;angle=pose.angles[joint-1];
    $("angle").value=String(angle/rad);renderPose();fillMotion();
  };
  $("path-route").onchange=()=>{
    independentMode();selectedRoute=$("path-route").value;
    if(currentTrace())seek(0);else{renderPose();fillMotion();}
  };
  $("pair-form").onsubmit=e=>{e.preventDefault();stop();pair(+$("pair-q4").value*rad,+$("pair-q5").value*rad);};
  $("play").onclick=()=>{
    if(playing){stop();return;}
    if($("play").disabled)return;
    const trace=currentTrace();if(!trace?.samples?.length)return;
    const last=trace.samples.length-1;if(!last)return;
    if(browserMotion===last&&endpointData(trace)?.relation!=="closed")return;
    if(poseMode!=="path"||browserMotion===last)seek(0);
    tick=performance.now()-browserMotion/last*6200;playing=true;$("play").textContent="Pause path";
    watchFrame=requestAnimationFrame(function step(now){
      const index=Math.min(last,Math.floor((now-tick)*last/6200));
      if(index>=0&&index!==browserMotion)seek(index);
      if(index===last||!playing)stop();else watchFrame=requestAnimationFrame(step);
    });
  };
  $("rewind").onclick=()=>{stop();seek(0);};
  $("show-end").onclick=()=>{stop();const trace=currentTrace();if(trace)seek(trace.samples.length-1);};
  $("trace-seek").oninput=()=>{stop();seek(+$("trace-seek").value);};
  $("chart").onchange=$("trace-overlay").onchange=renderChart;
  $("observable").onchange=()=>{if($("observable").value==="tool")$("property").value="image";renderParameters();};
  $("property").onchange=renderParameters;
  $("elevation").oninput=()=>elevationTo($("elevation").value);
  $("elev-sweep").onclick=()=>{
    if(elevFrame!==null){stopElevation();return;}
    if(!q.rho)return;
    const start=performance.now();let last=0;
    $("elev-sweep").textContent="Pause elevation";
    elevFrame=requestAnimationFrame(function frame(now){
      const t=Math.min(1,(now-start)/5500);
      if(now-last>155){elevationTo(90*Math.sin((2*t-1)*pi/2),true);last=now;}
      if(t<1)elevFrame=requestAnimationFrame(frame);else stopElevation();
    });
  };
  function canvasPoint(e,canvas){const rect=canvas.getBoundingClientRect();
    return {x:(e.clientX-rect.left)*canvas.width/rect.width,y:(e.clientY-rect.top)*canvas.height/rect.height};}
  $("configuration").onclick=e=>{
    if(!chartPick||record.tool==="EMPTY")return;
    const [a,b]=chartPick(canvasPoint(e,$("configuration")));
    independentMode();
    if($("chart").value==="wrist"){
      const r=Math.hypot(a,b);
      if(!q.c||r>q.c){results("Outside the terminal disk.","excluded");showOptions([]);return;}
      const yaw=Math.atan2(b,a),pitch=Math.acos(Math.min(1,r/q.c));
      $("pair-q4").value=String(yaw/rad);$("pair-q5").value=String(pitch/rad);pair(yaw,pitch);
    }else if($("chart").value==="yaw"&&a>=0&&a<=tau&&b>=0&&b<=tau){
      const solutions=M.chartPair(q,a,b,false);
      results(solutions.length?"Verified yaw and elbow chart point.":"No verified assembly for that yaw and elbow pair.",
        solutions.length?"accepted":"open");
      if(solutions.length){angle=solutions[0].angles[joint-1];$("angle").value=String(angle/rad);}
      showOptions(solutions);fillMotion();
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
      if(changed){selectedRoute="auto";beginJoint();}else request(angle);
    };
    dials.push({card:button,canvas,summary});
  }
  $("camera-reset").onclick=()=>{camera={...defaults};renderPose();};
  $("axes").onchange=$("sphere").onchange=$("tool-frame").onchange=$("endpoint-overlay").onchange=renderPose;
  let drag=null;
  const canvas=$("robot");
  canvas.onpointerdown=e=>{drag=[e.clientX,e.clientY,{...camera}];canvas.setPointerCapture(e.pointerId);};
  canvas.onpointermove=e=>{
    if(!drag)return;
    const [x,y,initial]=drag;
    camera={...initial,azimuth:initial.azimuth+(e.clientX-x)*.012,
      elevation:Math.max(-1.4,Math.min(1.4,initial.elevation-(e.clientY-y)*.012))};
    drawRobot();
  };
  canvas.onlostpointercapture=()=>{drag=null;};
  canvas.addEventListener("wheel",e=>{
    e.preventDefault();camera.zoom=Math.max(.55,Math.min(3,camera.zoom*Math.exp(-e.deltaY/950)));
    drawRobot();
  },{passive:false});
  $("export-query").onclick=()=>{
    const trace=currentTrace(),sample=poseMode==="path"?trace?.samples?.[browserMotion]:null;
    const invariant=!pose||Boolean(M.checked(q,pose.angles));
    if(!invariant||poseMode==="path"&&(!sample||!pose||sample.angles.some((v,i)=>v!==pose.angles[i]))||
        pose&&!retained&&M.angleError(angle,pose.angles[joint-1])>1e-10){
      results("The selected state is inconsistent. Select a fresh pose or seek a path sample before exporting.","open");return;
    }
    const endpoints=endpointData(trace),source=selectedStart(trace,endpoints);
    const evidence=endpoints?{relation:endpoints.relation,displacement_rad:endpoints.displacement_rad,
      wrapped_endpoint_mismatch_rad:endpoints.wrapped_endpoint_mismatch_rad,winding:endpoints.winding}:null;
    const data={schema:"uru01d.viewer-selection.v1",review_schema:D.schema,
      query_id:record.id,exact_lengths:record.exact_lengths||tokens(record,"lengths"),
      exact_target:importedConstruction(record)?null:record.exact_target||tokens(record,"target"),
      target_semantics:record.target_semantics||{kind:"authored_xyz"},lengths:record.lengths,target:record.target,
      tool:record.tool,images:record.images,selected:{joint,angle,mode:poseMode,frame:sample?browserMotion:null,
        route:sample?routeOf(trace):null,path_id:sample?pathIdentity(trace):null,assembly:activePoseIndex,
        event:sample?selectedEvent:null,wrapped_angles:pose?.angles.map(wrapped)||null,
        lifted_angles:pose?.angles||null,pose,retained,sheet_jump:sheetJump,from_selected_pose:source},
      endpoint:evidence,availability:availabilityFor(joint),proof_scope:image().motion.scope||"Angle selection at one exact input",
      numerical_status:sample?"VERIFIED_SAMPLE":pose?retained?"RETAINED":"VERIFIED_REPRESENTATIVE":"NO_NEW_WITNESS",
      evidence_class:record.preview?"browser-preview":"review-record",path:trace};
    const link=node("a",document.body);link.download=`${prefix}-${record.id}-q${joint}.json`;
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)+"\n"],{type:"application/json"}));
    link.href=url;link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),3000);
  };
  function openComparison(id){
    const next=byId.get(id);if(!next)return;
    joint=2;$("chart").value="pitch";$("observable").value="2";$("property").value="monotone_sweep";
    setInputsFromCase(next,{keepJoint:true});
  }
  for(const [id,label,key] of lead){
    if(!byId.has(id))continue;
    const article=node("article",$("comparison-cards"));article.className="comparison-case";article.id=key+"-card";
    node("h3",article,label);
    const outcome=node("p",article);outcome.className="compare-outcome";
    const canvas=node("canvas",article);canvas.width=390;canvas.height=267;canvas.setAttribute("aria-label",`${id} yaw and pitch feasibility`);
    const bar=node("div",article);bar.className="compare-run";node("i",bar);
    const scale=node("div",article);scale.className="advance-labels";
    for(const value of ["0°","180° · unwrapped advance","360°"])node("span",scale,value);
    const branch=node("p",article);branch.className="compare-branch";
    const button=node("button",article,`Inspect ${id}`);button.type="button";button.id=key;button.onclick=()=>openComparison(id);
    comparison.set(id,{article,canvas,branch,outcome,bar});
  }
  $("compare-form").onsubmit=e=>{e.preventDefault();const t=+$("compare-angle").value*rad;if(Number.isFinite(t))updateComparison(true,t);};
  function jumpSheet(t,expected){
    request(t);
    if(!pose||retained)return;
    const side=relativeSheet(record,pose);
    if(side!==expected){results("The expected sheet was not reconstructed for this request.","open");return;}
    sheetJump={kind:"independent_assembly_selection",sheet:side};
    results(`Independent selection on the ${side} sheet. This change of assembly is discontinuous.`,"accepted");
  }
  $("sheet-positive").onclick=()=>jumpSheet(0,"positive");
  $("sheet-negative").onclick=()=>jumpSheet(pi,"negative");
  const incoming=new URLSearchParams(location.search).get("case");
  if(byId.has(incoming))setInputsFromCase(byId.get(incoming));else if(byId.has("T2"))openComparison("T2");
  else setInputsFromCase(byId.get("W")||rows[0]);
  updateComparison(true,0);
})();
