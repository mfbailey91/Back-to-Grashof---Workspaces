"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const {UruAnalysis: A, UruGraphics: G, UruPointReceipts, Uru02h5Science: science,
    Uru02h5Comparisons: comparisons} = window;
  const axes = {XY: [0, 1, 2], XZ: [0, 2, 1], YZ: [1, 2, 0]};
  const xyz = ["X", "Y", "Z"];
  const scripts = new Map(), decoded = new Map(), robots = new Map();
  const canvas = $("section"), ctx = canvas.getContext("2d");
  const bitmap = document.createElement("canvas"), mask = bitmap.getContext("2d");
  let row, receipt, pose, manualPose = false, renderEpoch = 0, wireObservation = null;
  let examples = [];

  const html = (tag, text) => {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const number = value => typeof value === "number" ? value : A.number(A.evidenceExact(String(value)));
  const exact = value => A.canonical(A.exact(typeof value === "number" ? value.toFixed(12) : String(value)));
  const displayPoint = value => {
    try { return exact(value); } catch { return exact(number(value)); }
  };
  const format = value => value === null || value === undefined ? "—" : String(Number(Number(value).toPrecision(5)));
  const percent = value => value === null || value === undefined ? "—" : (100*value).toFixed(2)+"%";

  function loadScript(path) {
    if (!scripts.has(path)) {
      scripts.set(path, new Promise((resolve, reject) => {
        if (!/^(?:[\w.-]+\/)*[\w.-]+\.js$/.test(path) || path.split("/").includes("..")) {
          reject(new Error("Unrecognized local asset path."));
          return;
        }
        const script = html("script");
        script.src = path;
        script.onload = resolve;
        script.onerror = () => reject(new Error("The local asset is unavailable."));
        document.head.append(script);
      }));
    }
    return scripts.get(path);
  }

  function unpack(data) {
    const bytes = Uint8Array.from(atob(data), value => value.charCodeAt(0));
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).arrayBuffer();
  }

  function receiveMesh(key, data, Coordinates) {
    const path = document.currentScript?.getAttribute("src") || key;
    decoded.set(path, Promise.all([unpack(data.vertices), unpack(data.faces), unpack(data.points)])
      .then(([v, f, p]) => ({vertices: new Coordinates(v), faces: new Uint32Array(f), points: new Coordinates(p)})));
  }

  window.UruMesh = (key, data) => receiveMesh(key, data, Float32Array);
  window.UruObj = (key, data) => receiveMesh(key, data, Float64Array);
  window.UruModel = (key, data) => robots.set(key, unpack(data).then(G.parseGLB));

  function drawRobot() {
    const caseKey = $("case").value;
    const key = caseKey.split("-")[0];
    const robot = $("robot");
    const lengths = row.pointRow.physical.abc.map(number);
    const chosen = [...pose];
    const fk = G.fk(lengths, chosen);
    const limits = xyz.map((_,i) => {
      const values = fk.pivots.map(p=>p[i]);
      return [Math.min(...values),Math.max(...values)];
    });
    const options = {
      center:limits.map(([lo,hi])=>(lo+hi)/2),
      span:Math.max(.85,Math.hypot(...limits.map(([lo,hi])=>hi-lo))*.59+.18),
      plane:"orbit",angle:34,quarter:false,transient:true,
    };
    const paint = (parts, model) => {
      if ($("case").value !== caseKey || pose.some((v,i) => v !== chosen[i])) return;
      G.draw(robot, parts, options);
      robot.dataset.model = model;
    };
    paint(G.schematic(fk.pivots), "schematic");
    loadScript("arms/"+key+".js").then(() => robots.get(key)).then(model => {
      if (model) paint(G.articulated(model, chosen).parts, "articulated");
    }).catch(() => {});
    const witness = receipt?.position_witness;
    robot.dataset.pose = manualPose ? "manual" : witness ? "witness" : "reference";
    $("pose-status").textContent = manualPose ? "Manual joint settings" : witness ? "Verified pose at this tip" : "Reference pose";
  }

  function joints() {
    const physical = row.pointRow.physical;
    $("joints").replaceChildren();
    physical.stops_deg.forEach(([lo, hi], i) => {
      const wrap = html("label");
      const value = html("output", pose[i].toFixed(1)+"°");
      const slider = html("input");
      Object.assign(slider, {type:"range", min:lo, max:hi, step:"any", value:pose[i]});
      slider.setAttribute("aria-label", "J"+(i+1)+" angle");
      slider.addEventListener("input", () => {
        pose[i] = Number(slider.value);
        value.value = pose[i].toFixed(1)+"°";
        manualPose = true;
        drawRobot();
      });
      wrap.append(html("strong","J"+(i+1)), html("span", physical.axes[i]+"  "+lo+"° to "+hi+"°"), slider, value);
      $("joints").append(wrap);
    });
  }

  function planeState() {
    const plane = $("plane").value, basis = axes[plane];
    $("offset-label").firstChild.nodeValue = xyz[basis[2]]+" offset";
    const raw = $("offset").value.trim();
    let offset = exact(raw);
    const sign = $("sign").value;
    if (sign === "positive") offset = offset.replace(/^-/,"");
    if (sign === "negative" && offset !== "0" && !offset.startsWith("-")) offset = "-"+offset;
    const numeric = number(offset);
    if (!Number.isFinite(numeric) || Math.abs(numeric) > 1e6) throw new Error("Section offset is outside the recorded coordinate domain.");
    const known = row.sections.find(item => exact(item.offset) === offset && (
      Array.isArray(item.axes) ? item.axes[0]+item.axes[1] === plane : item.axes === plane));
    return {plane, basis, offset, numeric, known};
  }

  function currentRecord() {
    const method = $("method").value;
    const level = Number($("level").value);
    const fmt = $("format").value;
    const candidate = comparisons?.rows[$("case").value]?.[method]?.[level];
    const record = candidate?.formats?.[fmt];
    return {method, level, fmt, candidate, record};
  }

  function setMetric(label, value, grade) {
    const node = html("div");
    node.className = "metric";
    node.append(html("span", label), html("strong", value));
    if (grade) node.dataset.grade = grade;
    $("mesh-evidence").append(node);
  }

  function meshEvidence(choice, plane) {
    $("mesh-evidence").replaceChildren();
    const analytic = choice.method === "analytical";
    $("level").disabled = analytic;
    $("format").disabled = analytic;
    if (analytic || !choice.record) {
      const status = html("p", analytic ? "Analytical section selected. All mesh candidates have section-fidelity holds."
        : "This diagnostic representation is unavailable.");
      status.className = "caption";
      $("mesh-evidence").append(status);
      return;
    }
    const {record, candidate} = choice;
    setMetric("Exact geometry", record.geometry ?? "OPEN", record.geometry);
    setMetric("Section fidelity", record.scientific_fitness ?? "OPEN", record.scientific_fitness);
    setMetric("Triangles", Number(candidate.triangles).toLocaleString());
    const h = record.historical_area ?? {}, u = record.unseen_area ?? {};
    setMetric("Historical max area error", percent(h.maximum_relative ?? record.historical_max_relative));
    setMetric("Historical p95 area error", percent(h.p95_nearest_rank ?? record.historical_p95_relative));
    setMetric("Holdout max area error", percent(u.maximum_relative));
    const normalAxis = plane.basis[2];
    const matched = record.historical?.find(item => item.plane?.normal?.every((value,i) =>
      number(value)===(i===normalAxis ? 1 : 0)) && exact(item.plane.offset)===plane.offset);
    if (matched?.observed_area_model2 !== undefined) {
      setMetric("This plane · observed area", format(matched.observed_area_model2));
      setMetric("This plane · reference area", format(matched.reference_area_model2));
      setMetric("This plane · loops", String(matched.loops));
    }
  }

  function viewScale() {
    return Math.min(canvas.width,canvas.height)/(2*(2.05+row.pointRow.physical.abc.reduce((s,a) => s+number(a),0)/2.55));
  }

  function pointOnCanvas(world, plane) {
    const [u,v] = plane.basis, k = viewScale();
    return [canvas.width/2+k*world[u],canvas.height/2-k*world[v]];
  }

  function paintSection(plane) {
    const scale = viewScale(), width = canvas.width, height = canvas.height;
    const [u,v,n] = plane.basis, step = 4, layer = $("layer").value;
    bitmap.width = Math.ceil(width/step);
    bitmap.height = Math.ceil(height/step);
    const image = mask.createImageData(bitmap.width,bitmap.height);
    const chart = row.pointRow.chart;
    for (let y=0; y<bitmap.height; y++) {
      for (let x=0; x<bitmap.width; x++) {
        const world = [0,0,0];
        world[u] = ((x+.5)*step-width/2)/scale;
        world[v] = (height/2-(y+.5)*step)/scale;
        world[n] = plane.numeric;
        const [reach, full] = A.sample(chart, world);
        const color = full === "YES" && layer !== "reach" ? [38,137,122]
          : full === "OPEN" && layer !== "reach" ? [248,224,173]
          : reach && layer !== "full" ? [202,223,234] : [250,252,253];
        image.data.set([...color,255], (y*bitmap.width+x)*4);
      }
    }
    mask.putImageData(image,0,0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(bitmap,0,0,width,height);
    ctx.strokeStyle = "#314d6020";
    ctx.fillStyle = "#4d6678";
    ctx.font = "14px system-ui";
    ctx.textAlign = "left";
    for (let p=-3; p<=3; p++) {
      ctx.beginPath();
      ctx.moveTo(width/2+p*scale,0);
      ctx.lineTo(width/2+p*scale,height);
      ctx.moveTo(0,height/2-p*scale);
      ctx.lineTo(width,height/2-p*scale);
      ctx.stroke();
      if (p!==0) {
        ctx.fillText(String(p),width/2+p*scale+3,height/2+15);
        ctx.fillText(String(p),width/2+5,height/2-p*scale-3);
      }
    }
    ctx.fillText(xyz[u], width-24,height/2+16);
    ctx.fillText(xyz[v], width/2+23,21);
    const outline = plane.known?.outline;
    if (layer !== "reach" && outline?.length) {
      const paths = Array.isArray(outline[0]?.[0]) ? outline : [outline];
      ctx.strokeStyle = "#006459";
      ctx.fillStyle = "#006459";
      ctx.lineWidth = 2;
      for (const line of paths) {
        ctx.beginPath();
        line.forEach(([x,y],i) => ctx[i ? "lineTo":"moveTo"](width/2+x*scale,height/2-y*scale));
        if (line.length>2 && plane.known.dimension===2) ctx.closePath();
        ctx.stroke();
        if (line.length===1) {
          ctx.beginPath();
          ctx.arc(width/2+line[0][0]*scale,height/2-line[0][1]*scale,4,0,2*Math.PI);
          ctx.fill();
        }
      }
    }
  }

  function drawTip(plane) {
    if (!receipt) return;
    const world = receipt.tip.map(number);
    const [x,y] = pointOnCanvas(world,plane);
    ctx.beginPath();
    ctx.arc(x,y,5,0,2*Math.PI);
    ctx.lineWidth = 2;
    ctx.strokeStyle = "#ae6319";
    ctx.fillStyle = "#ecad4c";
    if (Math.abs(world[plane.basis[2]]-plane.numeric)<1e-9) ctx.fill();
    ctx.stroke();
  }

  function paintWire(mesh, plane, alternate=false) {
    const section = G.cut(mesh,plane.basis[2],plane.numeric);
    ctx.beginPath();
    ctx.strokeStyle = alternate ? "#735786":"#a95a24";
    ctx.setLineDash(alternate ? [5,4] : []);
    ctx.lineWidth = 1.9;
    for(const [a,b] of section.segments) {
      ctx.moveTo(...pointOnCanvas(a,plane));
      ctx.lineTo(...pointOnCanvas(b,plane));
    }
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = alternate ? "#735786":"#a95a24";
    for (const p of section.points) {
      ctx.beginPath();ctx.arc(...pointOnCanvas(p,plane),3,0,2*Math.PI);ctx.fill();
    }
    return section;
  }

  function sectionMembership(section, plane, tip) {
    const [u,v] = plane.basis, x = tip[u], y = tip[v], epsilon = 1e-8;
    const ends = new Map();
    const key = p => [u,v].map(i=>Math.round(p[i]/epsilon)).join(",");
    let parity = false;
    for(const [a,b] of section.segments) {
      const dx=b[u]-a[u], dy=b[v]-a[v], size=Math.hypot(dx,dy);
      if (size<=epsilon) return "OPEN";
      if (Math.abs(dx*(y-a[v])-dy*(x-a[u]))<=epsilon*size &&
          (x-a[u])*(x-b[u])+(y-a[v])*(y-b[v])<=epsilon*epsilon) return "OPEN";
      for(const p of [a,b]) ends.set(key(p),(ends.get(key(p))||0)+1);
      if ((a[v]>y)!==(b[v]>y) && x<a[u]+dx*(y-a[v])/dy) parity=!parity;
    }
    if (section.points.some(p=>Math.hypot(p[u]-x,p[v]-y)<=epsilon)
        || !ends.size || [...ends.values()].some(count=>count!==2)) return "OPEN";
    return parity ? "YES":"NO";
  }

  function compareTipOnWire(section, plane, choice) {
    if (!receipt) return;
    const status = $("wire-point-status");
    status.hidden = false;
    if (receipt.tip[plane.basis[2]]!==plane.offset) {
      status.textContent = "Center the section on this tip to see its numerical wire comparison.";
      return;
    }
    const wire = choice.record.geometry==="ACCEPT" ? sectionMembership(section,plane,receipt.tip.map(number)) : "OPEN";
    const analytical = receipt.full_pointing;
    const agreement = wire==="OPEN" || analytical==="OPEN" ? "OPEN" : wire===analytical ? "AGREES":"DISAGREES";
    wireObservation = {wire,analytical,agreement,scope:"finite browser closed-section parity"};
    status.textContent = "Numerical "+choice.fmt+" wire "+wire+" · physical full pointing "+analytical+
      " · comparison "+agreement+".";
  }

  function render() {
    const epoch = ++renderEpoch, choice = currentRecord();
    wireObservation = null;
    $("wire-point-status").hidden = true;
    canvas.dataset.view = $("view").value;
    let plane;
    try {
      plane = planeState();
    } catch (error) {
      $("section-status").textContent = error.message;
      return;
    }
    meshEvidence(choice, plane);
    const orbit = canvas.dataset.view === "orbit";
    const reachOnly = $("layer").value==="reach";
    const alternateFormat = choice.fmt === "JS" ? "OBJ":"JS";
    const alternatePath = choice.candidate?.formats?.[alternateFormat]?.asset;
    const showBoth = !reachOnly && !orbit && choice.method !== "analytical" && $("compare-formats").checked && alternatePath;
    $("compare-formats").disabled = reachOnly || orbit || choice.method === "analytical";
    $("second-wire-key").hidden = !showBoth;
    $("wire-key").hidden = reachOnly;
    paintSection(plane);
    drawTip(plane);
    const partial = plane.known
      ? (plane.known.status === "PARTIAL" ? "Section topology remains open." : "Named analytical section verified.")
      : "Arbitrary offset displayed by sampling. Exact loop incidence is unavailable here.";
    const status = $("section-status");
    status.dataset.mesh = "off";
    status.textContent = (reachOnly ? "Qualified 3D reach solid unavailable. " : orbit ? "Select a diagnostic method to orbit its measured mesh. " : "")+
      "Shading samples the analytical predicates. "+partial;
    if (reachOnly || !choice.record?.asset) return;
    status.dataset.mesh = "loading";
    status.textContent = "Opening the saved "+choice.fmt+" diagnostic mesh.";
    const path = choice.record.asset;
    const first = loadScript(path).then(() => decoded.get(path));
    const second = showBoth ? loadScript(alternatePath).then(() => decoded.get(alternatePath)) : null;
    Promise.all([first,second]).then(([mesh,alternate]) => {
      if (epoch !== renderEpoch) return;
      if (!mesh) throw new Error("The mesh payload is missing.");
      if (orbit) {
        const shown = mesh.vertices instanceof Float32Array ? mesh : {...mesh, vertices: Float32Array.from(mesh.vertices),points:Float32Array.from(mesh.points)};
        G.draw(canvas,[{key:choice.method,mesh:shown,color:[.68,.36,.17],alpha:.42}],{
          center:[0,0,0],span:3.1,plane:"orbit",angle:34,quarter:false,transient:true,
          query:receipt ? receipt.tip.map(number) : null,
        });
      } else {
        const section = paintWire(mesh,plane);
        if (alternate) paintWire(alternate,plane,true);
        drawTip(plane);
        compareTipOnWire(section,plane,choice);
      }
      status.dataset.mesh = "shown";
      status.textContent = choice.method+" L"+choice.level+" "+choice.fmt+
        (alternate ? " paired with "+alternateFormat : "")+
        " diagnostic. "+(alternate && path===alternatePath ? "Both formats share this numerical browser projection. " :
          "Browser geometry is a numerical preview. ")+(orbit ? "Qualified 3D reach solid unavailable." : partial);
    }).catch(error => {
      if (epoch !== renderEpoch) return;
      status.dataset.mesh = "unavailable";
      status.textContent = error.message+" The analytical section remains available.";
    });
  }

  function tipFields(values) {
    values.forEach((value,i) => { $("tip-"+xyz[i].toLowerCase()).value = displayPoint(value); });
  }

  function checkTip(keepPose=false) {
    const region = $("point-status");
    region.replaceChildren();
    try {
      receipt = UruPointReceipts.inspect(row.pointRow, ["tip-x","tip-y","tip-z"].map(id => $(id).value));
      region.dataset.reach = receipt.reach;
      region.dataset.full = receipt.full_pointing;
      region.dataset.status = receipt.status;
      for(const [label,value] of [["Positional reach",receipt.reach],["Full pointing",receipt.full_pointing]]) {
        const result = html("div");
        result.className = "result";
        result.dataset.grade = value;
        result.append(html("span",label),html("strong",value));
        region.append(result);
      }
      const witness = receipt.position_witness;
      if (!keepPose) {
        pose = witness ? [...witness.q_deg] : [...row.referencePose.q_deg];
        manualPose = false;
      }
      $("point-evidence").textContent = "Tip ("+receipt.tip.join(", ")+"). "+
        (witness ? "Legal pose for one tool axis ("+witness.direction.map(format).join(", ")+"). "
          : "A legal pose witness is unavailable for this tip. ")+
        (receipt.status === "INCOMPLETE" ? "Point receipt remains incomplete." : "Point receipt complete.")+
        (receipt.active_features.length ? " Active features "+receipt.active_features.join(", ")+".":"");
    } catch(error) {
      receipt = null;
      delete region.dataset.reach; delete region.dataset.full; delete region.dataset.status;
      region.append(html("p","Inspection unavailable."));
      $("point-evidence").textContent = error.message;
    }
    $("export").disabled = !receipt;
    $("use-witness").disabled = !receipt?.position_witness;
    $("show-inspection").disabled = !receipt;
    joints();drawRobot();render();
  }

  function describeEquations() {
    const lines = [
      ["Radial shell","rᵢ ≤ √(x² + y² + z²) ≤ rₒ"],
      ["Rear sphere","x² + y² + (|z| − a)² ≤ (b − c)² in the clipped rear sector"],
      ["Lateral trims","d² + u² ≥ c² on the middle strip, d ≥ c on the low plane"],
    ];
    const mount = $("equations");
    const shell = row.boundary;
    mount.replaceChildren(html("p","Inner radius "+(shell.inner_radius?.exact ?? "from the folded-elbow bound")+
      ". Outer radius "+(shell.outer_radius?.exact ?? shell.outer_radius)+" model units."));
    for(const [label,eq] of lines) {
      const p = html("p");
      p.append(html("strong",label+" "),html("code",eq));mount.append(p);
    }
    const held = science.failures.coupled.length;
    mount.append(html("p","Exact graph scope includes two collapsed pole contacts. General oblique loop incidence and "+
      held+" earlier coupled profiles remain open."));
  }

  function loadCase() {
    row = science.cases[$("case").value];
    $("lengths").textContent = row.pointRow.physical.abc.join(" / ")+" model units";
    pose = [...row.referencePose.q_deg];
    manualPose = false;
    tipFields(row.initialTip);
    describeEquations();
    checkTip();
    showExample();
  }

  function centerTip() {
    if (!receipt) return;
    const basis = axes[$("plane").value];
    $("offset").value = receipt.tip[basis[2]];
    $("sign").value = "entered";
    $("view").value = "section";
    render();
  }

  function labelFor(item, i) {
    return item.label || item.title || (item.kind || item.family || "Recorded failure").replaceAll("-"," ")+" "+(i+1);
  }

  function crossingDiagram(item, mount) {
    const formatKey = $("format").value;
    const specimen = item[formatKey] ?? item.JS;
    const raw = specimen.selected_binary_coordinates ?? specimen.selected_literal_coordinates;
    if (!raw?.length || !specimen.intersection?.point) return;
    const shown = html("canvas");
    shown.width=640;shown.height=230;
    shown.className="crossing";
    shown.setAttribute("aria-label","Two selected wire triangles and their independently verified piercing");
    const context = shown.getContext("2d");
    const triangles = raw.map(t => t.map(point => point.map(number)));
    const points = triangles.flat();
    const selected = specimen.intersection.point.map(number);
    const center = selected;
    const extent = Math.max(...points.map(p=>Math.hypot(...p.map((v,i)=>v-center[i]))));
    const project = G.projector(shown,{angle:31,plane:"orbit",center,span:1.35*extent});
    context.fillStyle="#fffdf9";context.fillRect(0,0,shown.width,shown.height);
    for(const [i,tri] of triangles.entries()) {
      context.beginPath();
      for(const [j,v] of tri.entries()) context[j?"lineTo":"moveTo"](...project(v).slice(0,2));
      context.closePath();
      context.fillStyle=i===0?"#2f8376a0":"#bc6b35a0";
      context.strokeStyle=i===0?"#006457":"#975026";context.lineWidth=2;
      context.fill();context.stroke();
    }
    const [x,y]=project(selected);
    context.beginPath();context.arc(x,y,5,0,2*Math.PI);
    context.fillStyle="#182f42";context.fill();
    mount.append(shown);
    mount.append(html("p","Verified piercing of faces "+item.face_pair.join(" and ")+". Projection is numerical."));
  }

  function selectedExample() {
    const value = $("example").value;
    return value === "" ? null : examples[Number(value)];
  }

  function selectedWire(choice) {
    const active = choice.method !== "analytical";
    return {source_stage:active ? choice.candidate?.source_stage ?? null : null,
      physical_id:row.pointRow.physical_id, candidate:active ? choice.candidate?.candidate ?? null : null,
      method:choice.method, variant:active ? choice.candidate?.variant ?? null : null,
      level:active ? choice.level:null, format:active ? choice.fmt:null,
      wire_sha256:active ? choice.record?.wire_sha256 ?? null : null};
  }

  function inspectFailure(item, wire) {
    if (!item || !Array.isArray(item.current_observations)) return null;
    const matches = item.current_observations.filter(obs => item.current_request_id && obs.request_id===item.current_request_id &&
      Object.keys(wire).every(key => wire[key]===obs[key]));
    const observation = matches.length===1 ? matches[0] : null;
    return {id:item.id, physical_id:item.physical_id, request_id:item.request_id,
      current_request_id:item.current_request_id, status:observation ? "MATCHED" : "UNAVAILABLE", observation};
  }

  function observationTable(mount, rows, lane, archiveStage) {
    const table = html("table");
    table.dataset.evidenceLane = lane;
    for (const obs of rows) {
      const tr = html("tr");
      const physical = obs.physical_grade ?? obs.analytical_grade ?? obs.grade;
      const mesh = obs.mesh_grade ?? obs.wire_grade;
      const gap = obs.mesh_open_gap_estimate ?? obs.gap_model_units ?? obs.gap_model_unit_estimate ??
        obs.gaps_model_units_estimate?.reduce((s,x)=>s+number(x),0);
      const method = [obs.method,obs.variant].filter(Boolean).join("/");
      const label = html("th",[obs.source_stage ?? archiveStage,method,obs.level && "L"+obs.level,obs.format]
        .filter(Boolean).join(" · ") || "Evidence");
      label.title = [obs.candidate,obs.request_id,obs.wire_sha256].filter(Boolean).join(" | ");
      if (obs.candidate) tr.dataset.candidate = obs.candidate;
      if (obs.source_stage) tr.dataset.sourceStage = obs.source_stage;
      if (obs.wire_sha256) tr.dataset.wireSha256 = obs.wire_sha256;
      tr.append(label,
        html("td",obs.physical_grade ? "Physical "+physical : "Agreement "+(obs.grade ?? "OPEN")),
        html("td",mesh ? "Wire "+mesh : obs.span_count===null ? "Wire OPEN" : "Wire spans "+(obs.span_count ?? "—")),
        html("td",gap === undefined ? "" : "Gap "+format(gap)));
      table.append(tr);
    }
    mount.append(table);
  }

  function showExample() {
    const item = selectedExample();
    const mount = $("example-evidence");
    mount.replaceChildren();
    mount.hidden = !item;
    $("open-example").disabled = mount.hidden;
    if (mount.hidden) return;
    mount.append(html("strong", labelFor(item,Number($("example").value))));
    const message = item.summary ?? item.statement ?? item.description ?? item.reason;
    if (message) mount.append(html("p",typeof message === "string" ? message : JSON.stringify(message)));
    if (item.kind==="crossing") crossingDiagram(item,mount);
    if (item.analytical_span_count!==undefined) {
      const exactGap = (item.gap_model_unit_estimates || []).reduce((s,pair)=>
        s+(Array.isArray(pair) ? pair.map(number).reduce((a,b)=>a+b,0)/pair.length : number(pair)),0);
      mount.append(html("p","Archived analytical spans "+item.analytical_span_count+". Exact interior gap estimate "+
        format(exactGap)+"."));
    }
    const inspection = inspectFailure(item, selectedWire(currentRecord()));
    const status = html("p",inspection?.observation ? "Current wire observation" : "Current wire observation unavailable.");
    status.dataset.failureObservation = inspection?.status ?? "UNAVAILABLE";
    mount.append(status);
    if (inspection?.observation) observationTable(mount, [inspection.observation], "current");
    const rows = item.historical_observations ?? item.observations ?? item.readbacks ?? item.formats;
    if (rows && Object.keys(rows).length) {
      const values = Array.isArray(rows) ? rows : Object.entries(rows).map(([format,x]) => ({format,...x}));
      mount.append(html("p","Historical comparisons"));
      observationTable(mount, values, "historical", item.archive_stage);
    }
    const identities = [item.request_id ?? item.request, item.proof_sha256 ?? item.source_sha256].filter(v => typeof v === "string");
    if (identities.length) {
      const p = html("p",identities.map(v => v.slice(0,16)).join(" · "));
      p.title = identities.join(" | ");
      mount.append(p);
    }
    if (item.kind==="crossing" || item.observations?.some(obs => obs.midpoint)) {
      mount.append(html("p","The microscope retains the exact archived point. The editable tip fields show a rounded nearby location."));
    }
  }

  function registerExamples() {
    const f = science.failures || {};
    const caseByID = new Map(Object.entries(science.cases).map(([key,value])=>[value.pointRow.physical_id,key]));
    const onset = (f.onset || []).map(item=>({...item,case:caseByID.get(item.physical_id), axes:"XY",offset:item.start[2],
      tip:item.start.map((p,i)=>((number(p)+number(item.finish[i]))/2).toFixed(9)),
      label:item.family.replaceAll("-"," ")+"  ·  X "+format(number(item.start[0]))+"  Z "+format(number(item.start[2]))}));
    const caps = (f.caps?.paired_planes || []).map(item=>({...item,
      id:item.request?.request_id ?? null,axes:"XY",offset:item.request?.plane?.offset,
      label:"Arm "+item.case.slice(0,2)+" · archived "+(item.sign<0 ? "lower" : "upper")+" cap"}));
    const polar = f.caps?.smallest_polar_mismatch;
    const polarRows = polar ? [{...polar,label:"Arm 06 · smallest holdout polar false gap",archive_stage:"02H.4",
      id:polar.request?.request_id,axes:"XY",tip:polar.observations?.[0]?.midpoint}] : [];
    const crossings = (f.crossings || []).map(item=>({...item,kind:"crossing",
      label:"Arm "+item.case.slice(0,2)+" · archived crossing "+item.face_pair.join(" / "),
      tip:item.JS?.intersection?.point,axes:"XY"}));
    examples = [...onset,...caps,...polarRows,...crossings];
    for (const [i,item] of examples.entries()) {
      const option = html("option",labelFor(item,i));option.value = String(i);$("example").append(option);
    }
  }

  function openExample() {
    const item = selectedExample();
    if (!item) return;
    const key = item.case ?? item.model ?? item.profile;
    if (science.cases[key] && key !== $("case").value) {
      $("case").value = key;loadCase();
    }
    const obs = Array.isArray(item.observations) ? item.observations[0] : null;
    const tip = item.tip ?? item.point ?? item.start ?? item.query ?? item.request?.start ?? obs?.tip ?? obs?.midpoint;
    if (Array.isArray(tip) && tip.length===3) {
      tipFields(tip);checkTip();
    }
    const axis = item.plane?.axes ?? item.axes;
    if (axes[axis]) $("plane").value = axis;
    if (item.offset !== undefined || item.plane?.offset !== undefined) {
      $("offset").value = exact(item.offset ?? item.plane.offset);
      $("sign").value = "entered";
    } else if (receipt) {
      centerTip();
    }
    render();
  }

  function download() {
    if (!receipt) return;
    const plane = planeState(), choice = currentRecord();
    const active = choice.method !== "analytical";
    const selected = selectedWire(choice);
    const {wire_sha256,...wire} = selected;
    const example = selectedExample();
    const packet = {
      schema:"uru.02h5.inspection.v2",point:receipt,
      selection:{case:$("case").value,...wire,
        section_id:plane.known?.id ?? null,section_sha256:plane.known?.proof_sha256 ?? null,
        layer:$("layer").value,mesh_sha256:wire_sha256},
      failure_inspection:inspectFailure(example, selected),
      presentation:{plane:plane.plane,offset:plane.offset,view:$("view").value,
        failure_id:example?.id ?? null,
        sampled_section:true, paired_format:$("compare-formats").checked && $("view").value==="section" &&
          $("layer").value!=="reach" && active, wire_observation:wireObservation},
    };
    const url = URL.createObjectURL(new Blob([JSON.stringify(packet,null,2)+"\n"],{type:"application/json"}));
    const link = html("a");
    link.href = url;link.download = "uru-02h5-inspection.json";link.click();
    setTimeout(() => URL.revokeObjectURL(url),1000);
  }

  $("renderer").textContent = G.mode === "webgl" ? "WebGL arm view" : "Canvas arm view";
  $("case").addEventListener("change",loadCase);
  for(const id of ["view","plane","offset","sign","layer","method","level","format","compare-formats"]) $(id).addEventListener("change",() => {
    render();showExample();
  });
  $("tip-form").addEventListener("submit",event => {event.preventDefault();checkTip();});
  $("tip-form").addEventListener("input",() => {
    receipt=null;
    $("export").disabled=true;$("use-witness").disabled=true;$("show-inspection").disabled=true;
    $("point-status").replaceChildren();
    delete $("point-status").dataset.reach;delete $("point-status").dataset.full;delete $("point-status").dataset.status;
    $("point-evidence").textContent = "Check the edited coordinates to read their physical status.";
    render();
  });
  $("use-pose").addEventListener("click",() => {
    tipFields(G.fk(row.pointRow.physical.abc.map(number),pose).tip);checkTip(true);
  });
  $("use-witness").addEventListener("click",() => { if(receipt?.position_witness) {
    pose=[...receipt.position_witness.q_deg];manualPose=false;joints();drawRobot();
  } });
  $("show-inspection").addEventListener("click",centerTip);
  $("export").addEventListener("click",() => {try{download();}catch(error){$("point-evidence").textContent=error.message;}});
  $("example").addEventListener("change",showExample);
  $("open-example").addEventListener("click",openExample);
  canvas.addEventListener("click",event => {
    if ($("view").value !== "section") return;
    const rect = canvas.getBoundingClientRect();
    let plane;
    try { plane = planeState(); } catch { return; }
    const u = (event.clientX-rect.left)*canvas.width/rect.width;
    const v = (event.clientY-rect.top)*canvas.height/rect.height;
    const p = [0,0,0], scale=viewScale();
    p[plane.basis[0]] = ((u-canvas.width/2)/scale).toFixed(6);
    p[plane.basis[1]] = ((canvas.height/2-v)/scale).toFixed(6);
    p[plane.basis[2]] = plane.offset;
    tipFields(p);checkTip();
  });
  registerExamples();loadCase();
})();
