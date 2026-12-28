"use strict";
(() => {
  const data=window.uru02e;
  const $=id=>document.getElementById(id), rad=Math.PI/180, tau=2*Math.PI;
  if(!data?.cases?.length){$("notice").textContent="Open the built 02E review to load the sealed section data.";return;}
  const L=data.lengths.reduce((a,b)=>a+b,0), fmt=(v,n=5)=>Number.isFinite(v)?Number(v.toFixed(n)).toString():"—";
  const canvas=id=>$(id).getContext("2d"), clamp=(v,a,b)=>Math.min(b,Math.max(a,v));
  const saved=()=>stops.every((pair,i)=>pair[0]===data.stops[i][0]&&pair[1]===data.stops[i][1]);
  const distance=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
  const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0);
  let stops=data.stops.map(x=>x.slice()), phase=0, camera=[-.64,.39], state, updater=0;
  let physicalMap, chartMap, lastDraw=null;
  const actual = w=>Array.isArray(w?.source)?w.source:null;
  const normal = q=>PointingMath.sourceFK(...data.lengths,q);
  const profileScope=()=>saved()?"Five-stop profile": "Edited wrist yaw";
  const displayPhase=()=>data.phases[phase];
  const within=(r,z,d)=>r>=d[0]&&r<=d[1]&&z>=d[2]&&z<=d[3];
  const cellAt=(r,z)=>{
    const cells=displayPhase().cells.filter(c=>within(r,z,c.b));
    return cells.find(c=>c.s==="IN")||cells.find(c=>c.s==="OUT")||cells[0];
  };
  const sections=()=>saved()?displayPhase().cells:[];
  function matches(a,b){return a&&b&&a.length===b.length&&a.every((v,i)=>Object.is(v,b[i])||v===b[i]);}
  function liftAngle(t, stop){
    const lo=stop[0]*rad,hi=stop[1]*rad;
    const k=Math.ceil((lo-t)/tau);
    const q=t+k*tau;
    return q>=lo&&q<=hi?{q,k}:null;
  }
  function checked(w,p,limited=true){
    const q=actual(w);
    if(!q||q.length!==5||!q.every(Number.isFinite))return null;
    const angles=w.physical??q;
    if(!matches(q,angles))return null;
    if(limited&&angles.some((t,i)=>t<stops[i][0]*rad||t>stops[i][1]*rad))return null;
    const fk=normal(q), alternate=UruPosition.independentPosition(data.lengths,q);
    const error=[distance(p,fk.P)/L,distance(p,alternate)/L];
    if(error.some(x=>!Number.isFinite(x)||x>1e-10))return null;
    return {...w,source:q,physical:angles,heading:fk.d,residuals:error};
  }
  function terms(p,u,s){
    const [a,b,c]=data.lengths,[x,y,z]=p;
    const H=x*Math.cos(u)+y*Math.sin(u), J=-x*Math.sin(u)+y*Math.cos(u);
    const P=H*Math.cos(s)-z*Math.sin(s), T=-H*Math.sin(s)-z*Math.cos(s);
    const K=(dot(p,p)+a*a-b*b-c*c)/2, X=(K-a*P)/b;
    return {J,T,X,A:b+X,B:P-a,F:c*c-J*J-X*X};
  }
  function pair(p,u,s,verify=true){
    const {J,T,X,A,B,F}=terms(p,u,s);
    // Regular browser evaluations use margins around undecidable floating contacts.
    if(F<=96*Number.EPSILON*L*L||Math.hypot(J,X)<=1e-13*L)return [];
    const found=[];
    for(const sign of [1,-1])for(const wrist of [1,-1]){
      const V=sign*Math.sqrt(F), U=B*A+T*V, W=T*A-B*V;
      if(Math.hypot(U,W)<=1e-13*L*L)continue;
      const rep=[u,s,Math.atan2(W,U),Math.atan2(wrist*J,wrist*X),Math.atan2(V,wrist*Math.hypot(X,J))];
      const allowed=rep.map((v,i)=>liftAngle(v,stops[i]));
      if(allowed.some(x=>!x))continue;
      const q=allowed.map(x=>x.q), w={source:q,physical:q,turns:allowed.map(t=>t.k),assembly:sign,wrist,
        id:"browser/"+rep.map(x=>x.toPrecision(16)).join("/")};
      const result=verify?checked(w,p):w;
      if(result)found.push(result);
    }
    return found;
  }
  function ideal(p){
    const [a,b,c]=data.lengths, rho=Math.hypot(...p);
    if(rho>L||rho<Math.max(0,2*Math.max(a,b,c)-L))return null;
    const di=(Math.max(Math.abs(b-c),Math.abs(rho-a))+Math.min(b+c,rho+a))/2;
    const yaw=Math.atan2(p[1],p[0]), phi=Math.atan2(-p[2],Math.hypot(p[0],p[1]));
    const pitch=rho?phi-Math.acos(clamp((a*a+rho*rho-di*di)/(2*a*rho),-1,1)):0;
    const terminalPhase=rho?Math.atan2(-p[2]-a*Math.sin(pitch),Math.hypot(p[0],p[1])-a*Math.cos(pitch)):Math.PI;
    const v=c?Math.acos(clamp((di*di-b*b-c*c)/(2*b*c),-1,1)):0;
    const e=terminalPhase-Math.atan2(c*Math.sin(v),b+c*Math.cos(v))-pitch;
    return checked({source:[yaw,pitch,e,0,v]},p,false);
  }
  function chartSamples(s){
    const range=$("pitch-view").value;
    const slo=range==="low"?stops[1][0]-14:range==="high"?stops[1][1]-18:-180;
    const shi=range==="low"?stops[1][0]+18:range==="high"?stops[1][1]+14:180;
    return [slo,shi];
  }
  function change(p,r,z,stored=null){
    updater++;
    const tile=saved()?cellAt(r,z):null;
    const ws=stored&&saved()?(stored.witnesses||[]).map(w=>checked(w,p)).filter(Boolean):[];
    const recordStatus=stored&&saved()?stored.position:"UNKNOWN";
    if(tile?.s==="IN"&&ws.length===0&&tile.q?.length>=2)ws.push(...pair(p,tile.q[0],tile.q[1]));
    if(!stored&&tile?.s!=="OUT"&&!ws.length){
      const u0=Math.atan2(p[1],p[0])-Math.PI;
      for(let i=0;i<=14&&!ws.length;i++){
        const u=i===0&&liftAngle(u0,stops[0])?liftAngle(u0,stops[0]).q:(stops[0][0]+(stops[0][1]-stops[0][0])*i/14)*rad;
        for(let j=0;j<=44&&!ws.length;j++)ws.push(...pair(p,u,(stops[1][0]+(stops[1][1]-stops[1][0])*j/44)*rad));
      }
    }
    const conflict=ws.length>0&&(recordStatus==="NO"||tile?.s==="OUT");
    const position=conflict?"CONFLICT":ws.length?"YES":recordStatus==="NO"||tile?.s==="OUT"?"NO":"UNKNOWN";
    state={target:p,r,z,tile,stored,options:conflict?[]:ws,chosen:0,position,heading:"Untested",headingVector:null,
      ideal:ideal(p),id:++updater};
    $("radius").value=r;$("height").value=z;
    $("yaw").value="";$("pitch").value="";
    document.querySelectorAll("[data-case]").forEach(e=>e.setAttribute("aria-current",e.dataset.case===stored?.id));
    announce(position==="YES"?tile?.s==="IN"?"Point and neighborhood verified":"Point reachable · neighborhood unresolved":
      position==="NO"?"Limited position excluded at this pin":position==="CONFLICT"?"Conflicting evidence · pose withheld":"Limited position unresolved");
    show();
  }
  function chooseCase(row){if(!saved())resetProfile(false);change(row.target,row.r,row.z,row);}
  function announce(text){$("notice").textContent=text;}
  function graph(g,x0,x1,y0,y1,labels){
    const w=g.canvas.width,h=g.canvas.height, box={l:59,t:23,r:w-19,b:h-51};
    const to=(x,y)=>[box.l+(x-x0)/(x1-x0)*(box.r-box.l),box.b-(y-y0)/(y1-y0)*(box.b-box.t)];
    const from=(x,y)=>[x0+(x-box.l)/(box.r-box.l)*(x1-x0),y0+(box.b-y)/(box.b-box.t)*(y1-y0)];
    g.clearRect(0,0,w,h);g.fillStyle="#f6faf9";g.fillRect(0,0,w,h);
    g.font="13px system-ui";g.strokeStyle="#d4e3df";g.fillStyle="#365657";g.lineWidth=1;
    for(let i=0;i<=5;i++){
      const x=box.l+(box.r-box.l)*i/5,y=box.b-(box.b-box.t)*i/5;
      g.beginPath();g.moveTo(x,box.t);g.lineTo(x,box.b);g.moveTo(box.l,y);g.lineTo(box.r,y);g.stroke();
      g.fillText(fmt(x0+(x1-x0)*i/5,3),x-16,box.b+19);g.fillText(fmt(y0+(y1-y0)*i/5,3),5,y+4);
    }
    g.fillText(labels[0],w/2-33,h-9);g.fillText(labels[1],8,15);
    return {box,to,from,x0,x1,y0,y1};
  }
  function line(g,a,b,color,width=1,dash=[]){
    g.strokeStyle=color;g.lineWidth=width;g.setLineDash(dash);g.beginPath();g.moveTo(...a);g.lineTo(...b);g.stroke();g.setLineDash([]);
  }
  function mark(g,p,color,r=5){g.fillStyle=color;g.beginPath();g.arc(...p,r,0,tau);g.fill();g.strokeStyle="#fff";g.lineWidth=1.4;g.stroke();}
  function rectangle(g,to,b,color){
    const a=to(b[0],b[3]), z=to(b[1],b[2]);g.fillStyle=color;g.fillRect(a[0],a[1],z[0]-a[0]+.15,z[1]-a[1]+.15);
  }
  function renderPhysical(){
    const g=canvas("physical"), zoom=+$("zoom").value;
    const mid=data.cases[1], span=L/zoom, r0=zoom===1?0:Math.max(0,mid.r-span/2), r1=Math.min(L,r0+span);
    const z0=zoom===1?-L:mid.z-span, z1=zoom===1?L:mid.z+span;
    const map=graph(g,r0,r1,z0,z1,["Cylindrical radius","Height"]);physicalMap=map;
    const {box,to}=map;
    g.save();g.beginPath();g.rect(box.l,box.t,box.r-box.l,box.b-box.t);g.clip();
    const center=to(0,0), dx=Math.abs(to(L,0)[0]-center[0]), dy=Math.abs(to(0,L)[1]-center[1]);
    g.fillStyle="#dce9e8";g.beginPath();g.ellipse(...center,dx,dy,0,0,tau);g.fill();
    if($("overlay").checked){
      for(const tile of sections()){
        if(tile.b[1]<r0||tile.b[0]>r1||tile.b[3]<z0||tile.b[2]>z1)continue;
        rectangle(g,to,tile.b,{IN:"#369c88d0",OUT:"#dc9a8580",OPEN:"#e5d7a780"}[tile.s]);
      }
    }
    line(g,to(mid.r,z0),to(mid.r,z1),"#425e54",1,[4,5]);
    for(const row of data.cases)mark(g,to(row.r,row.z),row.position==="YES"?"#007c72":row.position==="NO"?"#b05035":"#977b39",4.5);
    mark(g,to(state.r,state.z),"#253b4b",6.5);
    g.restore();
    $("cell").textContent=saved()?state.tile?state.tile.s+" · "+state.tile.id:"Outside section":"No spatial certificate for edited profile";
  }
  function renderChart(){
    const g=canvas("chart"),[s0,s1]=chartSamples(state);
    const map=graph(g,-180,180,s0,s1,["Base yaw °","Pitch °"]);chartMap=map;
    const {to}=map,nx=128,ny=108,dx=360/nx,dy=(s1-s0)/ny;
    for(let i=0;i<nx;i++)for(let j=0;j<ny;j++){
      const u=-180+(i+.5)*dx,s=s0+(j+.5)*dy;
      if(terms(state.target,u*rad,s*rad).F<0)continue;
      const branches=pair(state.target,u*rad,s*rad,false);
      const c=branches.some(w=>w.assembly===1)?"#71bcaf":branches.length?"#b894c4":"#c7d8d7";
      rectangle(g,to,[u-dx/2,u+dx/2,s-dy/2,s+dy/2],c);
    }
    const a=to(stops[0][0],clamp(stops[1][1],s0,s1)), b=to(stops[0][1],clamp(stops[1][0],s0,s1));
    g.strokeStyle="#795e49";g.lineWidth=1.6;g.setLineDash([5,4]);g.strokeRect(a[0],a[1],b[0]-a[0],b[1]-a[1]);g.setLineDash([]);
    if(saved()&&$("events-layer").checked&&state.stored){
      for(const slice of state.stored.configuration_enclosure.fixed_yaw_slices){
        const u=slice.yaw/rad;
        for(const point of slice.points){
          const t=point.event.pitch/rad;
          if(t<s0||t>s1||point.status==="OUT")continue;
          mark(g,to(u,t),point.status==="YES"?"#327960":"#a98032",2.1);
        }
      }
    }
    const q=selected()?.source;
    if(q&&q[1]/rad>=s0&&q[1]/rad<=s1)mark(g,to(q[0]/rad,q[1]/rad),"#934922",6);
  }
  function selected(){return state.options[state.chosen]||null;}
  function renderRobot(){
    const g=canvas("robot"),w=g.canvas.width,h=g.canvas.height,[u,e]=camera;
    const toward=[Math.cos(u)*Math.cos(e),Math.sin(u)*Math.cos(e),Math.sin(e)];
    const right=[-Math.sin(u),Math.cos(u),0], up=[-Math.cos(u)*Math.sin(e),-Math.sin(u)*Math.sin(e),Math.cos(e)];
    const scale=h*.57*Number($("robot-zoom").value)/L;
    const project=p=>[w*.48+dot(p,right)*scale,h*.65-dot(p,up)*scale];
    g.clearRect(0,0,w,h);g.fillStyle="#f3f8f7";g.fillRect(0,0,w,h);
    const xyz=(r,z)=>[data.bearing[0]*r,data.bearing[1]*r,z];
    const plane=[xyz(-L*.22,-L*.55),xyz(L*.65,-L*.55),xyz(L*.65,L*.5),xyz(-L*.22,L*.5)].map(project);
    g.fillStyle="#bddad763";g.strokeStyle="#82aaa2";g.beginPath();g.moveTo(...plane[0]);plane.slice(1).forEach(p=>g.lineTo(...p));g.closePath();g.fill();g.stroke();
    for(let i=-3;i<=3;i++){const t=i*L/7;line(g,project([-L*.45,t,0]),project([L*.45,t,0]),"#cededb");line(g,project([t,-L*.45,0]),project([t,L*.45,0]),"#cededb");}
    if(state.ideal&&$("ghost").checked){
      const model=normal(state.ideal.source), q=[[0,0,0],model.E,model.W,model.P].map(project);
      q.slice(1).forEach((p,i)=>line(g,q[i],p,"#668989b5",5,[6,4]));
    }
    lastDraw=null;
    const wtn=selected();
    if(wtn){
      const model=PointingRobot.draw(g,project,toward,data.lengths,{valid:true,jointAngles:wtn.source},{showAxes:true,viewport:[w,h]});
      lastDraw={angles:wtn.source,endpoint:model.P,elbow:model.joints[2].anchor,wrist:model.joints[3].anchor};
      line(g,project(model.P),project(model.P.map((v,i)=>v+.16*L*wtn.heading[i])),"#087d72",3);
    }
    const pp=project(state.target);mark(g,pp,"#a84926",6);
    g.fillStyle="#503735";g.font="bold 14px system-ui";g.fillText("Pinned tip",pp[0]+8,pp[1]-8);
    $("pose-state").textContent=wtn?"Limited assembly · rendered from the selected five source angles":
      state.ideal?"Ideal ghost · no limited robot at this selection":"No verified robot at this selection";
    $("robot").dataset.limited=wtn?"true":"false";
  }
  function renderEvidence(){
    const row=selected(), limits=stops;
    const full=UruPosition.fiveStopFullExclusion(data.lengths,limits,state.target).full_pointing;
    $("decisions").replaceChildren(...[
      ["Position",state.position],["Requested heading",state.heading],["Full pointing",full],["Selected-start motion","Untested"],
    ].map(([k,v])=>{const d=document.createElement("div"), a=document.createElement("span");a.textContent=k;d.append(a,v);return d;}));
    const choice=$("branch");
    choice.replaceChildren(...state.options.map((w,i)=>{
      const option=document.createElement("option");option.value=i;
      option.textContent=(i+1)+" · assembly "+(w.assembly??"contact")+" · wrist "+(w.wrist??"free");
      return option;
    }));
    choice.value=state.chosen;choice.disabled=!row;
    const clear=row?row.physical.map((x,i)=>Math.min(x/rad-limits[i][0],limits[i][1]-x/rad)):[];
    $("joints").replaceChildren(...limits.map((stop,i)=>{
      const tr=document.createElement("tr");if(row&&clear[i]===Math.min(...clear))tr.className="active";
      for(const val of ["q"+(i+1),fmt(row?.source[i]/rad),fmt(row?.physical[i]/rad),row?.turns?.[i]??"—",stop.join(" … "),fmt(clear[i],6)]){
        const cell=document.createElement("td");cell.textContent=val;tr.append(cell);
      }return tr;
    }));
    $("residual").textContent=row?
      "Normalized tip residuals · source "+row.residuals[0].toExponential(2)+" · independent "+row.residuals[1].toExponential(2):
      state.position==="NO"?"A certified bound excludes a limited pose at this pin.":
      "No admitted branch is selected.";
    $("heading-detail").textContent=state.headingVector?
      "Requested unit vector "+state.headingVector.map(x=>fmt(x)).join(", ")+" · selected assembly retained.":
      row?"Actual tool direction "+row.heading.map(x=>fmt(x)).join(", "):"No selected heading.";
    if(row){$("yaw").value=fmt(row.source[0]/rad,9);$("pitch").value=fmt(row.source[1]/rad,9);}
  }
  function show(){renderPhysical();renderChart();renderRobot();renderEvidence();}
  function eventPoint(e,name){
    const c=$(name), r=c.getBoundingClientRect();
    return [(e.clientX-r.left)*c.width/r.width,(e.clientY-r.top)*c.height/r.height];
  }
  function usePair(u,s){
    if(!Number.isFinite(u)||!Number.isFinite(s)){announce("Enter finite source angles.");return;}
    const q=pair(state.target,u*rad,s*rad);
    if(!q.length){announce("Requested pair has no verified limited lift. Current selection retained.");return;}
    if(state.position==="NO"){announce("Pair conflicts with the sealed exclusion. Selection retained.");return;}
    state.options=q;state.chosen=0;state.position="YES";state.heading="Untested";state.headingVector=null;
    announce("Verified pair at the same Cartesian pin.");show();
  }
  function resetProfile(refresh=true){
    stops=data.stops.map(x=>x.slice());$("wrist-limit").value=stops[3][1];
    if(refresh)change(state.target,state.r,state.z,state.stored);
  }
  function request(){
    const q=UruRequest.create({geometry_id:"09",lengths:data.lengths,target:state.target,direction:state.headingVector||[0,0,1],
      limits:stops,profile:profileScope(),solver_version:"uru-02e-chart-v1",evidence_id:displayPhase().sha,
      target_provenance:state.stored?"binary64-anchor":"section-selection"});
    return {schema:"uru-02e-inspection-v1",request:q,request_id:UruRequest.decisionKey(q),
      section:displayPhase().sha,phase,chart:[state.r,state.z],case_id:state.stored?.id||null,
      decision:state.position,requested_heading:state.heading,selected:selected(),cell:state.tile,
      scope:"Static position and separately requested heading. Section cells use sealed spatial evidence."};
  }
  function reopen(value){
    if(value.schema!=="uru-02e-inspection-v1"||!data.phases[value.phase]||
       value.section!==data.phases[value.phase].sha)throw Error("Section identity differs");
    const q=UruRequest.create(value.request);
    if(UruRequest.decisionKey(q)!==value.request_id||!matches(q.lengths,data.lengths)||
       q.frame!=="base_xyz"||q.units!=="common_length_and_degrees")throw Error("Request identity differs");
    if(!q.limits.every((s,i)=>s&&s.length===2&&(i===3? s[0]===-s[1]&&s[1]>0&&s[1]<180:matches(s,data.stops[i]))))throw Error("Unsupported profile");
    const row=data.cases.find(x=>x.id===value.case_id&&matches(x.target,q.target));
    const [r,z]=value.chart;
    if(!Number.isFinite(r)||!Number.isFinite(z)||Math.abs(z-q.target[2])>1e-12*L||
       distance([r*data.bearing[0],r*data.bearing[1],z],q.target)>1e-12*L)throw Error("Chart pin differs");
    const previous=stops;
    stops=q.limits.map(x=>x.slice());
    const w=value.selected?checked(value.selected,q.target):null;
    if(value.selected&&!w){stops=previous;throw Error("Selected pose fails literal stops or FK");}
    phase=value.phase;$("phase").value=phase;$("wrist-limit").value=stops[3][1];
    change(q.target,r,z,row);
    if(w&&state.position!=="NO"){state.options=[w,...state.options.filter(x=>!matches(x.source,w.source))];state.chosen=0;state.position="YES";show();}
  }
  data.cases.forEach(row=>{const button=document.createElement("button");button.type="button";button.dataset.case=row.id;button.textContent=row.title;button.onclick=()=>chooseCase(row);$("probes").append(button);});
  data.phases.forEach((p,i)=>{const o=document.createElement("option");o.value=i;o.textContent=p.label;$("phase").append(o);});
  $("phase").onchange=()=>{phase=+$("phase").value;change(state.target,state.r,state.z,state.stored);};
  $("target-form").onsubmit=e=>{e.preventDefault();const r=Number($("radius").value),z=Number($("height").value);
    if(!Number.isFinite(r)||!Number.isFinite(z)||!within(r,z,[0,L,-L,L])){announce("Pin is outside the registered section. Selection retained.");return;}
    change([r*data.bearing[0],r*data.bearing[1],z],r,z);};
  $("physical").onclick=e=>{const [r,z]=physicalMap.from(...eventPoint(e,"physical"));if(within(r,z,[0,L,-L,L]))change([r*data.bearing[0],r*data.bearing[1],z],r,z);};
  $("chart").onclick=e=>usePair(...chartMap.from(...eventPoint(e,"chart")));
  $("pair-form").onsubmit=e=>{e.preventDefault();usePair(Number($("yaw").value),Number($("pitch").value));};
  $("branch").onchange=()=>{state.chosen=+$("branch").value;show();};
  $("zoom").oninput=renderPhysical;$("overlay").onchange=renderPhysical;$("pitch-view").onchange=renderChart;$("ghost").onchange=renderRobot;
  $("profile-form").onsubmit=e=>{e.preventDefault();const v=Number($("wrist-limit").value);
    if(!Number.isFinite(v)||v<=0||v>=180){announce("Wrist yaw half-width must be between 0° and 180°.");return;}
    stops[3]=[-v,v];change(state.target,state.r,state.z,state.stored);};
  $("reset-profile").onclick=()=>resetProfile();
  $("heading-form").onsubmit=e=>{e.preventDefault();const v=$("heading").value.split(",").map(Number), n=Math.hypot(...v);
    if(v.length!==3||!Number.isFinite(n)||!n){announce("Enter a finite nonzero heading triple.");return;}
    const revision=state.id, d=v.map(x=>x/n), target=state.target, profile=stops.map(s=>s.slice());
    state.heading="Checking";renderEvidence();
    Promise.resolve().then(()=>UruInverse.solve(data.lengths,target,d,profile)).then(result=>{
      if(state.id!==revision)return;
      state.heading=result.status||result.decision||"UNKNOWN";state.headingVector=d;renderEvidence();
    }).catch(()=>{if(state.id===revision){state.heading="UNKNOWN";renderEvidence();}});
  };
  $("download").onclick=()=>{const a=document.createElement("a"), u=URL.createObjectURL(new Blob([JSON.stringify(request(),null,2)],{type:"application/json"}));a.href=u;a.download="uru-02e-inspection.json";a.click();setTimeout(()=>URL.revokeObjectURL(u),2000);};
  $("reopen").onchange=async e=>{const f=e.target.files[0], revision=state.id;if(!f)return;
    try{const value=JSON.parse(await f.text());if(state.id!==revision)return;reopen(value);announce("Reopened and independently checked the saved selection.");}
    catch(error){announce("File rejected · "+error.message);}finally{e.target.value="";}};
  $("events-layer").onchange=renderChart;
  $("robot-zoom").oninput=renderRobot;
  $("camera").onclick=()=>{camera=[-.64,.39];$("robot-zoom").value=1.5;renderRobot();};
  let drag=null;$("robot").onpointerdown=e=>{drag=[e.clientX,e.clientY];$("robot").setPointerCapture(e.pointerId);};
  $("robot").onpointermove=e=>{if(!drag)return;camera[0]+=(e.clientX-drag[0])*.008;camera[1]=clamp(camera[1]+(e.clientY-drag[1])*.008,-1.2,1.2);drag=[e.clientX,e.clientY];renderRobot();};
  $("robot").onpointerup=$("robot").onpointercancel=()=>{drag=null;};
  window.uru02eInspection={request,drawn:()=>lastDraw,reopen};
  chooseCase(data.cases[0]);
})();
