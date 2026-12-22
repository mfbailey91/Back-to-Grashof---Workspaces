/* Shared offline dashboard for the B/C/D families. The original A controller remains independent. */
(function () {
  "use strict";
  const current=new URLSearchParams(location.search);
  if (current.get("lab")!=="v2") return;
  const family=current.get("family")?.toUpperCase() || "A";
  const header=document.querySelector("header"),nav=document.createElement("nav");
  const names={A:"U–R–U",B:"R–U–U",C:"U–U–R",D:"S–R–R",F:"R–S–R",G:"R–R–S"};
  nav.className="pa-family-nav";
  nav.setAttribute("aria-label","Five-joint architecture");
  for (const [key,name] of Object.entries(names)) {
    const link=document.createElement("a"),url=new URL(location.href);
    url.searchParams.set("family",key);
    link.href=url.href;
    link.textContent=key+" · "+name;
    if (key===(names[family]?family:"A")) link.setAttribute("aria-current","page");
    nav.append(link);
  }
  header.append(nav);
  if (family==="A" || !names[family]) return;

  const S=PointingFamiliesSource,D=PointingFamiliesDraw,A=PointingFamiliesAtlas;
  const Robot=PointingFamiliesRobot,W=PointingFamiliesWorkspace.create(family);
  const Sections=PointingFamiliesSections,spec=S.spec[family],oracle=globalThis["PointingFamilies"+family];
  const traces=[...(globalThis.PointingFamiliesEvidence[family] || []),
    ...(globalThis.PointingFamiliesExtendedEvidence?.[family] || []),
    ...(globalThis.PointingFamiliesAnalyticEvidence?.[family] || [])];
  const examples=PointingFamiliesWorkspace.examples[family];
  const axial=family==="G", extended=family==="F" || axial;
  const galleryAssets=extended?"family_plates_six":"family_plates";
  const companionAssets=extended?"family_captures_six":"family_captures";
  const RAD=Math.PI/180,TAU=2*Math.PI,X=[1,0,0],epsilon=4e-8;
  const docs={
    B:{name:"Offset base with two universals",meaning:"The shoulder traverses a horizontal circle. The workspace depends on radius and height.",
      law:"maxₖ D₋ ≤ b ≤ minₖ D₊",method:"Finite extrema over the exact sphere projection K",
      url:"../../../theory/POINTING_FAMILIES_BD.md"},
    C:{name:"Universal shoulder and elbow with a distal hinge",meaning:"The last two hinges stay parallel and spatially separated. Their common plane constrains pointing.",
      law:"∀ d ∈ S², ∃ u on the upper-arm circle with g(u) = 0",
      method:"Implicit workspace with certified inner and outer bounds",url:"../../../theory/POINTING_FAMILY_C.md"},
    D:{name:"Spherical shoulder with two hinges",meaning:"The shoulder orients the hinge plane freely. The ideal radial set agrees with A at equal lengths.",
      law:"|ρ − c| ≥ |a − b| and ρ + c ≤ a + b",method:"Closed radial intervals",
      url:"../../../theory/POINTING_FAMILIES_BD.md"},
    F:{name:"Offset base with spherical shoulder and terminal hinge",
      meaning:"The ideal direction set agrees with B at equal lengths. The physical spherical shoulder has its own ZYX coordinates.",
      law:"(R−a)²+Z² ≤ b² ≤ (R+a)²+Z²",
      method:"Meridional sphere extrema · same scalar predicate as B",
      url:"../../../theory/POINTING_FAMILY_F.md"},
    G:{name:"Two proximal revolutes and an axial spherical wrist",
      meaning:"The wrist moves on a surface. The physical roll can return on a regular leaf while the pointing direction stays fixed.",
      law:"(R−a)²+Z² = b² or (R+a)²+Z² = b²",
      method:"Exact axial-tool rank obstruction and empty / singleton / surface full set",
      url:"../../../theory/POINTING_FAMILY_G.md"}
  }[family];
  const d0=[.2,.3,Math.sqrt(.87)];
  const comparison=[[1,1,.5],[1.99-56/113,7.5/113,0],[-112/113,15/113,0]];
  const presets={
    B:{full:[[.5,1,.2],[.8,0,0],d0],partial:[[.5,1,.2],[1.4,0,0],[-1,0,0]],
      equal:[[1,1,.3],[.6,0,0],X],empty:[[.5,1,1.6],[1.4,0,0],X]},
    C:{full:[[1,1,.5],[.05,0,0],d0],partial:comparison,
      equal:[[1,1,.25],[.1,0,0],X],empty:[[1,1,2.25],[1,0,0],X]},
    D:{full:[[1,1,.5],[1.2,0,0],d0],partial:[[1,1,.5],[1.7,0,0],[-1,0,0]],comparison,
      matchA:[[1,.8,.3],[1,0,0],d0],
      equal:[[1,1,.3],[.3,0,0],X],empty:[[1.6,.6,.8],[1.5,0,0],X]},
    F:{full:[[.5,1,.2],[.8,0,0],d0],partial:[[.5,1,.2],[1.4,0,0],[-1,0,0]],
      equal:[[1,1,.3],[.6,0,0],X],empty:[[.5,1,1.6],[1.4,0,0],X]},
    G:{regular:[[1,.6,.3],[1.7,.2,.2],[1/3,2/3,2/3]],
      partial:[[1,.6,.3],[1.7,.2,.2],[-1,0,0]],empty:[[1,.6,.3],[3,0,0],X],
      singleton:[[0,1,1],[0,0,0],X],surface:[[1,.6,0],[1.6,0,0],X],
      section:[[1,.6,.6],[1,0,0],[0,0,1]]}
  }[family];
  const [lengths,p,d]=axial?presets.regular:presets.full;
  const state={lengths:[...lengths],p:[...p],d:[...d],lambda:axial?Math.atan2(2,1):0,beta:0,directionMode:"direction",
    trace:null,phase:0,workspace:"section",region:"combined",cutaway:true,wire:false,
    reach:false,full:false,sampled:true,exact:true,measured:true,reference:true,
    targetAngles:{az:0,el:0},directionAz:0,focus:"all",showAxes:false,housingScale:1,plane:{mode:"horizontal",follow:true,height:0,planes:false},
    view:"dashboard",slide:0};
  const cameraModes={iso:[-.93,.49],front:[0,0],side:[-Math.PI/2,0],top:[-.93,Math.PI/2]};
  const camera={yaw:cameraModes.iso[0],pitch:cameraModes.iso[1],zoom:1};
  const motion={mode:"great",progress:0,speed:1,playing:false,frame:0,clock:0,start:null,pose:null};
  const motionHelp={
    great:"Sweep β at fixed link lengths, target, and plane azimuth λ.",
    target:"Sweep virtual-ground radius with the target bearing fixed.",
    targetOrbit:"Move target radius, azimuth, and elevation together. Keep the requested heading fixed.",
    morph:"Vary physical lengths while holding the Cartesian target fixed.",
    story:"Compare the great circle, moving virtual ground, and changing link lengths.",
    joint:"Isolate each physical revolute. The tool point and heading follow source FK."
  };
  const slides=["Physical five-joint arm","Decomposing the five-joint manipulator","Four normalized radii",
    "Square bipyramid and plane section","Recovered pointing workspace","Requested pointing direction","Workspace atlas and examples"];
  const groupInfo=Robot.groups(family);
  const gallery="workspace_atlas/families.html?family="+family;
  const title="Pointing Laboratory · Family "+family;
  document.title=title;
  header.querySelector("h1").textContent=title;
  header.querySelector("p").textContent=docs.name+" · "+names[family];
  document.querySelector(".original-lab").textContent="Open the original Family A lab";
  const app=document.querySelector(".app");
  app.hidden=true;
  const dashboard=document.createElement("div");
  dashboard.className="app pa-family-app";

  dashboard.innerHTML=PointingFamiliesPanels({family,names,spec,groupInfo,traces,examples,gallery,docs,
    extended,axial,galleryAssets,companionAssets});

  app.after(dashboard);
  const $=id=>document.getElementById("pa-"+id);
  const all=selector=>[...dashboard.querySelectorAll(selector)];
  const fmt=x=>Number(x).toFixed(3);
  const fmtAngle=x=>Number(x/RAD).toFixed(1)+"°";
  const vec=x=>x.map(fmt).join(", ");
  const classNames={FULL:"Full pointing",PARTIAL:"Partial pointing",NONE:"Unreachable",
    UNKNOWN:"Unresolved all-direction coverage"};
  const cache={};
  let renderedPose=null,info=null,renderFrame=0,samplePending=null;

  function fields(id,entries) {
    const list=$(id),fragment=document.createDocumentFragment();
    for (const [term,value] of entries) {
      const cell=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");
      dt.textContent=term; dd.textContent=value; dd.title=value;
      cell.append(dt,dd); fragment.append(cell);
    }
    list.replaceChildren(fragment);
  }

  const spherical=v=>{
    const r=Math.hypot(v[0],v[1]);
    return {rho:S.norm(v),az:r?Math.atan2(v[1],v[0]):0,el:Math.atan2(v[2],r)};
  };

  function setSlider(id,value,label) {
    $(id).value=String(value);
    $(id+"-out").value=label;
  }

  function syncInputs({numbers=true}={}) {
    if (numbers) {
      for (const el of all("[data-length]")) el.value=String(state.lengths[el.dataset.length]);
      for (const el of all("[data-target]")) el.value=String(state.p[el.dataset.target]);
    }
    const p=spherical(state.p),d=spherical(state.d);
    if (p.rho) state.targetAngles={az:p.az,el:p.el};
    else Object.assign(p,state.targetAngles);
    if (Math.hypot(...state.d.slice(0,2))>1e-12) state.directionAz=d.az;
    else d.az=state.directionAz;
    for (const [i,key] of ["length-a","length-b","length-c"].entries()) {
      $(key).max=String(Math.max(3,Math.ceil(state.lengths[i])));
      setSlider(key,state.lengths[i],fmt(state.lengths[i]));
    }
    $("rho").max=String(Math.max(3.5,Math.ceil(p.rho)));
    setSlider("rho",p.rho,fmt(p.rho));
    setSlider("target-az",p.az/RAD,fmtAngle(p.az));
    setSlider("target-el",p.el/RAD,fmtAngle(p.el));
    setSlider("az",d.az/RAD,fmtAngle(d.az));
    setSlider("theta",(Math.PI/2-d.el)/RAD,fmtAngle(Math.PI/2-d.el));
    setSlider("lambda",Sections.angle(state.lambda)/RAD,fmtAngle(Sections.angle(state.lambda)));
    setSlider("beta",state.beta/RAD,fmtAngle(state.beta));
    setSlider("progress",Math.round(motion.progress*1000),Math.round(motion.progress*100)+"%");
    setSlider("phase",state.phase,state.trace?String(state.phase+1)+" / "+state.trace.samples.length:"—");
    $("direction-mode").value=state.directionMode;
    $("trace").value=state.trace?String(traces.indexOf(state.trace)):"";
    $("phase").max=String(state.trace?state.trace.samples.length-1:1);
    $("phase").value=String(state.phase);
    $("phase").disabled=!state.trace;
    $("play").disabled=!state.trace;
    $("animation").disabled=Boolean(state.trace);
    $("lambda").disabled=$("align-plane").disabled=Boolean(state.trace);
    $("beta").disabled=state.directionMode!=="sweep";
    $("theta").disabled=$("az").disabled=state.directionMode!=="direction";
    $("example").value=examples.find(ex=>ex.lengths.every((x,i)=>x===state.lengths[i]))?.id || "";
    $("sweep-note").textContent=state.trace?"β follows the saved component and chart." :
      state.directionMode==="sweep"?"β drives the requested direction along the selected plane.":
      "λ selects the plane independently of the requested heading.";
  }

  function stop() {
    motion.playing=false;
    if (motion.frame) cancelAnimationFrame(motion.frame);
    motion.frame=0; motion.clock=0;
    $("play").textContent="Play"; $("anim-play").textContent="Play";
  }

  function requestRender() {
    if (!renderFrame) renderFrame=requestAnimationFrame(()=>{renderFrame=0; render();});
  }

  function staticEdit() {
    stop();
    motion.start=null; motion.pose=null; motion.progress=0;
    if (state.trace) state.directionMode="direction";
    state.trace=null; state.phase=0;
    $("mesh-status").value="";
  }

  function selectPreset(key) {
    staticEdit();
    const [a,b,c]=presets[key];
    state.lengths=[...a]; state.p=[...b]; state.d=[...c]; state.directionMode="direction";
    if (axial) state.lambda=(key==="regular" || key==="partial")?Math.atan2(2,1):0;
    syncInputs(); requestRender();
  }

  function validated(q,direction,kind,target=state.p) {
    if (!q || q.length!==5 || !q.every(Number.isFinite)) return null;
    const pose=S.fk(family,state.lengths,q);
    const positionError=S.norm(S.sub(pose.position,target));
    const directionError=direction?S.norm(S.sub(pose.direction,direction)):0;
    const scale=Math.max(...state.lengths,S.norm(target));
    if (positionError>epsilon*scale || directionError>epsilon) return null;
    return {...pose,q,positionError,directionError,kind,referenceTarget:target};
  }

  function missingHeading(classification) {
    if (classification.kind==="FULL") return null;
    const missing=oracle.missingHeading?.(state.lengths,state.p);
    if (missing && oracle.direction(state.lengths,state.p,missing).feasible===false) return missing;
    if (classification.kind!=="PARTIAL") return null;
    const {az,rho}=spherical(state.p);
    const radial=rho?S.unit(state.p):X;
    const fixedC=[-.8*Math.cos(az)-.6*Math.sin(az),-.8*Math.sin(az)+.6*Math.cos(az),0];
    return [presets.partial[2],fixedC,S.scale(radial,-1),radial,[0,0,1],[0,0,-1],[0,1,0]]
      .find(d=>oracle.direction(state.lengths,state.p,d).feasible===false) || null;
  }

  function nearTarget() {
    const [a,b,c]=state.lengths,{rho,az}=spherical(state.p);
    if (family!=="B" && family!=="F") {
      const max=a+b+c,min=Math.max(0,2*Math.max(a,b,c)-max);
      return S.scale(rho?S.unit(state.p):X,Math.min(max,Math.max(min,rho)));
    }
    const reach=b+c,inner=Math.abs(b-c),shoulder=[a*Math.cos(az),a*Math.sin(az),0];
    const near=S.sub(state.p,shoulder),far=S.add(state.p,shoulder);
    if (S.norm(near)>reach && S.norm(near)>0) return S.add(shoulder,S.scale(S.unit(near),reach));
    if (S.norm(far)<inner) {
      return S.sub(S.scale(S.norm(far)?S.unit(far):X,inner),shoulder);
    }
    return state.p;
  }

  function candidateDirections(target) {
    const rho=S.norm(target),radial=rho?S.unit(target):X;
    const options=[state.d,radial,S.scale(radial,-1),[0,0,1],X,[0,1,0]];
    const native=oracle.witness?.(state.lengths,target);
    if (native) options.push(native.d);
    const [a,b,c]=state.lengths;
    if (family==="C" && c>0 && rho>0) {
      const min=Math.max(Math.abs(a-b),Math.abs(rho-c)),max=Math.min(a+b,rho+c);
      if (min<=max+epsilon*Math.max(...state.lengths)) {
        const wrist=(min+max)/2,cos=Math.min(1,Math.max(-1,(rho*rho+c*c-wrist*wrist)/(2*rho*c)));
        const v=S.sub([0,0,1],S.scale(radial,radial[2]));
        const side=S.norm(v)>1e-10?S.unit(v):X;
        options.push(S.add(S.scale(radial,cos),S.scale(side,Math.sqrt(1-cos*cos))));
      }
    }
    for (let i=0;i<48;i++) {
      const z=1-2*(i+.5)/48,phi=i*Math.PI*(3-Math.sqrt(5)),r=Math.sqrt(1-z*z);
      options.push([r*Math.cos(phi),r*Math.sin(phi),z]);
    }
    return options.sort((u,v)=>S.dot(state.d,v)-S.dot(state.d,u));
  }

  function referencePose(classification) {
    if (!state.reference || (axial && classification.kind==="NONE")) return null;
    const kind=classification.kind==="NONE"?"target-reference":"heading-reference";
    const target=kind==="target-reference"?nearTarget():state.p;
    for (const d of candidateDirections(target)) {
      const result=oracle.direction(state.lengths,target,d);
      if (result.feasible!==true) continue;
      const pose=validated(result.q,d,kind,target);
      if (pose) return pose;
    }
    return null;
  }

  function getPose(classification) {
    const key=[...state.lengths,...state.p,...state.d,state.reference,motion.pose?.activeJoint||""].join(",");
    if (cache.poseKey===key && !motion.pose) return cache.pose;
    const result=oracle.direction(state.lengths,state.p,state.d);
    const demo=motion.pose && validated(motion.pose.q,state.d,"demo");
    const direct=result.feasible===true?validated(result.q,state.d,"requested"):null;
    const picked=demo || direct || referencePose(classification);
    cache.poseKey=key;
    cache.pose={requested:demo?{...result,feasible:true}:result,picked};
    return cache.pose;
  }

  function chooseTrace(index) {
    staticEdit();
    const trace=traces[index];
    if (!trace?.samples.length) {state.directionMode="direction"; syncInputs(); requestRender(); return;}
    state.trace=trace; state.directionMode="replay";
    state.lengths=[...trace.lengths]; state.p=[...trace.target]; state.lambda=trace.lambda;
    tracePhase(0); syncInputs(); requestRender();
  }

  function tracePhase(index) {
    state.phase=Math.min(state.trace.samples.length-1,Math.max(0,index));
    state.beta=Sections.angle(state.trace.samples[state.phase].beta);
    state.d=D.meridian(state.lambda,state.beta);
    motion.progress=state.phase/(state.trace.samples.length-1);
  }

  function enterSweep() {
    if (state.directionMode!=="sweep") {
      const r=spherical(state.d);
      state.lambda=r.az; state.beta=Math.PI/2-r.el;
      state.directionMode="sweep";
    }
  }

  function setCamera(which) {
    [camera.yaw,camera.pitch]=cameraModes[which];
    camera.zoom=1;
    for (const button of all("[data-pa-camera]")) {
      button.setAttribute("aria-pressed",String(button.dataset.paCamera===which));
    }
    requestRender();
  }

  function orbit(canvas) {
    let drag=null;
    const allowed=()=>canvas.id!=="pa-world" || state.workspace!=="section";
    function changed() {
      for (const button of all("[data-pa-camera]")) button.setAttribute("aria-pressed","false");
      requestRender();
    }
    canvas.tabIndex=0;
    canvas.addEventListener("pointerdown",e=>{
      if (!allowed()) return;
      drag=[e.clientX,e.clientY]; canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener("pointermove",e=>{
      if (!drag) return;
      camera.yaw-=(e.clientX-drag[0])*.012;
      camera.pitch=Math.min(Math.PI/2,Math.max(-Math.PI/2,camera.pitch+(e.clientY-drag[1])*.012));
      drag=[e.clientX,e.clientY]; changed();
    });
    for (const event of ["pointerup","pointercancel","lostpointercapture"]) {
      canvas.addEventListener(event,()=>{drag=null;});
    }
    canvas.addEventListener("wheel",e=>{
      if (!allowed()) return;
      camera.zoom=Math.min(2.4,Math.max(.5,camera.zoom*(e.deltaY>0?.91:1.1)));
      e.preventDefault(); changed();
    },{passive:false});
    canvas.addEventListener("keydown",e=>{
      const steps={ArrowLeft:[-.12,0],ArrowRight:[.12,0],ArrowUp:[0,.12],ArrowDown:[0,-.12]};
      if (!allowed() || !steps[e.key]) return;
      const [dx,dy]=steps[e.key];camera.yaw+=dx;
      camera.pitch=Math.min(Math.PI/2,Math.max(-Math.PI/2,camera.pitch+dy));
      e.preventDefault(); e.stopPropagation(); changed();
    });
  }

  function setView(view,slide=state.slide) {
    state.view=view;
    state.slide=(slide+slides.length)%slides.length;
    const active=view==="slides";
    dashboard.classList.toggle("pa-slides",active);
    $("slides").setAttribute("aria-pressed",String(active));
    $("dashboard").setAttribute("aria-pressed",String(!active));
    $("slide-nav").hidden=!active;
    $("slide-title").textContent=(state.slide+1)+" · "+slides[state.slide];
    $("slide-number").value=(state.slide+1)+" / "+slides.length;
    for (const pane of all("[data-pa-slide]")) pane.hidden=active && Number(pane.dataset.paSlide)!==state.slide;
    $("evidence-panel").hidden=active;
    requestRender();
  }

  function capture() {
    const id=["arm","decomp-groups","radii","atlas","world","sphere"][state.view==="slides"?state.slide:0];
    if (!id) {window.print(); return;}
    const a=document.createElement("a");
    a.href=$(id).toDataURL("image/png");
    a.download="pointing-"+family.toLowerCase()+"-"+id+".png";
    a.click();
  }

  function motionStart() {
    return {lengths:[...state.lengths],p:[...state.p],d:[...state.d],lambda:state.lambda,
      beta:state.beta,directionMode:state.directionMode};
  }

  function motionAt(progress) {
    motion.progress=Math.max(0,Math.min(1,progress));
    if (state.trace) {
      tracePhase(Math.round(motion.progress*(state.trace.samples.length-1)));
      syncInputs(); requestRender(); return;
    }
    const s=motion.start ||= motionStart();
    state.lengths=[...s.lengths]; state.p=[...s.p]; state.d=[...s.d];
    state.lambda=s.lambda; state.beta=s.beta; state.directionMode=s.directionMode; motion.pose=null;
    let mode=motion.mode,t=motion.progress;
    if (mode==="story") {
      const part=Math.min(2,Math.floor(t*3));
      mode=["great","target","morph"][part];
      t=3*t-part;
    }
    if (mode==="great") {
      state.directionMode="sweep"; state.beta=TAU*t; state.d=D.meridian(state.lambda,state.beta);
    } else if (mode==="joint") {
      motion.pose=Robot.demo(family,state.lengths,t);
      state.p=motion.pose.position; state.d=motion.pose.direction; state.directionMode="direction";
    } else if (t>0 && t<1) {
      const excursion=(1-Math.cos(TAU*t))/2,p=spherical(s.p);
      if (mode==="morph") {
        state.lengths=s.lengths.map((l,i)=>l*(1+.21*excursion*Math.cos(2.1*i+TAU*t)));
      } else {
        const outer=s.lengths.reduce((a,b)=>a+b,0)+.25;
        const nextRadius=p.rho+((p.rho<outer*.6?outer:.2*outer)-p.rho)*excursion;
        const az=p.az+(mode==="targetOrbit"?TAU*t:0);
        const el=mode==="targetOrbit"?p.el+((p.el>=0?-.49:.49)-p.el)*excursion:p.el;
        state.p=S.scale(D.direction(az,el),nextRadius);
      }
    }
    syncInputs(); requestRender();
  }

  function resetMotion() {
    stop();
    if (state.trace) {motionAt(0);return;}
    if (motion.start) {
      const {lengths,p,d,lambda,beta,directionMode}=motion.start;
      Object.assign(state,{lengths:[...lengths],p:[...p],d:[...d],lambda,beta,directionMode});
    }
    motion.progress=0; motion.pose=null;
    syncInputs(); requestRender();
  }

  function tick(timestamp) {
    if (!motion.playing) return;
    if (!motion.clock) motion.clock=timestamp;
    if (timestamp-motion.clock>=32) {
      const step=Math.min(.15,(timestamp-motion.clock)/1000)*motion.speed/(state.trace?7:12);
      motion.clock=timestamp;
      const next=motion.progress+step;
      if (state.trace && next>=1) {motionAt(1);stop();return;}
      motionAt(next>1?next%1:next);
    }
    motion.frame=requestAnimationFrame(tick);
  }

  function play() {
    if (motion.playing) {stop();return;}
    if (!state.trace && !motion.start) {
      if (motion.mode==="great") {enterSweep();motion.progress=state.beta/TAU;}
      motion.start=motionStart();
    }
    if (motion.progress>=1) motionAt(0);
    motion.playing=true;
    $("anim-play").textContent="Pause"; $("play").textContent="Pause";
    motion.frame=requestAnimationFrame(tick);
  }

  function selectedBeta() {
    if (state.directionMode==="sweep" || state.trace) return state.beta;
    const normal=[-Math.sin(state.lambda),Math.cos(state.lambda),0];
    if (Math.abs(S.dot(state.d,normal))>1e-9) return null;
    const along=[Math.cos(state.lambda),Math.sin(state.lambda),0];
    return Sections.angle(Math.atan2(S.dot(state.d,along),state.d[2]));
  }

  function renderRobot(q,shown,child,sample) {
    const visible=id=>$(id).offsetParent!==null;
    const trace=child?{...sample,lambda:q.trace.lambda,status:q.trace.status}:null;
    const base={focus:q.focus,showAxes:q.showAxes,housingScale:q.housingScale,trace};
    if (visible("arm")) {
      const background=W.overlay(q.lengths,{reachable:q.reach,full_pointing:q.full,cutaway:true});
      const overlay=background?(g,project,toward)=>background(g,project,toward,camera.yaw):null;
      Robot.draw($("arm"),q,camera,shown,{...base,background:overlay});
      Robot.draw($("arm-skeleton"),q,camera,shown,{...base,stage:"axes",background:overlay});
    }
    if (!visible("decomp-axes")) return;
    for (const stage of ["axes","groups","closure","slice"]) {
      Robot.draw($("decomp-"+stage),q,camera,shown,{stage,compact:true,showAxes:q.showAxes,trace});
    }
    const observed=child || shown;
    Robot.draw($("child"),q,camera,observed,{stage:child?"slice":"closure",trace,showAxes:q.showAxes});
  }

  function renderAtlas(q,model,descriptor) {
    if ($("radii").offsetParent!==null) A.radii($("radii"),model);
    if ($("atlas").offsetParent!==null) {
      A.solid($("atlas"),model,camera);
      A.section($("atlas-section"),model);
    }
    const legend=$("atlas-legend"),k=model.exact?"radial":"meridional";
    if (legend.dataset.kind!==k) {
      legend.dataset.kind=k;
      legend.replaceChildren(...A.legend(model).map(({label,color})=>{
        const row=document.createElement("span"),b=document.createElement("b");
        b.className="pa-swatch";b.style.background=color;row.append(b,label);return row;
      }));
    }
    const height=model.plane.height;
    $("follow-field").hidden=height===null;
    $("slice-height").parentElement.hidden=height===null;
    $("slice-height").disabled=state.plane.follow || height===null;
    if (height!==null) setSlider("slice-height",height,fmt(height));
    $("slice-read").textContent=A.readout(model);
    $("atlas-note").textContent=axial?
      "The active inclination fixes this slice. Exceptional full-pointing strata are drawn as a point and limit curves.":
      family==="D"?
      "Exact radial behavior on the geometric length envelope. Gold marks the selected section and the fixed-arm trajectory.":
      "Geometric four-length envelope with family-specific behavior at the active target inclination. The face-on cut samples the corresponding predicate.";
    fields("radii-read",[
      ["Ordered (a, b, c, ρ) / s","("+vec(model.normalized)+")"],
      ["Normalization s",fmt(descriptor.size)+" · a + b + c + ρ"],
      ["Target coordinates","ρ "+fmt(descriptor.rho)+" · r "+fmt(descriptor.r)+" · z "+fmt(descriptor.z)],
      ["Family descriptor","("+vec(descriptor.values)+")"]
    ]);
    fields("param-read",[
      ["Contrasts A, B, C","("+vec(model.point)+")"],
      ["Geometric length envelope",model.assemblyBoundary?"Equality":model.assembly?"Inside":"Outside"],
      ["Conventional Grashof test",String(model.grashof)],
      ["Direct pointing predicate",docs.law]
    ]);
  }

  function renderWorkspace(q,classification) {
    const route=q.workspace==="3d"?"analytical":q.workspace;
    $("world").classList.toggle("pa-orbit",route!=="section");
    if ($("world").offsetParent!==null) {
      W.draw($("world"),q,camera,{route,mode:q.region,cutaway:q.cutaway,wire:q.wire,
        targetKind:classification.kind});
    }
    $("work-read").textContent=W.readout(q.lengths,route);
    $("work-note").textContent="The family predicate pulls back into physical position space. The marker shows the requested target.";
    $("work-legend").dataset.view=q.workspace;
    $("reach-key").textContent=route==="section"?"Reachable / partial":"Reachable envelope";
    $("cutaway").disabled=$("wire").disabled=route==="section";
    $("generate-mesh").hidden=route!=="sampled";
    $("generate-mesh").disabled=Boolean(samplePending);
    $("download-mesh").disabled=route==="sampled" && !W.ready(q.lengths);
    $("download-mesh").textContent=route==="sampled"?"Export sampled OBJ":"Export analytical OBJ";
  }

  function getSection(q,classification) {
    const key=[...q.lengths,...q.p,q.lambda].join(",");
    if (cache.sectionKey!==key) {
      cache.sectionKey=key;
      cache.section=Sections.section(q,oracle,classification.kind);
    }
    return cache.section;
  }

  function renderPointing(q,classification,section,shown,request,missing,child) {
    const beta=selectedBeta(), samples=q.measured && q.trace && !q.trace.analytic?q.trace.samples:[];
    const analyticSamples=q.trace?.analytic?q.trace.samples:[];
    const shownSet=q.sampled?section:{...section,samples:[]};
    if ($("sphere").offsetParent!==null) {
      const proof=axial?classification.kind==="FULL" && q.exact:
        q.exact && ["FULL","NONE"].includes(classification.kind)?classification.kind==="FULL":undefined;
      const quick=motion.playing && proof===undefined;
      const key=[...q.lengths,...q.p,proof,quick].join(",");
      if (cache.globeKey!==key) {
        cache.globeKey=key;
        cache.globe=D.sphereSamples(q,oracle,proof,quick);
        cache.locus=axial && classification.kind==="PARTIAL"?oracle.locus(q.lengths,q.p):null;
      }
      const shownDirection=shown?.kind==="heading-reference"?shown.direction:null;
      D.sphere($("sphere"),camera,cache.globe,q,classification.kind,q.exact,axial || q.sampled,
        samples.map(p=>D.meridian(q.lambda,p.beta)),shownDirection,missing,shownSet,
        axial && q.sampled?cache.locus:null);
      D.circle($("circle"),q,shownSet,samples,beta);
      D.intervalStrip($("interval-strip"),shownSet,beta,samples);
    }
    $("heading-query").textContent="(a, b, c) = ("+vec(q.lengths)+") · P = ("+vec(q.p)+
      ") · ρ = "+fmt(S.norm(q.p));
    const caps=s=>s[0].toUpperCase()+s.slice(1);
    $("circle-class").textContent=section.singletons.length && !section.measure?
      (axial?"Partial · isolated directions":"Partial · contact only"):
      caps(section.status);
    $("circle-measure").textContent=(section.continuous?fmtAngle(section.measure):
      fmtAngle(section.measure)+" to "+fmtAngle(section.upperMeasure))+" of 360° · "+section.method;
    $("sphere-class").textContent=classNames[classification.kind];
    const measuredRounding=axial && child && !q.trace.analytic && request.feasible!==true;
    $("request-class").textContent=measuredRounding?
      "Verified measured pose; rounded heading falls outside the tighter direct equality test":
      request.feasible===true?"Requested heading is feasible":
      request.feasible===false?"Requested heading is infeasible":"Requested heading is unresolved";
    const arc=([lo,hi])=>"["+fmtAngle(lo)+", "+fmtAngle(hi)+"]";
    const display=(rows,limit=6)=>rows.slice(0,limit).join(" ∪ ")+(rows.length>limit?" · +"+(rows.length-limit)+" more":"");
    const feasible=[...section.intervals.map(arc),...section.singletons.map(t=>"{"+fmtAngle(t)+"}")];
    $("circle-intervals").textContent=(section.continuous?"Feasible set ":"Established arcs ")+
      (display(feasible) || "∅")+(section.unresolved.length?" · Unresolved "+display(section.unresolved.map(arc)):"")+
      (section.constantContact?" · equality throughout":"");
    const motionScope=analyticSamples.length?
      "Analytical roll playback keeps the heading fixed. ":child?"Purple marks the measured component. ":"";
    const scope=axial?
      "The partial direction locus has zero solid angle. The displayed curves are resolution-qualified; the selected section has its own algebraic roots.":
      "A blocked or feasible sample refers to its selected direction. Arc colors and extent use the section method shown above.";
    const rollComparison=axial && child && section.singletons.length>1 ?
      " This roll component covers one of the "+section.singletons.length+" isolated section directions." : "";
    $("heading-read").textContent=motionScope+scope+rollComparison+
      (beta===null?" The request lies off the selected plane.":"");
  }

  function render() {
    const q={family,...state}, geometry=[...q.lengths,...q.p].join(",");
    if (cache.targetKey!==geometry) {
      cache.targetKey=geometry;
      cache.classification=oracle.classify(q.lengths,q.p);
    }
    const classification=cache.classification,descriptor=S.query(family,q.lengths,q.p);
    const {requested,picked}=getPose(classification);
    const sample=q.trace?.samples[q.phase];
    const child=sample?validated(sample.q,D.meridian(q.trace.lambda,sample.beta),
      q.trace.analytic?"analytic-roll":"leaf"):null;
    const shown=child || picked;
    const missing=requested.feasible===false && !(axial && child)?q.d:missingHeading(classification);
    const section=getSection(q,classification),model=A.build(q,oracle,q.plane);
    renderedPose=shown;
    const wrist=S.norm(S.sub(q.p,S.scale(q.d,q.lengths[2])));
    const [a,b]=q.lengths;
    const cContact=family==="C" && [Math.abs(a-b),a+b].some(bound=>
      Math.abs(wrist-bound)<=2e-12*Math.max(...q.lengths,S.norm(q.p)));
    const contact=Boolean(requested.contact || classification.contact || cContact);
    const component=q.trace?.component_return_status || "UNMEASURED";
    info={classification,requested,descriptor,child,section,
      atlas:{point:model.point,normalized:model.normalized,assembly:model.assembly,
        plane:model.plane,exact:model.exact,inclination:model.inclination},
      pointing_exact_class:classification.kind,evidence_method:classification.method,
      singular_contact:contact,strict_margin:family==="C" || axial?null:classification.margin,
      workspace_dimension:classification.workspaceDimension ?? null,
      workspace_kind:classification.workspaceKind ?? null,
      source_ranks:q.trace?.source_ranks || (requested.positionRank==null?null:{
        position_rank:requested.positionRank,task_rank:requested.taskRank}),
      selected_motion:q.trace?.analytic?"ANALYTICAL":q.trace?"MEASURED":"CURRENT_QUERY",
      component_return_status:component,
      designated_axis_coverage:q.trace?.designated_axis_coverage || "UNMEASURED",
      leaf_family_coverage:"EXACT_SET_RELATION_ONLY",
      reconstruction_status:q.trace?.reconstruction_status || "UNMEASURED_COLLECTIVE_SECTION_IMAGE"};
    $("status").dataset.kind=classification.kind;
    $("status").textContent=classNames[classification.kind]+" · "+classification.method.replaceAll("_"," ").toLowerCase();
    $("missing").disabled=!missing;
    $("missing").onclick=()=>{
      if (!missing) return;
      staticEdit(); state.directionMode="direction"; state.d=[...missing];
      syncInputs(); requestRender();
    };
    const compare=new URL(location.href), matched=new URL(location.href);
    compare.searchParams.set("family",family==="B"?"C":"B");
    matched.searchParams.set("family","F");
    const galleryURL=new URL(gallery,location.href);
    for (const [key,value] of [["lengths",q.lengths],["target",q.p],["direction",q.d]]) {
      compare.searchParams.set(key,value.join(","));
      matched.searchParams.set(key,value.join(","));
      galleryURL.searchParams.set(key,value.join(","));
    }
    $("compare").href=compare.href; $("gallery").href=galleryURL.href;
    if ($("matched-f")) $("matched-f").href=matched.href;

    renderRobot(q,shown,child,sample);
    renderAtlas(q,model,descriptor);
    renderWorkspace(q,classification);
    renderPointing(q,classification,section,shown,requested,missing,child);

    const poseLabels={leaf:"Verified saved child state","analytic-roll":"Verified analytical wrist roll",demo:"Source FK · "+motion.pose?.activeJoint,
      requested:"Verified requested pose","heading-reference":"Sampled feasible heading at requested P",
      "target-reference":"Verified pose at a nearby reachable target"};
    fields("arm-read",[
      ["Requested P","("+vec(q.p)+")"],
      ["Displayed pose",shown?poseLabels[shown.kind]:"No verified assembly shown"],
      ["Displayed P",shown?"("+vec(shown.position)+")":"—"],
      ["FK Δp · Δd",shown?shown.positionError.toExponential(1)+" · "+shown.directionError.toExponential(1):"—"]
    ]);
    $("child-note").textContent=child?
      spec.child+(q.trace.analytic?" analytical roll · virtual U at P":" measured frozen leaf · virtual U at P"):
      axial && requested.positionRank<3?"Rank-deficient position fiber · virtual S at P":
      shown && shown.kind!=="target-reference"?spec.parent+" parent · virtual S at a verified fixed tool point":
      spec.parent+" parent · no verified assembly at the requested point";
    fields("child-read",[
      ["Parent and child",spec.parent+" → "+spec.child],
      ["Component",q.trace?.status || "No measured component selected"],
      ["Virtual ground",fmt(descriptor.rho)+" length units"],
      ["Frozen section λ",fmtAngle(q.lambda)],
      ["Saved pose",child?"β "+fmtAngle(sample.beta)+" · α "+fmtAngle(sample.alpha):"—"],
      ["Closure residual · σₘᵢₙ",child?sample.residual.toExponential(1)+" · "+sample.sigma.toExponential(2):"—"],
      ["Observed span",q.trace?(axial?q.trace.section.observed_angle_span_rad.toExponential(2)+" rad":
        fmtAngle(q.trace.section.observed_angle_span_rad)):"—"],
      ["Return and winding",q.trace?.return_residual==null?"No localized return":
        q.trace.return_residual.toExponential(1)+" · β "+q.trace.winding_beta],
      ...(axial?[["Virtual α winding",String(q.trace?.winding_alpha ?? "—")],
        ["Position / pointing task ranks",q.trace?.source_ranks?
          q.trace.source_ranks.position_rank+" / "+q.trace.source_ranks.task_rank:
          requested.positionRank==null?"No lift":requested.positionRank+" / "+requested.taskRank]]:[])
    ]);
    fields("evidence-read",[
      ["Direct classification",classification.kind+" · "+classification.method],
      ["Constraint contact",contact?"Within predicate tolerance":"No contact reported"],
      ["Constructive singularity",requested.singular?"Present or chart nonunique":"None reported by this solve"],
      ["Predicate margin",typeof classification.margin==="number"?classification.margin.toExponential(3):"Bound or implicit condition"],
      ["Axis signature",spec.axes.toUpperCase()+" · slots "+spec.slots.join(",")],
      ["Designated observable","β determines d on the fixed-λ circle"],
      ["Component identity",q.trace?.component || "Select retained evidence"],
      ["Trace identity",q.trace?.geometry_sha256 || "Select retained evidence"],
      [q.trace?.analytic?"Analytical β coverage":"Measured β coverage",q.trace?.designated_axis_coverage || "UNMEASURED"],
      ["Measured family coverage",info.reconstruction_status],
      ["Parent output equivalence","Exact frozen-leaf union across all assemblies"],
      ["Workspace method",docs.method]
    ]);
    $("animation-note").textContent=state.trace?.analytic?
      "Analytical internal roll at fixed P, λ and β. The virtual α compensates.":
      state.trace?"Playback uses the recorded ray. Geometry, P and λ stay fixed.":motionHelp[motion.mode];
  }

  function arrayInput(selector,key) {
    for (const el of all(selector)) {
      const i=Number(el.dataset[key==="lengths"?"length":"target"]);
      el.addEventListener("input",()=>{
        if (!el.checkValidity() || !Number.isFinite(el.valueAsNumber)) return;
        staticEdit(); state[key][i]=el.valueAsNumber; syncInputs({numbers:false}); requestRender();
      });
      el.addEventListener("change",()=>syncInputs());
    }
  }
  arrayInput("[data-length]","lengths");
  arrayInput("[data-target]","p");
  for (const [i,id] of ["length-a","length-b","length-c"].entries()) $(id).oninput=()=>{
    staticEdit();state.lengths[i]=$(id).valueAsNumber;syncInputs();requestRender();
  };
  for (const id of ["rho","target-az","target-el"]) $(id).oninput=()=>{
    staticEdit();
    const az=$("target-az").valueAsNumber*RAD,el=$("target-el").valueAsNumber*RAD;
    state.targetAngles={az,el};
    state.p=S.scale(D.direction(az,el),$("rho").valueAsNumber);
    syncInputs();requestRender();
  };
  for (const id of ["az","theta"]) $(id).oninput=()=>{
    staticEdit(); state.directionMode="direction";
    state.directionAz=$("az").valueAsNumber*RAD;
    state.d=D.direction(state.directionAz,Math.PI/2-$("theta").valueAsNumber*RAD);
    syncInputs(); requestRender();
  };
  $("direction-mode").onchange=()=>{
    const mode=$("direction-mode").value;
    if (mode==="replay") {chooseTrace(0);return;}
    staticEdit();
    if (mode==="sweep") enterSweep(); else state.directionMode="direction";
    syncInputs(); requestRender();
  };
  for (const id of ["lambda","beta"]) $(id).oninput=()=>{
    staticEdit(); state[id]=$(id).valueAsNumber*RAD;
    if (state.directionMode==="sweep") state.d=D.meridian(state.lambda,state.beta);
    syncInputs(); requestRender();
  };
  $("align-plane").onclick=()=>{
    staticEdit(); state.lambda=spherical(state.p).az;
    if (state.directionMode==="sweep") state.d=D.meridian(state.lambda,state.beta);
    syncInputs(); requestRender();
  };
  $("circle").onclick=e=>{
    const box=$("circle").getBoundingClientRect();
    staticEdit(); state.directionMode="sweep";
    state.beta=Sections.angle(Math.atan2((e.clientX-box.left)*620/box.width-310,
      384*.46-(e.clientY-box.top)*384/box.height));
    state.d=D.meridian(state.lambda,state.beta);syncInputs();requestRender();
  };
  $("interval-strip").onclick=e=>{
    const strip=$("interval-strip"),box=strip.getBoundingClientRect(),x=(e.clientX-box.left)*strip.width/box.width;
    staticEdit(); state.directionMode="sweep";
    state.beta=Math.max(0,Math.min(TAU,(x-30)/(strip.width-60)*TAU));
    state.d=D.meridian(state.lambda,state.beta);syncInputs();requestRender();
  };
  for (const b of all("[data-family-preset]")) b.onclick=()=>selectPreset(b.dataset.familyPreset);
  for (const b of all("[data-pa-camera]")) b.onclick=()=>setCamera(b.dataset.paCamera);
  for (const id of ["arm","arm-skeleton","decomp-axes","decomp-groups","decomp-closure","decomp-slice","child","atlas","world","sphere"]) orbit($(id));
  $("example").onchange=()=>{
    const example=examples.find(x=>x.id===$("example").value);
    if (!example) return;
    staticEdit();state.lengths=[...example.lengths];syncInputs();requestRender();
  };
  $("focus").onchange=()=>{state.focus=$("focus").value;requestRender();};
  $("axes").onchange=()=>{state.showAxes=$("axes").checked;requestRender();};
  $("housing").onchange=()=>{state.housingScale=$("housing").valueAsNumber || Number($("housing").value);requestRender();};
  for (const flag of ["reach","full","reference","exact","sampled","measured","cutaway","wire"]) {
    $(flag).onchange=()=>{state[flag]=$(flag).checked;requestRender();};
  }
  $("work-view").onchange=()=>{
    state.workspace=$("work-view").value;$("mesh-status").value="";requestRender();
  };
  $("work-region").onchange=()=>{state.region=$("work-region").value;requestRender();};
  $("generate-mesh").onclick=()=>{
    stop();
    if (samplePending) return;
    samplePending=[...state.lengths];
    $("mesh-status").value="Building the Cartesian sampled mesh…";
    $("generate-mesh").disabled=true;
    setTimeout(()=>{
      try {
        W.generate(samplePending);
        $("mesh-status").value="Sampled mesh built · "+vec(samplePending);
      } catch (error) {
        $("mesh-status").value="Mesh generation failed: "+error.message;
      } finally {
        samplePending=null;requestRender();
      }
    },25);
  };
  const exportRoute=()=>state.workspace==="sampled"?"sampled":"analytical";
  $("download-mesh").onclick=()=>W.download(state.lengths,exportRoute(),state.region);
  $("download-materials").onclick=()=>PointingFamiliesWorkspace.save(
    "pointing-family-workspace.mtl",PointingFamiliesWorkspace.material());
  $("download-metadata").onclick=()=>PointingFamiliesWorkspace.save(
    "pointing-"+family.toLowerCase()+"-workspace.json",
    JSON.stringify(W.manifest(state.lengths,exportRoute()),null,2)+"\n","application/json");
  $("slice-mode").onchange=()=>{state.plane.mode=$("slice-mode").value;requestRender();};
  $("slice-follow").onchange=()=>{
    state.plane.follow=$("slice-follow").checked;
    if (!state.plane.follow) state.plane.height=info.atlas.plane.height??0;
    requestRender();
  };
  $("slice-height").oninput=()=>{
    state.plane.follow=false;$("slice-follow").checked=false;
    state.plane.height=$("slice-height").valueAsNumber;requestRender();
  };
  $("atlas-planes").onchange=()=>{state.plane.planes=$("atlas-planes").checked;requestRender();};
  $("trace").onchange=()=>chooseTrace($("trace").value);
  $("phase").oninput=()=>{stop();if (state.trace) tracePhase($("phase").valueAsNumber);syncInputs();requestRender();};
  if ($("analytic-roll")) $("analytic-roll").onclick=()=>{
    const index=traces.findIndex(t=>t.analytic);
    if (index>=0) chooseTrace(index);
  };
  $("play").onclick=play; $("anim-play").onclick=play;
  $("animation").onchange=()=>{
    resetMotion();motion.mode=$("animation").value;
    if (motion.mode!=="great") state.directionMode="direction";
    motion.start=motionStart();syncInputs();requestRender();
  };
  $("anim-reset").onclick=resetMotion;
  $("anim-step").onclick=()=>{
    stop();
    if (state.trace) {tracePhase(state.phase+1);syncInputs();requestRender();}
    else motionAt(Math.min(1,motion.progress+1/48));
  };
  $("speed").onchange=()=>{motion.speed=Number($("speed").value);};
  $("progress").oninput=()=>{stop();motionAt($("progress").valueAsNumber/1000);};
  $("dashboard").onclick=()=>setView("dashboard");
  $("slides").onclick=()=>setView("slides");
  $("slide-prev").onclick=()=>setView("slides",state.slide-1);
  $("slide-next").onclick=()=>setView("slides",state.slide+1);
  $("slide-print").onclick=()=>window.print();
  $("capture").onclick=capture;
  window.addEventListener("resize",requestRender);
  window.addEventListener("keydown",event=>{
    if (state.view!=="slides" || /INPUT|SELECT|TEXTAREA|CANVAS/.test(event.target?.tagName)) return;
    if (event.key==="ArrowRight") setView("slides",state.slide+1);
    if (event.key==="ArrowLeft") setView("slides",state.slide-1);
  });

  function inputVector(key) {
    const bits=current.get(key)?.split(",");
    if (bits?.length!==3 || bits.some(x=>!x.trim())) return null;
    const values=bits.map(Number);
    return values.every(Number.isFinite) && Number.isFinite(S.norm(values))?values:null;
  }
  const incomingLengths=inputVector("lengths"),incomingTarget=inputVector("target"),
    incomingDirection=inputVector("direction");
  if (incomingLengths && incomingLengths[0]>=(extended?0:.001) && incomingLengths[1]>=.001 && incomingLengths[2]>=0) {
    state.lengths=incomingLengths;
  }
  if (incomingTarget) state.p=incomingTarget;
  if (incomingDirection && S.norm(incomingDirection)) state.d=S.unit(incomingDirection);
  syncInputs();
  requestRender();
  window.pointingFamilyLab={
    getState:()=>structuredClone({family,lengths:state.lengths,p:state.p,d:state.d,phase:state.phase,
      trace:state.trace?.id || null,lambda:state.lambda,beta:state.beta,view:state.view,slide:state.slide,
      workspace:state.workspace,region:state.region,directionMode:state.directionMode,plane:state.plane,
      animation:{mode:motion.mode,progress:motion.progress,playing:motion.playing,speed:motion.speed}}),
    getResult:()=>structuredClone(info),
    getDisplayedPose:()=>structuredClone(renderedPose)
  };
})();
