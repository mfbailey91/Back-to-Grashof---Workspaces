"use strict";
(() => {
  const M = globalThis.Uru5cModel, D = globalThis.Uru5cDraw, bank = globalThis.uru5cAtlas;
  const $ = id => document.getElementById(id);
  const controls = selector => [...document.querySelectorAll(selector)];
  const paired = { P047:"P155", P155:"P047", P046:"P154", P154:"P046", P001:"P163", P163:"P001", "W5-13":"W5-14", "W5-14":"W5-15", "W5-15":"W5-14" };
  const defaults = () => ({ profile:"P155", window:"detail", point:["-89/100","0","1/25"], heading:null,
    pane:"workspace", plane:"3D", cut:"0", zoom:100, yaw:.23, tilt:.17, opacity:13, fit:"grid",
    stage:"finite", pair:false, layers:M.defaultVisibility() });
  let state=defaults(), mainGrid=null, pairedGrid=null, generation=0, visuals={}, sectionGrids=[], diskFrame=null, currentPhysical=null;
  const cache=new Map(), pending=new Map(), replayCache=new Map(), replayPending=new Map();
  const available=(profile,window)=>bank.grids[profile+"-"+window];
  const info=()=>bank.profiles[state.profile];
  const cast=code=>M.displayGrade(code);
  const selectState=()=>M.selection(mainGrid,state.point);
  const asText=value=>value===null||value===undefined?"—":typeof value==="string"?value:JSON.stringify(value);
  function element(tag,value,attrs={}) {
    const node=document.createElement(tag);
    node.textContent=value??"";
    for (const [name,setting] of Object.entries(attrs)) node.setAttribute(name,setting);
    return node;
  }
  function metrics(target, values) {
    const list=element("dl");
    for (const [key,value] of values) list.append(element("dt",key),element("dd",asText(value)));
    target.replaceChildren(list);
  }
  function summary(target, label, record) {
    const details=element("details");
    details.append(element("summary",label),element("pre",JSON.stringify(record,null,2)));
    target.append(details);
  }
  function notice(value="") { $("notice").textContent=value; }
  function option(value,label=value) { return new Option(label,value); }
  function URLstate() {
    const url=new URL(location.href);
    url.search="";
    url.searchParams.set("state",JSON.stringify(state));
    return url;
  }
  function save(mode) {
    if (mode) history[mode+"State"](null,"",URLstate());
  }
  function stateFrom(value) {
    const checked=Object.fromEntries(Object.entries(defaults()).map(([key,initial])=>[key,value[key]??initial]));
    if (!bank.profiles[checked.profile] || !["overview","detail","lens"].includes(checked.window)
        || !["workspace","disk","boundary","evidence"].includes(checked.pane)
        || ![...Object.keys(M.planes),"3D"].includes(checked.plane)
        || !["grid","reach","full"].includes(checked.fit) || !Object.hasOwn(M.stages,checked.stage)
        || !Array.isArray(checked.point) || checked.point.length!==3 || typeof checked.pair!=="boolean") throw new Error("Unknown mechanism or view.");
    for (const [name,[lo,hi]] of Object.entries({zoom:[50,300],opacity:[3,45],yaw:[-100,100],tilt:[-Math.PI/2,Math.PI/2]}))
      if (!Number.isFinite(checked[name])||checked[name]<lo||checked[name]>hi) throw new Error("Invalid camera or layer setting.");
    checked.layers={...M.defaultVisibility(),...checked.layers};
    if (Object.keys(checked.layers).length!==Object.keys(M.layers).length||Object.values(checked.layers).some(v=>typeof v!=="boolean"))
      throw new Error("Unknown or invalid layer.");
    checked.point=M.normalized(checked.point);
    checked.cut=M.literal(M.rational(checked.cut));
    if (checked.heading!==null && typeof checked.heading!=="string") throw new Error("Invalid selected ray reference.");
    return checked;
  }
  globalThis.uru5cRegister=(id,packet)=>{
    const descriptor=bank.grids[id];
    const valid=M.checkedGrid(packet,descriptor);
    cache.set(id,valid);
  };
  function loadGrid(descriptor) {
    if (!descriptor) return Promise.resolve(null);
    const id=descriptor.id;
    if (cache.has(id)) return Promise.resolve(cache.get(id));
    if (!pending.has(id)) {
      const promise=new Promise((resolve,reject)=>{
        const script=element("script");
        script.src=descriptor.asset;
        script.onload=()=>cache.has(id)?resolve(cache.get(id)):reject(new Error("Missing or mismatched workspace data: "+id));
        script.onerror=()=>reject(new Error("Offline workspace asset unavailable: "+id));
        document.head.append(script);
      }).finally(()=>pending.delete(id));
      pending.set(id,promise);
    }
    return pending.get(id);
  }
  globalThis.uru5cRegisterProof=(asset,packets)=>{
    if (!Object.hasOwn(bank.point_replay??{},asset) || replayCache.has(asset))
      throw new Error("Point replay asset is not in the offline inventory.");
    replayCache.set(asset,packets);
  };
  function loadProof(asset) {
    if (!asset) return Promise.resolve();
    if (!Object.hasOwn(bank.point_replay??{},asset)) return Promise.reject(new Error("Mismatched point replay asset."));
    if (replayCache.has(asset)) return Promise.resolve();
    if (!replayPending.has(asset)) {
      const promise=new Promise((resolve,reject)=>{
        const script=element("script");
        script.src=asset;
        script.onload=()=>replayCache.has(asset)?resolve():reject(new Error("Point replay packet unavailable: "+asset));
        script.onerror=()=>reject(new Error("Missing offline point proof: "+asset));
        document.head.append(script);
      }).finally(()=>replayPending.delete(asset));
      replayPending.set(asset,promise);
    }
    return replayPending.get(asset);
  }
  function detailFor(selected=selectState()) {
    const entries=bank.inspections[state.profile]??[];
    const known=entries.filter(row=>M.sameMechanism(info(),row.input)&&M.samePoint(state.point,row.input.p));
    const ref=selected.ref;
    const local=selected.local??{};
    const replay=replayCache.get(ref?.replay)?.[ref?.physical_id];
    let packet={};
    if (replay && replay.disk?.sha256===ref.disk?.proof && replay.disk.physical_id===ref.physical_id) {
      packet={disk:replay.disk};
      if (ref.blocker?.proof===replay.blocker?.sha256 && replay.blocker?.physical_id===ref.physical_id)
        packet.blocker=replay.blocker;
    }
    const combined={...known[0],...local,...packet};
    combined.choices=[...known.flatMap(row=>row.choices??[]),...(local.choices??[])];
    combined.heading=[...known.flatMap(row=>row.heading??[]),...(local.heading??[])];
    return combined;
  }
  const leavesFor=(detail,selected)=>{
    const disk=detail.disk??detail.disk_packet??selected.ref?.disk;
    if (!disk?.tree||typeof disk.tree!=="string") return Array.isArray(disk?.leaves)?disk.leaves:[];
    const leaves=[];
    let i=0;
    function walk(path) {
      const code=disk.tree[i++];
      if (code==="/") for(let c=0;c<4;c++) walk(path+c);
      else if ("abcdefghijkl?_.".includes(code??"§")) {
        const sign="abcdef".includes(code)?1:"ghijkl".includes(code)?-1:code==="."?"EXTERIOR":"OPEN";
        leaves.push({path,sign,predicate:code});
      } else throw new Error("Unrecognized direction-disk record.");
    }
    walk("");
    if (i!==disk.tree.length) throw new Error("Trailing disk cells.");
    return leaves;
  };
  function rayChoices(detail) {
    const rows=[];
    if (detail.blocker?.ray && detail.blocker?.proof) rows.push({
      ray:detail.blocker.ray,proof:detail.blocker.proof,id:detail.blocker.sha256,attribution:"Automatic"
    });
    if (Array.isArray(detail.heading)) rows.push(...detail.heading.map(row=>({attribution:"Independent control",...row})));
    if (Array.isArray(detail.directions)) rows.push(...detail.directions);
    if (Array.isArray(detail.choices)) rows.push(...detail.choices.map(row=>({attribution:"Released archive",...row})));
    const picked=rows.flatMap((c,i)=>{
      const ray=c.input?.heading??c.ray??c.direction;
      if (!ray) return [];
      const packet=c.proof&&typeof c.proof==="object"?c.proof:c.proof_packet??c;
      const grade=c.selected??c.strict_status??c.grade??packet.strict_status??"OPEN";
      const witness=c.witness??packet.witness??packet.certificate?.witness;
      const branches=c.branches??c.excluded_branches??packet.branches??packet.certificate?.branches;
      return [{ref:String(c.id??packet.sha256??i),ray,grade,witness,branches,packet,attribution:c.attribution}];
    });
    return [...new Map(picked.map(row=>[row.ref,row])).values()];
  }
  const pickedRay=detail=>{
    const choices=rayChoices(detail);
    return choices.find(r=>r.ref===state.heading)??choices.find(r=>r.grade==="NO")??choices[0]??null;
  };
  function registrationNote(selected) {
    if (selected.index===null) return mainGrid ? "Exact tip is off grid" : "No registered geometry";
    const axis=M.planes[state.plane]?.[2];
    return mainGrid.id+" ["+selected.index+"]"+(axis!==undefined&&state.point[axis]!==state.cut?" · off section":"");
  }
  function citationFor(selected, stage, identity) {
    const ref=selected.ref;
    // A registered index already binds its exact physical point in the admitted data.
    // The independent browser-computed identity cross-check replaces this on completion.
    identity=identity??ref?.physical_id;
    if (!ref || !identity || ref.physical_id!==identity) return null;
    const grade=cast(selected.fields[stage]);
    const inherited=ref.inherited?.physical_id===identity?ref.inherited:null;
    const rows={
      finite_disk:[ref.disk], finite_autonomous:[ref.blocker],
      finite:[ref.blocker,ref.disk], finite_b4:[inherited?.b4],
      finite_5b:inherited?.selected_policy==="B5"?[inherited.b5]:[inherited?.b4],
    }[stage]??[];
    const source=rows.find(row=>row?.grade===grade && typeof row.proof==="string" &&
                           (!row.physical_id || row.physical_id===identity));
    return source?{physical_id:identity,stage,grade,method:source.method,proof:source.proof}:null;
  }
  function paintInspector() {
    const selection=selectState(), details=detailFor(selection), chosen=pickedRay(details);
    const {fields,ref}=selection;
    const citation=citationFor(selection,state.stage,currentPhysical);
    const visual=chosen?.grade==="YES"?chosen:rayChoices(details).find(ray=>ray.grade==="YES"&&ray.witness);
    metrics($("inspection"),[
      ["Registration",registrationNote(selection)],["Exact tip",M.pointLabel(state.point)],
      ["Physical ID",currentPhysical??details.physical_id??ref?.physical_id??"Calculating exact identity"],
      ["Reach",cast(fields.position_effective)],["Direct reach",cast(fields.position_direct)],["Implied reach",cast(fields.position_implied)],
      ["Full pointing · "+M.stages[state.stage],cast(fields[state.stage])],
      ["Matched Q1/Q3 reference",cast(fields.free)],["Selected heading",chosen?chosen.grade:"UNCOMPUTED"],
      ["Displayed legal pose",visual?asText(visual.ray?.squares??visual.ray):null],
      ["Method",citation?.method??"See admitted source"],
      ["Proof",citation?.proof??null],
    ]);
    if (visual) D.pose($("pose"),info().abc,visual.witness);
    else $("pose").hidden=true;
    const position=details.reach??ref?.reach;
    if (position?.witness && $("pose").hidden) D.pose($("pose"),info().abc,position.witness);
    metrics($("stops"),info().stops.map((stop,i)=>["Q"+(i+1),JSON.stringify(stop)+"°"]));
    for (let i=0;i<3;i++) $(M.axes[i]).value=state.point[i];
  }
  function paintWorkspace() {
    if (state.pane!=="workspace") return;
    const extents=D.fit([mainGrid,pairedGrid],state), gridView=state.plane==="3D"?"orthographic orbit":state.plane+" · "+M.axes[M.planes[state.plane][2]]+" = "+state.cut;
    visuals.primary=D.workspace($("primary"),mainGrid,state,state.point,extents);
    $("primary-caption").textContent=(mainGrid?.id??state.profile+" · exact point only")+" · "+gridView+" · model units";
    $("paired-figure").hidden=!state.pair;
    if (state.pair) {
      visuals.paired=D.workspace($("paired"),pairedGrid,state,state.point,extents);
      $("paired-caption").textContent=(pairedGrid?.id??"No paired grid")+" · "+gridView+" · shared scale";
    }
    for(const key of Object.keys(M.layers)) $("count-"+key).textContent=(visuals.primary.counts[key]??0).toLocaleString("en-US");
  }
  function paintDisk() {
    const selected=selectState(), detail=detailFor(selected), choices=rayChoices(detail), ray=pickedRay(detail), leaves=leavesFor(detail,selected);
    $("disk-tip").textContent=state.profile+" · "+M.pointLabel(state.point)+" · "+registrationNote(selected);
    diskFrame=D.disk($("disk-canvas"),leaves,M.chartPoint(ray?.ray,state.point,M.number(info().abc[2])),
      {"1":$("disk-plus").checked,"-1":$("disk-minus").checked,OPEN:$("disk-open").checked,shoulder:$("disk-shoulder").checked,wrist:$("disk-wrist").checked});
    metrics($("disk-evidence"),[["Admitted positive leaves",leaves.filter(x=>Math.abs(x.sign)===1).length],
      ["Unresolved or unvisited",leaves.filter(x=>x.sign==="OPEN").length],["Guard",detail.disk?.outcome??detail.disk?.geometry?.sheet??"No closed disk packet supplied"],
      ["Evidence",detail.disk?.sha256??selected.ref?.disk?.proof??null]]);
    $("directions").replaceChildren();
    if (choices.length) {
      const select=element("select");
      select.id="selected-ray";select.setAttribute("aria-label","Verified heading");
      for(const item of choices) select.add(option(item.ref,item.grade+" · "+asText(item.ray?.squares??item.ray)+" · "+(item.attribution??"Exact replay")));
      select.value=ray.ref;
      select.onchange=()=>{state.heading=select.value;save("replace");paint();};
      $("directions").append(select);
      if (ray?.grade==="YES" && ray.witness) {
        const q=ray.witness.physical??ray.witness.source;
        if(Array.isArray(q)) {
          const joints=element("div");
          table(joints,["Joint","Physical angle","Literal components"],q.map((angle,i)=>[
            "Q"+(i+1),(angle*180/Math.PI).toFixed(4)+"°",JSON.stringify(info().stops[i])]));
          $("directions").append(joints);
        }
        summary($("directions"),"Verified pose and joint-limit readback",ray.witness);
      }
      if (ray?.grade==="NO" && ray.branches) summary($("directions"),"All checked inverse exclusions",ray.branches);
    } else $("directions").append(element("p","No separately checked heading is published at this tip."));
  }
  function table(target, headings, rows) {
    const content=element("table"), head=element("tr");
    for(const title of headings) head.append(element("th",title,{scope:"col"}));
    const thead=element("thead");thead.append(head);content.append(thead);
    const tbody=element("tbody");
    for(const row of rows) {
      const tr=element("tr");
      for(const value of row) tr.append(element("td",asText(value)));
      tbody.append(tr);
    }
    content.append(tbody);
    const wrapper=element("div",null,{class:"scroll"});
    wrapper.append(content);target.replaceChildren(wrapper);
  }
  function paintBoundary() {
    const selected=selectState(), decisions=bank.boundary??{};
    $("boundary-tip").textContent=state.profile+" · "+M.pointLabel(state.point)+" · "+registrationNote(selected);
    $("boundary-domain").replaceChildren();
    const scopes={P047:"P047 closed workspace",P155_positive:"P155 positive X",P155_strip:"P155 negative-X strip",
      P155_threshold:"P155 height threshold",radial_extension:"P155 continuous radial extension"};
    for (const [key,label] of Object.entries(scopes)) {
      const decision=decisions[key], status=decision?.status??decision?.grade??"OPEN";
      const note=element("p",label+" · "+status,{class:"call","data-state":status});
      if(decision?.reason||decision?.summary||decision?.claim) note.append(element("span", " · "+(decision.reason??decision.summary??decision.claim)));
      $("boundary-domain").append(note);
      if (decision?.proof||decision?.sha256) summary($("boundary-domain"),label+" evidence",decision);
    }
    $("boundary-canvas").hidden=sectionGrids.length===0;
    if (sectionGrids.length) {
      const charts=D.sections($("boundary-canvas"),sectionGrids,state,state.point,decisions);
      $("boundary-canvas").onclick=e=>{
        for(const chart of charts) {
          const i=D.pick(chart.pixels,e.offsetX,e.offsetY);
          if(i!==null){ action({profile:chart.grid.profile,window:"detail",point:M.pointAt(chart.grid,i),cut:"0",plane:"XZ",pane:"workspace"});break;}
        }
      };
    }
    $("section-rows").replaceChildren();
    if (Array.isArray(decisions.sections)&&decisions.sections.length) table($("section-rows"),
      ["Radius", "Lower height", "Upper height", "Width", "Yaw clip", "Decision"],
      decisions.sections.map(r=>[r.radius??r.r,(r.lower??r.inner)?M.number(r.lower??r.inner).toPrecision(8):null,(r.upper??r.outer)?M.number(r.upper??r.outer).toPrecision(8):null,r.width?.toPrecision(4),r.yaw_maximum_height?.map(v=>Number(M.number(v).toPrecision(6))).join(" to ")??r.yaw_clip,r.status]));
    metrics($("local-formulation"),[["Exact radius² (display)",state.point.map(M.number).reduce((a,b)=>a+b*b,0).toPrecision(8)],
      ["Reference",cast(selected.fields.free)],["Full pointing",cast(selected.fields[state.stage])],
      ["Proof scope",selected.ref?.disk?"Fixed-tip disk":"See admitted evidence"]]);
  }
  function paintEvidence() {
    const selected=selectState(), detail=detailFor(selected), reports=bank.summary??{};
    $("evidence-tip").textContent=state.profile+" · "+M.pointLabel(state.point)+" · "+registrationNote(selected);
    const sums=mainGrid?.summary??{};
    table($("counts"),["Stage","YES","NO","OPEN","U"],Object.entries(M.stages).map(([k,name])=>{
      const c=sums[k];
      return [name,...[..."YNOU"].map(grade=>c?.[grade]??0)];
    }));
    const combinations=mainGrid?.compare;
    if (combinations) table($("cross"),["Reach × Full pointing", "YES","NO","OPEN","U"],
      [..."YNOU"].map(r=>[cast(r),...[..."YNOU"].map(f=>combinations[r+f]??0)]));
    else $("cross").replaceChildren(element("p","No registered position comparison for this view."));
    const citation=citationFor(selected,state.stage,currentPhysical);
    metrics($("source-record"),[["Request",currentPhysical??selected.ref?.physical_id??null],
      ["Proof",citation?.proof??null],
      ["Source",selected.ref?"Verified projection":"No per-tip proof reference supplied"],
      ["Reach proof ledger",mainGrid?.reach_proof_namespace??null],["Reach window readback",mainGrid?.reach_proof_view??null],
      ["Admission",bank.authority],["Run",bank.run]]);
    if (selected.ref) summary($("source-record"),"Exact proof references",selected.ref);
    if (detail.source||detail.method) summary($("source-record"),"Exact inspection packet",detail);
    $("parameter-cuts").replaceChildren(element("h3","Parameter-space ledger"));
    metrics($("cohorts"),[["Traced MIXED boxes",reports.traced??"—"],["Verified cuts",reports.cuts??"—"],
      ["MIXED boxes without traced boundaries",reports.untraced??"—"]]);
    if (Object.keys(reports.distinct??{}).length) summary($("cohorts"),"Distinct position requests",reports.distinct);
    if (Object.keys(reports.pointing_delta??{}).length) summary($("cohorts"),"Distinct pointing transitions",reports.pointing_delta);
    if (reports.retrospective) summary($("cohorts"),"Retrospective comparison · separate from automatic results",reports.retrospective);
  }
  function paint() {
    for(const pane of controls(".panel")) pane.hidden=pane.id!==state.pane;
    for(const tab of controls("[data-pane]")) {
      if(tab.dataset.pane===state.pane)tab.setAttribute("aria-current","page");
      else tab.removeAttribute("aria-current");
    }
    for(const button of controls("[data-view]")) button.setAttribute("aria-pressed",button.dataset.view===state.plane);
    $("profile").value=state.profile;
    $("stage").value=state.stage;
    $("pair").checked=state.pair;
    $("dimensions").textContent="a "+info().abc[0]+" · b "+info().abc[1]+" · c "+info().abc[2]+" model units";
    const windows=Object.values(bank.grids).filter(x=>x.profile===state.profile).map(d=>d.window);
    $("window").replaceChildren(...(windows.length?windows:[state.window]).map(w=>option(w,w[0].toUpperCase()+w.slice(1))));
    $("window").value=state.window;
    $("swap").disabled=!paired[state.profile];$("swap").textContent=paired[state.profile]?"Swap to "+paired[state.profile]:"Swap links";
    $("zoom").value=state.zoom;$("zoom-read").textContent=state.zoom+"%";
    $("opacity").value=state.opacity;$("opacity-read").textContent=state.opacity+"%";
    for(const [key,v] of Object.entries(state.layers)) $("layer-"+key).checked=v;
    const section=M.slice(mainGrid,state.plane,state.cut);
    $("cut-controls").hidden=!section;
    if(section) {
      $("cut").max=mainGrid.axes[M.axes[section.axis]].length-1;
      $("cut").value=section.i;
      $("cut-label").textContent=M.axes[section.axis]+" = "+state.cut+" model units";
    }
    $("exportCsv").disabled=!section||state.cut!==section.offset;
    $("exportPng").disabled=!mainGrid;
    $("exportJson").disabled=!currentPhysical;
    paintInspector();
    if(state.pane==="workspace") paintWorkspace();
    else if(state.pane==="disk") paintDisk();
    else if(state.pane==="boundary") paintBoundary();
    else paintEvidence();
  }
  async function activate(next,mode) {
    state=stateFrom(next);
    currentPhysical=null;
    save(mode);
    const token=++generation, primary=available(state.profile,state.window), pair=state.pair?paired[state.profile]:null;
    const secondary=pair&&(available(pair,state.window)??available(pair,"detail"));
    if(!primary||mainGrid?.id!==primary.id) mainGrid=null;
    if(!secondary||pairedGrid?.id!==secondary.id) pairedGrid=null;
    notice(primary&&!mainGrid?"Loading "+primary.id+"…":!primary?"Exact point mode. Matching workspace data is unavailable.":"");
    paint();
    try {
      const [grid,comparison,sections,id]=await Promise.all([loadGrid(primary),loadGrid(secondary),
        state.pane==="boundary"?Promise.all([loadGrid(available("P047","detail")),loadGrid(available("P155","detail"))]):Promise.resolve(sectionGrids),M.physicalID(info(),state.point)]);
      if(token!==generation)return;
      mainGrid=grid;pairedGrid=comparison;sectionGrids=sections;currentPhysical=id;
      const proof=selectState().ref?.replay;
      if (proof && ["disk","evidence"].includes(state.pane)) {
        await loadProof(proof);
        if (token!==generation) return;
      }
      notice(!primary?"Exact point mode. Matching workspace data is unavailable.":"");
      paint();
    } catch(error) {
      if(token!==generation)return;
      notice(error.message);
      paint();
    }
  }
  function action(patch,mode="push") { return activate({...state,...patch},mode); }
  function useIndex(grid,i) {
    if(!grid||i===null)return;
    action({profile:grid.profile,window:grid.window,point:M.pointAt(grid,i),heading:null});
  }
  function freshLink() { return URLstate().href; }
  function payload() {
    const selection=selectState(), detail=detailFor(selection), cut=M.slice(mainGrid,state.plane,state.cut);
    return {schema:"uru.02f5c.inspection.v1",authority:bank.authority,run:bank.run,view:state,
      input:{...M.mechanism(info()),p:state.point}, grid:mainGrid?.id??null, registration:mainGrid?.registration??null,
      selected_index:selection.index, section:cut&&cut.offset===state.cut?cut:null, fields:selection.fields,
      proof_refs:selection.ref, citation:citationFor(selection,state.stage,currentPhysical),
      physical_id:currentPhysical??detail.physical_id??selection.ref?.physical_id??null};
  }
  async function importFile(value) {
    if(value.schema!=="uru.02f5c.inspection.v1"||value.authority!==bank.authority||value.run!==bank.run)
      throw new Error("Inspection comes from a different result or evidence scope.");
    const next=stateFrom(value.view), mechanism=bank.profiles[next.profile];
    if(!M.sameMechanism(mechanism,value.input)||!M.samePoint(next.point,value.input.p)) throw new Error("Exact tip, units or mechanism changed.");
    const descriptor=available(next.profile,next.window), grid=await loadGrid(descriptor), selected=M.selection(grid,next.point);
    const section=M.slice(grid,next.plane,next.cut);
    if(value.grid!==(grid?.id??null)||value.registration!==(grid?.registration??null)||selected.index!==value.selected_index
       ||M.stable(value.section)!==M.stable(section&&section.offset===next.cut?section:null)
       ||M.stable(value.fields)!==M.stable(selected.fields)||M.stable(value.proof_refs)!==M.stable(selected.ref))
      throw new Error("Inspection differs from the exact registration, cut or admitted evidence.");
    const exact=(bank.inspections[next.profile]??[]).find(row=>M.sameMechanism(mechanism,row.input)&&M.samePoint(next.point,row.input.p))??selected.local??{};
    const identity=await M.physicalID(mechanism,next.point);
    if(Object.hasOwn(value,"citation")&&M.stable(value.citation)!==M.stable(citationFor(selected,next.stage,identity)))
      throw new Error("Inspection citation differs from the chosen stage and exact physical proof.");
    if(value.physical_id!==identity || (exact.physical_id && exact.physical_id!==identity))
      throw new Error("Inspection physical identity differs from admitted evidence.");
    await activate(next,"push");
  }
  function download(name,data,type) {
    const blob=data instanceof Blob?data:new Blob([data],{type}), url=URL.createObjectURL(blob);
    const link=element("a",null,{href:url,download:name});
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  function exportSection() {
    const section=M.slice(mainGrid,state.plane,state.cut);
    if(!mainGrid||!section||section.offset!==state.cut)return;
    const fields=["position_direct","position_implied","position_effective","finite_5a","finite_b4","finite_5b","finite","free"];
    const rows=[["registration","center","x","y","z",...fields,"shown_stage","plane","cut","units","admission"].join(",")];
    D.iterable(mainGrid,section,i=>rows.push([mainGrid.id,i,...M.pointAt(mainGrid,i),
      ...fields.map(k=>cast(mainGrid.fields[k][i])),state.stage,state.plane,state.cut,mainGrid.units,bank.authority].join(",")));
    download(mainGrid.id+"-"+state.plane+".csv",rows.join("\n")+"\n","text/csv");
  }
  function exportImage() {
    if(!mainGrid)return;
    const frozen=payload(), canvas=D.captioned($("primary"),state.profile+" · "+mainGrid.window+" · "+state.plane,
      [M.stages[state.stage]+" | cut "+state.cut+" model units | "+state.zoom+"% zoom",
       "tip "+M.pointLabel(state.point)+" | center "+(frozen.selected_index??"off grid"),"run "+bank.run+" | "+bank.authority.slice(0,22)]);
    canvas.toBlob(blob=>{if(blob)download(frozen.grid+"-"+frozen.view.plane+".png",blob,"image/png");});
  }
  function changeSlice(i) {
    if(!mainGrid||!M.planes[state.plane])return;
    const axis=M.planes[state.plane][2], values=mainGrid.axes[M.axes[axis]], k=Math.max(0,Math.min(values.length-1,i));
    action({cut:M.literal(M.rational(values[k]+"/"+mainGrid.denominator))},"replace");
  }
  function setPlane(plane) {
    const axis=M.planes[plane]?.[2];
    const chosen=axis===undefined?"0":state.point[axis];
    const cut=M.slice(mainGrid,plane,chosen)?.offset??chosen;
    action({plane,cut});
  }
  function plots(canvas,which) {
    let gesture=null;
    canvas.onpointerdown=e=>{gesture={x:e.offsetX,y:e.offsetY,yaw:state.yaw,tilt:state.tilt};canvas.setPointerCapture(e.pointerId);};
    canvas.onpointermove=e=>{
      if(!gesture||state.plane!=="3D")return;
      state.yaw=Math.max(-100,Math.min(100,gesture.yaw+(e.offsetX-gesture.x)*.009));
      state.tilt=Math.max(-1.56,Math.min(1.56,gesture.tilt+(e.offsetY-gesture.y)*.009));
      paintWorkspace();
    };
    canvas.onpointerup=e=>{
      if(gesture&&Math.hypot(e.offsetX-gesture.x,e.offsetY-gesture.y)<4)
        useIndex(which==="primary"?mainGrid:pairedGrid,D.pick(visuals[which]?.pixels??[],e.offsetX,e.offsetY));
      gesture=null;save("replace");
    };
    canvas.onpointercancel=()=>gesture=null;
    canvas.onkeydown=e=>{
      const grid=which==="primary"?mainGrid:pairedGrid;
      if(!grid||!["ArrowLeft","ArrowRight","ArrowDown","ArrowUp"].includes(e.key))return;
      e.preventDefault();
      const i=M.lookup(grid,state.point)??0, nx=grid.axes.x.length, ny=grid.axes.y.length, nz=grid.axes.z.length;
      const offset=[i%nx,Math.floor(i/nx)%ny,Math.floor(i/(nx*ny))];
      const [h,v]=M.planes[state.plane]??[0,2];
      const axis=e.key==="ArrowLeft"||e.key==="ArrowRight"?h:v, sign=e.key==="ArrowLeft"||e.key==="ArrowDown"?-1:1;
      offset[axis]=Math.max(0,Math.min([nx,ny,nz][axis]-1,offset[axis]+sign));
      useIndex(grid,offset[0]+nx*(offset[1]+ny*offset[2]));
    };
    canvas.addEventListener("wheel",e=>{e.preventDefault();action({zoom:Math.max(50,Math.min(300,Math.round(state.zoom*Math.exp(-e.deltaY*.001))))},"replace");},{passive:false});
  }
  const initial=defaults();
  if(bank.fixture) document.querySelector("header .context").textContent="Engineering fixture · archived 02F.5B center grades";
  for(const [key,label] of Object.entries(M.layers)) {
    const control=element("label"), input=element("input",null,{type:"checkbox",id:"layer-"+key});
    const symbol=element("i",null,{class:"icon "+key,"aria-hidden":"true"}), count=element("output",null,{id:"count-"+key});
    control.append(input,symbol,element("span",label),count);
    $("legend").append(control);
    input.onchange=()=>action({layers:{...state.layers,[key]:input.checked}},"replace");
  }
  const arms=Object.keys(bank.profiles);
  const sampled=new Set(Object.values(bank.grids).map(x=>x.profile));
  const listed=[...arms.filter(a=>sampled.has(a)),...arms.filter(a=>!sampled.has(a))];
  $("profile").replaceChildren(...listed.map(a=>option(a)));
  const profileChange=profile=>action({profile,window:available(profile,state.window)?state.window:profile==="W5-14"?"lens":"detail",heading:null,fit:"grid"});
  $("profile").onchange=e=>profileChange(e.target.value);
  $("window").onchange=e=>action({window:e.target.value,fit:"grid"});
  $("swap").onclick=()=>profileChange(paired[state.profile]);
  $("pair").onchange=e=>action({pair:e.target.checked});
  $("stage").onchange=e=>action({stage:e.target.value});
  $("exact").onsubmit=e=>{
    e.preventDefault();
    try {action({point:M.normalized(M.axes.map(x=>$(x).value)),heading:null});}
    catch(error){notice(error.message);}
  };
  $("cut").oninput=e=>changeSlice(+e.target.value);
  $("nearSlice").onclick=()=>changeSlice(+$("cut").value-1);
  $("farSlice").onclick=()=>changeSlice(+$("cut").value+1);
  $("zoom").oninput=e=>action({zoom:+e.target.value},"replace");
  $("opacity").oninput=e=>action({opacity:+e.target.value},"replace");
  $("fitReach").onclick=()=>action({fit:"reach",zoom:100});
  $("fitFull").onclick=()=>action({fit:"full",zoom:100});
  $("reset").onclick=()=>action({plane:"3D",cut:"0",fit:"grid",zoom:100,yaw:initial.yaw,tilt:initial.tilt});
  $("openDisk").onclick=()=>action({pane:"disk"});
  for(const tab of controls("[data-pane]")) tab.onclick=()=>action({pane:tab.dataset.pane});
  for(const button of controls("[data-view]")) button.onclick=()=>setPlane(button.dataset.view);
  for(const id of ["disk-plus","disk-minus","disk-open","disk-shoulder","disk-wrist"]) $(id).onchange=paintDisk;
  $("disk-canvas").onpointermove=e=>{
    if(!diskFrame)return;
    const [x,y,r]=diskFrame, a=(e.offsetX-x)/r,b=(y-e.offsetY)/r;
    if(a*a+b*b<=1) {
      const c=Math.sqrt(Math.max(0,1-a*a-b*b));
      $("disk-probe").textContent="Disk coordinate A "+a.toFixed(4)+" · B "+b.toFixed(4)+" · C ±"+c.toFixed(4);
    }
  };
  plots($("primary"),"primary");
  plots($("paired"),"paired");
  $("exportCsv").onclick=exportSection;
  $("exportPng").onclick=exportImage;
  $("exportJson").onclick=()=>download((mainGrid?.id??"exact-tip")+".inspection.json",JSON.stringify(payload(),null,2),"application/json");
  $("importJson").onchange=async e=>{
    try {if(e.target.files[0]) await importFile(JSON.parse(await e.target.files[0].text()));}
    catch(error){notice(error.message);}
    finally{e.target.value="";}
  };
  $("copyLink").onclick=async()=>{
    try{await navigator.clipboard.writeText(freshLink());notice("Inspection link copied.");}
    catch{save("replace");notice("Inspection link saved in the address bar.");}
  };
  window.addEventListener("resize",paint);
  function restore(){
    try {
      const link=new URL(location.href), saved=link.searchParams.get("state");
      if(saved)activate(JSON.parse(saved),null);
      else {
        const profile=link.searchParams.get("profile")??initial.profile;
        const window=link.searchParams.get("window")??initial.window;
        const descriptor=available(profile,window);
        const index=link.searchParams.get("index");
        const plane=link.searchParams.get("plane")??initial.plane;
        const point=index&&descriptor?M.pointAt({...descriptor,fields:{finite:{length:descriptor.centers}}},+index):initial.point;
        const cut=point[M.planes[plane]?.[2]]??"0";
        activate({...initial,profile,window,point,plane,cut}, "replace");
      }
    } catch(error){activate(initial,"replace");notice(error.message);}
  }
  globalThis.uru5cSheet={ snapshot:()=>JSON.parse(JSON.stringify({state,grid:mainGrid?.id??null,pair:pairedGrid?.id??null,inspection:payload(),liveLink:freshLink()})) };
  window.addEventListener("popstate",restore);
  restore();
})();
