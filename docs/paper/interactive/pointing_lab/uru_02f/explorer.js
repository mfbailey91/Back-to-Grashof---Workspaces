"use strict";
(() => {
  const M=Uru02FViewerModel,$=id=>document.getElementById(id);
  let data;
  try { data=M.setup(globalThis.uru02f); }
  catch(error) { $("status").textContent="Viewer data unavailable · "+error.message; return; }
  const TAU=2*Math.PI,rad=M.rad;
  const ctx=id=>$(id).getContext("2d"), fmt=(x,n=5)=>Number.isFinite(x)?Number(x.toFixed(n)).toString():"—";
  const sub=(a,b)=>a.map((x,i)=>x-b[i]),scale=(a,k)=>a.map(x=>x*k);
  const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),dist=(a,b)=>Math.hypot(...sub(a,b));
  const clamp=(n,lo,hi)=>Math.min(hi,Math.max(n,lo)), tipError=(p,q)=>dist(p,q)/L();
  const a=()=>data.arms[$("arm").value], L=()=>M.length(a()), n=()=>Number($("n").value);
  const forward=PointingMath.sourceFK, independent=UruPosition.independentPosition;
  const signColors=["#068c79","#5d58b6","#1a82aa","#a3578b","#59757a"];
  const stopColors=["#3f727a","#508148","#936147","#7158a5","#b25376"];
  const ruleColors=["#a56933","#b94c49","#924b88","#675691","#4f798c"];
  const faceCache=new Map();
  let current,branch=0,requestedHeading=null,headingEdited=false,editedWidth=null,drag=null,sectionMap=null,lastDraw=null,loading=0;
  let camera=[-.665,.57];
  let sectionPositions=[], xsMap=null;
  function note(message){$("status").textContent=message;}
  function segment(g,a,b,c,w=1,dash=[]){
    g.strokeStyle=c;g.lineWidth=w;g.setLineDash(dash);g.beginPath();g.moveTo(...a);g.lineTo(...b);g.stroke();g.setLineDash([]);
  }
  function mark(g,p,c,r=4){
    g.beginPath();g.arc(...p,r,0,TAU);g.fillStyle=c;g.fill();g.strokeStyle="#fff";g.lineWidth=1.2;g.stroke();
  }
  function label(g,text,p,opts={}){
    g.fillStyle=opts.color||"#31575f";g.font=(opts.bold?"600 ":"")+(opts.size||13)+"px system-ui";
    g.textAlign=opts.align||"left";g.fillText(text,...p);
  }
  function wipe(g){
    g.clearRect(0,0,g.canvas.width,g.canvas.height);g.fillStyle="#f8fbfa";
    g.fillRect(0,0,g.canvas.width,g.canvas.height);
  }
  function bearing(t,e){
    return {right:[Math.cos(t),-Math.sin(t),0],up:[-Math.sin(t)*Math.sin(e),-Math.cos(t)*Math.sin(e),Math.cos(e)],
      toward:[Math.sin(t)*Math.cos(e),Math.cos(t)*Math.cos(e),Math.sin(e)]};
  }
  function localPoint(e,c){
    const r=c.getBoundingClientRect();
    return [(e.clientX-r.left)*c.width/r.width,(e.clientY-r.top)*c.height/r.height];
  }
  function stopIndex(rec,stops){
    let index=-1,clearance=Infinity;
    if(rec?.[0]===1)rec[1].forEach((x,i)=>{
      const s=stops[i];if(s===null)return;
      const d=Math.min(x-s[0]*rad,s[1]*rad-x);
      if(d<clearance){index=i;clearance=d;}
    });
    return index;
  }
  function ruleIndex(r){
    const tag=String(r?.[1]||"");
    if(/elbow|radius|yaw.*elbow/.test(tag))return 0;
    if(/distance|proximal|bernstein|first-three|shoulder/.test(tag))return 1;
    if(/wrist|sector/.test(tag))return 2;
    if(/atlas|arrangement|stratum/.test(tag))return 3;
    return 4;
  }
  function tone(r,mode){
    const code=M.state(r),color=$("color").value;
    if(mode==="ideal"&&code!==0&&code!==5)return "#567c8e";
    if(code===1&&color==="signs"){
      const [sign,wrist]=r.slice(2,4);
      return sign===0||wrist===0?signColors[4]:signColors[(sign===1?0:2)+(wrist===1?0:1)];
    }
    if(code===1&&color==="stop")return stopColors[stopIndex(r,a().stops)]||"#758783";
    if(code===2&&color==="rule")return ruleColors[ruleIndex(r)];
    return M.color[code];
  }
  function legend(el,extra){
    const tags=M.names.map((name,i)=>[name,M.color[i]]);
    if(extra==="signs")tags.push(...["+ / +","+ / −","− / +","− / −","Contact"].map((x,i)=>[x,signColors[i]]));
    if(extra==="stop")tags.push(...M.fields.map((x,i)=>[x,stopColors[i]]));
    if(extra==="rule")tags.push(...["Yaw and elbow","Distance","Wrist","Signed atlas","Other exclusion"].map((x,i)=>[x,ruleColors[i]]));
    $(el).replaceChildren(...tags.map(([name,c])=>{
      const p=document.createElement("span"),s=document.createElement("i");
      s.className="swatch";s.style.background=c;p.append(s,name);return p;
    }));
  }
  const isVisible=(code,mode)=>({
    ideal:code>0&&code<5,inside:code>0&&code<5,yes:code===1,no:code===2,open:code===3,
    conflict:code===4,outside:code===0,missing:code===5
  })[mode];
  function drawVolume(element,mode,title){
    const g=element.getContext("2d"),[w,h]=[element.width,element.height];
    wipe(g);
    const D=n(),l=L(),size=Math.min(w,h)*.36/l;
    const view=bearing(Number($("turn").value)*rad,Number($("elevation").value)*rad);
    const project=p=>[w/2+dot(p,view.right)*size,h*.52-dot(p,view.up)*size];
    const grid=a().grids[D],glyphs=[],cap=Number($("clip").value);
    for(let i=0;i<grid.length;i++){
      const z=Math.floor(i/(D*D));
      if(z>cap)break;
      const r=grid[i],k=M.state(r);
      if(!isVisible(k,mode))continue;
      const p=[i%D,Math.floor(i/D)%D,z].map(j=>M.coordinate(j,D,l));
      const loc=project(p);
      glyphs.push([dot(p,view.toward),loc[0],loc[1],i,r]);
    }
    glyphs.sort((x,y)=>x[0]-y[0]);
    const side=Math.min(15,Math.max(2.3,1.52*l*size/D));
    // Each glyph is a point marker centered at its input. The spacing and
    // painter ordering do not supply a spatial classification.
    g.globalAlpha=mode==="ideal"?.47:mode==="inside"?.75:.89;
    for(const [,x,y,,r] of glyphs){
      g.fillStyle=tone(r,mode);
      g.fillRect(x-side/2,y-side/2,side,side);
    }
    g.globalAlpha=1;
    const selected=project(current.target);
    g.beginPath();g.arc(...selected,7,0,TAU);g.strokeStyle="#253c50";g.lineWidth=2.1;g.stroke();
    mark(g,selected,"#d25726",3.3);
    const origin=[62,h-56];
    [[1,0,0],[0,1,0],[0,0,1]].forEach((axis,i)=>{
      const end=project(scale(axis,l*.16)),c=project([0,0,0]);
      const loc=[origin[0]+end[0]-c[0],origin[1]+end[1]-c[1]];
      segment(g,origin,loc,"#45646d",1.6);label(g,"XYZ"[i],[loc[0]+4,loc[1]+4],{bold:true});
    });
    label(g,title,[18,26],{bold:true,size:17});
    label(g,glyphs.length.toLocaleString("en-US")+" displayed",[w-19,h-17],{align:"right"});
    if(!glyphs.length)label(g,"No centers in this layer",[w/2,h*.52],{align:"center",bold:true,size:20});
    faceCache.set(element.id,{glyphs,side,D});
  }
  function volumes(){
    const mode=$("layer").value,pair=mode==="pair";
    $("volumes").classList.toggle("comparing",pair);
    $("voxel-limited").hidden=!pair;
    drawVolume($("voxel"),pair?"ideal":mode,pair?"Ideal reach":"Selected layer");
    if(pair)drawVolume($("voxel-limited"),"yes","Limited reach");
    const counts=Array.from({length:6},()=>0);
    a().grids[n()].forEach(r=>counts[M.state(r)]++);
    $("voxel-scope").textContent=n()+"³ independent centers · Z ≤ "+fmt(M.coordinate(Number($("clip").value),n(),L()),4);
    legend("volume-legend",$("color").value);
    $("volume-legend").querySelectorAll("span").forEach((e,i)=>{ if(i<6)e.append(" "+counts[i].toLocaleString("en-US")); });
  }
  function chooseVoxel(e,id){
    const cache=faceCache.get(id);
    if(!cache)return;
    const [x,y]=localPoint(e,$(id)),pad=cache.side/2+.7;
    for(let i=cache.glyphs.length-1;i>=0;i--){
      const [,u,v,index]=cache.glyphs[i];
      if(Math.abs(u-x)<=pad&&Math.abs(v-y)<=pad){ choose({kind:"grid",n:cache.D,i:index});return; }
    }
  }
  const axes={xy:[0,1,2],xz:[0,2,1],yz:[1,2,0]};
  function section(){
    const id=$("mode").value,g=ctx("section"),coords=axes[id],linear=!!coords;
    const plane=linear?null:a().planes[id],nn=linear?n():plane.n,half=linear?L():plane.width/2,
          center=linear?[0,0]:plane.center;
    const k=Number($("slice").value),offset=linear?M.coordinate(k,nn,L()):0;
    $("slice").disabled=!linear;
    const xyz=["X","Y","Z"],horizontal=linear?xyz[coords[0]]:"Signed radius",vertical=linear?xyz[coords[1]]:"Z";
    $("slice-value").textContent=linear?xyz[coords[2]]+" = "+fmt(offset,7):
      "Bearing "+fmt(Math.atan2(a().bearing[1],a().bearing[0])/rad,2)+"°";
    wipe(g);
    const [w,h]=[g.canvas.width,g.canvas.height],dim=Math.min(w-107,h-85),x0=68,y0=21,d=dim/nn;
    const bbox=[center[0]-half,center[1]-half,center[0]+half,center[1]+half];
    const map=([x,y,z])=>linear?[...[x,y,z].filter((_,i)=>coords.slice(0,2).includes(i)),[x,y,z][coords[2]]]:
      [x*a().bearing[0]+y*a().bearing[1],z,-x*a().bearing[1]+y*a().bearing[0]];
    function to(p){ const [x,y,z]=map(p);return [x0+(x-bbox[0])*dim/(2*half),y0+(bbox[3]-y)*dim/(2*half),z-offset]; }
    function at(i,j){
      if(!linear)return {loc:{kind:"plane",part:id,i:j*nn+i},record:plane.records[j*nn+i]};
      const ix=[];
      ix[coords[0]]=i;ix[coords[1]]=j;ix[coords[2]]=k;
      const index=(ix[2]*nn+ix[1])*nn+ix[0];
      return {loc:{kind:"grid",n:nn,i:index},record:a().grids[nn][index]};
    }
    sectionMap={x0,y0,dim,nn,at};
    for(let j=0;j<nn;j++)for(let i=0;i<nn;i++){
      const r=at(i,j).record;
      g.fillStyle=tone(r,"inside");
      g.fillRect(x0+i*d,y0+(nn-1-j)*d,d+.22,d+.22);
    }
    g.strokeStyle="#78929a";g.lineWidth=1;g.strokeRect(x0,y0,dim,dim);
    label(g,vertical,[18,16],{bold:true});
    label(g,horizontal,[x0+dim/2,h-16],{align:"center",bold:true});
    for(let i=0;i<=4;i++){
      const yy=y0+dim*i/4,xx=x0+dim*i/4;
      label(g,fmt(bbox[3]-2*half*i/4,4),[x0-8,yy+4],{align:"right"});
      label(g,fmt(bbox[0]+2*half*i/4,4),[xx,y0+dim+18],{align:"center"});
    }
    const inBox=(x,y)=>x>=x0&&x<=x0+dim&&y>=y0&&y<=y0+dim;
    sectionPositions=[];
    if(!linear){
      const ray=a().probes.filter(x=>x.id.startsWith("w-ray"));
      if(ray.length){
        g.save();g.beginPath();g.rect(x0,y0,dim,dim);g.clip();
        segment(g,to([0,0,0]).slice(0,2),to(scale(ray.at(-1).p,1.25)).slice(0,2),"#1f426c",1.5,[5,4]);g.restore();
      }
      a().probes.forEach((pin,i)=>{
        const [x,y,z]=to(pin.p);
        if(!inBox(x,y)||Math.abs(z)>1e-8*L())return;
        const key=String.fromCharCode(65+i);
        mark(g,[x,y],"#1c344c",4);
        label(g,key,[x+8,y-5],{bold:true,size:14});
        sectionPositions.push({x,y,id:pin.id});
      });
    }
    const [cx,cy,gap]=to(current.target),on=Math.abs(gap)<=1e-10*L();
    if(inBox(cx,cy)){
      g.beginPath();g.arc(cx,cy,7,0,TAU);g.strokeStyle="#1e4263";g.lineWidth=2.4;
      if(!on)g.setLineDash([3,2]);g.stroke();g.setLineDash([]);
      if(on)mark(g,[cx,cy],"#d25726",3.5);
    }
    $("distance").textContent=(on?"Selected point lies on this plane.":"Selected point is "+fmt(Math.abs(gap),8)+" model units from this plane.")+
      " "+nn+" × "+nn+" independent section samples.";
    legend("section-legend",$("color").value);
  }
  function chooseSection(e){
    const [x,y]=localPoint(e,$("section"));
    const hit=sectionPositions.find(p=>Math.hypot(p.x-x,p.y-y)<=7);
    if(hit){choose({kind:"probe",id:hit.id});return;}
    const {x0,y0,dim,nn,at}=sectionMap;
    if(x<x0||x>=x0+dim||y<y0||y>=y0+dim)return;
    const i=Math.floor((x-x0)*nn/dim), j=nn-1-Math.floor((y-y0)*nn/dim);
    choose(at(i,j).loc);
  }

  function ideal(p){
    const [a0,b,c]=a().abc,l=L(),r=Math.hypot(...p),f=Math.hypot(p[0],p[1]);
    if(r>l||r<Math.max(0,2*Math.max(a0,b,c)-l))return null;
    const dt=(Math.max(Math.abs(b-c),Math.abs(r-a0))+Math.min(b+c,r+a0))/2;
    const u=Math.atan2(p[1],p[0]),phi=Math.atan2(-p[2],f);
    const s=r?phi-Math.acos(clamp((a0*a0+r*r-dt*dt)/(2*a0*r),-1,1)):0;
    const v=c?Math.acos(clamp((dt*dt-b*b-c*c)/(2*b*c),-1,1)):0;
    const q=[u,s,Math.atan2(-p[2]-a0*Math.sin(s),f-a0*Math.cos(s))-s-
      Math.atan2(c*Math.sin(v),b+c*Math.cos(v)),0,v];
    const frame=forward(...a().abc,q);
    return tipError(p,frame.P)<=1e-10?frame:null;
  }
  function robot(){
    const g=ctx("robot"),[w,h]=[g.canvas.width,g.canvas.height], l=L(), sc=h*.47*Number($("zoom").value)/l;
    const view=bearing(...camera), project=p=>[w*.51+dot(p,view.right)*sc,h*.60-dot(p,view.up)*sc];
    wipe(g);
    const [dx,dy]=a().bearing,toPlane=(r,z)=>[r*dx,r*dy,z];
    const vertices=[toPlane(-l*.63,-l*.42),toPlane(l*.63,-l*.42),toPlane(l*.63,l*.72),toPlane(-l*.63,l*.72)].map(project);
    g.beginPath();g.moveTo(...vertices[0]);for(const p of vertices.slice(1))g.lineTo(...p);g.closePath();
    g.fillStyle="#b5d5cf66";g.fill();g.strokeStyle="#86a8a3";g.stroke();
    for(let i=-4;i<=4;i++){
      const q=i*l/8;
      segment(g,project([-l*.5,q,0]),project([l*.5,q,0]),"#ccdedb");
      segment(g,project([q,-l*.5,0]),project([q,l*.5,0]),"#ccdedb");
    }
    const ghost=$("ghost").checked?ideal(current.target):null;
    if(ghost){
      const p=[[0,0,0],ghost.E,ghost.W,ghost.P].map(project);
      for(let i=0;i<3;i++)segment(g,p[i],p[i+1],"#587e8290",4,[6,4]);
    }
    const wtn=current.options[branch];
    lastDraw=null;
    if(wtn){
      const model=PointingRobot.draw(g,project,view.toward,a().abc,{valid:true,jointAngles:wtn.source},
                                    {showAxes:true,viewport:[w,h]});
      lastDraw={source:wtn.source,tip:model.P,elbow:model.joints[2].anchor,wrist:model.joints[3].anchor};
      const heading=model.P.map((x,i)=>x+l*.16*wtn.heading[i]);
      segment(g,project(model.P),project(heading),"#007e71",2.5);
    }
    const p=project(current.target);
    mark(g,p,"#bd4d2a",5.4);label(g,"Pinned tip",[p[0]+8,p[1]-5],{bold:true});
    $("robot").dataset.limited=wtn?"true":"false";
    $("pose-scope").textContent=wtn?"Articulated pose from the selected five source angles.":
      ghost?"Ideal ghost at the selected pin. Limited pose unavailable.":"Limited pose unavailable at this pin.";
  }

  function xs(){
    const g=ctx("xs"),[w,h]=[g.canvas.width,g.canvas.height],[A,B,C]=a().abc,[x,y,z]=current.target;
    const rr=x*x+y*y,rho=rr+z*z,k=(rho+A*A-B*B-C*C)/2,
      ymax=Math.max(C*C*1.07,1e-9),xmax=Math.max(1e-6,C*1.06);
    const W=w-82,H=h-57,to=(X,S)=>[53+(X/xmax+1)*W/2,17+(1-S/ymax)*H];
    wipe(g);g.strokeStyle="#d1dfdd";g.strokeRect(53,17,W,H);
    const cap=X=>Math.min(rr,rho-((k-B*X)/A)**2,C*C-X*X);
    g.fillStyle="#bba8d250";
    for(let i=0;i<360;i++){
      const X=(2*i+1-360)*xmax/360,Y=cap(X);
      if(Y<0)continue;
      const p=to(X,Y);g.fillRect(p[0]-W/720,p[1],W/360+1,to(X,0)[1]-p[1]);
    }
    const arr=current.meta.arrangement;
    const events=!current.edited?(arr?.x_events||[]).map(e=>({...e,physical:e.x*L()})):[];
    for(const event of events){
      if(Math.abs(event.physical)>xmax)continue;
      segment(g,to(event.physical,0),to(event.physical,ymax),"#a695ad4d",.7,[2,4]);
    }
    function curve(fn,color){
      let previous=null;
      for(let i=0;i<=160;i++){
        const X=xmax*(2*i/160-1),Y=fn(X);
        if(!Number.isFinite(Y)||Y<0||Y>ymax){previous=null;continue;}
        const value=to(X,Y);
        if(previous)segment(g,previous,value,color,1);
        previous=value;
      }
    }
    for(const [i,stop] of current.profile.entries()){
      if(!stop)continue;
      for(const d of stop){
        const t=d*rad,co=Math.cos(t),si=Math.sin(t);
        if(i===0)curve(()=> (y*co-x*si)**2, stopColors[i]);
        if(i===1&&Math.abs(co)>1e-12)curve(X=>rr-(((k-B*X)/A+z*si)/co)**2,stopColors[i]);
        if(i===2&&Math.abs(si)>1e-12)curve(X=>C*C-X*X-(((k-B*X)/A-A-(B+X)*co)/si)**2,stopColors[i]);
        if(i===3&&Math.abs(co)>1e-12)curve(X=>X*X*(si/co)**2,stopColors[i]);
        if(i===4)curve(X=>C*C*co*co-X*X,stopColors[i]);
      }
    }
    curve(cap,"#675084");
    const support=current.edited?null:current.meta.chart_samples;
    for(const [xn,sn,dimension,branches] of support?.strata||[]){
      const X=xn*L(), S=sn*L()**2;
      if(Math.abs(X)<=xmax&&S>=0&&S<=ymax&&(branches>0||dimension===0))
        mark(g,to(X,S),branches>0?"#287d6eba":"#88718ea0",dimension===0?2.7:1.8);
    }
    const positions=current.options.map(wtn=>{
      const q=wtn.source,distance=C*Math.cos(q[4]),X=distance*Math.cos(q[3]),J=distance*Math.sin(q[3]);
      return to(X,J*J);
    });
    positions.forEach((p,index)=>{if(index!==branch)mark(g,p,"#1b8577a0",3.2);});
    if(positions[branch])mark(g,positions[branch],"#ae4e26",5);
    xsMap={events,positions,x0:53,w:W,xmax};
    label(g,"S = J²",[8,16],{bold:true});
    label(g,"X",[w*.53,h-11],{bold:true});
    label(g,fmt(-xmax,4),[51,h-13]);
    label(g,fmt(xmax,4),[w-27,h-13],{align:"right"});
    $("xs-caption").textContent=(arr&&!current.edited?
      "Signed chart "+arr.status+" · Coverage "+arr.coverage+" · "+events.length+" isolated X events. ":"")+
      "Shading shows ideal support. Teal dots show evaluated admissible representatives and the orange dot is the selected pose.";
    $("xs-event").textContent=events.length?"Click a marked X value to inspect its event labels.":"";
    $("xs-legend").replaceChildren(...[
      ["Ideal support","#bba8d2"],["Selected pose","#ae4e26"],["Admitted representative","#1b8577"],
      ...M.fields.map((f,i)=>[f+" endpoints",stopColors[i]]),
    ].map(([name,c])=>{
      const p=document.createElement("span"), sw=document.createElement("i");
      sw.className="swatch";sw.style.background=c;p.append(sw,name);return p;
    }));
  }

  function evidence(){
    const w=current.options[branch],code=current.verdict,rec=$("decision");
    rec.textContent=M.states[code];rec.dataset.status=M.states[code];
    $("pin-name").textContent=current.label+" · "+(current.loc.kind==="probe"?"Exact pin":"Independent center");
    $("target").textContent=current.target.map((v,i)=>"XYZ"[i]+" "+Number(v).toString()).join(" · ");
    $("reason").textContent=String(current.reason).replace(/_/g," ");
    $("pose").replaceChildren(...current.options.map((p,i)=>{
      const el=document.createElement("option");el.value=i;
      el.textContent="Pose "+(i+1)+" · assembly "+p.assembly+" · wrist "+p.wrist;return el;
    }));
    $("pose").disabled=!w;$("pose").value=branch;
    const smallest=w?Math.min(...w.clearance.filter(x=>x!==null)):Infinity;
    $("angles").replaceChildren(...current.profile.map((s,i)=>{
      const tr=document.createElement("tr");if(w&&w.clearance[i]===smallest)tr.className="tight";
      for(const value of [M.fields[i],fmt(w?.source[i]/rad),fmt(w?.physical[i]/rad),w?.turns[i]??"—",s?s.join(" … "):"Free",fmt(w?.clearance[i]/rad,6)]){
        const td=document.createElement("td");td.textContent=value;tr.append(td);
      }return tr;
    }));
    $("residual").textContent=w?"Normalized tip residuals · source "+w.errors[0].toExponential(2)+
      " · independent "+w.errors[1].toExponential(2)+" · actual heading "+w.heading.map(x=>fmt(x,6)).join(", "):"";
    $("receipt").replaceChildren();
    if(current.meta.receipt){
      const button=document.createElement("button");
      button.type="button";button.textContent="Save point certificate";
      button.onclick=()=>save("URU_02F_certificate.json",new Blob([JSON.stringify(current.meta.receipt,null,2)+"\n"],{type:"application/json"}));
      $("receipt").append(button);
    }
    $("wrist").value=current.profile[3]&&current.profile[3][0]===-current.profile[3][1]?current.profile[3][1]:"";
    $("profile").textContent=current.edited?"Edited wrist yaw. Voxel and section colors use the released five stops.":
      "Selected pin profile · "+(M.equal(current.profile,a().stops)?"released five stops":"separate control");
    $("heading-note").textContent=requestedHeading?
      "Retained heading request · "+requestedHeading.join(", ")+". Position evidence uses free direction.":"Requested heading unspecified.";
  }
  function render(){
    volumes();section();robot();xs();evidence();
  }
  function setPins(){
    $("pin").replaceChildren(...a().probes.map(p=>{
      const option=document.createElement("option");option.value=p.id;option.textContent=p.title||p.id;return option;
    }));
  }
  function choose(loc,retainId=null){
    const arm=$("arm").value,selected=M.lookup(data,arm,loc),profile=selected.stops.map(x=>x&&x.slice());
    if(editedWidth!==null)profile[3]=[-editedWidth,editedWidth];
    current=M.selection(data,arm,loc,profile,forward,independent);loading++;
    branch=Math.max(0,current.options.findIndex(w=>w.id===retainId));
    if(!headingEdited){
      requestedHeading=M.finiteTuple(current.meta.requested_heading,3)?current.meta.requested_heading:null;
      $("heading").value=requestedHeading?.join(", ")||"";
    }
    $("pin").value=loc.kind==="probe"?loc.id:"";
    note(M.names[current.verdict]+" · "+current.label);
    render();
  }
  function changeArm(){
    setPins();
    choose({kind:"probe",id:a().probes[0].id});
  }
  function updateGrid(){
    for(const key of ["slice","clip"]){
      $(key).max=n()-1;$(key).value=key==="slice"?Math.floor(n()/2):n()-1;
    }
    render();
  }
  function save(name,blob){
    const link=document.createElement("a"),url=URL.createObjectURL(blob);
    link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  }
  function csv(){
    const rows=["arm,resolution,index,x,y,z,status,method,nearest_stop,min_normalized_residual,request_key"];
    const D=n(), l=L(),escape=v=>'"'+String(v).replaceAll('"','""')+'"';
    for(const [i,r] of a().grids[D].entries()){
      const x=[i%D,Math.floor(i/D)%D,Math.floor(i/(D*D))].map(k=>M.coordinate(k,D,l));
      const arm=$("arm").value;
      const id=M.requestId({arm,target:x,profile:a().stops},a().abc);
      rows.push([arm,D,i,...x,M.states[M.state(r)],escape(r?.[0]===1?r[6]||"":r?.[1]||""),
        r?.[0]===1?M.fields[stopIndex(r,a().stops)]||"":"",
        r?.[0]===1?Math.min(r[4],r[5]):"",escape(id)].join(","));
    }
    save("URU_02F_"+$("arm").value+"_"+D+".csv",new Blob([rows.join("\n")+"\n"],{type:"text/csv"}));
  }
  $("arm").onchange=changeArm;$("n").onchange=updateGrid;
  $("pin").onchange=()=>choose({kind:"probe",id:$("pin").value});
  for(const id of ["layer","color","turn","elevation","clip","mode","slice"])$(id).oninput=render;
  $("section").onclick=chooseSection;
  $("xs").onclick=e=>{
    if(!xsMap)return;
    const p=localPoint(e,$("xs"));
    const index=xsMap.positions.findIndex(where=>dist(where,p)<=7);
    if(index>=0){branch=index;evidence();robot();xs();return;}
    const x=xsMap.xmax*(2*(p[0]-xsMap.x0)/xsMap.w-1);
    const hit=xsMap.events.reduce((best,e)=>!best||Math.abs(e.physical-x)<Math.abs(best.physical-x)?e:best,null);
    if(hit)$("xs-event").textContent="X = "+fmt(hit.physical,8)+" · "+hit.labels.join(", ");
  };
  for(const id of ["voxel","voxel-limited"])$(id).onclick=e=>chooseVoxel(e,id);
  $("pose").onchange=()=>{branch=Number($("pose").value);evidence();robot();xs();};
  $("ghost").onchange=robot;$("zoom").oninput=robot;
  $("profile-form").onsubmit=e=>{
    e.preventDefault();const w=Number($("wrist").value);
    if(!Number.isFinite(w)||w<=0||w>=180){note("Enter a wrist yaw half-width between 0° and 180°.");return;}
    editedWidth=w;choose(current.loc,current.options[branch]?.id);
  };
  $("profile-reset").onclick=()=>{editedWidth=null;choose(current.loc,current.options[branch]?.id);};
  $("heading-form").onsubmit=e=>{
    e.preventDefault();const input=$("heading").value.trim(),v=input?input.split(",").map(Number):null;
    if(v&&(!M.finiteTuple(v,3)||!Math.hypot(...v))){note("Enter a finite nonzero heading triple.");return;}
    requestedHeading=v;headingEdited=true;loading++;evidence();note("The heading request is retained with this inspection.");
  };
  $("reset-camera").onclick=()=>{$("turn").value=-37;$("elevation").value=24;camera=[-.665,.57];$("zoom").value=1.26;render();};
  $("robot").onpointerdown=e=>{drag=[e.clientX,e.clientY];$("robot").setPointerCapture(e.pointerId);};
  $("robot").onpointermove=e=>{
    if(!drag)return;
    camera[0]+=.008*(e.clientX-drag[0]);camera[1]=clamp(camera[1]+.008*(e.clientY-drag[1]),-1.15,1.35);
    drag=[e.clientX,e.clientY];robot();
  };
  $("robot").onpointerup=$("robot").onpointercancel=()=>{drag=null;};
  $("csv").onclick=csv;
  const exportRecord=()=>M.exportState(data,current,branch,requestedHeading);
  $("export").onclick=()=>save("URU_02F_inspection.json",new Blob([JSON.stringify(exportRecord(),null,2)+"\n"],{type:"application/json"}));
  $("import").onchange=async e=>{
    const f=e.target.files[0],stamp=loading;if(!f)return;
    try{
      const record=JSON.parse(await f.text());
      if(loading!==stamp){note("A newer selection is active. The saved request was skipped.");return;}
      const restored=M.reopen(data,record,forward,independent);
      current=restored.selection;branch=restored.index;requestedHeading=restored.heading;headingEdited=true;loading++;
      editedWidth=current.edited?current.profile[3][1]:null;$("arm").value=current.arm;
      if(current.loc.kind==="grid"){
        $("n").value=current.loc.n;$("clip").max=n()-1;$("clip").value=n()-1;
        $("slice").max=n()-1;$("slice").value=Math.floor(n()/2);
      }
      setPins();$("pin").value=current.loc.kind==="probe"?current.loc.id:"";
      $("heading").value=requestedHeading?.join(", ")||"";
      render();note("Reopened the recorded pin and checked the selected physical evidence.");
    }catch(error){note("File rejected · "+error.message);}finally{e.target.value="";}
  };
  $("save-png").onclick=()=>{
    const out=document.createElement("canvas");out.width=1500;out.height=1190;
    const g=out.getContext("2d");g.fillStyle="#f1f7f5";g.fillRect(0,0,out.width,out.height);
    label(g,"URU 02F · Arm "+$("arm").value+" · "+M.names[current.verdict],[24,42],{bold:true,size:24});
    label(g,current.label+" · "+current.target.join(", "),[24,71],{size:16});
    g.drawImage($("voxel"),20,96,$("voxel-limited").hidden?740:370,553);
    if(!$("voxel-limited").hidden)g.drawImage($("voxel-limited"),390,96,370,553);
    g.drawImage($("section"),770,96,710,553);
    g.drawImage($("robot"),20,660,740,510);g.drawImage($("xs"),770,710,710,350);
    label(g,"Independent center samples · "+$("distance").textContent,[770,1145],{size:15});
    out.toBlob(blob=>save("URU_02F_"+$("arm").value+".png",blob),"image/png");
  };
  window.uru02fInspection={exportRecord,drawn:()=>lastDraw,
    visible:()=>faceCache.get("voxel")?.glyphs.map(x=>x.slice(1,4))||[],
    gridCanvas:()=>({width:$("voxel").width,height:$("voxel").height})};
  setPins();choose({kind:"probe",id:a().probes[0].id});
})();
