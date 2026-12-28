/* Keep workspace meshes keyed by arm geometry, with the query as an overlay. */
"use strict";
const LabWorkspaceView = (() => {
  const display = {reachable:"Reachable",full_pointing:"Full pointing",combined:"Combined"};
  const fmt = value => Number(value.toFixed(6)).toString();
  const set = bands => bands.map(([lo,hi]) => lo===hi
    ? "{"+fmt(lo)+"}" : "["+fmt(lo)+", "+fmt(hi)+"]").join(" ∪ ") || "∅";
  const modeLayers = (layers,mode) => mode==="combined" ? layers : {[mode]:layers[mode]};

  function section(g,w,h,reachable,full,{extent,target,targetMarker,samples,removed,projected=false},mode) {
    const center = [w/2,h/2], scale = Math.min(w,h)*.46/extent;
    const drawBands = (bands,fill,stroke) => {
      for (const [lo,hi] of bands) {
        if (!hi) {
          WorkspaceMeshView.mark(g,center,stroke,4.5);
          continue;
        }
        g.beginPath();
        g.arc(...center,hi*scale,0,2*Math.PI);
        if (lo===hi) g.setLineDash([4,4]);
        else {
          if (lo) {
            g.moveTo(center[0]+lo*scale,center[1]);
            g.arc(...center,lo*scale,0,2*Math.PI,true);
          }
          g.fillStyle = fill;
          g.fill("evenodd");
        }
        g.strokeStyle = stroke;
        g.lineWidth = 1.25;
        g.stroke();
        g.setLineDash([]);
      }
    };
    g.save();
    if (mode!=="full_pointing") drawBands(reachable,"#e0e6ed","#8699a9");
    if (mode!=="reachable") drawBands(full,"#83c5b8","#12766b");
    if(samples){
      const value=globalThis.Uru02F2State?.numeric??Number;
      const spacing=(globalThis.Uru02F2State?.span(samples.grid)??
        samples.grid.abc.reduce((sum,x)=>sum+value(x),0))*2/samples.grid.n;
      const axes=[0,1,2].filter(i=>"xyz"[i]!==samples.grid.axis);
      // Colored marks denote solved centers. Their sides are a display glyph, not tested cells.
      const edge=spacing*scale*.71;
      for(const row of samples.rows){
        if(!row||!row.ideal)continue;
        const x=center[0]+value(row.p[axes[0]])*scale-edge/2,y=center[1]-value(row.p[axes[1]])*scale-edge/2;
        g.fillStyle=({YES:"#138576",NO:"#e0e6ed",OPEN:"#b69239",CONFLICT:"#8d3b87"})[row.status]||"#83909d";
        g.fillRect(x,y,edge,edge);
        if(removed?.has(row.index)){
          g.strokeStyle="#ae563a";g.lineWidth=1;g.strokeRect(x-.5,y-.5,edge+1,edge+1);
        }
      }
    }
    g.beginPath();
    g.moveTo(10,center[1]); g.lineTo(w-10,center[1]);
    g.moveTo(center[0],10); g.lineTo(center[0],h-10);
    g.strokeStyle = "#6e8794";
    g.lineWidth = .8;
    g.setLineDash([3,4]);
    g.stroke();
    g.setLineDash([]);
    WorkspaceMeshView.mark(g,center,"#263c50",2.2);
    const targetScreen = [center[0]+target[0]*scale,center[1]-target[1]*scale];
    if(samples){
      g.setLineDash([2,4]);g.strokeStyle="#b86638";g.lineWidth=.65;g.beginPath();
      g.moveTo(targetScreen[0],10);g.lineTo(targetScreen[0],h-10);
      g.moveTo(10,targetScreen[1]);g.lineTo(w-10,targetScreen[1]);g.stroke();g.setLineDash([]);
    }
    if (projected) WorkspaceMeshView.mark(g,targetScreen,"#dce5e2",4,"#b86638");
    else if (targetMarker) targetMarker(g,targetScreen);
    else WorkspaceMeshView.mark(g,targetScreen,"#c57524",4);
    if (mode==="full_pointing" && !full.length) WorkspaceMeshView.label(g,w,h,"∅ Full-pointing set");
    g.restore();
  }

  function init(readState,renderLab,targetMarker) {
    const lookup = id => document.getElementById(id);
    const cache = new Map();
    const pointEvidence=UruRequest.evidenceSession(UruEvidence);
    const route = lookup("workspaceRoute"), group = lookup("workspaceGroup");
    const cutaway = lookup("workspaceCutaway"), wire = lookup("workspaceWire");
    const generate = lookup("generateWorkspaceMesh"), download = lookup("downloadWorkspaceMesh");
    const readout = lookup("workread"), canvas = lookup("workspace");
    const idealCanvas=lookup("workspaceIdeal"),compare=lookup("workspaceCompare");
    const idealPane=lookup("workspaceIdealPane"),idealState=lookup("workspaceIdealState");
    const limitedState=lookup("workspaceLimitedState"),paneTitle=lookup("workspacePaneTitle");
    const idealStats=lookup("workspaceIdealStats"),limitedStats=lookup("workspaceLimitedStats");
    // This opt-in layer never changes the ideal presenter, trace or sphere.
    const parameters=new URLSearchParams(location.search);
    let linkedRequest=null,profileError="";
    if(parameters.has("uru02b")){
      try { linkedRequest=UruRequest.fromSearch(location.search); }
      catch (error) { profileError="Invalid URU request. "+error.message; }
    }
    let stops=linkedRequest?.limits || UruModel.profiles.sector,limitRecord=null,idealRecord=null,evidenceRecord=null;
    let requestedResolution=linkedRequest?.resolution || 52;
    let requestedDirections=linkedRequest?.direction_count || 54;
    if(!linkedRequest && parameters.has("n")){
      const value=Number(parameters.get("n"));
      if(Number.isInteger(value)&&value>=8&&value<=128&&value%2===0)requestedResolution=value;
    }
    if(!linkedRequest && parameters.has("count")){
      const value=Number(parameters.get("count"));
      if(Number.isInteger(value)&&value>=6&&value<=512&&value%2===0)requestedDirections=value;
    }
    if(!linkedRequest && parameters.has("stops")){
      try {const input=JSON.parse(parameters.get("stops"));UruModel.validate([1,1,0],input);stops=input;}
      catch {profileError="Invalid joint limits. Specify a valid profile in the comparison view.";}
    }
    if(parameters.get("workspace")==="limited"||
      (!parameters.has("workspace")&&parameters.get("lab")==="v2"&&
        (parameters.get("family")||"A")==="A"))route.value="limited";
    const comparisonVisible=()=>route.value==="limited";
    function updateLayout(){
      const active=comparisonVisible();
      compare.dataset.layout=active?"compare":"single";
      idealPane.hidden=!active;
      idealStats.hidden=!active;limitedStats.hidden=!active;
      idealState.hidden=!active;limitedState.hidden=!active;
      lookup("workspacePointEvidence").hidden=!active;
      paneTitle.textContent=active?"Joint-limited":"Workspace";
      document.body.classList.toggle("uru-comparison",active&&parameters.get("lab")==="v2");
    }
    updateLayout();
    const experiment = globalThis.Uru02F2Lab?.attach({readState,renderLab,contextFor,drawSection:section,targetMarker});
    const geometryKey = lengths => lengths.join(",");
    const work02Lengths=[1,1,.25];
    const sameVector=(left,right)=>Boolean(left&&right)&&
      left.length===right.length&&left.every((value,index)=>value===right[index]);
    const profileName=limits=>Object.keys(UruModel.profiles).find(
      name=>JSON.stringify(UruModel.profiles[name])===JSON.stringify(limits))||"custom";
    function requestFor(state=readState()){
      const match=sameVector(state.lengths,work02Lengths)?{id:"W"}:preset(state.lengths);
      const sameLengths=linkedRequest&&sameVector(state.lengths,linkedRequest.lengths);
      const sameTarget=linkedRequest&&sameVector(state.target,linkedRequest.target);
      const sameDirection=linkedRequest&&sameVector(state.direction,linkedRequest.direction);
      return UruRequest.create({
        geometry_id:match?.id||"custom",lengths:state.lengths,
        target:sameTarget?linkedRequest.target:state.target,
        direction:sameDirection?linkedRequest.direction:state.direction,target_provenance:sameTarget?
          linkedRequest.target_provenance:"derived-slider",
        direction_provenance:sameDirection?linkedRequest.direction_provenance:"derived-slider",
        target_construction:sameTarget?linkedRequest.target_construction:null,
        coverage_mode:linkedRequest?.coverage_mode,
        missing_heading:sameLengths&&sameTarget?linkedRequest?.missing_heading:null,
        profile:profileName(stops),limits:stops,frame:linkedRequest?.frame||"base_xyz",
        units:linkedRequest?.units||"common_length_and_degrees",resolution:requestedResolution,
        direction_count:requestedDirections,solver_version:UruRequest.SOLVER_VERSION,
        evidence_id:sameLengths&&sameTarget&&sameDirection&&
          linkedRequest.solver_version===UruRequest.SOLVER_VERSION?
            linkedRequest.evidence_id:"lab-live-request"
      });
    }
    function solveRequest(lengths,target,direction,limits){
      const request=requestFor({lengths,target,direction});
      return {request,result:UruInverse.solve(request.lengths,request.target,request.direction,
        limits,UruRequest.solverOptions(request))};
    }
    function limitMesh(lengths){
      const key=JSON.stringify([UruEvidence.version,lengths,stops,requestedResolution,requestedDirections]);
      if(limitRecord?.key!==key){
        limitRecord={key};
        try {
          if(profileError)throw Error(profileError);
          limitRecord.model=UruModel.fields(lengths,stops);
          limitRecord.mesh=UruEvidence.build(lengths,stops,requestedResolution,requestedDirections);
          limitRecord.rule=UruEvidence.theorem(lengths,stops);
          limitRecord.shell=UruPosition.radialShell(lengths,stops);
        }catch(e){limitRecord.error=e.message;}
      }
      return limitRecord;
    }
    function idealMesh(lengths){
      const key=JSON.stringify([UruModel.version,lengths,requestedResolution]);
      if(idealRecord?.key!==key){
        idealRecord={key};
        try {
          idealRecord.model=UruModel.fields(lengths,UruModel.profiles.free);
          idealRecord.mesh=UruModel.build(lengths,UruModel.profiles.free,requestedResolution);
        }catch(e){idealRecord.error=e.message;}
      }
      return idealRecord;
    }
    const preset = lengths => PointingCases.find(item => item.lengths_decimal.every(
      (value,i) => Number(value)===lengths[i]));
    const recordFor = lengths => cache.get(geometryKey(lengths));
    const visibleLayer = () => group.value;
    const classificationLabel={FULL:"Full pointing",PARTIAL:"Limited pointing",NONE:"Unreachable",
      UNKNOWN:"Unresolved",NO:"Unreachable",YES:"Reachable",CONFLICT:"Evidence conflict"};
    function setState(element,kind,label){
      element.dataset.kind=kind;element.textContent=label||classificationLabel[kind]||kind;
    }
    const heldFull=(mesh,mode)=>mode==="full_pointing"&&mesh?.meta.full_export?.status==="WITHHELD"&&
      !mesh.full_pointing.contacts?.length;
    function metricMarkup(mesh,reference){
      return ["reachable","full_pointing"].map((key,index)=>{
        const analytical=index&&mesh.meta.full_export;
        const value=analytical?UruEvidence.fullVolume(mesh):mesh[key].volume,base=reference[key].volume;
        const relative=analytical||mesh===reference||base<=0?"":
          "<em>"+Number((100*value/base).toFixed(2))+"% kept</em>";
        const label=index?(mesh.meta.full_status==="PROVED_EMPTY"?"Full · proved empty":
          ["UNKNOWN","SAMPLED_CANDIDATE"].includes(mesh.meta.full_status)?"Full · unresolved":
          analytical?"Full pointing · analytical volume":"Full pointing"):"Reachable · direct position";
        if(index&&mesh.meta.full_status==="UNKNOWN")return "<div><span>"+label+"</span><b>—</b></div>";
        const displayed=value>0?Number(value.toPrecision(4)).toString():"0";
        return "<div><span>"+label+" · u³</span><b>"+displayed+"</b>"+relative+"</div>";
      }).join("");
    }
    function limitedEvidence(lengths,target,direction){
      const rec=limitMesh(lengths);
      if(!rec.mesh||!rec.model)return {rec};
      const canonical=requestFor({lengths,target,direction});
      const key=UruEvidence.key(canonical);
      if(evidenceRecord?.key!==key){
        const evidence=pointEvidence.assess(canonical,{model:rec.model,rule:rec.rule,shell:rec.shell});
        const full={CONFIRMED:"YES",EXCLUDED:"NO",QUARANTINED:"CONFLICT"}[evidence.full_layer]||"UNKNOWN";
        evidenceRecord={key,rec,request:evidence.requested_direction,position:evidence.rawPosition,
          proof:evidence.proof,evidence,full};
      }
      return evidenceRecord;
    }

    function ensureMesh() {
      if (route.value!=="sampled") return;
      const {lengths} = readState();
      const key = geometryKey(lengths);
      if (cache.has(key)) return;
      const caseData = preset(lengths);
      const record = {pending:true};
      cache.set(key,record);
      while (cache.size>3) cache.delete(cache.keys().next().value);
      // Give the loading state a turn to paint before a custom grid is built.
      setTimeout(async () => {
        try {
          if (caseData) {
            const [reachable,full_pointing] = await Promise.all(
              ["reachable","full_pointing"].map(layer => SampledWorkspaceView.mesh(caseData.id,layer)));
            record.mesh = {reachable,full_pointing,n:81,spacing:.08};
          } else {
            record.mesh = LiveWorkspaceMesh.build(lengths);
          }
        } catch (error) {
          record.error = error.message;
        } finally {
          record.pending = false;
          renderLab();
        }
      },0);
    }

    function update() {
      const {lengths} = readState();
      const isSection = route.value==="section", isSampled = route.value==="sampled";
      const record = recordFor(lengths);
      updateLayout();
      experiment?.update();
      if(experiment?.active()){
        const volume=experiment.is3D();
        canvas.dataset.threeD=String(volume);idealCanvas.dataset.threeD=String(volume);
        cutaway.disabled=wire.disabled=!volume;
        generate.hidden=true;
        return;
      }
      canvas.dataset.threeD = String(!isSection);
      idealCanvas.dataset.threeD = String(comparisonVisible());
      cutaway.disabled = isSection;
      wire.disabled = isSection;
      generate.hidden = !isSampled || Boolean(record?.mesh);
      generate.disabled = Boolean(record?.pending);
      generate.textContent = record?.pending ? "Building…" : "Build sampled mesh";
      download.disabled = isSampled && !record?.mesh;
      const fullOption=group.querySelector('[value="full_pointing"]');
      const limitedRecord=route.value==="limited"?limitMesh(lengths):null;
      const label=limitedRecord?.mesh?.meta.full_status==="PROVED_EMPTY"?"Full pointing · proved empty":
        ["UNKNOWN","SAMPLED_CANDIDATE"].includes(limitedRecord?.mesh?.meta.full_status)
          ?"Full pointing · unresolved":"Full pointing";
      if(fullOption.textContent!==label)fullOption.textContent=label;
      if(route.value==="limited"){
        const item=limitMesh(lengths),ideal=idealMesh(lengths);
        const fullHeld=heldFull(item.mesh,visibleLayer());
        download.disabled=!item.mesh||!ideal.mesh||fullHeld;
        download.title=fullHeld?item.mesh.meta.full_export.reason:"";
        download.textContent="Export limited OBJ";
        return;
      }
      download.title="";
      download.textContent = isSampled ? "Export sampled OBJ" : "Export analytical OBJ";
    }

    function updateReadout() {
      if(experiment?.active()){experiment.renderReadout();return;}
      const {lengths,target,direction} = readState();
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const record = recordFor(lengths);
      if(route.value==="limited"){
        const {rec,request,position,proof,evidence,full}=limitedEvidence(lengths,target,direction);
        const ideal=idealMesh(lengths);
        if(!rec.mesh||!ideal.mesh){readout.textContent=rec.error||ideal.error;return;}
        setState(idealState,ideal.model.classify(target));
        setState(limitedState,evidence.classification,evidence.classification==="UNKNOWN"?
          (evidence.position.decision==="YES"?"Reachable · full pointing undecided":
            evidence.full_layer==="EXCLUDED"?"Full excluded · reach unresolved":"Reach unresolved"):
          evidence.classification==="PARTIAL"&&evidence.full_layer==="EXCLUDED"?"Full pointing excluded":undefined);
        idealStats.innerHTML=metricMarkup(ideal.mesh,ideal.mesh);
        limitedStats.innerHTML=metricMarkup(rec.mesh,ideal.mesh);
        const label=stops.map((t,i)=>"q"+(i+1)+" "+(t?t.join("…")+"°":"free")).join(" · ");
        const text=UruRequest.evidenceRows(evidence);
        lookup("workspaceReachEvidence").textContent=text.reach;
        lookup("workspaceHeadingEvidence").textContent=text.heading;
        lookup("workspaceFullEvidence").textContent=text.coverage;
        readout.textContent="Work 02D.2 · Joint-limited point and workspace reference. "+label+". Position "+evidence.position.decision+
          " ("+evidence.position.basis.replaceAll("_"," ")+
          (evidence.position.direct_decision!==evidence.position.decision?
            ", direct search "+evidence.position.direct_decision:"")+")"+
          " · requested direction "+request.status+" · full pointing "+full+". "+
          UruRequest.enclosureReadout(position)+UruRequest.unresolvedReadout(evidence)+UruRequest.meshReadout(rec.mesh.meta)+
          (proof?.full_pointing==="NO"?"Exact five-stop proof excludes full pointing. ":
            rec.mesh.meta.full_status==="PROVED_EMPTY"?(rec.mesh.meta.full_exclusion||"Full pointing excluded")+". ":
            rec.mesh.meta.full_status==="UNKNOWN"?"Full pointing coverage is unresolved. ":"Analytical wrist test. ")+
          (rec.mesh.meta.full_export?.status==="WITHHELD"?
            "Full-pointing mesh unavailable. "+rec.mesh.meta.full_export.reason+". ":"")+
          (requestFor({lengths,target,direction}).coverage_mode==="heading-only"?
            "The linked point uses the heading-only diagnostic. ":"")+
          requestedResolution+" divisions · "+requestedDirections+" direction controls. "+
          "Mesh volumes are estimates. All other panels remain ideal.";
        return;
      }
      const topology = full.some(([lo,hi]) => lo===hi)
        ? " Isolated radii represent surfaces or the origin. They contribute zero volume." : "";
      let method = route.value==="section" ? " Central xy section"
        +(Math.abs(target[2])>1e-12 ? " · target projected onto z=0." : ".")
        : " Analytical-radius tessellation. Display cuts leave the exported mesh closed.";
      if (route.value==="sampled") {
        method = record?.mesh
          ? " Approximate "+record.mesh.n+"³ solid boundary, physical spacing "
            +fmt(record.mesh.spacing)+". Isolated radii appear in the analytical view."
          : record?.error ? " Sampled mesh unavailable: "+record.error
            : record?.pending ? " Building the sampled mesh." : " Build the sampled mesh for these lengths.";
      }
      readout.textContent = "Reachable ρ "+set(reachable)+" · Full pointing ρ "+set(full)+"."+topology+method;
    }

    function contextFor(element){
      const ratio=window.devicePixelRatio||1,box=element.getBoundingClientRect();
      const width=Math.max(100,box.width),height=box.height||100;
      element.width=Math.round(width*ratio);element.height=Math.round(height*ratio);
      const context=element.getContext("2d");context.scale(ratio,ratio);
      return {context,width,height,ratio};
    }
    function draw(g,w,h,camera) {
      if(experiment?.active()){experiment.draw(g,w,h,camera);return;}
      const {lengths,target,direction} = readState();
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const mode = visibleLayer(), extent = 1.12*Math.max(lengths.reduce((a,b) => a+b),Math.hypot(...target));
      const options = {extent,target,targetMarker,cutaway:cutaway.checked,wire:wire.checked};
      if(route.value==="limited"){
        const rec=limitMesh(lengths),ideal=idealMesh(lengths);
        if(!rec.mesh||!ideal.mesh){WorkspaceMeshView.label(g,w,h,rec.error||ideal.error);return;}
        // The existing Lab scales the canvas by the device pixel ratio.
        const ratio=g.canvas.width/w;
        const idealView=contextFor(idealCanvas);
        const idealPose=solveRequest(lengths,target,direction,UruModel.profiles.free).result;
        const limitedPose=limitedEvidence(lengths,target,direction).request;
        UruView.render(idealView.context,idealCanvas.width,idealCanvas.height,ideal.mesh,camera,
          {...options,direction,mode,pose:idealPose,pixelRatio:idealView.ratio,transparent:true});
        UruView.render(g,g.canvas.width,g.canvas.height,rec.mesh,camera,{...options,direction,
          mode,pose:limitedPose,pixelRatio:ratio,
          transparent:true});
      } else if (route.value==="section") {
        section(g,w,h,reachable,full,options,mode);
      } else if (route.value==="sampled") {
        const record = recordFor(lengths);
        if (record?.mesh) SampledWorkspaceView.draw(g,w,h,camera,mode,record.mesh,options);
        else WorkspaceMeshView.label(g,w,h,record?.pending ? "Building Cartesian mesh…" : "Build a sampled mesh for these lengths");
      } else {
        WorkspaceMeshView.draw(g,w,h,camera,{reachable,full_pointing:full},mode,options);
      }
    }

    route.onchange = () => { updateLayout(); ensureMesh(); renderLab(); };
    group.onchange = cutaway.onchange = wire.onchange = renderLab;
    generate.onclick = () => {
      const key = geometryKey(readState().lengths);
      if (cache.get(key)?.error) cache.delete(key);
      ensureMesh();
      renderLab();
    };
    download.onclick = () => {
      if(experiment?.active()){experiment.exportSection();return;}
      const {lengths} = readState(), mode = visibleLayer();
      if(route.value==="limited"){
        const rec=limitMesh(lengths);
        if(!rec.mesh||heldFull(rec.mesh,mode))return;
        const url=URL.createObjectURL(new Blob([UruModel.obj(rec.mesh,mode)],{type:"text/plain"}));
        const link=document.createElement("a");link.href=url;
        link.download="URU-"+mode+"-limited.obj";
        link.click();setTimeout(()=>URL.revokeObjectURL(url),3000);return;
      }
      const isSampled = route.value==="sampled";
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const layers = isSampled ? recordFor(lengths)?.mesh
        : {reachable:LiveWorkspaceMesh.exact(reachable),full_pointing:LiveWorkspaceMesh.exact(full)};
      if (!layers) return;
      const text = LiveWorkspaceMesh.obj(modeLayers({reachable:layers.reachable,full_pointing:layers.full_pointing},mode),
        display[mode]+"; "+(isSampled ? "sampled solid" : "analytical-radius tessellation")+"; a,b,c="+lengths.join(",")
        +"; reachable rho="+set(reachable)+"; full pointing rho="+set(full));
      const url = URL.createObjectURL(new Blob([text],{type:"text/plain"}));
      const link = document.createElement("a");
      link.download = "pointing-"+mode+"-"+(isSampled ? "sampled" : "analytical")+".obj";
      link.href = url;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url),1000);
    };

    function outgoingRequest(){
      const state=readState(),q=requestFor(state);
      if(route.value!=="limited"||experiment?.active())return q;
      const evidence=limitedEvidence(state.lengths,state.target,state.direction).evidence;
      return pointEvidence.linked(q,evidence);
    }
    return {update,updateReadout,draw,is3d:() => experiment?.active()?experiment.is3D():route.value!=="section",
      request:outgoingRequest,syncStudyLinks:()=>experiment?.syncStudyLinks()??false};
  }
  return {init,drawSampleSection:section};
})();
