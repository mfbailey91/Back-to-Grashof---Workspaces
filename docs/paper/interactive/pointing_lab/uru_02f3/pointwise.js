/* Native V2 pointwise direction overlays and exact authored controls. */
"use strict";
globalThis.Uru02F3UI=(()=>{
  const query=new URLSearchParams(location.search);
  const active=()=>query.get("lab")==="v2"&&query.get("family")==="A"&&
    query.get("workspace")==="limited"&&["02f3","02f4"].includes(query.get("experiment"));
  const control=["-9/64","0","55/64"];
  const signed=sign=>({schema:"uru.02f3.signed-squares.v1",squares:[control[0],"0",sign>0?control[2]:"-55/64"]});
  const both=[[-140,-100],[100,140]];
  const profile=kind=>kind==="Wfree"?[[-15,15],null,[80,140],null,null]:
    [[-15,15],[-170,170],both.map(a=>a.slice()),[-165,165],[-165,165]];
  function presetName({stops,angles={}}){
    if(!stops||angles.units==="radians"||angles.signs?.some(s=>s!==1)||
      angles.offsets?.some(v=>Uru02F2State.numeric(v)!==0))return "custom";
    const M=Uru02F2State;
    const components=entry=>M.simple(entry)?[entry]:entry;
    const matches=(a,b)=>a===null||b===null?a===b:
      a.length===b.length&&a.every((interval,i)=>interval.every((v,j)=>
        M.ordered(v,b[i][j])&&M.ordered(b[i][j],v)));
    return ["W5","Wfree"].find(kind=>profile(kind).every((domain,i)=>
      matches(components(stops[i]),components(domain))))??"custom";
  }
  const $=id=>document.getElementById(id);

  function vector(ray){
    const M=globalThis.Uru02F2State;
    if(!M)return null;
    let values;
    if(Array.isArray(ray)&&M.finite(ray,3))values=ray.map(M.numeric);
    else if(ray?.schema==="uru.02f3.signed-squares.v1"&&M.finite(ray.squares,3)){
      const s=ray.squares.map(M.numeric);
      if(Math.abs(s.reduce((a,b)=>a+Math.abs(b),0)-1)>1e-12)return null;
      values=s.map(v=>Math.sign(v)*Math.sqrt(Math.abs(v)));
    }else if(ray?.schema==="uru.02f3.quadratic-ray.v1"&&M.finite(ray.rational,3)&&M.finite(ray.radical,3)){
      const t=Math.sqrt(M.numeric(ray.radicand));
      values=ray.rational.map((v,i)=>M.numeric(v)+t*M.numeric(ray.radical[i]));
    }
    if(!values||!values.every(Number.isFinite))return null;
    const n=Math.hypot(...values);
    return n>0?values.map(v=>v/n):null;
  }

  function mount(api){
    if(!active())return;
    const controls=document.createElement("div");
    controls.id="f3Controls";
    controls.className="workspace-controls";
    controls.innerHTML='<label>Profile preset <select id="f3Control"><option value="W5">W5</option><option value="Wfree">Wfree</option><option value="custom" disabled>Custom profile</option></select></label>'
      +'<button type="button" id="f3Positive">Positive elbow only</button>'
      +'<button type="button" id="f3Both">Restore authored elbow</button><button type="button" id="f3Negative">Negative elbow only</button>'
      +'<button type="button" id="f3PlusX">Check +X</button><button type="button" id="f3DPlus">Check d₊</button>'
      +'<button type="button" id="f3DMinus">Check d₋</button><button type="button" id="f3Tangent">Check 9/41, −40/41, 0</button>'
      +'<label>Inspect sphere <select id="f3Branch"><option value="union">Admitted union</option><option value="positive">Positive elbow</option>'
      +'<option value="negative">Negative elbow</option></select></label><button type="button" id="f3Map">Map checked sphere cells</button>'
      +'<button type="button" id="f3Export">Export direction evidence</button><div id="f3Detail" class="readout" role="status"></div>';
    $("f2Profile").after(controls);
    const profileNote=document.createElement("div");
    profileNote.id="f3ProfileNote";profileNote.className="readout";profileNote.setAttribute("role","status");
    controls.after(profileNote);
    let lastProfile=null;
    let physical=null,circle=null,map=null,full=null,circleKey=null,mapKey=null,mapWanted=false,branch="union";
    let circleFlight=null,mapFlight=null,mapJob=null,drawContext=null,pointer=null,mapError="";
    const atlas=globalThis.Uru02F4UI?.active();
    const research=query.get("research");
    const endpoint=atlas?(["02f5","02f5a","02f5b"].includes(research)?research:"02f4"):"02f3";
    const request=()=>{const {heading,...rest}=api.request()??{};return rest;};
    const activePoint=s=>{
      const current=s?.heading?s.headingRecord:s?.record;
      if(!current||s.pinState!=="ready"||s.heading&&s.headingState!=="ready"||
          Boolean(s.heading)!==Boolean(current.heading))return null;
      return current;
    };
    function run(kind, packet, controller){
      if(atlas&&location.protocol==="file:"){
        return Promise.resolve().then(()=>{
          const replay=globalThis.uru02f4Replay?.openDirection(kind,packet);
          if(!replay)throw new Error("This exact direction calculation requires the local service.");
          return replay;
        });
      }
      return fetch("/api/"+endpoint+"/"+kind,{method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({numeric:"binary64",...packet}),signal:controller.signal})
        .then(async res=>{const data=await res.json();if(!res.ok)throw new Error(data.error||"Calculation unavailable");return data;});
    }
    const clear=flight=>flight?.abort();
    function stopMap(){
      clear(mapFlight);mapFlight=null;
      if(mapJob&&location.protocol!=="file:"){
        void fetch("/api/02f2/cancel",{method:"POST",headers:{"Content-Type":"application/json"},
          body:JSON.stringify({job:mapJob}),keepalive:true}).catch(()=>{});
      }
      mapJob=null;
    }
    window.addEventListener("pagehide",stopMap);
    const show=(record, kind)=>record?record[kind]??"OPEN":"UNCOMPUTED";
    function changeElbow(which){
      profileNote.textContent="";
      try{void api.filterElbow(which);}
      catch(error){profileNote.textContent=error.message;}
    }
    $("f3Positive").onclick=()=>changeElbow("positive");
    $("f3Both").onclick=()=>changeElbow("restore");
    $("f3Negative").onclick=()=>changeElbow("negative");
    $("f3Control").onchange=()=>{
      const kind=$("f3Control").value;
      if(kind==="W5"||kind==="Wfree"){
        profileNote.textContent="";
        void api.setPreset(profile(kind));
      }
    };
    $("f3PlusX").onclick=()=>api.heading([1,0,0]);
    $("f3DPlus").onclick=()=>api.heading(signed(1));
    $("f3DMinus").onclick=()=>api.heading(signed(-1));
    $("f3Tangent").onclick=()=>api.heading(["9/41","-40/41",0]);
    $("f3Map").onclick=()=>{mapWanted=true;mapKey=null;api.render();};
    $("f3Branch").onchange=()=>{
      branch=$("f3Branch").value;mapWanted=true;mapKey=null;map=null;stopMap();api.render();
    };
    $("f3Export").onclick=()=>{
      const snapshot=api.snapshot(),current=atlas?activePoint(snapshot):(snapshot?.headingRecord??snapshot?.record);
      if(!current||atlas&&(!full||current.effective_full?.calculation_id!==full.calculation_id))return;
      const section=circle?.record_json?circle:null,scope=map?.record_json?map:null;
      if(atlas&&scope?.branch==="union"&&["YES","NO"].includes(scope.status)&&
          ![scope.status,"CONFLICT"].includes(current.effective_full.strict_status))return;
      const {study_point_json,...position}=snapshot?.record??{};
      const witness=atlas?api.witness()?.witness_id:null;
      api.save(atlas?"URU-02F4A-direction-evidence.json":"URU-02F3-direction-evidence.json",JSON.stringify({
        schema:atlas?"uru.02f4a.pointwise-evidence.v2":"uru.02f3a.pointwise-evidence.v1",
        physical:request(),selected:snapshot?.heading??null,
        position:snapshot?.record?position:null,heading:current.heading??null,
        full,circle:section,map:scope,
        ...(atlas?{effective_id:full.calculation_id,azimuth:section?.azimuth_degrees??null,
          ...(witness?{selection:{witness_id:witness,request_id:current.request_id,
            calculation_id:current.calculation_id,direction_evidence_hash:current.direction_evidence_hash}}:{})}:{}),
        checked:{
          point_json:current.point_record_json??null,
          sphere_json:current.effective_full_json??null,
          circle_json:section?.record_json??null,map_json:scope?.record_json??null
        }
      },null,2)+"\n","application/json");
    };
    const sphere=$("sphere");
    sphere.addEventListener("pointerdown",e=>{pointer=[e.clientX,e.clientY];});
    sphere.addEventListener("click",e=>{
      if(!drawContext||!pointer||Math.hypot(e.clientX-pointer[0],e.clientY-pointer[1])>4)return;
      const {basis,zoom}=drawContext,rect=sphere.getBoundingClientRect();
      const radius=Math.min(rect.width,rect.height)*.41*zoom;
      const x=(e.clientX-rect.left-rect.width/2)/radius,y=(rect.height*.51-e.clientY+rect.top)/radius;
      if(x*x+y*y>1)return;
      const z=Math.sqrt(Math.max(0,1-x*x-y*y));
      api.heading(basis.right.map((v,i)=>v*x+basis.up[i]*y+basis.toward[i]*z));
      const d=basis.right.map((v,i)=>v*x+basis.up[i]*y+basis.toward[i]*z);
      if(Math.hypot(d[0],d[1])>1e-10)drawContext.setPlane((Math.atan2(d[1],d[0])*180/Math.PI+360)%360);
    });
    globalThis.uru02f3Lab={snapshot:()=>({physical,branch,full,circle,map,mapError}),profile,ray:signed};

    return function sync(azimuth,context){
      drawContext=context;
      const profileState=api.snapshot();
      if(profileState){
        const key=Uru02F2State.stable([profileState.stops,profileState.angles]);
        if(key!==lastProfile){
          $("f3Control").value=presetName(profileState);profileNote.textContent="";lastProfile=key;
        }
      }
      const s=api.snapshot(), live=s?.record?.identities?.schema==="uru.02f3a.identities.v1";
      const id=live?s.record.request_id:null;
      if(physical!==id){
        physical=id;clear(circleFlight);stopMap();circle=null;map=null;full=null;mapError="";
        circleKey=mapKey=null;mapWanted=false;
      }
      if(live){
        full=s.coverageRecord??s.record.full_pointing;
        const current=atlas?activePoint(s):s.record;
        const wantedCircle=current?physical+":"+String(azimuth)+":"+full?.calculation_id+
          (atlas?":"+current.identities.selected_heading_id:""):null;
        if(circleKey!==wantedCircle&&!current){
          clear(circleFlight);circleFlight=null;circle=null;circleKey=null;
        }
        if(current&&circleKey!==wantedCircle){
          clear(circleFlight);circle=null;circleKey=wantedCircle;
          const controller=circleFlight=new AbortController(), rev=s.revision;
          const selected=atlas&&s.heading?{...request(),heading:s.heading}:request();
          const identity=full?.calculation_id;
          run("circle",{request:selected,azimuth:String(azimuth),revision:rev,
            ...(atlas?{effective_id:identity}:{})},controller).then(data=>{
            if(controller!==circleFlight||data.revision!==rev||data.record.physical_id!==physical||
                atlas&&data.effective_id!==identity)return;
            circle=data.record;api.render();
          }).catch(error=>{if(controller===circleFlight&&error.name!=="AbortError"){circle={trace_status:"OPEN",reason:error.message};api.render();}});
        }
        const wantedMap=physical+":"+branch+(atlas?":"+String(s.selection):"");
        if(mapWanted&&mapKey!==wantedMap){
          stopMap();map=null;mapError="";mapKey=wantedMap;
          const controller=mapFlight=new AbortController(), rev=s.revision;
          mapJob="f3-map:"+crypto.randomUUID();
          const requestedBranch=branch;
          run("map",{request:request(),branch,job:mapJob,cells:768,depth:7,revision:rev},controller).then(async data=>{
            const record=data.record;
            if(controller!==mapFlight||data.revision!==rev||
                record.parent_id&&record.parent_id!==physical||
                record.branch&&record.branch!==requestedBranch)return;
            mapJob=null;
            if(record.branch==="union"&&["YES","NO"].includes(record.status)){
              if(!atlas){void api.inspect();}
              else if(location.protocol!=="file:"){
                await api.inspect();
                if(controller!==mapFlight)return;
                const current=activePoint(api.snapshot());
                if(![record.status,"CONFLICT"].includes(current?.effective_full?.strict_status))
                  throw new Error("The updated sphere could not reopen with this admitted union map.");
              }
            }
            map=record;api.render();
          }).catch(error=>{if(controller===mapFlight&&error.name!=="AbortError"){mapError=error.message;api.render();}});
        }
      }
      $("f3Export").disabled=!live||atlas&&(!activePoint(s)||Boolean(circleFlight&&!circle&&circleKey));
      const detail=$("f3Detail");
      detail.textContent=mapError||(
        map?.certificate?("Sphere cells · "+map.certificate.visited+" checked · "+map.branch+" view"):
          map?.reason??(mapWanted&&live?"Checking closed sphere cells…":""));
      detail.dataset.full=show(full,"status");
      detail.dataset.circle=show(circle,"trace_status");
      detail.dataset.map=map?.status??"UNCOMPUTED";
      return {full,circle,map,branch,requested:s?.heading??null};
    };
  }

  function circleView(record){
    return {status:record?.trace_status==="OPEN"?"unknown":"partial",checked:true,
      intervals:record?.intervals??[],excluded:record?.excluded_intervals??[],
      open:record?.open_intervals??[[0,2*Math.PI]],
      contacts:(record?.contacts??[]).filter(c=>c.status==="YES").map(c=>c.beta),
      blockedContacts:(record?.contacts??[]).filter(c=>c.status==="NO").map(c=>c.beta),singletons:[]};
  }

  function cellClassifier(map){
    const rows=map?.certificate?.leaves??[];
    const leaves=new Map(rows.map(r=>[r.face+":"+r.path,r.state]));
    const depth=map?.certificate?.policy?.depth??0;
    return direction=>{
      let i=0;
      for(let j=1;j<3;j++)if(Math.abs(direction[j])>Math.abs(direction[i]))i=j;
      const radius=Math.abs(direction[i]);
      const coord=direction.filter((_,j)=>j!==i).map(v=>(v/radius+1)/2);
      const face=2*i+(direction[i]<0?1:0);
      let path="";
      for(let level=0;level<=depth;level++){
        const status=leaves.get(face+":"+path);
        if(status)return status;
        const child=coord.map(v=>v>.5?1:0);
        path+=String(child[0]+2*child[1]);
        coord.forEach((v,j)=>{coord[j]=2*v-child[j];});
      }
      return "UNVISITED";
    };
  }
  return {active,vector,mount,profile,signed,circleView,cellClassifier};
})();
