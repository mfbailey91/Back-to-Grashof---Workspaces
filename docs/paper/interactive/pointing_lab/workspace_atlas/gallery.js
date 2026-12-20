/* Ten frozen exact controls, with linked display state and explicit task queries. */
"use strict";

(() => {
  if(globalThis.Uru02F4Gallery?.open())return;
  const {projection, camera3D, draw, drawSection, mark} = WorkspaceMeshView;
  const cases = WorkspaceGalleryData.cases;
  const origin = [0,0,0];
  const pointEvidence = UruRequest.evidenceSession(UruEvidence);
  const layers = ["reachable","full_pointing"];
  const $ = id => document.getElementById(id);
  const status = $("route-status");
  const selection = $("example");
  const route = $("route");
  const options = () => ({
    cutaway: $("cutaway").checked,
    wire: $("wire").checked,
  });
  const headings = ["Physical five-R arm","Reachable workspace","Full-pointing workspace","Combined cutaway"];
  const modes = ["arm",...layers,"combined"];
  const queryParams = new URLSearchParams(window.location.search);
  let incomingRequest=null;
  try { if(queryParams.has("uru02b"))incomingRequest=UruRequest.fromSearch(location.search); }
  catch { incomingRequest=null; }
  const incomingCase=incomingRequest&&cases.find(item=>item.lengths.every(
    (value,index)=>Number(value)===incomingRequest.lengths[index]));
  let preserveCustom=Boolean(incomingRequest&&!incomingCase);
  const customEvidence=preserveCustom?pointEvidence.assess(incomingRequest):null;
  let linkedEvidence=customEvidence;
  function renderPointEvidence(){
    const container=$("atlasPointEvidence");
    container.hidden=!linkedEvidence;
    if(!linkedEvidence)return;
    const text=UruRequest.evidenceRows(linkedEvidence);
    $("atlasReachEvidence").textContent=text.reach;
    $("atlasHeadingEvidence").textContent=text.heading;
    $("atlasFullEvidence").textContent=text.coverage;
  }
  const sameVector=(left,right)=>Boolean(left&&right)&&left.every((value,index)=>value===right[index]);
  const preservedLabel=incomingRequest?.geometry_id==="W"?"linked W control":"linked custom geometry";
  const size = Number(queryParams.get("raster")) === 2 ? 512 : 256;
  const printMode = queryParams.has("print");
  const fmt = value => Number(value.toFixed(8)).toString();
  const describeIntervals = intervals => intervals.length
    ? intervals.map(([lo,hi]) => lo === hi ? `{${fmt(lo)}}` : `[${fmt(lo)}, ${fmt(hi)}]`).join(" ∪ ")
    : "∅";
  const percent = fraction => (100*fraction).toFixed(2) + "%";
  const threeVector = name => {
    const values = (queryParams.get(name) || "").split(",").map(Number);
    return values.length === 3 && values.every(Number.isFinite) ? values : null;
  };
  const localTarget = printMode ? null : incomingRequest?.target || threeVector("target");
  const localDirection = printMode ? null : incomingRequest?.direction || threeVector("direction");
  const localDirectionNorm = localDirection && Math.hypot(...localDirection);

  function element(tag, text, parent, classes) {
    const node = document.createElement(tag);
    if (classes) node.className = classes;
    if (text) node.textContent = text;
    if (parent) parent.append(node);
    return node;
  }
  function segment(g,a,b,color,width,dashed = false) {
    g.beginPath();
    g.moveTo(...a);
    g.lineTo(...b);
    g.strokeStyle = color;
    g.lineWidth = width;
    g.setLineDash(dashed ? [4,3] : []);
    g.stroke();
    g.setLineDash([]);
  }

  function routeRequest(state) {
    if(preserveCustom&&incomingRequest)return pointEvidence.linked(incomingRequest,customEvidence);
    const basis=incomingRequest||{};
    const sameTarget=sameVector(state.target,basis.target),sameDirection=sameVector(state.direction,basis.direction);
    const sameGeometry=sameVector(state.data.lengths,basis.lengths);
    return UruRequest.create({...basis,geometry_id:state.data.id,lengths:state.data.lengths,
      target:state.target,direction:state.direction,profile:basis.profile||"free",
      target_provenance:sameTarget?basis.target_provenance:"derived-atlas",
      target_construction:sameTarget?basis.target_construction:null,
      missing_heading:sameGeometry&&sameTarget?basis.missing_heading:null,
      direction_provenance:sameDirection?basis.direction_provenance:"derived-atlas",
      limits:basis.limits||[null,null,null,null,null],resolution:basis.resolution||52,
      direction_count:basis.direction_count||54,
      evidence_id:sameGeometry&&sameTarget&&sameDirection?basis.evidence_id:"atlas-live-request"});
  }
  function limitURL(state) {
    const request=routeRequest(state);
    return Uru02D2Route.link("../uru.html"+UruRequest.toSearch(request)+"&view=atlas",request);
  }
  function link(state) {
    const url = new URL("../index.html", location.href);
    url.search = UruRequest.toSearch(routeRequest(state)).slice(1);
    if(incomingRequest){
      url.searchParams.set("lab","v2");
      url.searchParams.set("workspace","limited");
    }
    return Uru02D2Route.link(url,routeRequest(state));
  }

  let linkedCamera = {...camera3D}, active;
  let requested = false;
  let limitedStudy = null;
  const states = new Map();
  const visible = new Set();
  const canvasSize = 256;

  for (let i=0; i<cases.length; i+=5) {
    const plate = element("section", "", $("plates"), "plate");
    plate.id = `plate-${1+i/5}`;
    const heading = element("header", "", plate, "plate-heading");
    element("h2", `Arms ${cases[i].id}–${cases[i+4].id}`, heading);
    element("h1", "Pointing Workspace Atlas", heading, "plate-title");
    element("p", `Plate ${1+i/5} of 2 · Structured 5R · Total physical length 3 per arm. Quarter cutaways reveal internal boundaries.`, heading);
    const columns = element("div","",plate,"columns");
    headings.forEach(text => element("div",text,columns));
    cases.slice(i,i+5).forEach(data => createRow(plate, data));
    element("p", "Gray · reachable workspace   |   Teal · full pointing on S²   |   Dot · shoulder origin   |   Common physical scale in all panels", plate, "plate-legend");
  }

  function createCanvas(parent, label, sizePx, orbit) {
    const canvas = element("canvas", "", parent, orbit ? "orbit" : "");
    canvas.width = canvas.height = sizePx;
    canvas.setAttribute("role","img");
    canvas.setAttribute("aria-label",label);
    return canvas;
  }

  function createRow(parent, data) {
    const {id,name} = data;
    element("option", `${id} · ${name}`, selection).value = id;
    const row = element("article","",parent,"case-row");
    row.id = `case-${id}`;
    const head = element("header","",row,"case-head");
    const h3 = element("h3","",head);
    element("small",id,h3);
    h3.append(name);
    const islands = data.full_pointing.filter(([lo,hi]) => hi>lo).length;
    const singletons = data.full_pointing.filter(([lo,hi]) => lo === hi);
    const topology = !data.full_pointing.length ? "Empty full-pointing set"
      : singletons.length ? "Isolated origin and spherical surface · zero volume"
        : `${islands} ${islands === 1 ? "solid component" : "separate solid components"}`;
    element("span", topology, head);
    const grid = element("div","",row,"view-grid");
    const captions = [
      `a / b / c = ${data.lengths_decimal.join(" / ")}`,
      `ρ ${describeIntervals(data.reachable)}`,
      `ρ ${describeIntervals(data.full_pointing)}`,
      `${percent(data.full_pointing_fraction)} of reachable volume`,
    ];
    const canvases = modes.map((mode, i) => {
      const figure = element("figure","",grid,mode.replace("_","-"));
      const canvas = createCanvas(figure,`${id} ${headings[i]}`,size,true);
      const caption = element("figcaption","",figure);
      element("span",headings[i],caption,"compact-heading");
      caption.append(captions[i]);
      return canvas;
    });
    const query = element("div","",row,"query");
    const slider = element("input","",query);
    Object.assign(slider,{id:`rho-${id}`,type:"range",min:0,max:3.2,step:"any"});
    const queryLabel = element("label","",query,"query-label");
    queryLabel.htmlFor = slider.id;
    const volumes = `Reachable ${data.reachable_volume.toFixed(3)} · full pointing ${data.full_pointing_volume.toFixed(3)} units³`;
    element("span",volumes,query).title = "Analytical volumes";
    const open = element("a","Open in lab",query);
    const section = element("figure","",$("sections"));
    element("h3",`${id} · ${name}`,section);
    const sectionCanvas = createCanvas(section,`${id} central Cartesian workspace section`,size,false);
    element("figcaption",captions[2],section);
    const state = {data,row,canvases,slider,queryLabel,open,sectionCanvas,
      camera:{...camera3D}, sampled:null};
    states.set(id,state);
    setQuery(state,localTarget || data.pose.P,localDirectionNorm
      ? localDirection.map(x=>x/localDirectionNorm) : data.pose.d, !localTarget && !localDirectionNorm);
    sectionCanvas.onclick = () => {activate(state); row.scrollIntoView({block:"start"});};
    slider.oninput = () => {
      activate(state);
      const radius = Number(slider.value);
      const oldNorm = Math.hypot(...state.target);
      const source = oldNorm > 0 ? state.target : data.pose.P;
      const norm = Math.hypot(...source);
      setQuery(state,source.map(value => value*radius/norm),state.direction);
      limitedStudy?.setTarget(state.data.id,state.target);
      schedule();
    };
    canvases.forEach(canvas => {
      let drag;
      canvas.addEventListener("pointerdown",event => {
        activate(state);
        drag = [event.clientX,event.clientY,{...camera(state)}];
        canvas.setPointerCapture(event.pointerId);
      });
      canvas.addEventListener("pointermove",event => {
        if (!drag) return;
        const [x,y,start] = drag;
        setCamera({
          ...start,
          azimuth: start.azimuth + (event.clientX-x)*.012,
          elevation: Math.max(-Math.PI/2,Math.min(Math.PI/2,start.elevation-(event.clientY-y)*.012)),
        });
      });
      canvas.addEventListener("lostpointercapture",() => { drag = null; });
    });
  }

  function setQuery(state,target,direction,reference = false) {
    const {data,slider,queryLabel,open} = state;
    Object.assign(state,{target,direction,reference});
    const rho = Math.hypot(...target);
    const radius = Number(slider.max);
    if (rho > radius) slider.max = rho;
    slider.value = rho;
    const result = PointingMath.atlas(...data.lengths,rho);
    const coverage = result.full ? "Full pointing" : result.assembly ? "Partial pointing" : "Unreachable";
    const source = reference ? "FK preset" : "Requested target";
    let limited="";
    if(incomingRequest&&!preserveCustom&&data.id===incomingCase?.id){
      const evidence=pointEvidence.assess(routeRequest(state));
      linkedEvidence=evidence;
      limited=" · Limited point "+evidence.position.decision+" / "+evidence.classification;
    }
    queryLabel.textContent = `ρ ${rho.toFixed(3)} · Ideal ${coverage} · ${source}${limited}`;
    open.href = link(state);
    if (active === state) {
      Uru02D2Route.render(routeRequest(state));
      $("open-lab").href = link(state);
      if(limitedStudy)$("open-lab").href = limitedStudy.link();
      $("open-limits").href=limitURL(state);
    }
  }

  const camera = state => $("linked").checked ? linkedCamera : state.camera;
  function setCamera(newCamera) {
    if ($("linked").checked) linkedCamera = newCamera;
    else active.camera = newCamera;
    $("zoom").value = newCamera.zoom;
    schedule();
  }

  function activate(state,userAction=true) {
    if(userAction){preserveCustom=false;linkedEvidence=null;}
    if (active) active.row.dataset.active = "false";
    active = state;
    state.row.dataset.active = "true";
    selection.value = limitedStudy ? limitedStudy.selected() ?? "custom" : state.data.id;
    Uru02D2Route.render(routeRequest(state));
    $("zoom").value = camera(state).zoom;
    $("open-lab").href = limitedStudy ? limitedStudy.link() : link(state);
    $("open-limits").href=limitURL(state);
  }

  function startDrawing(canvas) {
    const g = canvas.getContext("2d");
    g.setTransform(size/canvasSize,0,0,size/canvasSize,0,0);
    return g;
  }

  function arm(g,state,view,plate) {
    const {data} = state;
    const target = plate ? data.pose.P : state.target;
    const direction = plate ? data.pose.d : state.direction;
    let p;
    if (state.checked) {
      const source = state.record?.witness.source;
      p = source ? {...PointingMath.sourceFK(...data.lengths,source),jointAngles:source,valid:true} : {valid:false};
    } else {
      p = plate || state.reference ? {...data.pose,valid:true,jointAngles:data.pose.joint_angles}
        : PointingMath.pose(...data.lengths,target,direction);
    }
    const {project,toward} = projection(canvasSize,canvasSize,view);
    g.clearRect(0,0,canvasSize,canvasSize);
    segment(g,project(origin),project(target),"#9b764d",1.5,true);
    if (p.valid && (plate || $("robot").checked)) {
      PointingRobot.draw(g,project,toward,data.lengths,p,{showLabels:false,showAxes:false});
    } else if (p.valid) {
      const joints = [origin,p.E,p.W,p.P].map(project);
      ["#4e7392","#ac734a","#168d7e"].forEach((color,i) => {
        g.lineCap = "round";
        segment(g,joints[i],joints[i+1],"#243a4d",8);
        segment(g,joints[i],joints[i+1],color,6);
        mark(g,joints[i],"#f5f9fb",3,"#243a4d");
      });
    }
    if (!plate && direction) {
      const head = project(target.map((value,i) => value + .42*direction[i]));
      const base = project(target);
      const angle = Math.atan2(head[1]-base[1],head[0]-base[0]);
      segment(g,base,head,"#9c4b11",1.5);
      for (const side of [-.55,.55]) {
        const end = [head[0]-5*Math.cos(angle+side),head[1]-5*Math.sin(angle+side)];
        segment(g,head,end,"#9c4b11",1.5);
      }
    }
    if (!p.valid) WorkspaceMeshView.label(g,canvasSize,canvasSize,state.checked?
      "Verified assembly unavailable":"Requested pose unavailable");
    mark(g,project(origin),"#263c50",2.7);
    mark(g,project(target),plate ? "#08796e" : "#c57524",3.4);
  }

  async function sampledLayers(state) {
    const [reachable,full_pointing] = await Promise.all(layers.map(mode =>
      SampledWorkspaceView.mesh(state.data.id,mode)));
    state.sampled = {reachable,full_pointing};
    schedule();
  }

  function render(plate = false) {
    requested = false;
    const showingSampled = !plate && route.value === "sampled";
    const customNotice=preserveCustom?
      "The "+preservedLabel+" has position "+customEvidence.position.decision+
        " and pointing "+customEvidence.classification+". Open the limited Lab to inspect its exact geometry. ":"";
    status.textContent = customNotice+(showingSampled
      ? "Sampled positive-volume boundaries · 0.08-unit grid spacing. Open cuts reveal the actual mesh. For isolated equality sets, choose Atlas-boundary tessellation."
      : "Exact radial sets with tessellated boundaries. Combined panels overlay reachable and full-pointing surfaces. Cutaways affect the display only.");
    renderPointEvidence();
    for (const state of states.values()) {
      const {data,canvases,sectionCanvas,row} = state;
      if (!plate && !visible.has(row)) continue;
      const view = plate ? camera3D : camera(state), target = plate ? null : state.target;
      const style = plate ? {cutaway:true,wire:false} : options();
      arm(startDrawing(canvases[0]),state,view,plate);
      if (showingSampled && !state.sampled && !state.loading) {
        state.loading = sampledLayers(state).catch(error => {
          state.error = error;
          schedule();
        });
      }
      if (showingSampled) {
        canvases.slice(1).forEach((canvas,i) => {
          const g = startDrawing(canvas);
          if (state.sampled) {
            SampledWorkspaceView.draw(g,canvasSize,canvasSize,view,modes[i+1],state.sampled,{...style,target});
          } else {
            g.clearRect(0,0,canvasSize,canvasSize);
            const label = state.error ? "Sampled mesh unavailable" : "Loading sampled mesh…";
            WorkspaceMeshView.label(g,canvasSize,canvasSize,label);
          }
        });
      } else {
        canvases.slice(1).forEach((canvas,i) =>
          draw(startDrawing(canvas),canvasSize,canvasSize,view,data,modes[i+1],{...style,target}));
      }
      // Cross-section reads the radial coordinate, without projecting an off-plane tool point.
      drawSection(startDrawing(sectionCanvas),canvasSize,data,!plate && active === state
        ? Math.hypot(...state.target) : null);
    }
    if (limitedStudy && !plate) {
      limitedStudy.render(camera(active),(canvas,state,view)=>arm(startDrawing(canvas),state,view,false),startDrawing);
      for (const state of states.values()) state.open.href = limitedStudy.link(state.data.id);
    }
  }

  function schedule() {
    if (!requested) {
      requested = true;
      requestAnimationFrame(() => render(printMode));
    }
  }

  function download(parts,filename) {
    const uri = URL.createObjectURL(new Blob(parts,{type:"text/plain"}));
    const anchor = element("a","");
    anchor.href = uri;
    anchor.download = filename;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(uri),30000);
  }

  let template;
  async function analyticalTemplate() {
    const view = new DataView(await SampledWorkspaceView.bytes(WorkspaceGalleryData.sphere));
    const count = view.getUint32(0,true);
    const position = Float64Array.from({length:3*count},(_,i) => view.getFloat64(4+8*i,true));
    const offset = 4 + position.length*8;
    const indices = Uint16Array.from({length:(view.byteLength-offset)/2},(_,i) => view.getUint16(offset+2*i,true));
    return {position,indices};
  }

  function appendMesh(parts,mesh,offset,scale,reverse) {
    for (let i=0; i<mesh.position.length; i+=3) {
      const xyz = Array.from(mesh.position.subarray(i,i+3),value => (value*scale).toPrecision(12));
      parts.push(`v ${xyz.join(" ")}\n`);
    }
    const first = offset+1;
    for (let i=0; i<mesh.indices.length; i+=3) {
      const a = mesh.indices[i], b = mesh.indices[i+(reverse ? 2 : 1)], c = mesh.indices[i+(reverse ? 1 : 2)];
      parts.push(`f ${first+a} ${first+b} ${first+c}\n`);
    }
    return offset+mesh.position.length/3;
  }

  async function exportSelected() {
    $("download").disabled = true;
    try {
      const data = active.data;
      const sampled = route.value === "sampled";
      const type = $("export").value;
      const selectedLayers = type === "combined" ? layers : [type];
      const method = sampled ? "sampled_cartesian" : "atlas_boundary";
      const parts = [`# ${method}; complete boundary, physical length units.\n`,
        "# Combined records overlay independent layers.\nmtllib workspace.mtl\n"];
      let offset = 0;
      for (const selected of selectedLayers) {
        if (sampled) {
          const mesh = await SampledWorkspaceView.mesh(data.id,selected);
          parts.push(`g ${selected}_sampled_solid\nusemtl ${selected}\n`);
          offset = appendMesh(parts,mesh,offset,1,false);
        } else {
          if (!template) template = analyticalTemplate();
          const mesh = await template;
          for (const {index,radius,kind} of data.components[selected]) {
            parts.push(`g ${selected}_component_${index}_${kind}\nusemtl ${selected}\n`);
            if (kind === "point") {
              parts.push(`v 0 0 0\np ${++offset}\n`);
            } else {
              offset = appendMesh(parts,mesh,offset,radius,kind === "cavity");
            }
          }
        }
      }
      download(parts,`arm_${data.id}_${type}_${method}.obj`);
    } catch {
      status.textContent = "Mesh download unavailable in this browser.";
    } finally {
      $("download").disabled = false;
    }
  }

  selection.onchange = () => {
    preserveCustom=false;
    if (limitedStudy) {
      const id = selection.value;
      if (id !== "custom") limitedStudy.activate(id);
      if (states.has(id)) activate(states.get(id));
      else if (active) active.row.dataset.active = "false";
      selection.value = id;
      limitedStudy.openPanel();
      schedule();
      return;
    }
    activate(states.get(selection.value));
    active.row.scrollIntoView({block:"start"});
    schedule();
  };
  $("linked").onchange = () => {
    if ($("linked").checked) linkedCamera = {...active.camera};
    else for (const state of states.values()) state.camera = {...linkedCamera};
    schedule();
  };
  $("zoom").oninput = () => setCamera({...camera(active),zoom:Number($("zoom").value)});
  $("camera-3d").onclick = () => setCamera({...camera3D});
  $("camera-front").onclick = () => setCamera({azimuth:-Math.PI/2,elevation:0,zoom:1});
  $("camera-side").onclick = () => setCamera({azimuth:0,elevation:0,zoom:1});
  $("camera-top").onclick = () => setCamera({azimuth:-Math.PI/2,elevation:Math.PI/2,zoom:1});
  [route,$("cutaway"),$("wire"),$("robot")].forEach(control => {control.onchange = schedule;});
  $("download").onclick = exportSelected;
  $("materials").onclick = () => download([WorkspaceGalleryData.material],"workspace.mtl");
  limitedStudy = Uru02F2Gallery.install({cases,params:queryParams,createCanvas,element,schedule});
  limitedStudy?.addChoice(selection);
  const requestedState=states.get(limitedStudy?.selected())||
    incomingCase&&states.get(incomingCase.id)||states.get(queryParams.get("example"));
  activate(requestedState||states.values().next().value,false);
  if (!limitedStudy && localTarget && localDirectionNorm) $("back-lab").href = link(active);
  const observer = new IntersectionObserver(entries => {
    for (const {target,isIntersecting} of entries) {
      const row = target.closest(".case-row") || [...states.values()].find(state => state.sectionCanvas === target).row;
      // Any row may also be requested by the separate Cartesian section gallery.
      if (isIntersecting) visible.add(row);
      else if (target === row && !sectionVisible.has(row)) visible.delete(row);
      if (target !== row) {
        if (isIntersecting) sectionVisible.add(row);
        else sectionVisible.delete(row);
      }
    }
    schedule();
  },{rootMargin:"250px"});
  const sectionVisible = new Set();
  for (const {row,sectionCanvas} of states.values()) {
    observer.observe(row);
    observer.observe(sectionCanvas);
  }
  window.addEventListener("beforeprint",() => render(true));
  window.addEventListener("afterprint",schedule);
  if (printMode) {
    document.body.classList.add("plate-export");
    render(true);
  } else {
    schedule();
  }
  document.body.dataset.ready = "true";
})();
