"use strict";

(() => {
  const M=globalThis.Uru5aAtlasModel,V=globalThis.Uru5aAtlasVisual,D=globalThis.uru5aAtlasIndex;
  const $=id=>document.getElementById(id);
  if(!M||!V||!Array.isArray(D?.profiles)||!Array.isArray(D?.stories)){
    $("error").hidden=false;
    $("error").textContent="Atlas data is absent. Open a prepared 02F.5A viewer.";
    return;
  }
  const profileBook=new Map(D.profiles.map(p=>[p.id,p]));
  const storyBook=new Map(D.stories.map(s=>[s.id,s]));
  const q=new URLSearchParams(location.search);
  const fromQuery=(key,items,fallback)=>items.includes(q.get(key))?q.get(key):fallback;
  const bound=(n,lo,hi)=>Math.max(lo,Math.min(hi,n));
  const setting=(key,lo,hi,base)=>q.has(key)&&Number.isFinite(Number(q.get(key)))?bound(Number(q.get(key)),lo,hi):base;
  const state={
    profile:profileBook.has(q.get("profile"))?q.get("profile"):profileBook.has("P046")?"P046":D.profiles[0].id,
    window:/^[a-z-]+$/.test(q.get("window")??"")?q.get("window"):"detail",
    tab:fromQuery("tab",["space","profiles","parameters"],"space"),
    plane:fromQuery("plane",["xy","xz","yz"],"xz"),
    layer:fromQuery("layer",M.layers,"finite"),
    aspect:fromQuery("aspect",["equal","fit"],"equal"),
    index:q.has("index")?Number(q.get("index")):null,
    story:storyBook.has(q.get("story"))?q.get("story"):null,
    choice:q.has("choice")?Number(q.get("choice")):null,
    zoom:setting("zoom",50,240,100),
    rotation:setting("rotation",-80,80,-.52),
    tilt:setting("tilt",-1.53,1.53,.42),
    clip:q.get("clip")==="1",
    enabled:new Set(["Y","L","O","C"]),
    band:fromQuery("band",["90,130","100,140","120,175"],"100,140"),
    yaw:fromQuery("yaw",["13","14","15"],"13"),
    focus:null
  };
  const loaded=new Map(),pending=new Map();
  let grid=null, token=0, positionList=[], plottedSection=null, plottedParameters=null, frame=0,drag=null;
  const asFormat=value=>Array.isArray(value)?value.join(", "):String(value??"—");
  const signedRay=value=>value?.squares?.map(x=>{
    const n=M.number(x);
    return Math.sign(n)*Math.sqrt(Math.abs(n));
  })??value;
  const buttonText={Y:"YES",L:"Proved loss",N:"Other NO",O:"OPEN",U:"UNCOMPUTED",C:"CONFLICT",X:"CONFLICT"};
  const profile=()=>profileBook.get(state.profile);
  const currentStory=()=>storyBook.get(state.story)??(grid&&grid.inspections?.[state.index])??null;
  const currentChoice=()=>{
    const story=currentStory(), choice=state.choice!==null&&story?.choices?.[state.choice];
    return choice?{...story,...choice}:story;
  };
  const inspectedPoint=()=>currentChoice()?.input?.p??(grid&&state.index!==null?M.point(grid,state.index):null);
  const exactRequest=()=>currentChoice()?.input??(grid&&inspectedPoint()?{abc:profile().abc,p:inspectedPoint(),stops:profile().stops,
    ...(profile().angles?{angles:profile().angles}:{})}:null);
  const configEquals=(left,right)=>Array.isArray(left)&&Array.isArray(right)?left.length===right.length&&left.every((v,i)=>configEquals(v,right[i]))
    :left===null||right===null?left===right:M.number(left)===M.number(right);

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
    return p.toString();
  }

  function saveLocation(){
    try{history.replaceState(null,"","?"+queryString());}catch{}
  }

  function linkExact(anchor,input){
    if(!input){anchor.removeAttribute("href");anchor.setAttribute("aria-disabled","true");return;}
    anchor.href=M.labUrl(input,queryString());
    anchor.removeAttribute("aria-disabled");
  }

  function fetchGrid(owner,kind){
    const meta=owner.grids?.[kind];
    if(!meta)return Promise.resolve(null);
    const key=meta.id;
    if(loaded.has(key))return Promise.resolve(loaded.get(key));
    if(!pending.has(key)){
      const task=new Promise((resolve,reject)=>{
        const index=globalThis.uru5aAtlasGrids;
        const check=record=>{
          try{
            const valid=M.validate(record,owner,meta,kind);
            loaded.set(key,valid);
            resolve(valid);
          }catch(error){reject(error);}
        };
        if(index?.[key]){check(index[key]);return;}
        const script=node("script",null,{src:M.gridPath(meta.script)});
        script.onload=()=>{script.remove();check(globalThis.uru5aAtlasGrids?.[key]);};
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
    const story=currentStory(), identity=story&&story.input.abc&&
      (!configEquals(story.input.abc,chosen.abc)||!configEquals(story.input.stops,chosen.stops));
    const counts=Object.entries(chosen.observed??{}).map(([k,v])=>v+" "+M.grade(k)).join(", ");
    const sheets=chosen.sheets?.length?" Checked sheets: "+chosen.sheets.join(", ")+".":"";
    const record=node("strong",identity?"Exact comparison":chosen.id+" · "+chosen.status,{"data-grade":identity?"":chosen.status});
    const description=identity?" "+asFormat(input?.abc)+". The selected mechanism has its own exact point receipts."
      :" "+asFormat(chosen.abc)+". "+(counts?"Registered tips: "+counts+". ":"")+sheets;
    const reason=node("p",identity?"Exact comparison route":chosen.method+(chosen.proof?" · "+chosen.proof:""));
    $("mechanism").replaceChildren(record,document.createTextNode(description),reason);
    $("stops").textContent=formatStops(input?.stops??chosen.stops);
    syncStop();
  }

  function preferenceGrid(owner){
    const g=owner.grids??{}, names=Object.keys(g);
    if(!g[state.window]&&names.length)state.window=g.detail?"detail":names[0];
    $("window").replaceChildren(...names.map(name=>new Option(
      ({overview:"Overview",detail:"Detail",lens:"Magnified certified region"})[name]??name,name)));
    $("window").disabled=!names.length;
    $("window").value=state.window;
  }

  function anchorGridIndex(nextGrid,point){
    if(point)return M.samePoint(nextGrid,point);
    if(state.index!==null){
      try{M.digits(nextGrid,state.index);return state.index;}catch{}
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

  async function loadGrid(keep=null){
    const id=++token, owner=profile();
    preferenceGrid(owner);
    $("swap").disabled=!D.pairs?.[owner.id];
    $("windowInfo").textContent="Loading the registered view…";
    message("");
    try{
      const nextGrid=await fetchGrid(owner,state.window);
      if(id!==token)return;
      grid=nextGrid;
      if(grid){
        const exact=anchorGridIndex(grid,keep);
        state.index=exact??M.centerOf(grid);
      }
      if(keep&&(!grid||M.samePoint(grid,keep)===null)&&!state.story){
        message("The previous coordinate is outside this sampled window. The selected center is shown explicitly.");
      }
      $("views").hidden=!grid;
      $("unsampled").hidden=Boolean(grid);
      if(!grid){
        $("windowInfo").textContent="";
        const provenance=node("p","No voxel window has been generated for "+owner.id+". The profile proof and any exact inspected tips remain available.");
        const command=node("code","python scripts/build_uru_02f5a_atlas.py --inputs PHYSICAL --verified SCORE --out NEW_ATLAS --profile "+owner.id);
        $("unsampled").replaceChildren(provenance,command);
      }
      rebuild();
    }catch(error){
      if(id!==token)return;
      grid=null;
      $("views").hidden=true;
      $("unsampled").hidden=true;
      message(error);
      readings();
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
    const matches=p=>configEquals(p.abc,story.input.abc)&&configEquals(p.stops,story.input.stops);
    if(matches(profile()))return profile().id;
    const named=profileBook.get(story.id.split(" | ",1)[0])??profileBook.get(story.id.split("-swap",1)[0]);
    if(named&&matches(named))return named.id;
    const match=D.profiles.find(p=>p.grids?.detail&&matches(p))??D.profiles.find(matches);
    return match?.id??null;
  }

  function setProfile(id,mode){
    if(!profileBook.has(id))return;
    const point=mode==="swap"?inspectedPoint():null;
    state.profile=id;
    state.story=null;
    state.choice=null;
    state.index=null;
    if(mode==="swap"){
      const peer=storyBook.get(id+"-swap");
      if(peer&&point&&configEquals(peer.input.p,point))state.story=peer.id;
    }
    if(!profile().grids?.[state.window]&&profile().grids?.detail)state.window="detail";
    $("profile").value=id;
    $("story").value=state.story??"";
    chooseTab("space");
    void loadGrid(point);
  }

  function setStory(id){
    if(!storyBook.has(id)){
      state.story=null;
      state.choice=null;
      readings();paint();return;
    }
    const story=storyBook.get(id), associated=profileForStory(story);
    state.story=id;
    state.choice=null;
    if(associated&&associated!==state.profile){
      state.profile=associated;
      $("profile").value=associated;
      state.index=null;
    }
    $("story").value=id;
    chooseTab("space");
    void loadGrid(story.input.p);
  }

  function selectIndex(index){
    if(!grid)return;
    try{M.digits(grid,index);}catch(error){message(error);return;}
    message("");
    state.index=index;state.story=null;state.choice=null;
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
    const associatedProfile=!record||(configEquals(record.input.abc,profile().abc)&&configEquals(record.input.stops,profile().stops));
    const fits=grid&&record&&associatedProfile?M.samePoint(grid,point):null;
    const index=(!record&&grid)?state.index:fits;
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
    return {record,fields,index,letter,positiveReach,point:point??(available?M.point(grid,index):null)};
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
          ["yaw "+(row.bearing_sign??"—"),"elbow "+(row.elbow_sign??"—"),"wrist "+(row.wrist_form??"—"),
            "Q"+(row.excluded??[]).join("/Q")].join(" · ")).join("  |  "));
      }
      const choices=currentStory()?.choices;
      if(choices?.length>1){
        const chooser=node("select",null,{"aria-label":"Verified selected directions",id:"rayChoice"});
        for(const [i,choice] of choices.entries()){
          const label=choice.input.heading?asFormat(signedRay(choice.input.heading))+" · "+choice.selected:"Clear selected direction";
          chooser.add(new Option(label,String(i)));
          if(!state.choice&&choice.input.heading===currentStory().input.heading)chooser.value=String(i);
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
    const layerNote=index===null&&record?"Exact off-grid inspection. ":"";
    const reason=record?.reason??D.reasons?.[letter]??M.reasons[letter]??"No inspected point for the selected profile.";
    const difference=fields.free==="YES"&&fields.finite==="NO"?" A direction is proved lost under the five stops.":fields.free==="YES"&&fields.finite==="OPEN"
      ?" Finite coverage is unresolved for this center.":"";
    const offline=record?.offline?" Offline Lab replay included.":point?" Uncached physical inputs need the live Lab.":"";
    $("reason").textContent=layerNote+reason+difference+offline;
    $("index").value=state.index??"";
    $("go").disabled=!grid;$("csv").disabled=!grid;$("png").disabled=!grid;$("json").disabled=!point;
    linkExact($("openLab"),exactRequest());
    proofInfo(record,index,positiveReach);
    profileInfo();
  }

  function legend(counts){
    $("legend").replaceChildren();
    for(const code of ["Y","L","O","N","U","C","X"]){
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
      $("windowInfo").textContent=n.toLocaleString()+" centers · "+bound.join(" · ")+(typeof scoped==="number"?" · "+scoped.toLocaleString()+" directed center queries":"")+
        (grid.window==="lens"?" · Magnified physical window":"");
    }
    readings();
    paint();
    saveLocation();
  }

  function paint(){
    if(!grid||state.index===null||state.tab!=="space")return;
    const active=M.section(grid,state.index,state.plane);
    const {point,index}=selectedData();
    state.offgrid=index===null;
    plottedSection=V.section($("section"),grid,state,active,point);
    V.cloud($("cloud"),grid,state,positionList,point);
    $("slice").max=grid.axes[active.fixed].length-1;$("slice").value=active.i;
    $("previous").disabled=active.i===0;$("next").disabled=active.i===Number($("slice").max);
    const names=active.rows.reduce((result,idx)=>{const c=M.code(grid,idx,state.layer);result[c]=(result[c]??0)+1;return result;},{});
    $("sectionInfo").textContent=active.fixed.toUpperCase()+" = "+active.coordinate+" · "+Object.entries(names).map(([k,n])=>n+" "+buttonText[k]).join(" · ");
  }

  function shiftSlice(i){
    if(!grid)return;
    const active=M.section(grid,state.index,state.plane);
    const index=bound(i,0,grid.axes[active.fixed].length-1);
    selectIndex(M.indexOf(grid,{...M.digits(grid,state.index),[active.fixed]:index}));
  }

  function syncStop(){
    const input=exactRequest(), chosen=(input?.stops??profile().stops)[Number($("joint").value)];
    $("editStop").value=JSON.stringify(chosen??null);
  }

  function download(filename,value,mediaType){
    const object=value instanceof Blob?value:new Blob([value],{type:mediaType});
    const href=URL.createObjectURL(object);
    const target=node("a",null,{href,download:filename});target.click();
    setTimeout(()=>URL.revokeObjectURL(href),1250);
  }

  function exportSection(){
    if(!grid)return;
    const current=M.section(grid,state.index,state.plane);
    const data=[["index","x","y","z","ideal","free","finite","position","comparison","reason","grid","ideal_proof","free_proof","finite_proof","position_proof"],
      ...M.rows(grid,current.rows)];
    download(grid.id+"-"+state.plane+"-"+current.i+".csv",M.csv(data),"text/csv");
  }

  function exportPoint(){
    const shown=selectedData(),raw=exactRequest();
    if(!raw)return;
    const slice=grid?M.section(grid,state.index,state.plane):null;
    const layerProof=shown.index!==null?Object.fromEntries(M.layers.map(k=>[k,grid.proof+"/"+shown.index+"/"+k])):null;
    const record={schema:"uru.02f5a.workspace-inspection.v1",input:raw,physical_id:shown.record?.physical_id??null,current:shown.record,
      grid:grid?.id??null,grid_id:grid?.grid_id??null,index:shown.index,plane:state.plane,slice:slice?.coordinate??null,
      grades:shown.fields,reasons:shown.letter,layer_proofs:layerProof,separate_reach:shown.positiveReach??null};
    download((shown.record?.id??(grid.id+"-"+shown.index))+".inspection.json",JSON.stringify(record,null,2),"application/json");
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

  for(const p of D.profiles)$("profile").add(new Option(p.id+" · "+p.abc.join(" / "),p.id));
  for(const story of D.stories)$("story").add(new Option(story.label??story.id,story.id));
  for(const band of ["90,130","100,140","120,175"])$("band").add(new Option(band.replace(",","–")+"°",band));
  for(const yaw of ["13","14","15"])$("yaw").add(new Option("±"+yaw+"°",yaw));
  $("profile").value=state.profile;$("story").value=state.story??"";$("aspect").value=state.aspect;
  $("zoom").value=state.zoom;$("clip").checked=state.clip;
  $("profile").onchange=e=>setProfile(e.target.value);
  $("story").onchange=e=>setStory(e.target.value);
  $("window").onchange=e=>{const p=inspectedPoint();state.window=e.target.value;state.index=null;void loadGrid(p);};
  $("swap").onclick=()=>setProfile(D.pairs[state.profile],"swap");
  $("profileFilter").onchange=profileRows;
  $("band").onchange=e=>{state.band=e.target.value;parameterPage();saveLocation();};
  $("yaw").onchange=e=>{state.yaw=e.target.value;parameterPage();saveLocation();};
  $("cellFilter").onchange=parameterPage;
  $("aspect").onchange=e=>{state.aspect=e.target.value;paint();saveLocation();};
  $("clip").onchange=e=>{state.clip=e.target.checked;paint();saveLocation();};
  $("zoom").oninput=e=>{state.zoom=Number(e.target.value);paint();saveLocation();};
  $("reset").onclick=()=>{state.rotation=-.52;state.tilt=.42;state.zoom=100;$("zoom").value="100";paint();saveLocation();};
  $("go").onclick=()=>{if($("index").value!=="")selectIndex(Number($("index").value));};
  $("index").onkeydown=e=>{if(e.key==="Enter")$("go").click();};
  $("slice").oninput=e=>shiftSlice(Number(e.target.value));
  $("previous").onclick=()=>shiftSlice(Number($("slice").value)-1);
  $("next").onclick=()=>shiftSlice(Number($("slice").value)+1);
  $("center").onclick=()=>{
    if(!grid)return;
    const fixed=M.axes.find(a=>!state.plane.includes(a));
    shiftSlice(M.digits(grid,M.centerOf(grid))[fixed]);
  };
  $("section").onclick=e=>{const idx=plottedSection?.(e);if(idx!==null&&idx!==undefined)selectIndex(idx);};
  $("plot").onclick=e=>plottedParameters?.(e);
  $("csv").onclick=exportSection;
  $("json").onclick=exportPoint;
  $("png").onclick=()=>{if(grid)$("section").toBlob(blob=>{if(blob)download(grid.id+"-"+state.plane+"-"+$("slice").value+".png",blob,"image/png");});};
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
  for(const [which,items] of [["plane",["xy","xz","yz"]],["layer",M.layers]]){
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
  globalThis.uru5aAtlas=Object.freeze({
    snapshot:()=>({state:{...state,enabled:[...state.enabled]},grid:grid?.id,selection:selectedData(),url:$("openLab").href}),
    selectIndex
  });
  chooseTab(state.tab);
  void loadGrid(state.story?storyBook.get(state.story).input.p:null);
})();
