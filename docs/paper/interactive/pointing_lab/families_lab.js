/* One offline V2 shell, with the original A lab and a shared B/C/D dashboard. */
(function () {
  "use strict";
  const current=new URLSearchParams(location.search);
  if (current.get("lab")!=="v2") return;
  const family=current.get("family")?.toUpperCase() || "A";
  const header=document.querySelector("header");
  const nav=document.createElement("nav");
  nav.className="pa-family-nav";
  nav.setAttribute("aria-label","Five-joint architecture");
  for (const [key,name] of Object.entries({A:"U–R–U",B:"R–U–U",C:"U–U–R",D:"S–R–R"})) {
    const a=document.createElement("a"),url=new URL(location.href);
    url.searchParams.set("family",key);
    a.href=url.href;
    a.textContent=key+" · "+name;
    if (key===family || (key==="A" && !["B","C","D"].includes(family))) {
      a.setAttribute("aria-current","page");
    }
    nav.append(a);
  }
  header.append(nav);
  if (!["B","C","D"].includes(family)) return;

  const S=PointingFamiliesSource,D=PointingFamiliesDraw,spec=S.spec[family];
  const oracle=globalThis["PointingFamilies"+family];
  const traces=globalThis.PointingFamiliesEvidence?.[family] || [];
  const RAD=Math.PI/180;
  const docs={
    B:{name:"Offset base with two universals",meaning:"The shoulder traverses a horizontal circle. The pointing workspace depends on radius and height.",
      law:"maxₖ D₋ ≤ b ≤ minₖ D₊",method:"Finite extrema over the exact sphere projection K",
      url:"../../../theory/POINTING_FAMILIES_BD.md"},
    C:{name:"Universal shoulder and elbow with a distal hinge",meaning:"The last two hinges stay parallel and spatially separated. Their common plane constrains the tool direction.",
      law:"∀ d ∈ S², ∃ u on the upper-arm circle with g(u) = 0",
      method:"Implicit workspace with certified inner and outer bounds",
      url:"../../../theory/POINTING_FAMILY_C.md"},
    D:{name:"Spherical shoulder with two hinges",meaning:"The shoulder orients the hinge plane freely. This geometry has the same ideal pointing workspace as A at equal lengths.",
      law:"|ρ − c| ≥ |a − b| and ρ + c ≤ a + b",method:"Closed radial intervals",
      url:"../../../theory/POINTING_FAMILIES_BD.md"}
  }[family];
  const controls={
    B:{full:[[.5,1,.2],[.8,0,0],[.2,.3,Math.sqrt(.87)]],partial:[[.5,1,.2],[1.4,0,0],[-1,0,0]]},
    C:{full:[[1,1,.5],[.05,0,0],[.2,.3,Math.sqrt(.87)]],
      partial:[[1,1,.5],[1.99-56/113,7.5/113,0],[-112/113,15/113,0]]},
    D:{full:[[1,1,.5],[1.2,0,0],[.2,.3,Math.sqrt(.87)]],partial:[[1,1,.5],[1.7,0,0],[-1,0,0]]}
  }[family];
  const comparator={
    partial:[[1,1,.5],[1.99-56/113,7.5/113,0],[-112/113,15/113,0]]
  };
  const camStart={yaw:-.93,pitch:.49};
  const cameras={arm:{...camStart},sphere:{...camStart},world:{...camStart},child:{...camStart}};
  const state={
    lengths:[...controls.full[0]],p:[...controls.full[1]],d:[...controls.full[2]],lambda:0,
    trace:null,phase:0,playing:false,workspace:"section",reach:false,full:false,sampled:true,
    exact:true,measured:true,reference:true
  };
  const title="Pointing Laboratory · Family "+family;
  document.title=title;
  header.querySelector("h1").textContent=title;
  header.querySelector("p").textContent=docs.name+" · "+spec.groups.split("").join("–");
  const app=document.querySelector(".app");
  app.hidden=true;
  const dashboard=document.createElement("div");
  dashboard.className="app pa-family-app";
  const controlsHtml=`
    <h2>Arm and query</h2>
    <div class="pa-seeds">
      <button type="button" data-family-preset="full">Full control</button>
      <button type="button" data-family-preset="partial">Partial control</button>
      ${family==="D" ? '<button type="button" data-family-preset="comparison">C comparison</button>' : ""}
    </div>
    <fieldset>
      <legend>Physical lengths</legend>
      <div class="pa-three">
        <label>a<input data-length="0" type="number" min="0.001" step="any"></label>
        <label>b<input data-length="1" type="number" min="0.001" step="any"></label>
        <label>c<input data-length="2" type="number" min="0" step="any"></label>
      </div>
    </fieldset>
    <fieldset>
      <legend>Fixed tool point P</legend>
      <div class="pa-three">
        <label>x<input data-target="0" type="number" step="any"></label>
        <label>y<input data-target="1" type="number" step="any"></label>
        <label>z<input data-target="2" type="number" step="any"></label>
      </div>
      <p class="sub">Lengths and targets use the same unit. Editing lengths keeps P fixed.</p>
    </fieldset>
    <fieldset>
      <legend>Requested direction</legend>
      <label class="pa-slider">Azimuth <output id="pa-az-out"></output>
        <input id="pa-az" type="range" min="-180" max="180" step="0.1">
      </label>
      <label class="pa-slider">Elevation <output id="pa-el-out"></output>
        <input id="pa-el" type="range" min="-90" max="90" step="0.1">
      </label>
      <button id="pa-missing" type="button">Show a missing heading</button>
    </fieldset>
    <div class="status pa-class" id="pa-status" aria-live="polite"></div>
    <a class="pa-doclink" href="FAMILIES.md">Family comparisons and reproduction</a>
    <a class="pa-doclink" id="pa-compare">Compare this query in Family ${family==="B" ? "C" : "B"}</a>
  `;
  const canvas=(id,name,cls="") => `<canvas id="${id}" class="viz pa-canvas ${cls}" width="620" height="384" role="img" aria-label="${name}"></canvas>`;
  dashboard.innerHTML=`
    <aside class="controls pa-controls">${controlsHtml}</aside>
    <main class="main pa-main">
      <div class="pa-grid">
        <section class="panel">
          <h2>1 · Physical five-joint arm</h2>
          <p class="sub">Physical axes J1–J5 · dashed gold O → P is virtual ground</p>
          ${canvas("pa-arm","Rotatable solved physical arm with five axes and virtual ground","pa-orbit")}
          <div class="pa-toggles">
            <label><input type="checkbox" id="pa-reach"> Reachable overlay</label>
            <label><input type="checkbox" id="pa-full"> Full-pointing overlay</label>
            <label><input type="checkbox" id="pa-reference" checked> Feasible reference pose</label>
            <button type="button" data-camera="arm">Reset view</button>
          </div>
          <dl class="pa-readout" id="pa-arm-read"></dl>
        </section>
        <section class="panel">
          <h2>2 · Ideal pointing workspace</h2>
          <p class="sub" id="pa-work-note"></p>
          ${canvas("pa-world","Meridional workspace section or rotatable revolved cutaway")}
          <div class="pa-toggles">
            <label>View <select id="pa-work-view">
              <option value="section">Meridional section</option><option value="3d">3D cutaway</option>
            </select></label>
            <button type="button" data-camera="world">Reset view</button>
          </div>
          <div class="pa-key" id="pa-work-legend">
            <span data-key="FULL">Full</span><span data-key="PARTIAL" id="pa-reach-key">Partial</span>
            <span data-key="UNKNOWN">Unresolved</span><span data-key="NONE">Unreachable</span>
          </div>
        </section>
        <section class="panel">
          <h2>3 · Virtual parent and frozen child</h2>
          <p class="sub" id="pa-child-note"></p>
          ${canvas("pa-child","Saved frozen-child motion with its physical source overlay","pa-orbit")}
          <div class="pa-toggles">
            <label>Measured trace <select id="pa-trace">
              <option value="">Current query</option>
              ${traces.map((t,i)=>`<option value="${i}">${t.id || "Saved trace "+(i+1)}</option>`).join("")}
            </select></label>
            <button id="pa-play" type="button" disabled>Play</button>
            <button type="button" data-camera="child">Reset view</button>
          </div>
          <label class="pa-slider">Measured phase <output id="pa-phase-out"></output>
            <input id="pa-phase" type="range" min="0" max="1" step="1" value="0" disabled>
          </label>
          <dl class="pa-readout" id="pa-child-read"></dl>
        </section>
        <section class="panel">
          <h2>4 · Normalized mechanism space</h2>
          <p class="sub" id="pa-atlas-note"></p>
          ${canvas("pa-atlas","Family-specific ordered normalized workspace slice and target")}
          <dl class="pa-readout" id="pa-param-read"></dl>
        </section>
      </div>
      <section class="panel wide" id="pa-heading-panel">
        <h2>5 · Requested pointing direction</h2>
        <p class="sub">The globe shows direction feasibility at the same fixed target. The face-on section freezes virtual azimuth λ.</p>
        <div class="pa-grid">
          <div>
            <h3>Direction sphere</h3>
            ${canvas("pa-sphere","Rotatable unit sphere with requested and measured directions","pa-orbit")}
          </div>
          <div>
            <h3>Fixed-λ section</h3>
            ${canvas("pa-circle","Face-on pointing section with analytical samples and measured child directions")}
          </div>
        </div>
        <div class="pa-toggles">
          <label><input type="checkbox" id="pa-exact" checked> Proven whole-sphere class</label>
          <label><input type="checkbox" id="pa-sampled" checked> Sampled direct directions</label>
          <label><input type="checkbox" id="pa-measured" checked> Measured child samples</label>
          <button type="button" data-camera="sphere">Reset globe</button>
        </div>
        <label class="pa-slider">Frozen azimuth λ <output id="pa-lambda-out"></output>
          <input id="pa-lambda" type="range" min="-180" max="180" step="0.1" value="0">
        </label>
        <div class="pa-note" id="pa-heading-read"></div>
      </section>
      <section class="panel wide">
        <h2>Evidence and proof scope</h2>
        <p class="sub">${docs.meaning}</p>
        <dl class="pa-readout" id="pa-evidence-read"></dl>
        <div class="pa-links">
          <a href="${docs.url}">Direction and workspace derivation</a>
          <a href="../../../theory/POINTING_FAMILIES_LEAVES.md">Parent ↔ child maps</a>
          <a href="../../../../results/pointing_families/leaves/section_comparisons.json">Measured section audit</a>
          <a href="../../../../results/pointing_families/PLAN_STATUS.md">Phase status</a>
          <a href="FAMILIES.md">Reproduction</a>
        </div>
      </section>
    </main>`;
  app.after(dashboard);
  const $=id => document.getElementById("pa-"+id);
  const All=selector => [...dashboard.querySelectorAll(selector)];
  const fmt=x=>Number(x).toFixed(3);
  const fmtAngle=x=>Number(x/RAD).toFixed(1)+"°";
  const vec=x=>x.map(fmt).join(", ");
  const epsilon=4e-8;
  let renderedPose=null,info=null,renderFrame=0,openFrame=0,clock=0;
  const cache={gridKey:"",sphereKey:"",circleKey:""};
  const classNames={FULL:"Full pointing",PARTIAL:"Partial pointing",NONE:"Unreachable",
    UNKNOWN:"Unresolved all-direction coverage"};

  function fields(id,entries) {
    const list=$(id);
    list.replaceChildren();
    for (const [term,value] of entries) {
      const cell=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");
      dt.textContent=term; dd.textContent=value;
      dd.title=value;
      cell.append(dt,dd); list.append(cell);
    }
  }

  function syncGoal() {
    for (const e of All("[data-length]")) e.value=String(state.lengths[e.dataset.length]);
    for (const e of All("[data-target]")) e.value=String(state.p[e.dataset.target]);
    const el=Math.asin(Math.max(-1,Math.min(1,state.d[2])))/RAD;
    const az=Math.atan2(state.d[1],state.d[0])/RAD;
    $("az").value=String(az); $("el").value=String(el);
    $("az-out").value=fmtAngle(az*RAD); $("el-out").value=fmtAngle(el*RAD);
    $("lambda").value=String(state.lambda/RAD); $("lambda-out").value=fmtAngle(state.lambda);
  }

  function stop() {
    state.playing=false;
    if (openFrame) cancelAnimationFrame(openFrame);
    openFrame=0;
    $("play").textContent="Play";
  }

  function unlink() {
    stop();
    state.trace=null; state.phase=0;
    $("trace").value=""; $("phase").disabled=true; $("phase").value=0;
    $("play").disabled=true;
  }

  function requestRender() {
    if (!renderFrame) renderFrame=requestAnimationFrame(() => {renderFrame=0; render();});
  }

  function preset(key) {
    unlink();
    const [lengths,p,d]=key==="comparison" ? comparator.partial : controls[key];
    state.lengths=[...lengths]; state.p=[...p]; state.d=[...d];
    syncGoal(); requestRender();
  }

  function validated(q,expectedDirection,kind) {
    if (!q || q.length!==5 || !q.every(Number.isFinite)) return null;
    const pose=S.fk(family,state.lengths,q);
    const positionError=S.norm(S.sub(pose.position,state.p));
    const directionError=expectedDirection ? S.norm(S.sub(pose.direction,expectedDirection)) : 0;
    const tolerance=epsilon*Math.max(...state.lengths,S.norm(state.p));
    if (positionError>tolerance || directionError>epsilon) return null;
    return {...pose,q,positionError,directionError,kind};
  }

  function missingHeading(classification) {
    const missing=oracle.missingHeading?.(state.lengths,state.p);
    if (missing && oracle.direction(state.lengths,state.p,missing).feasible===false) return missing;
    if (classification.kind!=="PARTIAL") return null;
    const d0=controls.partial[2];
    const radial=S.norm(state.p) ? S.unit(state.p) : [1,0,0];
    const horizontal=Math.atan2(state.p[1],state.p[0]);
    const fixedC=[-.8*Math.cos(horizontal)-.6*Math.sin(horizontal),
      -.8*Math.sin(horizontal)+.6*Math.cos(horizontal),0];
    const candidates=[d0,fixedC,S.scale(radial,-1),radial,[0,0,1],[0,0,-1],[0,1,0]];
    return candidates.find(d => oracle.direction(state.lengths,state.p,d).feasible===false) || null;
  }

  function referencePose(classification) {
    if (!state.reference || classification.kind==="NONE") return null;
    const witness=oracle.witness?.(state.lengths,state.p);
    if (witness) return validated(witness.q,witness.d,"reference");
    const radial=S.norm(state.p) ? S.unit(state.p) : [1,0,0];
    const guesses=[radial,S.scale(radial,-1),[0,0,1],[1,0,0],[0,1,0]];
    const [a,b,c]=state.lengths, rho=S.norm(state.p);
    if (family==="C" && c>0 && rho>0) {
      const lo=Math.max(Math.abs(a-b),Math.abs(rho-c)),hi=Math.min(a+b,rho+c);
      if (lo<=hi) {
        const wrist=(lo+hi)/2;
        const cos=Math.min(1,Math.max(-1,(rho*rho+c*c-wrist*wrist)/(2*rho*c)));
        const k=[0,0,1],regular=S.sub(k,S.scale(radial,radial[2]));
        const side=S.norm(regular)>1e-10 ? S.unit(regular) : [1,0,0];
        guesses.unshift(S.add(S.scale(radial,cos),S.scale(side,Math.sqrt(1-cos*cos))));
      }
    }
    for (const d of guesses) {
      const result=oracle.direction(state.lengths,state.p,d);
      if (result.feasible===true) {
        const pose=validated(result.q,d,"reference");
        if (pose) return pose;
      }
    }
    return null;
  }

  function chooseTrace(index) {
    stop();
    const trace=traces[index];
    if (!trace || !trace.samples?.length) {unlink(); requestRender(); return;}
    state.trace=trace; state.phase=0;
    state.lengths=[...trace.lengths]; state.p=[...trace.target];
    state.lambda=trace.lambda;
    $("trace").value=String(index);
    $("phase").max=String(trace.samples.length-1); $("phase").value="0"; $("phase").disabled=false;
    $("play").disabled=false;
    syncGoal(); requestRender();
  }

  function viewpoint(name) {
    const canvas=$(name);
    let drag=null;
    canvas.addEventListener("pointerdown",event => {
      if (name==="world" && state.workspace!=="3d") return;
      drag={x:event.clientX,y:event.clientY};
      canvas.setPointerCapture(event.pointerId);
    });
    canvas.addEventListener("pointermove",event => {
      if (!drag) return;
      cameras[name].yaw-=(event.clientX-drag.x)*.012;
      cameras[name].pitch=Math.min(1.48,Math.max(-1.48,cameras[name].pitch+(event.clientY-drag.y)*.012));
      drag={x:event.clientX,y:event.clientY}; requestRender();
    });
    for (const e of ["pointerup","pointercancel","lostpointercapture"]) {
      canvas.addEventListener(e,()=>{drag=null;});
    }
    canvas.tabIndex=0;
    canvas.addEventListener("keydown",event => {
      const arrows={ArrowLeft:[-.12,0],ArrowRight:[.12,0],ArrowUp:[0,.12],ArrowDown:[0,-.12]};
      if (!arrows[event.key] || (name==="world" && state.workspace!=="3d")) return;
      const [dx,dy]=arrows[event.key];
      cameras[name].yaw+=dx;
      cameras[name].pitch=Math.min(1.48,Math.max(-1.48,cameras[name].pitch+dy));
      event.preventDefault(); requestRender();
    });
  }

  function refreshCaches(q) {
    const gridKey=JSON.stringify(q.lengths), sphereKey=JSON.stringify([q.lengths,q.p]);
    const circleKey=sphereKey+q.lambda;
    if (cache.gridKey!==gridKey) {
      cache.gridKey=gridKey; cache.grid=D.displayGrid(q,oracle,true); cache.faces=null;
    }
    if ((q.reach || q.full || q.workspace==="3d") && !cache.faces) {
      cache.faces=D.facesFromGrid(cache.grid,q.lengths,family);
      cache.reachFaces=cache.faces.filter(f=>f.layer==="reach");
      cache.fullFaces=cache.faces.filter(f=>f.layer==="full");
    }
    if (cache.sphereKey!==sphereKey) {
      cache.sphereKey=sphereKey;
      cache.sphere=D.sphereSamples(q,oracle);
    }
    if (cache.circleKey!==circleKey) {
      cache.circleKey=circleKey;
      cache.circle=Array.from({length:144},(_,i) => {
        const d=D.meridian(q.lambda,(i+.5)*Math.PI/72);
        return oracle.direction(q.lengths,q.p,d).feasible;
      });
    }
    if (cache.trace!==q.trace) {
      cache.trace=q.trace;
      cache.traceDirections=q.trace?.samples.map(sample => D.meridian(q.trace.lambda,sample.beta)) || [];
    }
  }

  function render() {
    const q={...state,family}, classification=oracle.classify(q.lengths,q.p);
    const requested=oracle.direction(q.lengths,q.p,q.d);
    const verified=requested.feasible===true ? validated(requested.q,q.d,"requested") : null;
    const wristRadius=S.norm(S.sub(q.p,S.scale(q.d,q.lengths[2])));
    const [a,b]=q.lengths;
    const cShellContact=family==="C" && [Math.abs(a-b),a+b].some(bound=>
      Math.abs(wristRadius-bound)<=2e-12*Math.max(...q.lengths,S.norm(q.p)));
    const contact=Boolean(requested.contact || classification.contact || cShellContact);
    const missing=requested.feasible===false ? q.d : missingHeading(classification);
    const shown=verified || referencePose(classification);
    renderedPose=shown;
    const sample=q.trace?.samples[q.phase];
    const child=sample && validated(sample.q,D.meridian(q.trace.lambda,sample.beta),"leaf");
    const descriptor=S.query(family,q.lengths,q.p);
    info={classification,requested,descriptor,child:child || null,
      pointing_exact_class:classification.kind,evidence_method:classification.method,
      singular_contact:contact,
      strict_margin:family!=="C" ? classification.margin : null,
      component_return_status:q.trace?.component_return_status || "UNMEASURED",
      designated_axis_coverage:q.trace?.designated_axis_coverage || "UNMEASURED",
      leaf_family_coverage:"EXACT_SET_RELATION_ONLY",
      reconstruction_status:q.trace?.reconstruction_status || "UNMEASURED_COLLECTIVE_SECTION_IMAGE"};

    refreshCaches(q);
    $("status").dataset.kind=classification.kind;
    $("status").textContent=classNames[classification.kind]+" · "+classification.method.replaceAll("_"," ").toLowerCase();
    $("missing").disabled=!missing;
    $("missing").onclick=() => {
      if (missing) {state.d=[...missing]; syncGoal(); requestRender();}
    };
    const overlays=[...(q.reach ? cache.reachFaces : []),...(q.full ? cache.fullFaces : [])];
    D.arm($("arm"),q,cameras.arm,overlays,shown);
    const observed=child || shown;
    const virtual=observed ? {kind:child?"U":"S",d:observed.direction,
      lambda:child?q.trace.lambda:Math.atan2(observed.direction[1],observed.direction[0])} : null;
    D.arm($("child"),child?{...q,d:child.direction}:q,cameras.child,null,observed,
      child&&shown?shown:null,virtual);
    const compare=new URL(location.href);
    compare.searchParams.set("family",family==="B" ? "C" : "B");
    for (const [key,value] of [["lengths",q.lengths],["target",q.p],["direction",q.d]]) {
      compare.searchParams.set(key,value.join(","));
    }
    $("compare").href=compare.href;
    $("world").classList.toggle("pa-orbit",q.workspace==="3d");
    if (q.workspace==="3d") D.workspace3d($("world"),q,cache.grid,cache.faces,cameras.world);
    else D.section($("world"),q,cache.grid,false);
    if (family==="D") D.radial($("atlas"),q,oracle.intervals(q.lengths));
    else D.section($("atlas"),q,cache.grid,true);

    const proofVisible=q.exact;
    const samplesVisible=q.sampled;
    const measuredVisible=q.measured;
    const sectionSamples=proofVisible && ["FULL","NONE"].includes(classification.kind)
      ? cache.circle.map(()=>classification.kind==="FULL")
      : samplesVisible ? cache.circle : cache.circle.map(()=>null);
    D.sphere($("sphere"),cameras.sphere,cache.sphere,q,classification.kind,proofVisible,samplesVisible,
      measuredVisible?cache.traceDirections:[],shown?.kind==="reference"?shown.direction:null,missing);
    D.circle($("circle"),q,sectionSamples,measuredVisible?q.trace?.samples || []:[],measuredVisible?sample:null);

    $("work-legend").dataset.view=q.workspace;
    $("reach-key").textContent=q.workspace==="3d" ? "Reachable envelope" : "Partial";
    $("work-note").textContent=(family==="D" ? "Exact radial rule · " : "")+
      (cache.grid.certified ? "Cached closed-cell bounds. Purple cells remain unresolved." :
        "Display grid sampled from the direct predicate. Marker classification is evaluated separately.")+
      (q.workspace==="3d" ? " Rotated display cutaway." : "");
    $("atlas-note").textContent=family==="D" ?
      "Fixed arm ray in the ordered four-length descriptor. Segments use exact radial endpoints." :
      "Fixed a:b:c section through the ordered five-coordinate descriptor. Gold line follows the target meridian.";
    const desired=requested.feasible===null ? "Unresolved heading" :
      requested.feasible ? (verified?"Verified requested pose":"Feasible rule · pose residual failed") : "Infeasible heading";
    fields("arm-read",[
      ["Tool point P","("+vec(q.p)+")"],["Requested direction",desired],
      ["Displayed pose",shown?.kind==="reference" ? "Verified alternate heading at P" : shown ? "Requested heading" : "Unavailable"],
      ["FK errors",shown ? shown.positionError.toExponential(1)+" position · "+
        shown.directionError.toExponential(1)+" direction" : "—"]
    ]);
    const participation=q.trace?.status || "No measured component selected";
    $("child-note").textContent=child ? spec.child+" frozen leaf · virtual U at P" :
      spec.parent+" parent · virtual S at P";
    fields("child-read",[
      ["Parent and child",spec.parent+" → "+spec.child],
      ["Component",participation],
      ["Virtual ground",fmt(descriptor.rho)+" length units"],
      ["Chart angles",virtual ? "λ "+fmtAngle(virtual.lambda)+(child?" · α "+fmtAngle(sample.alpha):"")
        : "No verified parent pose"],
      ["Saved pose",child ? "β "+fmtAngle(sample.beta)+" · closure "+Number(sample.residual).toExponential(1)
        : "Source/parent reference; no verified child frame"],
      ["Observed span",q.trace ? fmtAngle(q.trace.section?.observed_angle_span_rad ?? (
        Math.max(...q.trace.samples.map(s=>s.beta)) - Math.min(...q.trace.samples.map(s=>s.beta)))) : "—"],
      ["Return and winding",q.trace?.return_residual==null ? "No localized return" :
        q.trace.return_residual.toExponential(1)+" · β "+q.trace.winding_beta],
      ["Closure σₘᵢₙ",child ? Number(sample.sigma).toExponential(2) : "—"]
    ]);
    fields("param-read",[
      ["Ordered coordinates",descriptor.meridional?"(a, b, c, r, z) / s":"(a, b, c, ρ) / s"],
      ["Selected point","("+vec(descriptor.values)+")"],["Scale s",fmt(descriptor.size)+" · perim. + ρ"],
      ["Direct behavior",docs.law]
    ]);
    $("phase-out").value=sample?String(q.phase+1)+" / "+q.trace.samples.length:"—";
    $("lambda-out").value=fmtAngle(q.lambda);
    $("heading-read").textContent="Gold: request · red: missing witness · purple dots: saved child samples. "+
      "Direct display resolution is 36 × 18 sphere facets and 144 circle bins. "+
      "The feasibility of the requested heading is evaluated directly.";
    fields("evidence-read",[
      ["Exact query class",classification.kind+" · "+classification.method],
      ["Constraint contact",contact ? "Detected within predicate tolerance" : "No reported contact"],
      ["Constructive singularity",requested.singular ? "Present or chart nonunique" : "None reported by this solve"],
      ["Predicate margin",typeof classification.margin==="number" ? classification.margin.toExponential(3)+" · rule units" : "Bound or implicit condition"],
      ["Designated observable","β determines d on the fixed-λ circle"],
      ["Measured β coverage",q.trace?.designated_axis_coverage || "UNMEASURED"],
      ["Measured component",participation],
      ["Component identity",q.trace?.component || "Select retained evidence"],
      ["Measured family coverage",q.trace?.reconstruction_status || "Unresolved across components and λ"],
      ["Parent output equivalence","Across the exact frozen-leaf union. See proof notes."],
      ["Axis signature",spec.axes.toUpperCase()+" · ordered slots "+spec.slots.join(",")],
      ["Assumptions","Unrestricted R angles · rigid links · collisions excluded from model"],
      ["Trace identity",q.trace?.geometrySha256 || q.trace?.geometry_sha256 || "Select retained evidence"],
      ["Workspace method",docs.method]
    ]);
  }

  function advance(timestamp) {
    if (!state.playing || !state.trace) return;
    if (timestamp-clock>=38) {
      clock=timestamp;
      state.phase+=1;
      if (state.phase>=state.trace.samples.length) {
        state.phase=state.trace.samples.length-1; stop(); requestRender(); return;
      }
      $("phase").value=String(state.phase);
      requestRender();
    }
    openFrame=requestAnimationFrame(advance);
  }

  for (const node of All("[data-family-preset]")) node.addEventListener("click",()=>preset(node.dataset.familyPreset));
  for (const [attr,key] of [["length","lengths"],["target","p"]]) for (const node of All("[data-"+attr+"]")) {
    node.addEventListener("input",()=>{
      const value=node.valueAsNumber;
      if (!node.checkValidity() || !Number.isFinite(value)) return;
      unlink(); state[key][node.dataset[attr]]=value; requestRender();
    });
    node.addEventListener("change",()=>{if (!node.checkValidity() || !Number.isFinite(node.valueAsNumber)) syncGoal();});
  }
  for (const axis of ["az","el"]) $(axis).addEventListener("input",()=>{
    state.d=D.direction($("az").valueAsNumber*RAD,$("el").valueAsNumber*RAD);
    $("az-out").value=fmtAngle($("az").valueAsNumber*RAD);
    $("el-out").value=fmtAngle($("el").valueAsNumber*RAD);
    requestRender();
  });
  $("lambda").addEventListener("input",()=>{
    unlink(); state.lambda=$("lambda").valueAsNumber*RAD; requestRender();
  });
  $("trace").addEventListener("change",()=>chooseTrace($("trace").value));
  $("work-view").addEventListener("change",()=>{state.workspace=$("work-view").value; requestRender();});
  for (const flag of ["sampled","exact","measured","reach","full","reference"]) $(flag).addEventListener("change",()=>{
    state[flag]=$(flag).checked; requestRender();
  });
  $("phase").addEventListener("input",()=>{
    stop(); state.phase=$("phase").valueAsNumber; requestRender();
  });
  $("play").addEventListener("click",()=>{
    if (state.playing) {stop(); return;}
    if (state.phase===state.trace.samples.length-1) state.phase=0;
    clock=performance.now(); state.playing=true; $("play").textContent="Pause";
    openFrame=requestAnimationFrame(advance);
  });
  for (const name of Object.keys(cameras)) viewpoint(name);
  for (const button of All("[data-camera]")) button.addEventListener("click",()=>{
    cameras[button.dataset.camera]={...camStart}; requestRender();
  });
  $("circle").addEventListener("click",event=>{
    const area=$("circle").getBoundingClientRect();
    const beta=Math.atan2((event.clientX-area.left)*620/area.width-310,
      384*.46-(event.clientY-area.top)*384/area.height);
    state.d=D.meridian(state.lambda,beta);
    syncGoal(); requestRender();
  });
  function inputVector(key) {
    const fields=current.get(key)?.split(",");
    if (fields?.length!==3 || fields.some(x=>!x.trim())) return null;
    const values=fields.map(Number);
    return values.every(Number.isFinite) && Number.isFinite(S.norm(values)) ? values : null;
  }
  const incomingLengths=inputVector("lengths"),incomingTarget=inputVector("target"),
    incomingDirection=inputVector("direction");
  if (incomingLengths && incomingLengths.slice(0,2).every(x=>x>=.001) && incomingLengths[2]>=0) {
    state.lengths=incomingLengths;
  }
  if (incomingTarget) state.p=incomingTarget;
  if (incomingDirection && S.norm(incomingDirection)) state.d=S.unit(incomingDirection);
  syncGoal(); requestRender();
  window.pointingFamilyLab={
    getState:()=>structuredClone({family,lengths:state.lengths,p:state.p,d:state.d,
      phase:state.phase,trace:state.trace?.id || null,lambda:state.lambda}),
    getResult:()=>structuredClone(info),
    getDisplayedPose:()=>structuredClone(renderedPose)
  };
})();
