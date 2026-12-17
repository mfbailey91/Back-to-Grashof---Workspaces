/* Keep workspace meshes keyed by arm geometry, with the query as an overlay. */
"use strict";
const LabWorkspaceView = (() => {
  const display = {reachable:"Reachable",full_pointing:"Full pointing",combined:"Combined"};
  const fmt = value => Number(value.toFixed(6)).toString();
  const set = bands => bands.map(([lo,hi]) => lo===hi
    ? "{"+fmt(lo)+"}" : "["+fmt(lo)+", "+fmt(hi)+"]").join(" ∪ ") || "∅";
  const modeLayers = (layers,mode) => mode==="combined" ? layers : {[mode]:layers[mode]};

  function section(g,w,h,reachable,full,{extent,target,targetMarker},mode) {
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
    g.beginPath();
    g.moveTo(10,center[1]); g.lineTo(w-10,center[1]);
    g.moveTo(center[0],10); g.lineTo(center[0],h-10);
    g.strokeStyle = "#6e8794";
    g.lineWidth = .8;
    g.setLineDash([3,4]);
    g.stroke();
    g.setLineDash([]);
    WorkspaceMeshView.mark(g,center,"#263c50",2.2);
    const projected = [center[0]+target[0]*scale,center[1]-target[1]*scale];
    if (targetMarker) targetMarker(g,projected);
    else WorkspaceMeshView.mark(g,projected,"#c57524",4);
    if (mode==="full_pointing" && !full.length) WorkspaceMeshView.label(g,w,h,"∅ Full-pointing set");
    g.restore();
  }

  function init(readState,renderLab,targetMarker) {
    const lookup = id => document.getElementById(id);
    const cache = new Map();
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
      catch (error) { profileError="Invalid Work 02C request. "+error.message; }
    }
    let stops=linkedRequest?.limits || UruModel.profiles.sector,limitRecord=null,idealRecord=null;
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
      paneTitle.textContent=active?"Joint-limited":"Workspace";
      document.body.classList.toggle("uru-comparison",active&&parameters.get("lab")==="v2");
    }
    updateLayout();
    const geometryKey = lengths => lengths.join(",");
    const work02Lengths=[1,1,.25];
    const sameVector=(left,right,tolerance=2e-12)=>Boolean(left&&right)&&
      left.length===right.length&&left.every((value,index)=>
        Math.abs(value-right[index])<=tolerance*Math.max(1,Math.abs(value),Math.abs(right[index])));
    const profileName=limits=>Object.keys(UruModel.profiles).find(
      name=>JSON.stringify(UruModel.profiles[name])===JSON.stringify(limits))||"custom";
    function requestFor(state=readState()){
      const match=sameVector(state.lengths,work02Lengths,0)?{id:"W"}:preset(state.lengths);
      const sameLengths=linkedRequest&&sameVector(state.lengths,linkedRequest.lengths);
      const sameTarget=linkedRequest&&sameVector(state.target,linkedRequest.target);
      const sameDirection=linkedRequest&&sameVector(state.direction,linkedRequest.direction);
      return UruRequest.create({
        geometry_id:match?.id||"custom",lengths:state.lengths,
        target:sameTarget?linkedRequest.target:state.target,
        direction:sameDirection?linkedRequest.direction:state.direction,target_provenance:sameTarget?
          linkedRequest.target_provenance:"derived-slider",
        direction_provenance:sameDirection?linkedRequest.direction_provenance:"derived-slider",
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
      const key=JSON.stringify([UruModel.version,lengths,stops,requestedResolution,requestedDirections]);
      if(limitRecord?.key!==key){
        limitRecord={key};
        try {
          if(profileError)throw Error(profileError);
          limitRecord.model=UruModel.fields(lengths,stops);
          limitRecord.mesh=UruModel.build(lengths,stops,requestedResolution,requestedDirections);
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
      UNKNOWN:"Unresolved",NO:"Unreachable",YES:"Reachable"};
    function setState(element,kind,label){
      element.dataset.kind=kind;element.textContent=label||classificationLabel[kind]||kind;
    }
    function metricMarkup(mesh,reference){
      return ["reachable","full_pointing"].map((key,index)=>{
        const value=mesh[key].volume,base=reference[key].volume;
        const relative=mesh===reference||base<=0?"":
          "<em>"+Number((100*value/base).toFixed(2))+"% kept</em>";
        const label=index?(mesh.meta.full_status==="PROVED_EMPTY"?"Full · proved empty":
          ["UNKNOWN","SAMPLED_CANDIDATE"].includes(mesh.meta.full_status)?"Full · unresolved":
          "Full pointing"):"Reachable · direct position";
        const displayed=value>0?Number(value.toPrecision(4)).toString():"0";
        return "<div><span>"+label+" · u³</span><b>"+displayed+"</b>"+relative+"</div>";
      }).join("");
    }
    function limitedEvidence(lengths,target,direction){
      const rec=limitMesh(lengths);
      if(!rec.mesh||!rec.model)return {rec};
      const solved=solveRequest(lengths,target,direction,stops);
      const request=solved.result;
      // Keep the authored position used by the direction solver. The Lab may
      // reconstruct a slightly different vector when it restores sliders.
      target=solved.request.target;
      const position=globalThis.UruPosition?.decide
        ? UruPosition.decide(lengths,target,stops,{directionCount:requestedDirections})
        : {decision:"UNKNOWN",reason:"Direct position solver unavailable"};
      let full="UNKNOWN",proof=null;
      if(rec.model.fiveStopExclusion&&globalThis.UruPosition?.fiveStopFullExclusion){
        try { proof=UruPosition.fiveStopFullExclusion(lengths,stops,target); }
        catch { proof=null; }
      }
      const evidence=UruModel.targetEvidence(rec.model.classify(target,position),position,proof,request);
      if(proof?.full_pointing==="NO"||rec.model.fullExclusion||request.status==="NO")full="NO";
      else if(evidence.classification==="FULL")full="YES";
      else if(evidence.classification==="PARTIAL"||evidence.classification==="NONE")full="NO";
      return {rec,request,position,proof,evidence,full};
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
        download.disabled=!item.mesh||!ideal.mesh;
        download.textContent="Export limited OBJ";
        return;
      }
      download.textContent = isSampled ? "Export sampled OBJ" : "Export analytical OBJ";
    }

    function updateReadout() {
      const {lengths,target,direction} = readState();
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const record = recordFor(lengths);
      if(route.value==="limited"){
        const {rec,request,position,proof,evidence,full}=limitedEvidence(lengths,target,direction);
        const ideal=idealMesh(lengths);
        if(!rec.mesh||!ideal.mesh){readout.textContent=rec.error||ideal.error;return;}
        setState(idealState,ideal.model.classify(target));
        setState(limitedState,evidence.classification,evidence.classification==="UNKNOWN"?
          (evidence.position.decision==="YES"?"Reachable · coverage open":"Reach unresolved"):
          evidence.classification==="PARTIAL"&&proof?.full_pointing==="NO"?"Full pointing excluded":undefined);
        idealStats.innerHTML=metricMarkup(ideal.mesh,ideal.mesh);
        limitedStats.innerHTML=metricMarkup(rec.mesh,ideal.mesh);
        const label=stops.map((t,i)=>"q"+(i+1)+" "+(t?t.join("…")+"°":"free")).join(" · ");
        readout.textContent="Work 02C · Only this panel applies stops. "+label+". Position "+evidence.position.decision+
          " ("+evidence.position.basis.replaceAll("_"," ")+
          (evidence.position.direct_decision!==evidence.position.decision?
            ", direct search "+evidence.position.direct_decision:"")+")"+
          " · requested direction "+request.status+" · full pointing "+full+". "+
          UruRequest.enclosureReadout(position)+UruRequest.unresolvedReadout(evidence)+UruRequest.meshReadout(rec.mesh.meta)+
          (proof?.full_pointing==="NO"?"Exact five-stop proof excludes full pointing. ":
            rec.mesh.meta.full_status==="PROVED_EMPTY"?(rec.mesh.meta.full_exclusion||"Full pointing excluded")+". ":
            rec.model.requireIK?"Sampled full pointing is provisional. ":"Analytical wrist test. ")+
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
        const limitedPose=solveRequest(lengths,target,direction,stops).result;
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
      const {lengths} = readState(), mode = visibleLayer();
      if(route.value==="limited"){
        const rec=limitMesh(lengths);
        if(!rec.mesh)return;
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

    return {update,updateReadout,draw,is3d:() => route.value!=="section",request:requestFor};
  }
  return {init};
})();
