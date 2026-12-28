/* Opt-in bindings for the native Pointing Lab comparison panes. */
"use strict";
globalThis.Uru02F2Lab=(()=>{
  const M=globalThis.Uru02F2State;
  const query=new URLSearchParams(location.search);
  const pointwise=globalThis.Uru02F3UI?.active()===true;
  const spatial=globalThis.Uru02F4UI?.active()===true;
  const matches=()=>query.get("lab")==="v2"&&query.get("family")==="A"&&
    query.get("workspace")==="limited"&&(query.get("experiment")==="02f2"||pointwise);
  const $=id=>document.getElementById(id);
  let lab=null;
  function save(name,value,type){
    const object=URL.createObjectURL(new Blob([value],{type}));
    const link=document.createElement("a");
    link.download=name;link.href=object;link.click();
    window.setTimeout(()=>URL.revokeObjectURL(object),5000);
  }
  function describe(row,state,error){
    if(!row)return state==="unavailable"?(error||"Calculation required"):"Awaiting checked position";
    if(row.status==="YES")return row.strict_status==="YES"?"Reachable · proved":"Reachable · verified numerical pose";
    if(row.status==="NO")return "Excluded · proved";
    if(row.status==="CONFLICT")return "Conflict · proof review required";
    return "Open · unresolved";
  }
  const pretty=x=>M.numeric(x).toPrecision(12).replace(/(?:\.0+|(?<=\.\d*?)0+)$/,"");
  function attach(host){
    if(!matches())return null;
    const {readState,renderLab,contextFor,drawSection,targetMarker}=host;
    let model=null, setters=null, draft=false, queued=false, starting=false;
    let pendingError="",importedEvidence=null,importedSelection=null,importedGrid=null,importedIdentities=null;
    let studyUnits=null,studyCheck="",gridCheck="",identityCheck="",studyProvenance="";
    let studyCamera=null,configuredPlane=null;
    let phase=null, displayedIndex=null, pendingVolume=null, selectedWitness=null, linkedDirection=null;
    let lastSource=null,atlasView=null;
    const I=Uru02F2Inspection;
    const toolbar=$("workspaceRoute").closest(".workspace-controls");
    const controls=document.createElement("form");
    controls.id="f2Profile";
    controls.className="workspace-controls";
    controls.setAttribute("aria-label","Physical joint limits");
    controls.innerHTML='<div id="f2StopRows"></div><div id="f2AngleUnits">Physical travel · degrees</div>'
      +'<button id="f2ApplyProfile" type="submit">Apply limits</button>'
      +'<button id="f2UndoProfile" type="button">Undo limit edit</button>'
      +'<button id="f2ResetProfile" type="button">Restore released limits</button>'
      +'<button id="f2PinReceipt" type="button">Export point receipt</button>'
      +'<button id="f2StopGrid" type="button">Stop calculation</button>'
      +'<button id="f2ResumeGrid" type="button">Resume grid</button>';
    toolbar.after(controls);
    const atlasControls=document.createElement("div");
    atlasControls.className="workspace-controls";
    atlasControls.id="f2AtlasControls";
    atlasControls.innerHTML='<label>Sample view <select id="f2Display"><option value="section">Section</option><option value="volume">Linked 3D volume</option></select></label>'
      +'<label>Plane <select id="f2Plane"><option value="x">YZ</option><option value="y">XZ</option><option value="z">XY</option></select></label>'
      +'<label>Physical offset <input type="number" id="f2Offset" step="any" value="0"></label>'
      +'<label>Resolution <select id="f2Resolution"><option value="27">27</option><option value="41">41</option></select></label>'
      +'<label>Common half-span <input id="f2Span" type="number" min="0" step="any" placeholder="Link sum"></label>'
      +'<label><input type="checkbox" id="f2Clip"> Clip on plane</label>'
      +'<button id="f2SetReference" type="button">Use current profile as reference</button>';
    controls.after(atlasControls);
    const studyTools=document.createElement("div");
    studyTools.id="f2StudyTools";
    studyTools.className="workspace-controls";
    studyTools.innerHTML='<button id="f2ExportStudy" type="button">Export study JSON</button>'
      +'<label>Import study <input id="f2StudyInput" type="file" accept="application/json,.json"></label>'
      +'<div id="f2StudyReadout" class="readout" role="status"></div>';
    atlasControls.after(studyTools);
    let interrupted=false;
    window.addEventListener("pagehide",()=>{interrupted=model?.suspend()??false;});
    window.addEventListener("pageshow",event=>{
      if(event.persisted&&interrupted)void model?.reopen();
      interrupted=false;
    });
    const compareLink=$("uruCompare");
    const meshLabel=compareLink.textContent;
    const editorLink=$("uruProfile");
    editorLink.addEventListener("click",event=>{
      if(!active()||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      event.preventDefault();
      controls.scrollIntoView({block:"start"});
      fields(0).enable.focus({preventScroll:true});
    });
    const inspection=document.createElement("div");
    inspection.className="workspace-controls";
    inspection.id="f2Inspection";
    inspection.innerHTML='<table aria-label="Selected sample"><thead><tr><th>Target</th><th>Inspected center</th><th>Position</th><th>Proof grade</th></tr></thead>'
      +'<tbody><tr><td id="f2TableTarget"></td><td id="f2TableCenter"></td><td id="f2TableStatus"></td><td id="f2TableStrict"></td></tr></tbody></table>'
      +'<label>Center index <input id="f2CenterIndex" type="number" step="1" min="0"></label>'
      +'<button id="f2UseCenter" type="button">Inspect center</button>'
      +'<button id="f2PrevCenter" type="button" aria-label="Previous center">←</button>'
      +'<button id="f2NextCenter" type="button" aria-label="Next center">→</button>';
    $("workread").after(inspection);
    $("workspace").tabIndex=0;
    const group=$("workspaceGroup");
    const newModes=[["removed","Removed centers"],["open","Open and unresolved centers"]].map(([value,label])=>{
      const option=new Option(label,value);group.add(option);return option;
    });
    const ids=(i,end)=>i===3&&end!=="enable"?"f2Wrist"+(end==="low"?"Lower":"Upper"):
      "f2Q"+(i+1)+({enable:"Enable",low:"Lower",high:"Upper"})[end];
    UruRequest.installStopEditor($("f2StopRows"),{ids,identify:true,controls:i=>
      ' <button type="button" data-f2-lock="'+i+'">Lock at lower stop</button>'+
      ' <button type="button" data-f2-restore="'+i+'">Restore interval</button>'});
    const fields=i=>UruRequest.stopControls($,i,ids);
    const edits=Array.from({length:5},()=>new Set());
    const priorIntervals=M.clone(M.defaults);
    let unsupported=new Set();
    function editableRow(i){
      const {enable,low,high}=fields(i),locked=unsupported.has(i);
      enable.disabled=locked;
      low.disabled=high.disabled=locked||!enable.checked;
      const row=controls.querySelector('[data-f2-joint="'+(i+1)+'"]');
      row.querySelector("[data-f2-lock]").disabled=locked||!enable.checked;
      row.querySelector("[data-f2-restore]").disabled=locked;
    }

    const active=()=>$("workspaceRoute").value==="limited";
    const physicalInspector=I.create({contextFor,readState,onHeading:changeHeading,onWitness:id=>{
      selectedWitness=id;notify();
    }});
    function clearHeadingLabel(){
      $("workspaceHeadingEvidence").dataset.f2Status="MISSING";
      $("workspaceHeadingEvidence").textContent="No heading selected";
    }
    function changeHeading(d){
      if(!model)return;
      linkedDirection=I.unit(d);
      if(linkedDirection)setters.setDirection(linkedDirection);
      selectedWitness=null;lastSource=null;
      delete $("arm").dataset.f2WitnessId;
      if(d===null){
        clearHeadingLabel();
        if(pointwise){
          $("arm").dataset.f2Assembly="false";
          $("arm").dataset.assembled="false";
        }
      }
      void model.setHeading(d,{defer:draft});notify();
    }
    function chosen(s){
      const options=I.possibilities(s);
      const witness=options.find(w=>w.witness_id===selectedWitness)??
        (pointwise&&lastSource?options.find(w=>M.stable(w.source)===M.stable(lastSource)):null)??options[0]??null;
      if(pointwise&&witness)lastSource=witness.source;
      return witness;
    }
    function directionRecord(s){
      return {heading:s?.heading?s.headingRecord?.heading:null,coverage:s?.coverageRecord??s?.record?.full_pointing,
        state:s?.headingState??"idle",requested:s?.heading};
    }
    function directionPresentation(){
      return active()?directionRecord(snapshot()):null;
    }

    const research=spatial&&["02f5","02f5a","02f5b"].includes(query.get("research"));
    const endpoint=research?query.get("research"):spatial?"02f4":pointwise?"02f3":"02f2";
    const transport=()=>M.transport(()=>spatial?globalThis.uru02f4Replay:globalThis.uru02f2Replay,
      location.protocol,endpoint);
    const is3D=()=>model?.view().plane.axis==="volume";
    const axes=axis=>[0,1,2].filter(i=>"xyz"[i]!==axis);
    const resolvedSpec=()=>({
      axis:$("f2Plane").value,
      offset:configuredPlane?.offset!==undefined?configuredPlane.offset:
        $("f2Offset").value===""?NaN:Number($("f2Offset").value),
      n:Number($("f2Resolution").value),
      ...(configuredPlane?.span!==undefined?{span:configuredPlane.span}:
        $("f2Span").value?{span:Number($("f2Span").value)}:{})
    });

    function describePlane(plane){
      if(plane.axis==="volume")return plane.n+"³ volume";
      return axes(plane.axis).map(i=>"XYZ"[i]).join("")+" · "+plane.axis.toUpperCase()+" = "+plane.offset;
    }
    const sectionRadii=(bands,offset)=>bands.filter(([_,hi])=>hi>=Math.abs(offset))
      .map(([lo,hi])=>[Math.sqrt(Math.max(0,(lo-offset)*(lo+offset))),Math.sqrt(Math.max(0,(hi-offset)*(hi+offset)))]);
    function changeView(forcePlane=false){
      if(!model)return;
      if(draft){pendingError="Apply the limits before changing the sample view.";notify();return;}
      try{
        const spec=resolvedSpec();
        if(!Number.isFinite(M.numeric(spec.offset)))throw new Error("Enter a finite physical offset.");
        if(spec.span!==undefined&&!(M.numeric(spec.span)>0))throw new Error("A common half-span must be positive.");
        const volume=!forcePlane&&$("f2Display").value==="volume";
        const volumeSpec={...spec,axis:"volume",offset:null};
        pendingError="";displayedIndex=null;pendingVolume=null;
        if(volume&&model.view().gridState==="pending"&&!is3D()&&model.view().plane.n===spec.n){
          pendingVolume=volumeSpec;notify();return;
        }
        void model.setPlane(volume?volumeSpec:spec,model.view().p.map(M.numeric));
        notify();
      }catch(error){pendingError=error.message;notify();}
    }
    $("f2Display").onchange=()=>changeView();
    $("f2Plane").onchange=()=>{if(is3D())notify();else changeView(true);};
    $("f2Offset").onchange=()=>{
      if(configuredPlane)delete configuredPlane.offset;
      if(is3D())notify();else changeView(true);
    };
    $("f2Resolution").onchange=()=>changeView();
    $("f2Span").onchange=()=>{
      if(configuredPlane)delete configuredPlane.span;
      changeView();
    };
    $("f2Clip").onchange=notify;
    $("f2SetReference").onclick=()=>{
      if(!draft&&model){
        void model.useReference();
        notify();
      }
    };
    function editor(){
      const s=model?.view(),profile=s?.stops??M.defaults,unit=s?.angles.units??"degrees";
      unsupported=new Set();
      $("f2AngleUnits").textContent="Physical travel · "+unit;
      profile.forEach((stop,i)=>{
        const {enable,low,high}=fields(i),simple=M.simple(stop);
        edits[i].clear();
        if(simple&&!M.ordered(stop[1],stop[0]))priorIntervals[i]=M.clone(stop);
        if(stop!==null&&!simple)unsupported.add(i);
        const values=simple?stop:priorIntervals[i];
        enable.checked=stop!==null;
        low.value=unsupported.has(i)?"":String(values[0]);
        high.value=unsupported.has(i)?"":String(values[1]);
        editableRow(i);
      });
      if(unsupported.size)pendingError="Imported disjoint components are retained. Their endpoints are read-only here.";
    }
    function pulse(){
      if(!queued){queued=true;requestAnimationFrame(()=>{queued=false;renderLab();});}
    }
    function snapshot(){
      if(!model)return null;
      const s=model.view();

      return {...s,record:draft?null:s.record,headingRecord:draft?null:s.headingRecord,
        coverageRecord:draft?null:s.coverageRecord,section:draft?null:s.section,
        counts:!draft&&s.section?M.counts(s.section):null,
        differences:!draft&&s.section?M.pairs(s.section,s.reference):null,
        poseDrawn:!draft&&s.record?.status==="YES"&&Boolean(s.record.witness)};
    }
    function setButtonStates(){
      if(!active())return;
      const s=snapshot();
      $("downloadWorkspaceMesh").textContent=is3D()?"Export volume CSV":"Export section CSV";
      $("downloadWorkspaceMesh").title="";
      $("downloadWorkspaceMesh").disabled=!s?.section;
      $("f2StopGrid").disabled=s?.gridState!=="pending";
      $("f2ResumeGrid").disabled=draft||!(["partial","canceled","unavailable"].includes(s?.gridState));
      $("f2PinReceipt").disabled=!s?.record;
      $("f2SetReference").disabled=draft||!s?.section?.complete;
      $("f2ExportStudy").disabled=draft||!s||spatial&&(
        s.pinState!=="ready"||Boolean(s.heading)&&s.headingState!=="ready"||
        !(s.headingRecord??s.record)?.study_point_json);
      $("f2UndoProfile").disabled=!(draft||s?.prior);
    }
    function notify(){
      const s=draft?null:model?.view();
      verifyImported(s);
      verifyStudyGrid(s);
      setButtonStates();researchGuide?.update();pulse();
      if(pendingVolume&&model?.view().gridState==="ready"){
        const spec=pendingVolume;pendingVolume=null;
        void model.setPlane(spec,model.view().p.map(M.numeric));
      }
    }
    function currentStudy(){
      if(!model)return null;
      const s=model.view();
      const chosenPlane=resolvedSpec();
      if(!Number.isFinite(M.numeric(chosenPlane.offset)))return null;
      const record=draft?null:(s.headingRecord??s.record),assembly=record?chosen(s):null;
      const selection=record&&assembly?{request_id:record.request_id,calculation_id:record.calculation_id,
        witness_id:assembly.witness_id,...(s.heading&&record.direction_evidence_hash?
          {direction_evidence_hash:record.direction_evidence_hash}:{})}:null;
      const reference=s.referenceInput;
      const grid=draft||s.plane.n!==chosenPlane.n?null:s.section?.grid;
      const studyGrid=grid?{id:grid.grid_id,ideal_id:grid.ideal_id,order:grid.order,total:grid.total,
        completed_ranges:s.section.complete?[[0,grid.total]]:completedRuns(s.section.rows),
        reference_id:s.reference?.grid.grid_id,grid_calculation_id:grid.grid_calculation_id,
        reference_calculation_id:s.reference?.grid.reference_calculation_id}:null;
      const atlas=atlasView?.save(s);
      return M.readStudy({
        ...(atlas?{atlas}:{}),
        schema:spatial?M.compactStudy:pointwise?M.pointwiseStudy:M.studyVersion,
        input:{...model.request(),heading:s.heading??null,units:studyUnits??"model"},
        view:{plane:chosenPlane,layer:group.value,mode:s.plane.axis==="volume"?"volume":"section",
          clip:$("f2Clip").checked,...(studyCamera?{camera:studyCamera}:{})},
        ...(reference?{reference}:{}),...(selection?{selection}:{}),...(studyGrid?{grid:studyGrid}:{}),
        ...(record?.identities&&(!s.heading||s.headingRecord)?{identities:record.identities}:{}),policy:{assisted:false}
      });
    }
    function updateStudyLink(){
      if(!active()){
        compareLink.textContent=meshLabel;compareLink.removeAttribute("title");
        return false;
      }
      let study;
      try{study=currentStudy();}catch(error){studyCheck=error.message;}
      if(!study){
        $("workspaceGallery").removeAttribute("href");
        compareLink.removeAttribute("href");
        editorLink.removeAttribute("href");
        return true;
      }
      if(spatial){
        const gallery=atlasView.gallery();
        gallery.searchParams.set("study",JSON.stringify(study));
        $("workspaceGallery").href=gallery.href;
        $("workspaceGallery").hidden=false;
        compareLink.href=gallery.href;
        compareLink.textContent="Compare full-pointing sections";
        compareLink.hidden=false;
        const edit=new URL(location.href);
        edit.hash="f2Profile";edit.searchParams.set("study",JSON.stringify(study));editorLink.href=edit.href;
        return true;
      }
      if(pointwise){
        $("workspaceGallery").hidden=true;
        compareLink.hidden=true;
        const edit=new URL(location.href);
        edit.hash="f2Profile";edit.searchParams.set("study",JSON.stringify(study));
        editorLink.href=edit.href;
        return true;
      }
      const link=new URL("workspace_atlas/index.html",location.href);
      link.searchParams.set("experiment","02f2");
      link.searchParams.set("study",JSON.stringify(study));
      $("workspaceGallery").href=compareLink.href=link.href;
      compareLink.textContent="Joint limits · compare URU sections";
      compareLink.title="Compare the checked sampled sections for this exact study.";
      const edit=new URL("index.html?lab=v2&family=A&workspace=limited&experiment=02f2#f2Profile",location.href);
      edit.searchParams.set("study",JSON.stringify(study));
      editorLink.href=edit.href;
      return true;
    }
    function configure(study,evidence=null,{external=false}={}){
      const {input,view,reference}=study;
      model?.dispose();
      model=null;draft=false;pendingError="";studyCheck="";gridCheck="";identityCheck="";
      $("arm").dataset.f2Assembly="false";
      $("arm").dataset.f2WitnessId="";
      $("arm").dataset.assembled="false";
      displayedIndex=null;pendingVolume=null;selectedWitness=null;
            const historical=pointwise&&study.schema==="uru.02f3.study.v1";
      studyProvenance=historical?"Historical 02F3.1 inputs replayed under 02F3A.1. The new results have their own proof identities.":"";
      importedEvidence=historical?null:evidence;
      importedSelection=historical?null:study.selection??null;
      importedGrid=study.grid??null;
      importedIdentities=historical?null:study.identities??null;
      studyUnits=input.units??null;
      linkedDirection=I.unit(input.heading);
      setters.setLengths(input.abc.map(M.numeric));
      setters.setTarget(input.p.map(M.numeric));
      if(linkedDirection)setters.setDirection(linkedDirection);
      if(view.camera)setters.setWorkspaceCamera(view.camera);
      $("f2Display").value=view.mode;
      const plane=view.plane.axis==="volume"?{...view.plane,axis:"x",offset:0}:view.plane;
      configuredPlane=M.clone(plane);
      $("f2Plane").value=plane.axis;
      $("f2Offset").value=String(M.numeric(plane.offset));
      $("f2Resolution").value=String(plane.n);
      $("f2Span").value=plane.span===undefined?"":String(M.numeric(plane.span));
      group.value=view.layer;
      $("f2Clip").checked=view.clip??false;
      const activePlane=view.mode==="volume"?{...plane,axis:"volume",offset:null}:plane;
      model=M.create({...input,plane:activePlane,reference,pointOnly:pointwise},transport(),notify);
      if(spatial)atlasView.restore(study.atlas);
      if(external)researchGuide?.acceptImport(study);
      editor();void model.refresh();
    }
    function start(options){
      if(starting)return;
      starting=true;setters=options;
      const {setTarget,setExample,setDirection}=options;
      if(query.has("study")){
        try{configure(M.readStudy(JSON.parse(query.get("study"))));return;}
        catch(error){draft=true;pendingError=error.message;studyCheck=error.message;}
      }
      const guided=globalThis.Uru02F5UI?.initialStudy();
      if(guided){configure(guided);return;}
      const initial=readState();
      if(!query.has("example")&&!query.has("lengths")&&!query.has("uru02b"))setExample("W");
      const now=readState();
      if(!query.has("target")&&!query.has("uru02b")&&M.vector(now.lengths,[1,1,.25]))setTarget(pointwise?[1,0,0]:[0,.5,1]);

      let stops=pointwise?Uru02F3UI.profile():M.defaults,heading=pointwise?[1,0,0]:null;
      try{
        if(query.has("stops"))stops=JSON.parse(query.get("stops"));
        M.checkProfile(stops);
        if(query.has("direction")){
          heading=query.get("direction").split(",").map(M.scalar);
          if(!I.unit(heading))throw new Error("Enter a nonzero physical direction.");
          linkedDirection=I.unit(heading);
          setDirection(linkedDirection);
        }
      }catch(error){draft=true;pendingError=error.message;stops=M.defaults;heading=null;}
      if(pointwise&&heading){linkedDirection=I.unit(heading);if(linkedDirection)setDirection(linkedDirection);}
      const initialState=readState();
      model=M.create({abc:initialState.lengths,p:initialState.target,stops,heading,pointOnly:pointwise},transport(),notify);
      editor();
      if(!draft)model.refresh();
      else if(initial.target)notify();
    }
    function update(){
      controls.hidden=!active();
      controls.style.display=active()?"":"none";
      atlasControls.style.display=inspection.style.display=active()&&!pointwise?"":"none";
      if(pointwise){
        $("f2StopGrid").hidden=$("f2ResumeGrid").hidden=$("downloadWorkspaceMesh").hidden=true;
      }
      for(const option of newModes){option.hidden=!active();option.disabled=!active();}
      studyTools.style.display=active()?"":"none";
      atlasView?.show(active());
      researchGuide?.show(active());
      if(!active()){
        if(newModes.some(option=>option.selected))group.value="combined";
        physicalInspector.render(null,null,false);return;
      }
      const current=readState();
      if(model){
        const s=model.view();

        if(!M.vector(current.lengths,s.abc)){
          displayedIndex=null;selectedWitness=null;
          const target=M.vector(current.target,s.p)?s.p:current.target;
          model.setGeometry(current.lengths,target,{defer:draft});
        }else if(!M.vector(current.target,s.p)){
          displayedIndex=null;selectedWitness=null;
          model.select(current.target,{defer:draft});
        }
        if(s.heading&&linkedDirection&&!M.vector(current.direction,linkedDirection)&&I.unit(current.direction)){
          linkedDirection=current.direction;
          selectedWitness=null;
          void model.setHeading(current.direction,{defer:draft});
        }
      }
      setButtonStates();
    }
    function nearest(grid,target){
      const L=M.span(grid),n=grid.n;
      const dimensions=grid.axis==="volume"?[0,1,2]:axes(grid.axis);
      return dimensions.reduce((index,axis,k)=>index+Math.max(0,Math.min(n-1,
        Math.floor((M.numeric(target[axis])+L)*n/(2*L))))*n**k,0);
    }
    function inspectIndex(index){
      const s=snapshot();
      if(!s||!setters)return;
      const grid=s.section?.grid??{...s.plane,abc:s.abc,total:s.plane.n**(s.plane.axis==="volume"?3:2)};
      const centerIndex=Math.max(0,Math.min(grid.total-1,index));
      const p=s.section?.rows[centerIndex]?.p??M.position(grid,centerIndex,true);
      setters.setTarget(p.map(M.numeric));model.select(p,{defer:draft});
      displayedIndex=centerIndex;notify();
    }
    function inspectStep(delta){
      const s=snapshot();
      if(s?.section)inspectIndex((displayedIndex??nearest(s.section.grid,s.p))+delta);
    }
    $("f2UseCenter").onclick=()=>{
      const field=$("f2CenterIndex");
      if(field.value&&field.checkValidity())inspectIndex(Number(field.value));
      else inspectStep(0);
    };
    $("f2PrevCenter").onclick=()=>inspectStep(-1);
    $("f2NextCenter").onclick=()=>inspectStep(1);
    $("workspace").addEventListener("keydown",event=>{
      if(!active()||!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(event.key))return;
      event.preventDefault();
      const delta=({ArrowLeft:-1,ArrowRight:1,ArrowUp:model?.view().plane.n,
        ArrowDown:-(model?.view().plane.n??27)})[event.key];
      inspectStep(delta);
    });
    function updateTable(s){
      if(!s)return;
      $("f2TableTarget").textContent=s.p.map(pretty).join(", ");
      const index=displayedIndex??(s.section?nearest(s.section.grid,s.p):null);
      const field=$("f2CenterIndex");
      field.max=String(s.plane.n**(s.plane.axis==="volume"?3:2)-1);
      if(document.activeElement!==field&&index!==null)field.value=String(index);
      const item=index===null?null:s.section?.rows[index];
      const coords=item?.p??(index!==null&&s.section?M.position(s.section.grid,index,true):null);
      $("f2TableCenter").textContent=coords?
        (M.vector(coords,s.p)?"":"Nearest center · ")+coords.map(pretty).join(", "):"—";
      $("f2TableStatus").textContent=item?M.getDisplay(item):"MISSING";
      $("f2TableStrict").textContent=item?.strict_status??"—";
    }
    function renderReadout(){
      const s=snapshot(), r=s?.record, reach=$("workspaceReachEvidence"), limited=$("workspaceLimitedState");
      const effective=pointwise?(s?.headingRecord??r)?.position_evidence??r:r;
      const implied=effective?.method?.startsWith("implied-by-");
      const label=draft?"Limits edited · apply to calculate":implied?"Reachable · implied by checked pointing":
        describe(effective,s?.pinState,s?.pinError);
      reach.textContent=label+(effective?" · "+effective.method:"");
      reach.dataset.f2Status=effective?.status??"MISSING";
      reach.dataset.f2Strict=effective?.strict_status??"OPEN";
      reach.dataset.f2RequestId=r?.request_id??"";
      limited.textContent=label;
      limited.dataset.kind=r?.status??"UNKNOWN";
      $("f2StudyReadout").textContent=[studyCheck,gridCheck,identityCheck,studyProvenance].filter(Boolean).join(" ");
      const {heading,coverage,state}=directionRecord(s);
      const pending=state==="pending";
      const fill=(id,record,fallback,missing="OPEN")=>{
        const item=$(id),grade=record?.status??missing;
        item.dataset.f2Status=grade;
        item.textContent=grade+" · "+(record?.reason??(r?.strict_status==="NO"?"Excluded by position proof":fallback));
      };
      if(s?.heading)fill("workspaceHeadingEvidence",heading,pending?"Checking the requested heading":
        s?.headingError||"No checked requested heading",
        spatial&&["unavailable","idle"].includes(state)?"UNCOMPUTED":"OPEN");
      else clearHeadingLabel();
      fill("workspaceFullEvidence",coverage,pending?"Checking directional evidence":"No full-direction certificate",
        spatial&&s?.pinState==="unavailable"?"UNCOMPUTED":"OPEN");
      physicalInspector.render(s,chosen(s),true);
      if(spatial){
        atlasView.update(s);
        $("workspaceIdealStats").replaceChildren();
        $("workspaceLimitedStats").replaceChildren();
        return;
      }
      const n=s?.plane.n??27,plane=s?.plane??{axis:"x",offset:0,n};
      const cardinality=n**(plane.axis==="volume"?3:2);
      const totals=s?.counts;
      updateTable(s);
      $("workread").textContent=pendingError||(pointwise?"Fixed-tip pointing study · see the verified direction sphere and circle.":(
        draft?"The current edit needs a fresh check.":
        s?.gridState==="unavailable"?s.gridError:
        totals?describePlane(plane)+" · "+n+(plane.axis==="volume"?"³":" × "+n)+" sampled centers"
          +(s.differences.comparable?" · "+s.differences.lost.length+" lost · "+s.differences.gains.length+
            " gained · "+(s.differences.retained.length+s.differences.stillExcluded.length)+" unchanged · "+
            s.differences.unresolved.length+" unresolved pairs versus reference.":".")+
          " Center decisions apply at the plotted points.":"Checking "+describePlane(plane)+"."));
      if(pendingVolume)$("workread").textContent+=" The volume is queued after this section.";
      if(s?.referenceState==="unmatched")$("workread").textContent+=" Choose a common half-span to compare these geometries.";
      if(s?.referenceState==="pending")$("workread").textContent+=" Checking the reference on this lattice.";
      if(s?.referenceState==="unavailable")$("workread").textContent+=" The reference needs a matching calculation.";
      if(plane.axis!=="volume"&&s&&M.numeric(s.p["xyz".indexOf(plane.axis)])!==M.numeric(plane.offset))
        $("workread").textContent+=" The marker is projected onto this plane. Its physical target stays fixed.";
      if(group.value==="full_pointing")$("workread").textContent+=" The limited full-pointing layer is uncomputed.";
      $("workspaceLimitedStats").innerHTML=totals?
        "<div><span>Reachable centers</span><b>"+totals.YES+"</b></div><div><span>Excluded inside ideal</span><b>"
        +totals.NO+"</b></div><div><span>Open</span><b>"+totals.OPEN+"</b></div><div><span>Missing</span><b>"
        +totals.MISSING+"</b></div><div><span>Conflict</span><b>"+totals.CONFLICT+"</b></div>":"";
      if(totals&&totals.MISSING)$("workread").textContent+=" "+(cardinality-totals.MISSING)+" of "+cardinality+" center checks completed.";
      const ideal=s?.reference&&M.vector(s.reference.grid.abc,s.abc)?M.counts(s.reference):totals;
      $("workspaceIdealStats").innerHTML=ideal?
        "<div><span>Inside ideal shell</span><b>"+(cardinality-ideal.OUTSIDE_IDEAL-ideal.MISSING)+"</b></div><div><span>Outside ideal</span><b>"
        +ideal.OUTSIDE_IDEAL+"</b></div>":"";
      $("workspaceIdealState").textContent="Ideal shell · "+describePlane(plane);
      $("workspaceIdealStats").title=s?.reference?"Comparison baseline "+s.reference.grid.stops.map((q,i)=>
        "Q"+(i+1)+" "+(q===null?"free":JSON.stringify(q))).join(" · "):"";
    }
    function draw(g,w,h,camera){
      studyCamera=camera;
      const read=readState(), s=snapshot(), L=read.lengths.reduce((sum,value)=>sum+value,0);

      if(spatial){
        atlasView.render(contextFor($("workspaceIdeal")),{context:g,width:w,height:h},s);
        return;
      }
      const extent=1.12*Math.max(L,M.numeric(s?.plane.span??0),Math.hypot(...read.target));
      const {reachable,full}=PointingMath.workspaceIntervals(...read.lengths);
      const ideal=contextFor($("workspaceIdeal")),plane=s?.plane??{axis:"x",offset:0,n:27};
      const mode=group.value;
      const removed=new Set(s?.differences?.lost??[]);
      const visible=row=>mode==="removed"?removed.has(row.index):
        mode==="open"?["OPEN","CONFLICT"].includes(row.status):mode==="reachable"?row.status==="YES":true;
      const samples=s?.section;
      if(plane.axis==="volume"){
        const opt={extent,target:read.target,cutaway:$("workspaceCutaway").checked,wire:$("workspaceWire").checked,
          clip:$("f2Clip").checked?{axis:"xyz".indexOf($("f2Plane").value),offset:M.numeric(resolvedSpec().offset)}:null};
        const idealMode=["combined","reachable","full_pointing"].includes(mode)?mode:"reachable";

        WorkspaceMeshView.draw(ideal.context,ideal.width,ideal.height,camera,{reachable,full_pointing:full},
          idealMode,{...opt,targetMarker});
        const picked=WorkspaceMeshView.drawSamples(g,w,h,camera,mode==="full_pointing"?null:samples,
          {...opt,filter:visible,highlight:removed});
        phase={w,h,extent,plane,picked};
      }else{
        const shown=axes(plane.axis),offset=M.numeric(plane.offset);
        const common={extent,target:shown.map(i=>read.target[i]),targetMarker,
          projected:read.target["xyz".indexOf(plane.axis)]!==offset};
        drawSection(ideal.context,ideal.width,ideal.height,sectionRadii(reachable,offset),sectionRadii(full,offset),
          common,["combined","reachable","full_pointing"].includes(mode)?mode:"reachable");
        const overlay=samples&&mode!=="full_pointing"?{...samples,rows:samples.rows.map(row=>row&&visible(row)?row:null)}:null;
        drawSection(g,w,h,[],[],{...common,samples:overlay,removed},"reachable");
        phase={w,h,extent,plane};
      }
      if(mode==="full_pointing")WorkspaceMeshView.label(g,w,h,"Limited full pointing · uncomputed");
      else if(mode==="removed"&&samples&&!s?.differences?.comparable)WorkspaceMeshView.label(g,w,h,"Matched reference unavailable");
      else if(!samples)WorkspaceMeshView.label(g,w,h,draft?"Apply limits to calculate.":
        s?.gridState==="unavailable"?"Calculation required":s?.gridState==="canceled"?"Calculation paused":"Checking samples…");
    }
    function presentation(){
      if(!active())return null;
      const {lengths,target,direction}=readState();
      const s=snapshot(),w=chosen(s);
      const status=s?.record?.status??"MISSING";
      if((status!=="YES"&&!(pointwise&&s?.headingRecord?.heading?.status==="YES"))||
          !w||!M.vector(s.record.p,target)||!M.vector(lengths,s.abc))
        return {pose:{valid:false,W:[0,0,0]},target,direction,kind:"unavailable"};
      const k=PointingMath.sourceFK(...lengths,w.source);
      const requested=I.unit(s.heading);
      const verifiedHeading=Boolean(w.direction_residuals);
      return {pose:{...k,jointAngles:w.source,valid:true,positionError:Math.hypot(...k.P.map((x,i)=>x-target[i]))},
        target,direction:k.d,kind:verifiedHeading?"heading-witness":"witness",witness:w,
        ...(requested&&!verifiedHeading?{otherHeading:requested}:{})};
    }
    function readArm(){
      if(!active()){
        delete $("arm").dataset.f2Assembly;delete $("arm").dataset.f2WitnessId;return;
      }
      const shown=presentation(),r=snapshot()?.record,w=shown?.witness;
      $("arm").dataset.f2Assembly=w?"true":"false";
      $("arm").dataset.f2WitnessId=w?.witness_id??"";
      $("arm").dataset.assembled=String(Boolean(w));
      $("arm").dataset.decision=r?.status??"OPEN";
      $("arm").dataset.verified=String(Boolean(w));
      $("armread").textContent="P = ("+shown.target.map(pretty).join(", ")+") · "+
        (w?(shown.kind==="heading-witness"?"Verified pose for the requested heading":
          shown.otherHeading?"Verified position-only pose · requested heading shown separately":"Verified physical witness")+
          " · "+w.physical.map((x,i)=>"Q"+(i+1)+" "+pretty(x*180/Math.PI)+"°").join(" · ")+
          " · dual FK "+w.fk_error.toExponential(2)+" / "+w.independent_error.toExponential(2):
          describe(r,snapshot()?.pinState,snapshot()?.pinError));
    }
    function exportSection(){
      const s=snapshot();
      if(s?.section&&!pointwise)save("URU-02F2-"+s.plane.axis+"-"+s.plane.n+".csv",M.csv(s.section,s.reference),"text/csv");
    }
    function dirty(i,key){
      edits[i].add(key);
      pendingVolume=null;selectedWitness=null;
      if(!draft)model?.cancel();
      draft=true;pendingError="";notify();
    }
    for(let i=0;i<5;i++){
      const group=fields(i);
      for(const key of ["enable","low","high"])group[key].addEventListener("input",()=>{
        editableRow(i);dirty(i,key);
      });
      controls.querySelector('[data-f2-lock="'+i+'"]').onclick=()=>{
        if(!group.low.value||!group.high.value){pendingError="Enter both endpoints before locking.";notify();return;}
        if(group.enable.checked&&!M.ordered(group.high.value,group.low.value)){
          priorIntervals[i]=[M.scalar(group.low.value),M.scalar(group.high.value)];
        }
        group.high.value=group.low.value;dirty(i,"high");
      };
      controls.querySelector('[data-f2-restore="'+i+'"]').onclick=()=>{
        group.enable.checked=true;
        [group.low.value,group.high.value]=priorIntervals[i].map(String);
        editableRow(i);
        for(const key of ["enable","low","high"])dirty(i,key);
      };
    }
    controls.onsubmit=event=>{
      event.preventDefault();
      if(!model)return;
      try{
        const s=model.view(),stops=M.clone(s.stops);
        for(let i=0;i<5;i++){
          if(unsupported.has(i)||!edits[i].size)continue;
          const row=fields(i);
          const previous=s.stops[i];
          if(!row.enable.checked){
            if(M.simple(previous)&&!M.ordered(previous[1],previous[0]))priorIntervals[i]=M.clone(previous);
            stops[i]=null;
          }else{
            stops[i]=["low","high"].map((key,j)=>M.simple(previous)&&!edits[i].has(key)?
              previous[j]:M.scalar(row[key].value));
          }
        }
        M.checkProfile(stops,s.angles);
        draft=false;pendingError="";
        if(M.stable(stops)===M.stable(s.stops)&&(!s.record||!s.section?.complete))model.refresh();
        else model.setProfile(stops,s.angles);
        editor();notify();
      }catch(error){draft=true;pendingError=error.message;notify();}
    };
    $("f2ResetProfile").onclick=()=>{
      if(!model)return;
      draft=false;pendingError="";
      model.setProfile(pointwise?Uru02F3UI.profile():M.defaults,{});editor();notify();
    };
    $("f2UndoProfile").onclick=()=>{
      const edit=draft;
      draft=false;pendingError="";
      if(!edit)model?.undo();
      else if(!model?.view().record)model?.refresh();
      editor();notify();
    };
    $("f2StopGrid").onclick=()=>model?.cancel();
    $("f2ResumeGrid").onclick=()=>model?.resume();
    function verifyImported(s){
      if(!s?.record||s.heading&&["idle","pending"].includes(s.headingState))return;
      const record=s.headingRecord??s.record;
      const matches=expected=>expected.request_id===record.request_id&&expected.calculation_id===record.calculation_id&&
        (!expected.direction_evidence_hash||expected.direction_evidence_hash===record.direction_evidence_hash);
      const witness=expected=>matches(expected)&&I.possibilities(s).some(w=>w.witness_id===expected.witness_id);
      if(importedSelection){
        if(witness(importedSelection))selectedWitness=importedSelection.witness_id;
        else studyCheck="The saved assembly identity is unavailable for this checked request.";
        importedSelection=null;
      }
      if(importedIdentities){
        if(M.stable(importedIdentities)!==M.stable(record.identities)){
          identityCheck="The saved point, heading or full-pointing identity changed. Showing independently checked evidence.";
        }
        importedIdentities=null;
      }
      if(!importedEvidence)return;
      const expected=importedEvidence;
      importedEvidence=null;
      const valid=typeof expected.receipt_json==="string"&&expected.receipt_json===record.receipt_json&&matches(expected);
      if(!valid){studyCheck="The imported receipt changed or belongs to another request. Showing independently checked evidence.";return;}
      if(expected.witness_id&&!witness(expected)){
        studyCheck="The imported assembly is unavailable. Showing independently checked evidence.";return;
      }
      if(expected.witness_id)selectedWitness=expected.witness_id;
      studyCheck="Study reopened with the same checked point receipt.";
    }
    function verifyStudyGrid(s){
      if(!importedGrid||!s||s.gridState==="idle"||s.gridState==="pending")return;
      if(importedGrid.reference_id&&["idle","pending"].includes(s.referenceState)&&s.section?.complete)return;
      const expected=importedGrid,grid=s.section?.grid;
      importedGrid=null;
      if(!grid||!s.section.complete){
        gridCheck="The saved section is incomplete or unavailable. Missing centers remain unverified.";return;
      }
      const fresh=grid.grid_id===expected.id&&grid.ideal_id===expected.ideal_id&&
        grid.order===expected.order&&grid.total===expected.total&&
        (!expected.reference_id||s.reference?.grid.grid_id===expected.reference_id)&&
        (!expected.grid_calculation_id||grid.grid_calculation_id===expected.grid_calculation_id)&&
        (!expected.reference_calculation_id||s.reference?.grid.reference_calculation_id===expected.reference_calculation_id);
      if(!fresh){
        gridCheck="The saved grid identity changed or its reference is unavailable. Only reopened results are shown.";return;
      }
      if(M.stable(expected.completed_ranges)!==M.stable([[0,grid.total]])){
        gridCheck="The saved completion mask was partial. The table shows the newly checked centers.";
      }
    }
    function completedRuns(rows){
      const runs=[];
      let start=null;
      for(let i=0;i<=rows.length;i++){
        if(rows[i]&&start===null)start=i;
        if(!rows[i]&&start!==null){runs.push([start,i]);start=null;}
      }
      return runs;
    }
    function exportStudy(){
      const study=currentStudy(),s=snapshot();
      if(!study||!s||draft)return;
      const r=s.headingRecord??s.record,w=chosen(s);
      if(spatial&&(!r?.study_point_json||s.pinState!=="ready"||
          Boolean(s.heading)!==Boolean(r.heading)||s.heading&&s.headingState!=="ready"))return;
      const result={
        ...study,policy:{assisted:false},
        ...(r?{evidence:{request_id:r.request_id,profile_id:r.profile_id,calculation_id:r.calculation_id,
          evidence_hash:r.evidence_hash,direction_evidence_hash:r.direction_evidence_hash,
          engine:r.engine,...(w?{witness_id:w.witness_id}:{}),
          ...(spatial?{point_json:r.study_point_json}:{
            receipt_json:r.receipt_json,
            ...(pointwise&&r.effective_full_json?{sphere_json:r.effective_full_json}:{})
          })}}:{})
      };
      const content=JSON.stringify(result,null,2)+"\n";
      if(spatial&&(new Blob([content]).size>16*1024*1024||
          new Blob([JSON.stringify({numeric:"binary64",study:result})]).size>2*1024*1024)){
        studyCheck="Study exceeds the 2 MiB live transfer or 16 MiB file limit.";
        notify();return;
      }
      save(spatial?"URU-02F4B-study.json":pointwise?"URU-02F3A-study.json":"URU-02F2-study.json",content,"application/json");
    }
    $("f2ExportStudy").onclick=exportStudy;
    $("f2StudyInput").onchange=async event=>{
      const input=event.target,file=input.files[0];
      if(!file)return;
      try{
        if(file.size>16*1024*1024)throw new Error("Study exceeds the 16 MiB file limit.");
        const lastModel=model,lastState=lastModel?.view();
        const raw=JSON.parse(await file.text());
        let study=M.readStudy(raw);
        const atlasSchema=[M.atlasStudy,M.compactStudy].includes(raw.schema);
        const pointwiseSchema=pointwise&&(raw.schema===M.pointwiseStudy||atlasSchema);
        const inputOnly=pointwiseSchema&&raw.evidence===undefined&&raw.identities===undefined&&
          raw.selection===undefined&&raw.grid===undefined;
        const stillCurrent=()=>{
          const now=lastModel?.view();
          return model===lastModel&&lastState?.revision===now?.revision&&lastState?.selection===now?.selection;
        };
        let evidence=raw.evidence;
        if(pointwiseSchema&&!inputOnly){
          if(raw.schema!==M.compactStudy&&!raw.evidence?.sphere_json)throw new Error("This checked study has no sphere attachment.");
          if(raw.schema===M.compactStudy){
            const compact=JSON.parse(raw.evidence.point_json);
            evidence={...raw.evidence,receipt_json:compact.sphere.position.record.receipt_json};
          }
          const {units,...request}=study.input;
          if(spatial&&location.protocol==="file:"){
            const replay=globalThis.uru02f4Replay;
            if(!replay)throw new Error("Open the live Lab to check this exact evidence.");
            await replay.openEvidence(request,raw.evidence.sphere_json,raw,stillCurrent);
          }else{
            const body=JSON.stringify(atlasSchema?{numeric:"binary64",study:raw}:
              {numeric:"binary64",request,evidence:raw.evidence.sphere_json});
            if(new Blob([body]).size>2*1024*1024)throw new Error("Study exceeds the 2 MiB live transfer limit.");
            const response=await fetch("/api/"+endpoint+"/evidence",{
              method:"POST",headers:{"Content-Type":"application/json"},body});
            const checked=await response.json();
            if(!response.ok||!checked.record?.sha256||
                atlasSchema&&checked.record.physical_id!==raw.evidence.request_id)
              throw new Error(checked.error||"Study sphere evidence did not reopen.");
            if(study.atlas&&checked.atlas_scope==="unavailable"){
              const {atlas,...withoutAtlas}=study;
              study=withoutAtlas;
            }
          }
        }
        if(!stillCurrent())throw new Error("The physical study changed while the import was being checked.");
        if(inputOnly){
          const {atlas,...authored}=study;
          configure(authored,null,{external:true});
          studyProvenance="Only the authored inputs were imported. The Lab recalculates their evidence.";
          notify();
        }else configure(study,evidence??null,{external:true});
      }catch(error){studyCheck=error.message;notify();}
      input.value="";
    };
    $("f2PinReceipt").onclick=()=>{
      const s=snapshot();
      if(s?.record)save("URU-02F2-point.json",s.record.receipt_json,"application/json");
    };
    let down=null;
    $("workspace").addEventListener("pointerdown",e=>{down=[e.clientX,e.clientY];});
    $("workspace").addEventListener("click",event=>{
      if(!active()||pointwise||!phase||!setters)return;
      if(down&&Math.hypot(event.clientX-down[0],event.clientY-down[1])>5){down=null;return;}
      down=null;
      const s=snapshot(),rect=$("workspace").getBoundingClientRect();
      if(!s)return;
      const x=event.clientX-rect.left,y=event.clientY-rect.top;
      if(phase.picked){
        let best=null,radius=Math.max(5,phase.picked.pointSize);
        for(const item of phase.picked.shown){
          const distance=Math.hypot(item.screen[0]-x,item.screen[1]-y);
          if(distance<=radius){best=item;radius=distance;}
        }
        if(best)inspectIndex(best.row.index);
        return;
      }
      const scale=Math.min(phase.w,phase.h)*.46/phase.extent;
      const coords=[(x-phase.w/2)/scale,(phase.h/2-y)/scale];
      const n=phase.plane.n,L=M.span({...s.plane,abc:s.abc});
      if(coords.some(v=>Math.abs(v)>L))return;
      const index=v=>Math.min(n-1,Math.max(0,Math.floor((v+L)*n/(2*L))));
      inspectIndex(index(coords[0])+n*index(coords[1]));
    });
    if(spatial)atlasView=Uru02F4UI.mount({
      anchor:controls,render:pulse,study:currentStudy,load:study=>configure(M.readStudy(study)),
      pick:p=>{if(!model)return;setters.setTarget(p.map(M.numeric));selectedWitness=null;void model.select(p);},
      heading:changeHeading,feasible:()=>snapshot()?.record?.witness?.heading,link:relative=>new URL(relative,location.href).href
    });
    const researchGuide=globalThis.Uru02F5UI?.mount({
      anchor:controls,active,snapshot,study:currentStudy,
      load:configure,heading:changeHeading
    });
    const syncPointwise=pointwise?Uru02F3UI.mount({snapshot,request:()=>model?.request(),
      witness:()=>chosen(snapshot()),
      render:pulse,save,heading:changeHeading,inspect:()=>model?.inspect(),setPreset:stops=>{
        if(!model)return;
        draft=false;pendingError="";
        void model.setProfile(stops,{});editor();notify();
      },filterElbow:which=>{
        if(!model)return;
        const calculation=model.filterElbow(which);
        draft=false;pendingError="";editor();notify();
        return calculation;
      }}):null;
    lab={active,start,update,draw,renderReadout,exportSection,readArm,presentation,directionPresentation,syncPointwise,
      changeHeading,snapshot,is3D,syncStudyLinks:updateStudyLink};
    globalThis.uru02f2Lab={snapshot,request:()=>model?.request(),presentation,study:currentStudy,
      ...(spatial?{atlas:()=>atlasView.view()}: {})};
    return lab;
  }
  return {matches,attach,start:setters=>lab?.start(setters),
    presentation:()=>lab?.presentation(),directionPresentation:()=>lab?.directionPresentation(),
    syncPointwise:(azimuth,context)=>lab?.active()?lab?.syncPointwise?.(azimuth,context):null,
    selectHeading:d=>lab?.active()&&lab.changeHeading(d),readArm:()=>lab?.readArm()};
})();
