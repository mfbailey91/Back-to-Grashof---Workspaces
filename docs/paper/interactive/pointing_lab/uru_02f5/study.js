/* Opt-in ordered-link guide using the original Pointing Lab pose and evidence state. */
"use strict";
globalThis.Uru02F5UI=(()=>{
  const query=new URLSearchParams(location.search);
  const active=()=>query.get("lab")==="v2"&&query.get("family")==="A"&&
    query.get("workspace")==="limited"&&query.get("experiment")==="02f4"&&["02f5","02f5a","02f5b"].includes(query.get("research"));
  const positive=["19/20","0","0"], negative=["-19/20","0","0"];
  const longFirst=["1","1/8","1/50"], shortFirst=["1/8","1","1/50"];
  const stops=(alpha,shoulder,wristYaw,wristPitch)=>[
    [-alpha,alpha],[-shoulder,shoulder],[[-140,-100],[100,140]],
    [-wristYaw,wristYaw],[-wristPitch,wristPitch]
  ];
  const cases={
    B01:{abc:["1","4/5","1/5"],p:["7/8","0","0"],stops:stops(13,170,165,165),
      heading:[1,0,0],label:"Six axes and an oblique ray"},
    A01:{abc:longFirst,p:positive,stops:stops(15,170,165,165),
      heading:[-1,0,0],label:"Long link first"},
    A04:{abc:shortFirst,p:positive,stops:stops(15,170,165,165),
      heading:[-1,0,0],label:"Link order swapped"},
    A05:{abc:shortFirst,p:positive,stops:stops(15,170,175,165),
      heading:[-1,0,0],label:"Widen Q4 only"},
    A06:{abc:shortFirst,p:positive,stops:stops(15,170,165,175),
      heading:[-1,0,0],label:"Widen Q5 only from A04"},
    A02:{abc:longFirst,p:negative,stops:stops(15,170,165,165),
      heading:[-1,0,0],label:"Reflected tip"},
    A03:{abc:longFirst,p:negative,stops:stops(15,175,165,165),
      heading:[-1,0,0],label:"Widen Q2 only"}
  };
  const axes=[["+X",[1,0,0]],["−X",[-1,0,0]],["+Y",[0,1,0]],["−Y",[0,-1,0]],
    ["+Z",[0,0,1]],["−Z",[0,0,-1]]];
  const sequence=["B01","A01","A04","A05","A04","A06","A02","A03"];
  const baselineId=id=>id==="B01"?"B01":id==="A02"||id==="A03"?"A02":"A01";
  const idFor=raw=>Object.hasOwn(cases,raw)?raw:null;
  const num=value=>globalThis.Uru02F2State.numeric(value);
  const equalScalar=(a,b)=>Uru02F2State.ordered(a,b)&&Uru02F2State.ordered(b,a);
  const same=(a,b)=>Array.isArray(a)||Array.isArray(b)
    ?Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>same(v,b[i]))
    :a===null||b===null?a===b:equalScalar(a,b);
  const vector=v=>v?.map(String).join(", ")??"—";
  const stopText=(profile,angles)=>profile.map((domain,index)=>{
    const unit=angles?.units==="radians"?" rad":"°";
    const text=domain===null?"free":Array.isArray(domain[0])
      ?domain.map(span=>"["+vector(span)+"]"+unit).join(" ∪ "):"["+vector(domain)+"]"+unit;
    return "Q"+(index+1)+" "+text;
  }).join(" · ");

  function studyFor(input,previous){
    return Uru02F2State.readStudy({
      schema:Uru02F2State.atlasStudy,
      input:{...input,units:"model"},
      view:previous?.view??{plane:{axis:"z",offset:0,n:27},layer:"combined",mode:"section"},
      policy:{assisted:false}
    });
  }
  function physical(id,heading){
    const {abc,p,stops,heading:defaultHeading}=cases[id];
    return {abc,p,stops,heading:heading??defaultHeading};
  }
  function initialStudy(){
    if(!active()||["study","lengths","target","stops","direction","example","uru02b"].some(key=>query.has(key)))return null;
    return studyFor(physical(idFor(query.get("pin"))??"B01"));
  }
  function pinOf(input){
    const angles=input?.angles;
    if(!input||angles?.units==="radians"||angles?.signs?.some(v=>v!==1)||
      angles?.offsets?.some(v=>num(v)!==0))return null;
    return Object.keys(cases).find(id=>["abc","p","stops"].every(key=>same(input[key],cases[id][key])))??null;
  }
  function safeLink(link){
    const url=new URL(link,location.href);
    if(!["file:","http:","https:"].includes(url.protocol)||url.origin!==location.origin)return null;
    return url;
  }
  function atlasLink(){
    const release=query.get("research");
    if(!["02f5a","02f5b"].includes(release))return;
    const atlas=new URL("uru_"+release+"/atlas/index.html",location.href);
    const raw=query.get("atlasReturn");
    if(!raw)return ["Pointing Workspace Atlas",atlas];
    try{
      const requested=new URL(raw,location.href);
      if(requested.origin===atlas.origin&&requested.protocol===atlas.protocol&&requested.pathname===atlas.pathname)
        return ["Return to atlas section",requested];
    }catch{}
    return ["Pointing Workspace Atlas",atlas];
  }
  function mount(api){
    if(!active())return null;
    const styles=document.createElement("style");
    styles.textContent="#f5Guide{display:grid;gap:.6rem;margin:.8rem 0}"
      +"#f5Guide[hidden]{display:none} #f5Guide h2,#f5Guide p,#f5Guide dl{margin:0}"
      +"#f5Guide h2{font-size:1.05rem} #f5Guide .f5-controls{display:flex;gap:.45rem;flex-wrap:wrap;align-items:center}"
      +"#f5Guide .f5-labels{display:grid;grid-template-columns:max-content minmax(0,1fr);gap:.3rem .75rem}"
      +"#f5Guide dt{font-weight:650} #f5Guide dd{margin:0;overflow-wrap:anywhere}"
      +"#f5Guide [data-status=YES]{color:var(--teal,#138576)} #f5Guide [data-status=NO]{color:var(--rust,#ae563a)}"
      +"#f5Guide [data-status=OPEN],#f5Guide [data-status=UNCOMPUTED]{color:var(--ochre,#8a6c22)}";
    document.head.append(styles);
    const guide=document.createElement("section");
    guide.id="f5Guide";
    guide.className="workspace-controls";
    guide.setAttribute("aria-labelledby","f5GuideTitle");
    guide.innerHTML='<h2 id="f5GuideTitle">Ordered links and joint stops</h2>'
      +'<div class="f5-controls"><label>Study <select id="f5Pin"></select></label>'
      +'<button type="button" id="f5Next">Next study</button><button type="button" id="f5Swap">Swap arm links</button>'
      +'<button type="button" id="f5Restore">Restore original profile</button></div>'
      +'<div class="f5-controls" id="f5Rays" aria-label="Exact tool directions"></div>'
      +'<div class="f5-controls"><label>Centered stop <select id="f5Joint"><option value="1">Q2 shoulder</option>'
      +'<option value="3">Q4 wrist yaw</option><option value="4">Q5 wrist pitch</option></select></label>'
      +'<label>Half-range (°) <input id="f5Stop" type="number" min="1" max="180" step="any"></label>'
      +'<button type="button" id="f5ApplyStop">Set this stop</button><span id="f5EditError" role="status"></span></div>'
      +'<dl class="f5-labels"><dt>Tip</dt><dd id="f5Target"></dd><dt>Original profile</dt><dd id="f5Original"></dd>'
      +'<dt>Current profile</dt><dd id="f5Current"></dd><dt>Selected ray</dt><dd id="f5Direction"></dd>'
      +'<dt>Whole sphere</dt><dd id="f5Full"></dd><dt>Selected direction</dt><dd id="f5Heading"></dd>'
      +'<dt>Verified position</dt><dd id="f5Position"></dd><dt>Position solver</dt><dd id="f5BasePosition"></dd>'
      +'</dl><p id="f5HistoryMode" hidden>Disconnected replay shows the checked snapshot for this exact selection. '
      +'Use the local service to extend its evidence history.</p><div id="f5Links" class="f5-controls"></div>';
    if(query.get("research")==="02f5b"){
      const detail=document.createElement("details");
      detail.id="f5Branches";
      detail.hidden=true;
      detail.innerHTML='<summary>Checked inverse branches</summary><ul></ul>';
      guide.querySelector("#f5Links").before(detail);
    }
    api.anchor.after(guide);
    const $=id=>guide.querySelector("#"+id);
    for(const [id,value] of Object.entries(cases))$("f5Pin").add(new Option(id+" · "+value.label,id));
    const custom=new Option("Custom physical request","custom");
    custom.disabled=true;
    $("f5Pin").add(custom);
    for(const [name,direction] of [...axes,["Oblique (1, −4, 0)",[1,-4,0]]]){
      const button=document.createElement("button");
      button.type="button";button.textContent=name;button.dataset.ray=direction.join(",");
      if(direction[1]===-4)button.id="f5Oblique";
      button.onclick=()=>api.heading(direction);
      $("f5Rays").append(button);
    }
    let guideIndex=sequence.indexOf(idFor(query.get("pin"))??"B01"),shown=null,origin=null;
    let imported=null,displayedLinkKey="",stopKey="",displayedBranches="";
    function load(input){
      $("f5EditError").textContent="";
      api.load(studyFor(input,api.study()));
    }
    function choose(id){
      if(!imported)origin=physical(baselineId(id));
      load(physical(id));
    }
    function selectStop(){
      const current=api.study()?.input?.stops[Number($("f5Joint").value)];
      $("f5Stop").value=Array.isArray(current)&&!Array.isArray(current[0])&&num(current[0])===-num(current[1])
        ?String(current[1]):"";
    }
    $("f5Pin").onchange=()=>{
      const id=idFor($("f5Pin").value);
      if(id){guideIndex=sequence.indexOf(id);choose(id);}
    };
    $("f5Next").onclick=()=>{
      guideIndex=(guideIndex+1)%sequence.length;
      choose(sequence[guideIndex]);
    };
    $("f5Swap").onclick=()=>{
      const current=api.study()?.input;
      if(!current)return;
      if(!origin)origin=current;
      const [a,b,c]=current.abc;
      load({...current,abc:[b,a,c]});
    };
    $("f5Restore").onclick=()=>{
      if(!origin)return;
      guideIndex=Math.max(0,sequence.indexOf(pinOf(origin)));
      if(imported){$("f5EditError").textContent="";api.load(imported);}
      else load(origin);
    };
    $("f5Joint").onchange=selectStop;
    $("f5ApplyStop").onclick=()=>{
      const current=api.study()?.input;
      const raw=$("f5Stop").value,v=Number(raw);
      if(!current||!raw||!(v>0&&v<=180)){
        $("f5EditError").textContent="Enter a half-range greater than 0° and at most 180°.";return;
      }
      if(current.angles?.units==="radians"){
        $("f5EditError").textContent="Use the physical editor for a radians profile.";return;
      }
      if(!origin)origin=current;
      const stops=current.stops.slice();
      stops[Number($("f5Joint").value)]=Number.isSafeInteger(v)?[-v,v]:["-"+raw,raw];
      load({...current,stops});
    };
    function status(id,value,reason){
      const node=$(id);
      const grade=value??"UNCOMPUTED";
      node.dataset.status=grade;
      node.textContent=reason?grade+" · "+reason:grade;
    }
    function update(){
      guide.hidden=!api.active();
      if(guide.hidden)return;
      const s=api.snapshot(),study=api.study(),input=study?.input;
      if(!s||!input)return;
      const id=pinOf(input);
      if(id&&id!==shown&&sequence[guideIndex]!==id){
        const following=(guideIndex+1)%sequence.length;
        guideIndex=sequence[following]===id?following:sequence.indexOf(id);
      }
      shown=id;
      if(!origin)origin=id?physical(baselineId(id)):input;
      guide.dataset.pin=id??"custom";
      guide.dataset.physical=s.record?.request_id??"";
      $("f5Pin").value=id??"custom";
      $("f5Next").title="Open "+sequence[(guideIndex+1)%sequence.length];
      $("f5Oblique").hidden=id!=="B01";
      $("f5Target").textContent=(id?id+" · ":"")+"("+vector(input.p)+")";
      $("f5Original").textContent="Links ("+vector(origin.abc)+") · "+stopText(origin.stops,origin.angles);
      $("f5Current").textContent="Links ("+vector(input.abc)+") · "+stopText(input.stops,input.angles);
      const controlKey=Uru02F2State.stable([input.stops,input.angles]);
      if(stopKey!==controlKey){stopKey=controlKey;selectStop();}
      $("f5Direction").textContent=Array.isArray(s.heading)?"("+vector(s.heading)+")":
        s.heading?.squares?"Signed squares ("+vector(s.heading.squares)+")":
          s.heading?"Exact quadratic ray":"—";
      const full=s.coverageRecord??s.record?.full_pointing,heading=s.headingRecord?.heading;
      status("f5Full",full?.strict_status??full?.status,full?.reason??full?.method);
      status("f5Heading",s.headingState==="ready"?heading?.strict_status??heading?.status:null);
      const branchView=$("f5Branches");
      if(branchView){
        const certificate=s.headingState==="ready"&&heading?.strict_status==="NO"?heading.checked_heading?.certificate:null;
        const checked=certificate?.kind==="EXCLUDED", branches=checked?certificate.branches??[]:[];
        const items=branches.map(row=>{
          const label=["bearing_sign","elbow_sign","wrist_form"].flatMap((k,i)=>
            row[k]===undefined?[]:[["Yaw","Elbow","Wrist"][i]+" "+row[k]]).join(" · ");
          return label+" fails "+row.excluded.map(index=>"Q"+index).join(", ");
        });
        if(checked&&!items.length)items.push("Exact geometric exclusion applies to every inverse branch.");
        const binding=JSON.stringify(items);
        if(binding!==displayedBranches){
          const list=branchView.querySelector("ul");
          list.replaceChildren(...items.map(text=>{
            const li=document.createElement("li");li.textContent=text;return li;
          }));
          displayedBranches=binding;
        }
        branchView.hidden=!checked;
      }
      const {units,...request}=input;
      $("f5HistoryMode").hidden=location.protocol!=="file:"||
        Boolean(globalThis.uru02f4Replay?.keepsHistory(request));
      const point=s.headingRecord??s.record;
      const verified=point?.position_evidence;
      status("f5Position",verified?.strict_status??verified?.status,verified?.method);
      status("f5BasePosition",point?.strict_status??point?.status,point?.method);
      const key=JSON.stringify([study.input,study.view,id]);
      if(key===displayedLinkKey)return;
      displayedLinkKey=key;
      const url=new URL(location.href);
      url.searchParams.set("study",JSON.stringify(studyFor(input,study)));
      const research=query.get("research");
      const bank=research==="02f5b"?globalThis.uru02f5bAssets:research==="02f5a"?globalThis.uru02f5aAssets:globalThis.uru02f5Assets;
      const assets=bank?.[id]??{};
      const links=[["Exact study",url.href],["Evidence",assets.evidence],["XY section",assets.xy],
        ["XZ section",assets.xz],["Parameter plot",assets.parameters],["P047 proved domain",assets["P047-domain"]],atlasLink()].filter(Boolean);
      $("f5Links").replaceChildren(...links.filter(([,href])=>href).flatMap(([label,asset])=>{
        const target=safeLink(asset.href??asset);
        if(!target)return [];
        const link=document.createElement("a");
        link.textContent=label;link.href=target.href;
        if(asset.panel){link.dataset.panel=asset.panel;link.dataset.sha256=asset.sha256;}
        return [link];
      }));
    }
    globalThis.uru02f5Lab={update,selected:()=>shown};
    return {update,acceptImport:study=>{
      imported=structuredClone(study);
      origin=imported.input;
    },show:visible=>{
      const changed=guide.hidden===visible;
      guide.hidden=!visible;
      if(changed&&visible)update();
    }};
  }
  return {active,initialStudy,mount};
})();
