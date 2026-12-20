"use strict";

(() => {
  const M=globalThis.Uru5bAtlasModel,V=globalThis.Uru5bAtlasVisual,D=globalThis.uru5bAtlasIndex;
  const $=id=>document.getElementById(id);
  if(!M||!V||!Array.isArray(D?.profiles)||!Array.isArray(D?.stories)){
    $("error").hidden=false;
    $("error").textContent="Atlas data is absent. Open a prepared 02F.5B viewer.";
    return;
  }
  const profileBook=new Map(D.profiles.map(p=>[p.id,p]));
  const storyBook=new Map(D.stories.map(s=>[s.id,s]));
  const layers=[...M.layers,"change4","change5"];
  const defaultFilters="YLOCABX";
  let q=new URLSearchParams(location.search);
  const fromQuery=(key,items,fallback)=>items.includes(q.get(key))?q.get(key):fallback;
  const bound=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const setting=(key,lo,hi,base)=>q.has(key)&&Number.isFinite(Number(q.get(key)))?bound(Number(q.get(key)),lo,hi):base;
  function startup(){return {
    profile:profileBook.has(q.get("profile"))?q.get("profile"):profileBook.has("P046")?"P046":D.profiles[0].id,
    window:/^[a-z-]+$/.test(q.get("window")??"")?q.get("window"):"detail",
    tab:fromQuery("tab",["space","profiles","parameters"],"space"),
    plane:fromQuery("plane",["xy","xz","yz"],"xz"),
    layer:fromQuery("layer",layers,"finite"),
    aspect:fromQuery("aspect",["equal","fit"],"equal"),
    index:q.has("index")?Number(q.get("index")):null,
    story:storyBook.has(q.get("story"))?q.get("story"):null,
    choice:q.has("choice")?Number(q.get("choice")):null,
    zoom:setting("zoom",50,240,100),
    rotation:setting("rotation",-80,80,-.52),
    tilt:setting("tilt",-1.53,1.53,.42),
    clip:q.get("clip")==="1",
    enabled:new Set(q.has("filter")?[...q.get("filter")].filter(k=>"YNLOUCXABD".includes(k)):defaultFilters),
    overlay:q.get("overlay")==="1",
    manual:["x","y","z"].every(k=>M.rational(q.get(k)))?["x","y","z"].map(k=>q.get(k)):null,
    anchor:q.has("anchor")?Number(q.get("anchor")):null,
    band:fromQuery("band",["90,130","100,140","120,175"],"100,140"),
    yaw:fromQuery("yaw",["13","14","15"],"13"),
    focus:null
  };}
  let state=startup();
  const loaded=new Map(),pending=new Map();
  let grid=null, token=0, positionList=[], plottedSection=null, plottedParameters=null, frame=0,drag=null;
  const asFormat=value=>Array.isArray(value)?value.join(", "):String(value??"—");
  const signedRay=value=>value?.squares?.map(x=>{
    const n=M.number(x);
    return Math.sign(n)*Math.sqrt(Math.abs(n));
  })??value;
  const buttonText={Y:"YES",L:"Proved loss",N:"Other NO",O:"OPEN",U:"UNCOMPUTED",C:"CONFLICT",X:"CONFLICT",A:"OPEN → YES",B:"OPEN → NO",D:"Unchanged"};
  const profile=()=>profileBook.get(state.profile);
  const currentStory=()=>storyBook.get(state.story)??(grid&&grid.inspections?.[state.index])??null;
  const currentChoice=()=>{
    const story=currentStory(), choice=state.choice!==null&&story?.choices?.[state.choice];
    return choice?{...story,...choice}:story;
  };
  const inspectedPoint=()=>currentChoice()?.input?.p??state.manual??(grid&&state.index!==null?M.point(grid,state.index):null);
  const exactRequest=()=>currentChoice()?.input??(profile()&&inspectedPoint()?{abc:profile().abc,p:inspectedPoint(),stops:profile().stops,
    ...(profile().angles?{angles:profile().angles}:{})}:null);
  const activeGrid=()=>grid&&M.sameMechanism(grid,exactRequest()??profile());
  const sectionAnchor=()=>state.anchor??state.index;

  function node(tag,text,tokens={}){
    const e=document.createElement(tag);
    if(text!==null)e.textContent=String(text);
    for(const [key,value] of Object.entries(tokens))e.setAttribute(key,value);
    return e;
  }

  function message(error){
    $("error").hidden=!error;
    $("error").textContent=error?String(error.message??error):"";
  }

  function queryString(){
    const p=new URLSearchParams();
    for(const key of ["profile","window","tab","plane","layer","aspect","index","story","choice","zoom","rotation","tilt","band","yaw"]){
      if(state[key]!==null)p.set(key,String(state[key]));
    }
    if(state.clip)p.set("clip","1");
    if(state.overlay)p.set("overlay","1");
    if([...state.enabled].join("")!==defaultFilters)p.set("filter",[...state.enabled].join(""));
    if(state.anchor!==null)p.set("anchor",state.anchor);
    if(state.manual)for(const [i,k] of M.axes.entries())p.set(k,state.manual[i]);
    return p.toString();
  }

  function saveLocation(push=false){
    try{history[push?"pushState":"replaceState"](null,"","?"+queryString());}catch{}
  }

  function linkExact(anchor,input){
    if(!input){anchor.removeAttribute("href");anchor.setAttribute("aria-disabled","true");return;}
    anchor.href=M.labUrl(input,queryString());
    anchor.removeAttribute("aria-disabled");
  }

  function fetchGrid(owner,kind){
    const meta=owner.grids?.[kind];
    if(!meta)return Promise.resolve(null);
    const key=meta.id+":"+meta.proof;
    if(loaded.has(key))return Promise.resolve(loaded.get(key));
    if(!pending.has(key)){
      const task=new Promise((resolve,reject)=>{
        const index=globalThis.uru5bAtlasGrids;
        const check=record=>{
          try{
            const valid=M.validate(record,owner,meta,kind);
            loaded.set(key,valid);
            resolve(valid);
          }catch(error){reject(error);}
        };
        if(index?.[meta.id]){check(index[meta.id]);return;}
        const script=node("script",null,{src:M.gridPath(meta.script)});
        script.onload=()=>{script.remove();check(globalThis.uru5bAtlasGrids?.[meta.id]);};
        script.onerror=()=>{script.remove();reject(new Error("The selected atlas shard could not be loaded."));};
        document.head.append(script);
      });
      pending.set(key,task);
      task.then(()=>pending.delete(key),()=>pending.delete(key));
    }
    return pending.get(key);
  }

  function formatStops(stops){
    return stops.map((value,i)=>{
      const ranges=value===null?"free":(Array.isArray(value[0])?value:[value]).map(r=>"["+r.join(", ")+"]°").join(" ∪ ");
      return "Q"+(i+1)+" "+ranges;
    }).join(" · ");
  }

  function profileInfo(){
    const chosen=profile(),input=exactRequest();
    if(!chosen){
      const title=node("strong","Exact mechanism · point-only view");
      $("mechanism").replaceChildren(title,document.createTextNode(" "+asFormat(input?.abc)+"."));
    }else{
      const counts=Object.entries(chosen.observed??{}).map(([k,v])=>v+" "+M.grade(k)).join(", ");
      const sheets=chosen.sheets?.length?" Checked sheets: "+chosen.sheets.join(", ")+".":"";
      const record=node("strong",chosen.id+" · "+chosen.status,{"data-grade":chosen.status});
      const reason=node("p",chosen.method+(chosen.proof?" · "+chosen.proof:""));
      $("mechanism").replaceChildren(record,document.createTextNode(" "+asFormat(chosen.abc)+". "+
        (counts?"Registered tips: "+counts+". ":"")+sheets),reason);
    }
    $("stops").textContent=input||chosen?formatStops(input?.stops??chosen.stops):"";
    syncStop();
  }

  function preferenceGrid(owner){
    const g=owner?.grids??{}, names=Object.keys(g);
    if(!g[state.window]&&names.length)state.window=g.detail?"detail":names[0];
    $("window").replaceChildren(...names.map(name=>new Option(
      ({overview:"Overview",detail:"Detail",lens:"Magnified certified region"})[name]??name,name)));
    $("window").disabled=!names.length;
    $("window").value=state.window;
  }

  function anchorGridIndex(nextGrid,point,requested){
    if(point)return M.samePoint(nextGrid,point);
    if(requested!==null){
      try{M.digits(nextGrid,requested);return requested;}catch{}
    }
    if(state.profile==="P046"||state.profile==="P154"){
      const example=storyBook.get(state.profile+"-swap");
      if(example){
        const found=M.samePoint(nextGrid,example.input.p);
        if(found!==null)return found;
      }
    }
    return M.centerOf(nextGrid);
  }

  function clearGrid(){
    ++token;
    grid=null;
    plottedSection=null;
    positionList=[];
    $("views").hidden=true;
    $("overlayControl").hidden=true;
    $("domainNote").textContent="";
    $("legend").replaceChildren();
    $("sectionInfo").textContent="";
    $("windowInfo").textContent="";
    for(const canvas of [$("cloud"),$("section")])canvas.getContext("2d").clearRect(0,0,canvas.width,canvas.height);
    readings();
  }

  async function loadGrid(keep=null){
    const requestedIndex=state.index, requestedAnchor=state.anchor;
    const owner=profile();
    state.index=null;state.anchor=null;
    clearGrid();
    const id=token;
    preferenceGrid(owner);
    $("swap").disabled=!owner||!D.pairs?.[owner.id];
    message("");
    $("unsampled").hidden=false;
    $("unsampled").replaceChildren(node("p",owner?.grids?.[state.window]?"Loading the registered view…":
      owner?"No voxel window has been generated for "+owner.id+". Exact point inspection remains available.":
      "This exact mechanism has no matching registered profile. Section downloads are unavailable."));
    if(owner&&!owner.grids?.[state.window]){
      $("unsampled").append(node("code","PYTHONPATH=src python scripts/generate_uru_02f5b_profile.py --profiles PHYSICAL/inherited/profiles.json --lab VIEWER/lab --out NEW_PROFILE --profile "+owner.id));
    }
    const windowName=state.window;
    try{
      const nextGrid=owner?await fetchGrid(owner,windowName):null;
      if(id!==token||profile()!==owner||state.window!==windowName)return;
      if(nextGrid&&!M.sameMechanism(nextGrid,exactRequest()??owner))throw new Error("The late grid has a different mechanism identity.");
      grid=nextGrid;
      if(grid){
        const physicalPoint=keep??currentStory()?.input?.p??state.manual;
        state.index=physicalPoint?M.samePoint(grid,physicalPoint):anchorGridIndex(grid,null,requestedIndex);
        state.anchor=state.index??anchorGridIndex(grid,null,requestedAnchor);
        $("unsampled").hidden=true;
        $("views").hidden=false;
      }
      rebuild();
    }catch(error){
      if(id!==token)return;
      clearGrid();
      message(error);
    }
  }

  function chooseTab(tab){
    state.tab=tab;
    for(const key of ["space","profiles","parameters"])$(key).hidden=key!==tab;
    for(const button of document.querySelectorAll("[data-tab]"))button.setAttribute("aria-pressed",String(button.dataset.tab===tab));
    if(tab==="profiles")profileRows();
    if(tab==="parameters")parameterPage();
    if(tab==="space")paint();
    saveLocation();
  }

  function profileForStory(story){
    const matches=p=>M.sameMechanism(p,story.input);
    if(matches(profile()))return profile().id;
    const named=profileBook.get(story.id.split(" | ",1)[0])??profileBook.get(story.id.split("-swap",1)[0]);
    if(named&&matches(named))return named.id;
    const match=D.profiles.find(p=>p.grids?.detail&&matches(p))??D.profiles.find(matches);
    return match?.id??null;
  }

  function updateSelects(){
    $("profile").value=state.profile??"";
    $("story").value=state.story??"";
    $("aspect").value=state.aspect;
    $("zoom").value=state.zoom;
    $("clip").checked=state.clip;
    $("overlay").checked=state.overlay;
    for(const which of ["plane","layer"]){
      for(const button of document.querySelectorAll("[data-"+which+"]"))
        button.setAttribute("aria-pressed",String(button.dataset[which]===state[which]));
    }
  }

  function setProfile(id,mode){
    if(!profileBook.has(id))return;
    const point=mode==="swap"?inspectedPoint():null;
    state.profile=id;
    state.story=null;state.choice=null;state.index=null;state.anchor=null;
    state.manual=point;
    if(mode==="swap"){
      const peer=storyBook.get(id+"-swap");
      if(peer&&point&&M.sameVector(peer.input.p,point,3)){state.story=peer.id;state.manual=null;}
    }
    clearGrid();
    updateSelects();
    state.tab="space";saveLocation(true);chooseTab("space");
    void loadGrid(point);
  }

  function setStory(id){
    if(!storyBook.has(id)){
      if(profile())setProfile(profile().id);
      else setProfile(profileBook.has("P046")?"P046":D.profiles[0].id);
      return;
    }
    const story=storyBook.get(id),associated=profileForStory(story);
    state.story=id;state.profile=associated;
    state.choice=null;state.index=null;state.anchor=null;state.manual=null;
    clearGrid();
    updateSelects();
    state.tab="space";saveLocation(true);chooseTab("space");
    void loadGrid(story.input.p);
  }

  function selectIndex(index){
    if(!activeGrid())return;
    try{M.digits(grid,index);}catch(error){message(error);return;}
    message("");
    state.index=index;state.anchor=index;state.story=null;state.choice=null;state.manual=null;
    $("story").value="";
    rebuild();
  }

  function recoverSelection(){
    const allowed=grid&&grid.inspections?.[state.index];
    let preferred=currentChoice();
    if(state.story){
      const explicit=storyBook.get(state.story);
      if(!preferred&&explicit)preferred=explicit;
    }
    return preferred??allowed;
  }

  function selectedData(){
    const record=recoverSelection(),point=record?.input?.p;
    const associatedProfile=activeGrid();
    const fits=grid&&record&&associatedProfile?M.samePoint(grid,point):null;
    const index=!record&&activeGrid()?state.index:fits;
    const available=grid&&index!==null;
    const fields=Object.fromEntries(M.layers.map(k=>[k,available?M.grade(grid.fields[k][index]):"UNCOMPUTED"]));
    if(record?.full)fields.finite=M.grade(record.full);
    const sameRequest=record?.choices?.filter(choice=>choice.physical_id===record.physical_id)??[];
    const positiveReach=sameRequest.find(choice=>M.grade(choice.position)==="YES");
    if(record?.position){
      const selected=M.grade(record.position);
      const otherYes=positiveReach||fields.position==="YES";
      fields.position=selected==="NO"&&otherYes?"CONFLICT":selected==="OPEN"&&otherYes?"YES":selected;
    }
    const letter=available?grid.fields.reason[index]:"";
    return {record,fields,index,letter,positiveReach,point:point??state.manual??(available?M.point(grid,index):null)};
  }

  function putReading(label,status){
    const wrapper=node("div",null);
    wrapper.append(node("small",label),node("strong",status,{"data-grade":status}));
    $("readings").append(wrapper);
  }

  function proofInfo(record,index,positiveReach) {
    $("caseProof").replaceChildren();
    if(!record&&index===null)return;
    const list=node("dl",null);
    function add(name,value){list.append(node("dt",name),node("dd",asFormat(value)));}
    if(grid&&index!==null){
      add("Grid and index",grid.id+" · "+index);
      add("Grid registration",grid.grid_id??grid.proof);
      add("Compact layer proofs",M.layers.map(k=>grid.proof+"/"+index+"/"+k));
      add("Stage grades",["5A "+M.grade(grid.fields.finite_5a[index]),"B4 "+M.grade(grid.fields.finite_b4[index]),
        "B5 "+M.grade(grid.fields.finite[index])].join(" · "));
      const stages=grid.proof_refs?.[index];
      if(stages){
        add("Checked spatial request",stages.physical_id);
        for(const [phase,receipt] of [["B4",stages.b4],["B5",stages.b5]]){
          if(!receipt)continue;
          add(phase+" method",receipt.method);
          add(phase+" proof",receipt.proof);
          if(receipt.reason)add(phase+" reason",receipt.reason);
        }
      }
      if(grid.fields.position_implied?.[index]==="Y")add("Reach implied by proven full pointing","YES");
      const meta=profile().grids?.[grid.window];
      if(meta?.json){const link=node("a","Registered grid data",{href:M.gridPath(meta.json)});$("caseProof").append(link);}
    }
    if(record){
      add("Exact physical ID",record.physical_id);
      add("Proof",record.proof);
      if(record.input?.heading)add("Selected ray",asFormat(signedRay(record.input.heading)));
      if(record.selected)add("Selected direction",record.selected);
      if(record.base_position)add("Base position solver",record.base_position);
      if(positiveReach&&record.position!=="YES")add("Separate checked reach proof",positiveReach.proof);
      if(record.witness){
        add("Admitted elbow / wrist",asFormat([record.witness.elbow_sign??record.witness.assembly,record.witness.wrist??record.witness.branch]));
        add("Physical angles, radians",record.witness.physical);
        add("Joint stop margins, radians",record.witness.stop_clearance);
      }
      if(record.missing_ray)add("Verified excluded ray",signedRay(record.missing_ray));
      if(record.excluded_branches?.length){
        add("Blocked inverse families",record.excluded_branches.map(row=>
          row.all_inverse_families?"All inverse families · "+(row.failed_joints??[]).join(", "):
          ["yaw "+(row.bearing_sign??"—"),"elbow "+(row.elbow_sign??"—"),"wrist "+(row.wrist_form??"—"),
            "Q"+(row.excluded??[]).join("/Q")].join(" · ")).join("  |  "));
      }
      const choices=currentStory()?.choices;
      if(choices?.length>1){
        const chooser=node("select",null,{"aria-label":"Verified selected directions",id:"rayChoice"});
        for(const [i,choice] of choices.entries()){
          const label=choice.input.heading?asFormat(signedRay(choice.input.heading))+" · "+choice.selected:"Clear selected direction";
          chooser.add(new Option(label,String(i)));
          if(state.choice===null&&choice.proof===record.proof&&
             JSON.stringify(choice.input.heading)===JSON.stringify(record.input.heading))chooser.value=String(i);
        }
        if(state.choice!==null)chooser.value=String(state.choice);
        chooser.onchange=()=>{state.choice=Number(chooser.value);readings();saveLocation();};
        const wrapper=node("label","Direction ");wrapper.append(chooser);$("caseProof").append(wrapper);
      }
    }
    $("caseProof").append(list);
  }

  function readings(){
    const {record,fields,index,letter,point,positiveReach}=selectedData();
    $("tip").textContent=point?"("+point.join(", ")+") model units":"Choose an exact example";
    $("readings").replaceChildren();
    for(const [key,label] of [["ideal","Ideal full pointing"],["free","Free shoulder and wrists"],["finite","Five-stop full pointing"],["position","Effective position reach"]]){
      putReading(label,fields[key]);
    }
    const layerNote=index===null&&point?(grid?"Exact off-grid inspection. ":"Point-only inspection. "):"";
    const reason=record?.reason??D.reasons?.[letter]??M.reasons[letter]??"No inspected point for the selected profile.";
    const difference=fields.free==="YES"&&fields.finite==="NO"?" A direction is proved lost under the five stops.":fields.free==="YES"&&fields.finite==="OPEN"
      ?" Finite coverage is unresolved for this center.":"";
    const offline=record?.offline?" Offline Lab replay included.":point?" Uncached physical inputs need the live Lab.":"";
    $("reason").textContent=layerNote+reason+difference+offline;
    $("index").value=state.index??"";
    $("go").disabled=!activeGrid();$("csv").disabled=!activeGrid();$("png").disabled=!activeGrid();$("json").disabled=!point;
    $("inspectExact").disabled=!profile();$("editLab").disabled=!exactRequest();
    if(point)for(const [i,k] of M.axes.entries())$("target-"+k).value=point[i];
    linkExact($("openLab"),exactRequest());
    proofInfo(record,index,positiveReach);
    profileInfo();
  }

  function legend(counts){
    $("legend").replaceChildren();
    for(const code of ["Y","L","O","N","U","C","X","A","B","D"]){
      const count=counts[code]??0;
      if(!count)continue;
      const check=node("input",null,{type:"checkbox"});
      check.checked=state.enabled.has(code);
      check.onchange=()=>{if(check.checked)state.enabled.add(code);else state.enabled.delete(code);rebuild();};
      const chip=node("i",null,{style:"background:"+V.color(code,state.layer)});
      const label=node("label",null);
      label.append(check,chip,document.createTextNode(buttonText[code]+" "+count.toLocaleString()));
      $("legend").append(label);
    }
  }

  function rebuild(){
    positionList=[];
    if(grid){
      const counts={};
      for(let i=0;i<M.total(grid);i++){
        const code=M.code(grid,i,state.layer);
        counts[code]=(counts[code]??0)+1;
        if(state.enabled.has(code))positionList.push(i);
      }
      legend(counts);
      const bound=M.axes.map(k=>{
        const v=grid.axes[k];return k.toUpperCase()+" "+M.exact(v[0],grid.denominator)+"…"+M.exact(v.at(-1),grid.denominator);
      });
      const n=grid.stats?.centers??M.total(grid);
      const scoped=grid.stats?.directed_center_queries;
      const domain=profile()?.spatial_domain;
      const supported=M.eligibleOverlay(domain,profile());
      $("overlayControl").hidden=!supported;
      $("domainNote").textContent=supported&&state.overlay?"Verified whole-profile domain. "+
        "x² + y² + z² ≤ (√(a² + b² − ab) − c)² and |x| sin "+domain.yaw_degrees+
        "° − |y| cos "+domain.yaw_degrees+"° ≥ "+domain.finger+". Proof "+domain.proof+".":"";
      $("windowInfo").textContent=n.toLocaleString()+" centers · "+bound.join(" · ")+(typeof scoped==="number"?" · "+scoped.toLocaleString()+" directed center queries":"")+
        (grid.window==="lens"?" · Magnified physical window":"");
    }
    readings();
    paint();
    saveLocation();
  }

  function paint(){
    if(!activeGrid()||sectionAnchor()===null||state.tab!=="space")return;
    const active=M.section(grid,sectionAnchor(),state.plane);
    const {point,index}=selectedData();
    state.offgrid=index===null;
    const domain=profile()?.spatial_domain;
    const scene={...state,index:sectionAnchor(),domain:state.overlay&&M.eligibleOverlay(domain,profile())?domain:null};
    plottedSection=V.section($("section"),grid,scene,active,point);
    V.cloud($("cloud"),grid,scene,positionList,point);
    $("slice").max=grid.axes[active.fixed].length-1;$("slice").value=active.i;
    $("previous").disabled=active.i===0;$("next").disabled=active.i===Number($("slice").max);
    const names=active.rows.reduce((result,idx)=>{const c=M.code(grid,idx,state.layer);result[c]=(result[c]??0)+1;return result;},{});
    $("sectionInfo").textContent=active.fixed.toUpperCase()+" = "+active.coordinate+" · "+Object.entries(names).map(([k,n])=>n+" "+buttonText[k]).join(" · ");
  }

  function shiftSlice(i){
    if(!activeGrid()||sectionAnchor()===null)return;
    const active=M.section(grid,sectionAnchor(),state.plane);
    const index=bound(i,0,grid.axes[active.fixed].length-1);
    const center=M.indexOf(grid,{...M.digits(grid,sectionAnchor()),[active.fixed]:index});
    if(state.story&&state.index===null||state.manual){state.anchor=center;paint();saveLocation();}
    else selectIndex(center);
  }

  function syncStop(){
    const input=exactRequest(), chosen=(input?.stops??profile()?.stops??[])[Number($("joint").value)];
    $("editStop").value=JSON.stringify(chosen??null);
  }

  function download(filename,value,mediaType){
    const object=value instanceof Blob?value:new Blob([value],{type:mediaType});
    const href=URL.createObjectURL(object);
    const target=node("a",null,{href,download:filename});target.click();
    setTimeout(()=>URL.revokeObjectURL(href),1250);
  }

  function exportSection(){
    if(!activeGrid()||sectionAnchor()===null)return;
    const current=M.section(grid,sectionAnchor(),state.plane);
    const data=[["index","x","y","z","ideal","free","finite","position","comparison","reason","grid","ideal_proof","free_proof","finite_proof","position_proof","finite_5a","finite_b4","delta_b4","delta_b5","grid_registration","policy","plane","slice"],
      ...M.rows(grid,current,state.plane)];
    download(grid.id+"-"+state.plane+"-"+current.i+".csv",M.csv(data),"text/csv");
  }

  async function importPoint(file){
    const session=queryString(),version=token;
    const data=JSON.parse(await file.text());
    if(data.schema!=="uru.02f5b.workspace-inspection.v1")throw new Error("Choose a 02F.5B Atlas inspection.");
    const request=M.exactStudy(data.input).input;
    const story=data.current?storyBook.get(data.current.id):null;
    const choice=story?.choices?.findIndex(item=>item.proof===data.current.proof&&
      JSON.stringify(item.input.heading)===JSON.stringify(request.heading))??-1;
    const candidate=choice<0?story:story.choices[choice];
    if(data.current&&(!candidate||candidate.physical_id!==data.physical_id||candidate.proof!==data.current.proof||
      !M.sameMechanism(candidate.input,request)||!M.sameVector(candidate.input.p,request.p,3)||
      JSON.stringify(candidate.input.heading)!==JSON.stringify(request.heading))){
      throw new Error("Inspection does not match an admitted exact point proof.");
    }
    if(data.grid===null&&["grid_id","index","plane","slice","layer_proofs","stages","anchor"].some(key=>data[key]!==null)){
      throw new Error("Point-only inspection includes a foreign section.");
    }
    const match=data.grid&&D.profiles.find(row=>Object.values(row.grids??{}).some(item=>item.id===data.grid));
    const owner=match??(story?profileBook.get(profileForStory(story)):profileBook.get(data.profile));
    if((owner&&!M.sameMechanism(owner,request))||(!owner&&!story)){
      throw new Error("Inspection mechanism, joint calibration or units changed.");
    }
    const windowName=data.grid&&Object.keys(owner?.grids??{}).find(key=>owner.grids[key].id===data.grid);
    if(data.grid&&!windowName)throw new Error("Inspection grid is unavailable.");
    const next=windowName?await fetchGrid(owner,windowName):null;
    if(next){
      const index=M.samePoint(next,request.p);
      if(data.grid_id!==next.grid_id||index!==data.index||!["xy","xz","yz"].includes(data.plane)){
        throw new Error("Inspection registration, center or plane changed.");
      }
      if(!M.sameScalar(data.slice,M.section(next,data.anchor,data.plane).coordinate)||
        index!==null&&index!==data.anchor)throw new Error("Inspection section slice changed.");
      const ids=index===null?null:Object.fromEntries(M.layers.map(k=>[k,next.proof+"/"+index+"/"+k]));
      if(ids?Object.keys(data.layer_proofs??{}).length!==M.layers.length||
        M.layers.some(k=>ids[k]!==data.layer_proofs[k]):data.layer_proofs!==null){
        throw new Error("Inspection links to different layer proofs.");
      }
      if(JSON.stringify(data.stages??null)!==JSON.stringify(index===null?null:next.proof_refs?.[index]??null)){
        throw new Error("Inspection links to different phase proofs.");
      }
    }
    if(version!==token||session!==queryString())return;
    state.profile=owner?.id??null;state.window=windowName||state.window;
    state.story=story?.id??null;state.choice=choice<0?null:choice;
    state.index=data.index;state.anchor=data.anchor;state.manual=story?null:request.p;
    state.plane=data.plane??state.plane;state.layer=layers.includes(data.layer)?data.layer:state.layer;
    state.tab="space";
    updateSelects();saveLocation(true);chooseTab("space");
    await loadGrid(request.p);
  }

  function exportPoint(){
    const shown=selectedData(),raw=exactRequest();
    if(!raw)return;
    const valid=activeGrid();
    const slice=valid&&sectionAnchor()!==null?M.section(grid,sectionAnchor(),state.plane):null;
    const layerProof=valid&&shown.index!==null?Object.fromEntries(M.layers.map(k=>[k,grid.proof+"/"+shown.index+"/"+k])):null;
    const record={schema:"uru.02f5b.workspace-inspection.v1",input:raw,physical_id:shown.record?.physical_id??null,current:shown.record,
      grid:valid?grid.id:null,grid_id:valid?grid.grid_id:null,index:valid?shown.index:null,plane:slice?state.plane:null,slice:slice?.coordinate??null,
      profile:profile()?.id??null,anchor:slice?sectionAnchor():null,layer:valid?state.layer:null,
      grades:shown.fields,reasons:shown.letter,layer_proofs:layerProof,
      stages:valid&&shown.index!==null?grid.proof_refs?.[shown.index]??null:null,
      separate_reach:shown.positiveReach??null};
    download((shown.record?.id??(valid?grid.id+"-"+(shown.index??"off-grid"):"exact-tip"))+".inspection.json",JSON.stringify(record,null,2),"application/json");
  }

  function profileRows(){
    const selection=$("profileFilter").value;
    const out=[];
    for(const p of D.profiles){
      if(selection!=="all"&&selection!==p.status)continue;
      const tr=node("tr",null,{"data-profile":p.id});
      const samples=Object.entries(p.observed??{}).map(([s,n])=>n+" "+s).join(", ")||"No registered tips";
      const fields=[p.id,p.abc.join(" · "),formatStops(p.stops),p.status,samples];
      for(const [i,label] of fields.entries())tr.append(node("td",label,i===3?{"data-grade":p.status,title:p.method??""}:{}));
      const view=node("button",p.grids?.detail?"Workspace":"Profile summary",{type:"button",title:p.method??""});
      view.onclick=()=>setProfile(p.id);
      const last=node("td",null);last.append(view);tr.append(last);out.push(tr);
    }
    $("profileRows").replaceChildren(...out);
  }

  function boundaryCells(){
    const payload=D.boundary?.cells??D.boundary?.parameter_cells??[];
    const input=Array.isArray(payload)?payload:Object.values(payload);
    return input.map(rec=>{
      const box=rec.box??rec.cell??rec;
      const band=box.elbow??box.band??box.stops?.[2]?.at(-1);
      return {id:rec.id??box.id,share:box.share??box.shares,finger:box.finger??box.fingers,
        yaw:String(box.yaw??box.stops?.[0]?.at(-1)??""),band:Array.isArray(band)?band.join(","):String(band??""),
        status:rec.status??box.status??"MIXED",traced:Boolean(rec.traced||rec.boundary||rec.curve||rec.cuts?.length),raw:rec};
    });
  }

  function parameterPage(){
    $("band").value=state.band;$("yaw").value=state.yaw;
    const profiles=D.profiles.filter(p=>String(p.stops[0]?.at(-1))===state.yaw&&p.stops[2]?.at(-1)?.join(",")===state.band);
    const filter=$("cellFilter").value;
    const cells=boundaryCells().filter(c=>c.yaw===state.yaw&&c.band===state.band&&
      (filter==="all"||filter==="traced"&&c.traced||c.status===filter));
    const traced=boundaryCells().filter(c=>c.traced).length||(D.boundary?.traced??0);
    $("parameterInfo").textContent=profiles.length+" registered mechanisms · "+cells.length+" visible parameter boxes"+
      (traced?" · "+traced+" traced MIXED boundaries across all bands and yaw stops":"");
    plottedParameters=V.parameters($("plot"),cells,profiles,state.focus,chosen=>{
      state.focus=chosen.id;
      const proof=node("p",chosen.id+" · "+chosen.status,{"data-grade":chosen.status});
      const description=node("p",chosen.raw?("Share "+asFormat(chosen.share)+" · Finger "+asFormat(chosen.finger)+
        " · "+(chosen.traced?"Directed boundary available.":"See the cell proof for its verified scope.")):(chosen.method??"")+" · "+(chosen.proof??""));
      $("boundaryDetail").replaceChildren(proof,description);
      if(!chosen.raw){
        const go=node("button","Open this mechanism workspace",{type:"button"});
        go.onclick=()=>setProfile(chosen.id);
        $("boundaryDetail").append(go);
      }
      parameterPage();
    });
    const cases=(D.boundary?.benchmark?.stories??[]).map(id=>storyBook.get(id)).filter(Boolean);
    $("boundaryCases").replaceChildren(...cases.map(row=>{
      const b=node("button","Share "+row.id.replace(/^boundary-/,""),{type:"button"});
      b.onclick=()=>setStory(row.id);
      return b;
    }));
    const benchmark=D.boundary?.benchmark;
    $("boundaryInset").replaceChildren();
    if(benchmark&&state.band==="100,140"&&state.yaw==="13"){
      const benchmarkCuts=boundaryCells().filter(c=>c.yaw==="13"&&c.band==="100,140")
        .flatMap(c=>(c.raw.cuts??[]).filter(cut=>cut.finger===benchmark.finger&&cut.included?.length));
      if(benchmarkCuts.length){
        $("boundaryInset").append(node("h2","Narrow survival interval and its mirror"));
        const small=node("div",null,{class:"inset-views"});
        for(const [i,cut] of benchmarkCuts.entries()){
          const block=node("div",null,{class:"inset-card"});
          block.append(node("strong",i===0?"Short first link":"Long first link"));
          const mini=node("canvas",null,{class:"inset",id:"benchmarkCut"+i,
            "aria-label":"Exact finger "+benchmark.finger+" share interval "+(i+1)});
          block.append(mini,node("p","Directed proof "+cut.proof,{class:"meta"}));
          small.append(block);
        }
        $("boundaryInset").append(small);
        for(const [i,cut] of benchmarkCuts.entries())V.inset($("benchmarkCut"+i),cut);
      }
      const closed=benchmark.disappearing_cuts??[];
      if(closed.length&&closed.every(cut=>cut.status==="EMPTY"&&!cut.included?.length&&!cut.possible?.length)){
        $("boundaryInset").append(node("p","At finger "+benchmark.disappearing+
          ", both benchmark share intervals are certified empty.",{"data-grade":"EMPTY",id:"disappearingCut"}));
      }
    }
  }

  $("profile").add(new Option("Exact unregistered mechanism",""));
  for(const p of D.profiles)$("profile").add(new Option(p.id+" · "+p.abc.join(" / "),p.id));
  for(const story of D.stories)$("story").add(new Option(story.label??story.id,story.id));
  for(const band of ["90,130","100,140","120,175"])$("band").add(new Option(band.replace(",","–")+"°",band));
  for(const yaw of ["13","14","15"])$("yaw").add(new Option("±"+yaw+"°",yaw));
  function restoreView(){
    q=new URLSearchParams(location.search);
    state=startup();
    if(state.story)state.profile=profileForStory(storyBook.get(state.story));
    clearGrid();updateSelects();chooseTab(state.tab);void loadGrid(inspectedPoint());
  }
  $("profile").onchange=e=>setProfile(e.target.value);
  $("story").onchange=e=>setStory(e.target.value);
  $("window").onchange=e=>{
    const p=inspectedPoint();state.window=e.target.value;state.index=null;state.anchor=null;
    saveLocation(true);void loadGrid(p);
  };
  $("swap").onclick=()=>setProfile(D.pairs[state.profile],"swap");
  $("profileFilter").onchange=profileRows;
  $("band").onchange=e=>{state.band=e.target.value;parameterPage();saveLocation();};
  $("yaw").onchange=e=>{state.yaw=e.target.value;parameterPage();saveLocation();};
  $("cellFilter").onchange=parameterPage;
  $("aspect").onchange=e=>{state.aspect=e.target.value;paint();saveLocation();};
  $("clip").onchange=e=>{state.clip=e.target.checked;paint();saveLocation();};
  $("overlay").onchange=e=>{state.overlay=e.target.checked;rebuild();};
  $("inspectExact").onclick=()=>{
    if(!profile())return;
    const point=M.axes.map(k=>$("target-"+k).value.trim());
    if(!point.every(M.rational)){message("Enter three finite rational coordinates.");return;}
    state.manual=point;state.story=null;state.choice=null;state.index=null;
    $("story").value="";
    saveLocation(true);void loadGrid(point);
  };
  $("zoom").oninput=e=>{state.zoom=Number(e.target.value);paint();saveLocation();};
  $("reset").onclick=()=>{state.rotation=-.52;state.tilt=.42;state.zoom=100;$("zoom").value="100";paint();saveLocation();};
  $("go").onclick=()=>{if($("index").value!=="")selectIndex(Number($("index").value));};
  $("index").onkeydown=e=>{if(e.key==="Enter")$("go").click();};
  $("slice").oninput=e=>shiftSlice(Number(e.target.value));
  $("previous").onclick=()=>shiftSlice(Number($("slice").value)-1);
  $("next").onclick=()=>shiftSlice(Number($("slice").value)+1);
  $("center").onclick=()=>{
    if(!activeGrid())return;
    const fixed=M.axes.find(a=>!state.plane.includes(a));
    shiftSlice(M.digits(grid,M.centerOf(grid))[fixed]);
  };
  $("section").onclick=e=>{const idx=plottedSection?.(e);if(idx!==null&&idx!==undefined)selectIndex(idx);};
  $("plot").onclick=e=>plottedParameters?.(e);
  $("csv").onclick=exportSection;
  $("json").onclick=exportPoint;
  $("import").onclick=()=>$("importInspection").click();
  $("importInspection").onchange=async e=>{
    const [file]=e.target.files;e.target.value="";
    if(!file)return;
    try{await importPoint(file);}catch(error){message(error);}
  };
  $("png").onclick=()=>{
    if(!activeGrid()||sectionAnchor()===null)return;
    const version=token,identity=queryString(),original=$("section");
    const picture=document.createElement("canvas");
    picture.width=original.width;picture.height=original.height+52;
    const pen=picture.getContext("2d");
    pen.fillStyle="#ffffff";pen.fillRect(0,0,picture.width,picture.height);
    pen.fillStyle="#233f50";pen.font="16px system-ui,sans-serif";
    const plane=M.section(grid,sectionAnchor(),state.plane);
    const name=grid.id+"-"+state.plane+"-"+plane.i;
    pen.fillText(grid.id+" · "+state.plane.toUpperCase()+" · "+plane.fixed+" = "+plane.coordinate+" · "+state.layer,12,22);
    if(state.overlay&&M.eligibleOverlay(profile()?.spatial_domain,profile())){
      pen.font="13px system-ui,sans-serif";pen.fillText("Dashed boundary · Verified whole-profile analytical domain",12,43);
    }
    pen.drawImage(original,0,52);
    const exact=selectedData();
    const proof=grid.proof;
    const metadata={grid:grid.id,grid_id:grid.grid_id,proof,policy:grid.policy,plane:state.plane,slice:plane.coordinate,
      layer:state.layer,profile:profile().id,index:exact.index,point:exact.point,physical_id:exact.record?.physical_id??null};
    picture.toBlob(async blob=>{
      if(!blob)return;
      try{
        const named=await M.labeledPng(blob,metadata);
        if(version===token&&identity===queryString()&&activeGrid())download(name+".png",named,"image/png");
      }catch(error){if(version===token)message(error);}
    });
  };
  $("joint").onchange=syncStop;
  $("editLab").onclick=()=>{
    try{
      const raw=exactRequest();
      if(!raw)throw new Error("Select an exact tip first.");
      const edited=JSON.parse($("editStop").value);
      if(!M.domain(edited))throw new Error("Use a closed degree interval, a list of components, or null for free travel.");
      const stops=raw.stops.slice();
      stops[Number($("joint").value)]=edited;
      location.href=M.labUrl({...raw,stops},queryString());
    }catch(error){message(error);}
  };
  for(const button of document.querySelectorAll("[data-tab]"))button.onclick=()=>chooseTab(button.dataset.tab);
  for(const [which,items] of [["plane",["xy","xz","yz"]],["layer",layers]]){
    const group=document.querySelectorAll("[data-"+which+"]");
    function confirmButtons(){for(const button of group)button.setAttribute("aria-pressed",String(button.dataset[which]===state[which]));}
    for(const button of group)button.onclick=()=>{
      const v=button.dataset[which];
      if(items.includes(v)){state[which]=v;confirmButtons();rebuild();}
    };
    confirmButtons();
  }
  $("cloud").onpointerdown=e=>{
    if(!grid)return;
    $("cloud").setPointerCapture(e.pointerId);
    drag=[e.clientX,e.clientY,state.rotation,state.tilt];
  };
  $("cloud").onpointermove=e=>{
    if(!drag)return;
    state.rotation=drag[2]+(e.clientX-drag[0])*.012;
    state.tilt=bound(drag[3]+(e.clientY-drag[1])*.012,-1.53,1.53);
    if(!frame)frame=requestAnimationFrame(()=>{frame=0;paint();});
  };
  $("cloud").onlostpointercapture=()=>{drag=null;saveLocation();};
  window.addEventListener("resize",()=>{if(state.tab==="parameters")parameterPage();else paint();});
  globalThis.uru5bAtlas=Object.freeze({
    snapshot:()=>({state:{...state,enabled:[...state.enabled]},grid:grid?.id??null,selection:selectedData(),url:$("openLab").href}),
    selectIndex
  });
  window.addEventListener("popstate",restoreView);
  restoreView();
})();
