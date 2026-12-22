/* Optional presentation for the V2 lab. Queries and analytical results stay shared. */
"use strict";

const PointingLabPreview = (() => {
  const query = new URLSearchParams(location.search);
  if (query.get("lab") !== "v2") return null;

  const status = {
    full: {color:"#146f64", label:"Full pointing"},
    partial: {color:"#9a4b19", label:"Reachable · limited pointing"},
    unknown: {color:"#756516", label:"Unknown · unresolved inequality"},
    unreachable: {color:"#9a3446", label:"Unreachable target"},
  };
  const length = vector => Math.hypot(...vector);
  const angleBetween = (a,b) => {
    const dot = a.reduce((sum,x,i) => sum+x*b[i],0);
    return Math.acos(Math.max(-1,Math.min(1,dot)))*180/Math.PI;
  };
  const vec = p => "(" + p.map(value => (Math.abs(value)<.0005 ? 0 : value).toFixed(3)).join(", ") + ")";
  const residual = value => Number.isFinite(value) ? value.toExponential(1) : "—";
  // This label answers the whole-sphere query. The normalized atlas remains a
  // separate diagnostic and must not override the sphere decision.
  const coverage = (_atlas,sphereStatus) => sphereStatus === "full" ? "full"
    : sphereStatus === "partial" ? "partial"
    : sphereStatus === "unknown" ? "unknown" : "unreachable";
  let closest, reachable, full, result, summary, poseFields, cachedKey, cachedPose;

  function install(styleRow,readout,render) {
    document.body.classList.add("pointing-v2");
    document.title = "Pointing Laboratory · V2 preview";
    document.querySelector("header h1").textContent = "Pointing Laboratory · V2 preview";
    const back = document.createElement("a");
    const original = new URLSearchParams(location.search);
    original.delete("lab");
    back.className = "original-lab";
    back.href = "index.html"+(original.size ? "?"+original : "")+location.hash;
    back.textContent = "Open the original lab";
    document.querySelector("header").append(back);

    const globe = document.getElementById("sphere");
    const pointingPanel = globe.closest(".panel");
    pointingPanel.querySelector("h2").textContent = "5 · Requested pointing direction";
    pointingPanel.querySelector(".sub").textContent =
      "Unit-sphere feasibility for the current fixed target. Unproved inequalities are labeled unknown.";
    globe.setAttribute("aria-label","Rotatable unit sphere. Teal marks feasible directions, gray infeasible directions and amber an unresolved numerical tolerance set.");
    const sphereKey = document.createElement("div");
    sphereKey.className = "v2-sphere-key";
    sphereKey.innerHTML = '<span class="sphere-feasible">Feasible direction</span>'
      + '<span class="sphere-blocked">Infeasible direction</span>'
      + '<span class="sphere-unknown">Unresolved analytical set</span>'
      + '<span class="sphere-request">Requested heading</span>';
    globe.after(sphereKey);
    pointingPanel.querySelector("#faceCircle").after(pointingPanel.querySelector(".circle-key"));

    const controls = document.createElement("div");
    controls.className = "preview-controls";
    controls.setAttribute("role","group");
    controls.setAttribute("aria-label","Workspace overlays and arm preview");
    controls.innerHTML = '<strong>Workspace overlay</strong>'
      + '<label><input type="checkbox" id="v2Reachable"> Reachable</label>'
      + '<label><input type="checkbox" id="v2FullPointing"> Full pointing</label>'
      + '<label><input type="checkbox" id="v2ClosestPose" checked> Show feasible reference pose</label>';
    styleRow.after(controls);
    closest = controls.querySelector("#v2ClosestPose");
    reachable = controls.querySelector("#v2Reachable");
    full = controls.querySelector("#v2FullPointing");
    [closest,reachable,full].forEach(input => input.addEventListener("change",render));

    result = document.createElement("div");
    result.className = "preview-result";
    result.setAttribute("role","status");
    result.innerHTML = "<strong></strong><span></span>";
    summary = result.lastElementChild;
    const footer = document.createElement("div");
    footer.className = "preview-arm-footer";
    readout.before(footer);
    footer.append(result,readout);
    readout.classList.add("preview-arm-readout");
    readout.innerHTML = `<dl class="preview-pose-fields" aria-label="Tool position and forward kinematics">
      <div><dt>Requested P</dt><dd data-value="requested"></dd></div>
      <div class="preview-reference-field"><dt>Reference P</dt><dd data-value="reference"></dd></div>
      <div><dt>FK Δp</dt><dd data-value="positionError"></dd></div>
      <div><dt>FK Δd</dt><dd data-value="pointingError"></dd></div>
    </dl>
    <p class="preview-pose-key">
      <span class="preview-ground-key">Virtual ground</span>
      <span class="preview-heading-key requested">Requested heading</span>
      <span class="preview-heading-key feasible">Feasible heading</span>
    </p>`;
    poseFields = Object.fromEntries([...readout.querySelectorAll("[data-value]")]
      .map(element => [element.dataset.value,element]));
    // The text legends accompany the same marker shapes in both plot families.
    const key = '<span><b class="full">●</b> Full pointing</span>'
      + '<span><b class="partial">◆</b> Limited pointing</span>'
      + '<span><b class="unreachable">×</b> Unreachable target</span>';
    document.getElementById("workspace").closest(".panel").querySelector(".sub").textContent =
      "Atlas-line intersections pull back into balls and shells around the shoulder. The marker follows the requested target.";
    for (const id of ["atlasread","workread"]) {
      const legend = document.createElement("div");
      legend.className = "preview-target-key";
      legend.setAttribute("aria-label","Requested target marker legend");
      legend.innerHTML = key;
      document.getElementById(id).after(legend);
    }
  }

  function resolve(lengths,target,direction,pose) {
    if (pose.decision === "unknown") return {pose,target,direction,kind:"unknown"};
    if (pose.decision === "yes" && pose.valid) return {pose,target,direction,kind:"requested"};
    if (!closest.checked) return {pose,target,direction,kind:"unavailable"};
    const key = [...lengths,...target,...direction].join(",");
    if (key !== cachedKey) {
      cachedPose = PointingV2Pose.resolve(...lengths,target,direction,pose);
      cachedKey = key;
    }
    return cachedPose;
  }

  const overlayOptions = () => ({reachable:reachable.checked,full:full.checked});

  function mark(g,at,classification) {
    const [x,y] = at, color = status[classification].color;
    g.save();
    if (classification === "full") {
      circle(g,at,6,color);
      circle(g,at,2.5,"#fff");
    } else if (classification === "partial") {
      g.beginPath();
      g.moveTo(x,y-7); g.lineTo(x+7,y); g.lineTo(x,y+7); g.lineTo(x-7,y); g.closePath();
      g.fillStyle = "#fff8ec";
      g.strokeStyle = color;
      g.lineWidth = 2.2;
      g.fill();
      g.stroke();
    } else {
      circle(g,at,7,"#fff5f6");
      line(g,[x-4.5,y-4.5],[x+4.5,y+4.5],color,2.4);
      line(g,[x-4.5,y+4.5],[x+4.5,y-4.5],color,2.4);
    }
    g.restore();
  }

  function posedReference(g,project,shown,requestTarget,requestDirection,arrowLength) {
    const displayed = shown.pose.P;
    const raw = project(requestTarget), tip = project(displayed);
    if (shown.kind === "target") {
      line(g,tip,raw,status.unreachable.color,1.5,[4,4]);
      mark(g,raw,"unreachable");
    }
    function arrow(origin,direction,color,dash) {
      const start = project(origin);
      const end = project(origin.map((v,i) => v+arrowLength*direction[i]));
      line(g,start,end,color,2.1,dash);
      circle(g,end,dash.length ? 3.1 : 2.4,color,dash.length === 0);
    }
    arrow(requestTarget,requestDirection,"#a44939",[5,4]);
    arrow(displayed,shown.direction,"#166d62",[]);
    if (shown.kind === "target") circle(g,tip,3.1,"#166d62");
  }

  function update(lengths,target,direction,pose,atlas,verifiedLimited) {
    const shown = verifiedLimited??resolve(lengths,target,direction,pose);
    const sphere = PointingMath.directionCoverage(...lengths,target);
    const classification = coverage(atlas,sphere.status);
    result.dataset.coverage = classification;
    result.dataset.pose = shown.kind;
    result.firstElementChild.textContent = (verifiedLimited?"Ideal · ":"")+status[classification].label;
    if(verifiedLimited){
      summary.textContent=shown.kind==="heading-witness"?"Verified exact heading and position":
        shown.kind==="witness"?"Verified exact position":"No verified physical assembly";
    }else if (shown.kind === "heading") {
      const difference = (shown.angularDisplacement*180/Math.PI).toFixed(1);
      summary.textContent = (shown.closestCertified
        ? "Closest feasible heading · " : "Feasible reference heading · ")
        +difference+"° from request.";
    } else if (shown.kind === "target") {
      summary.textContent = "Reference arm at a reachable point · offset "
        + shown.targetDisplacement.toFixed(3)+".";
    } else if (shown.kind === "unknown") {
      summary.textContent = "Requested pose unresolved: "+(pose.undecidedInequality
        || pose.uncertaintyReason || "an analytical inequality remains undecided")+".";
    } else if (!pose.valid) {
      summary.textContent = closest.checked ? "Requested pose unavailable." : "Pose preview is off.";
    } else {
      summary.textContent = shown.pose.singular
        ? "Verified 5R source pose · singular assembly."
        : "Verified 5R source pose.";
    }
    const overlays = overlayOptions();
    if (overlays.full && !PointingMath.workspaceIntervals(...lengths).full.length) {
      summary.textContent += " Arm has an empty full-pointing set.";
    }
    const readout = document.getElementById("armread");
    readout.dataset.referenceTarget = String(shown.kind === "target");
    readout.dataset.previewHeading = String(shown.kind === "heading" || shown.kind === "target");
    readout.dataset.overlay = String(overlays.reachable || overlays.full);
    const values = {
      requested: vec(target),
      reference: shown.kind === "target" ? vec(shown.target) : "",
      positionError: shown.pose.valid ? residual(shown.pose.positionError) : "—",
      pointingError: shown.pose.valid ? residual(shown.pose.pointingError) : "—",
    };
    for (const [key,value] of Object.entries(values)) {
      poseFields[key].textContent = value;
      poseFields[key].title = value;
    }
    for (const id of (verifiedLimited?["atlasread"]:["atlasread","workread"])) {
      const element = document.getElementById(id);
      element.dataset.coverage = classification;
      element.textContent += (verifiedLimited?" Ideal requested target · ":" Requested target · ")+status[classification].label+".";
    }
    const note = document.getElementById("v2DecompNote");
    note.hidden = shown.kind !== "heading" && shown.kind !== "target";
    note.textContent = shown.kind === "target"
      ? "These views follow the displayed reference arm. The requested target stays on the plots."
      : "These views follow the feasible heading preview at the requested target.";
  }

  return {install,resolve,overlayOptions,mark,coverage,posedReference,update};
})();
