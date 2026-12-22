'use strict';
// V2 PRESENTATION LAYER. Existing exact geometry, atlas and IK functions stay authoritative.
(function(){
  const palettes={base:'#53687a', a:'#8261b3', b:'#14848d', c:'#d08345', v:'#d2a43a', positive:'#087e7c', other:'#886bb0', partial:'#cf8453', non:'#96a5b2'};
  const settings={view:'dashboard',slide:0,mode:'great',playing:false,phase:0,speed:1,focus:'all',cam:{az:-55,el:26,zoom:1},showAxes:false,housingScale:1,planes:false,sliceMode:'horizontal',sliceFollow:true,sliceHeight:0};
  let linkedUruRequest=null;
  try { if(new URLSearchParams(location.search).has("uru02b"))linkedUruRequest=UruRequest.fromSearch(location.search); }
  catch { linkedUruRequest=null; }
  const scenes=[
    ['Physical 5R arm','The assembled robot-like shell and the simple five-axis joint/link model show the same configuration.'],
    ['Individual decompositions','R₁–R₅, their U–R–U grouping, virtual Sᵥ closure, and an illustrative single-coordinate slice.'],
    ['Four normalized radii','These are geometry parameters, not physical links arranged on four Cartesian axes.'],
    ['Square-bipyramid atlas + plane section','A gold cutting plane exposes the colored cross-section. Choose C=constant or a plane containing the fixed-arm trajectory.'],
    ['Pointing workspace','The atlas-line intersections pull back to exact radial balls and shells for the specified 5R family.'],
    ['Pointing sphere','The colored directions represent existence across admissible assemblies.'],
    ['Workspace atlas · ten arms','Same physical scale and three workspace views for every geometry.']
  ];
  const clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
  function make(tag,attrs,contents){let el=document.createElement(tag);for(let [k,v] of Object.entries(attrs||{})){if(k==='class')el.className=v;else if(k==='text')el.textContent=v;else el.setAttribute(k,v)}if(contents!==undefined)el.innerHTML=contents;return el}
  const panelArm=$('arm').closest('.panel'),topgrid=document.querySelector('.topgrid'),main=document.querySelector('.main');
  const armCanvas=$('arm'),armOldParent=armCanvas.parentNode;
  const duo=make('div',{class:'armduo'});
  const fac=make('div',{},'<div class="vizlabel">Articulated 5R facsimile</div>');
  const axis=make('div',{},'<div class="vizlabel">Original links and five revolute joint axes</div>');
  armOldParent.insertBefore(duo,armCanvas);fac.appendChild(armCanvas);duo.append(fac,axis);axis.appendChild(make('canvas',{id:'armSkeleton',class:'viz tall'}));
  const pa=panelArm.querySelector('.sub');pa.innerHTML='Same 5R kinematics, two render styles. <span class="cam-hint">Drag a 3D canvas to rotate · scroll to zoom.</span>';
  const focusRow=make('div',{class:'panellabels'});focusRow.style.marginBottom='8px';focusRow.innerHTML='<span class="cam-hint">Inspect joints: <select id="armfocus"><option value="all">All R₁–R₅</option><option value="shoulder">R₁ + R₂ · Shoulder U</option><option value="elbow">R₃ · Elbow R</option><option value="wrist">R₄ + R₅ · Wrist U</option><option value="closure">Virtual Sᵥ closure</option><option value="slice">Frozen-λ illustration</option></select></span><span class="cam-hint">Shoulder and wrist bearing pairs share a true axis intersection.</span>';
  duo.before(focusRow);
  const styleRow = make('div',{class:'workspace-controls robot-controls'},
    '<label><input id="armaxes" type="checkbox"> Show axes through housings</label>'
    + '<label>Housing style <select id="housingScale"><option value="1">Standard</option><option value=".8">Compact</option></select></label>');
  duo.before(styleRow);
  const preview = PointingLabPreview;
  preview?.install(styleRow,$('armread'),()=>render());
  const jointDemoStamp = make('div',{id:'jointDemoStamp',class:'readout',hidden:''});
  duo.after(jointDemoStamp);
  const decomp=make('section',{class:'panel decomp-panel'},'<h2>Decomposing the five-joint manipulator</h2><p class="sub">Each miniature shares the same lengths, target, pose, and camera. Colors identify physical joint groups; dashed gold is virtual ground.</p><div id="decompgrid" class="decompgrid"></div><div class="decompfoot">Grouping five physical revolutes as shoulder U + elbow R + wrist U does <b>not</b> remove a degree of freedom. Fixing the tool position and introducing a virtual spherical joint gives the 2-DOF parent closure. A further valid independent slice may produce 1 DOF; the final card is an illustration, <b>not</b> a certified UURU child.</div>');
  topgrid.after(decomp);
  if (preview) decomp.append(make('p',{id:'v2DecompNote',class:'readout',hidden:''}));
  const cards=[
    ['axes','1 · Five revolute axes','R₁ and R₂ intersect at O; R₃ sits at E; R₄ and R₅ intersect at W.'],
    ['groups','2 · U – R – U grouping','Shoulder U (2R), elbow R (1R), wrist U (2R): five physical DOF.'],
    ['closure','3 · U – R – U – Sᵥ parent','Add dashed ground O–P and virtual spherical closure at fixed P.'],
    ['slice','4 · One-coordinate slice','Illustrative λ-constant slice of the 2D parent, not a verified child.']
  ];
  cards.forEach(([id,h,description])=>{const wrap=make('div',{class:'decompcell'},`<h3>${h}</h3><p>${description}</p>`);wrap.appendChild(make('canvas',{id:`decomp-${id}`,class:'viz','data-rotate':'true'}));$('decompgrid').appendChild(wrap)});
  const head=make('div',{id:'v2bar'},'<strong>VIEW</strong> <button id="dashboard" class="selected">Dashboard</button><button id="slides">Slide view</button><span class="v2right"></span><strong>CAMERA</strong><button data-camera="iso" class="selected">3D</button><button data-camera="front">Front</button><button data-camera="side">Side</button><button data-camera="top">Top</button><button id="capture">Save view</button>');
  main.insertBefore(head,main.firstChild);
  const slideBar=make('div',{id:'v2presentation'},'<button id="slideBack">◀ Previous</button><strong id="slideTitle">1 · Physical arm</strong><small id="slidePage">1 / 6</small><button id="slideForward">Next ▶</button><button id="slidePrint">Print slide</button>');
  head.after(slideBar);
  [panelArm,decomp,...document.querySelectorAll('.topgrid > .panel:not(:first-child)'),...document.querySelectorAll('.bottomgrid > .panel'),$('sphere').closest('.panel')].forEach((e,i)=>e.dataset.slide=String(i));
  let paneList=[panelArm,decomp,document.querySelector('#radii').closest('.panel'),document.querySelector('#atlas').closest('.panel'),document.querySelector('#workspace').closest('.panel'),document.querySelector('#sphere').closest('.panel')];
  const gallerySlide = make('section',{class:'panel gallery-slide'},
    '<h2>Ten-arm pointing workspace atlas</h2><p class="sub">Analytical-radius cutaways at a common physical scale. The cases include disconnected shells, empty coverage and isolated radii.</p>'
    + '<a class="gallery-link" href="workspace_atlas/index.html">Open the interactive atlas</a>'
    + '<div class="gallery-plates"><img src="workspace_atlas/plates/plate-1.png" alt="Analytical comparison plate, cases 01 to 05">'
    + '<img src="workspace_atlas/plates/plate-2.png" alt="Analytical comparison plate, cases 06 to 10"></div>');
  main.appendChild(gallerySlide);
  paneList.push(gallerySlide);
  paneList.forEach((e,i)=>e.dataset.slide=String(i));
  const azlegend=make('div',{id:'atlaslegend'},'<span><b style="background:#13877d"></b>Full pointing</span><span><b style="background:#886bb0"></b>Other Grashof region</span><span><b style="background:#d9a178"></b>Assemblable, not Grashof</span><span><b style="background:#bdcbd2"></b>Equality planes</span>');
  $('atlas').after(azlegend);
  $('atlas').closest('.panel').querySelector('.sub').textContent='Colored behavior sectors, with an interactive gold cutting plane and its exact 2D cross-section below.';
  const visualWorkspace = LabWorkspaceView.init(
    () => ({lengths:[state.a,state.b,state.c],target:point(),direction:pointing()}), () => render(),
    preview ? (g,position) => {
      const query = atlas(state.a,state.b,state.c,norm(point()));
      const sphereStatus=PointingMath.directionCoverage(state.a,state.b,state.c,point()).status;
      preview.mark(g,position,preview.coverage(query,sphereStatus));
    } : undefined);
  const showplanes=make('label',{class:'check'},'<input id="planes" type="checkbox"> Show change-point planes in atlas');
  $('atlaslegend').after(showplanes);
  const slicePanel=make('section',{class:'slice-panel'},`<div class="slice-head"><strong>Plane through mechanism-parameter space</strong><span id="sliceStatus" class="slice-badge">live section</span></div>
    <div class="slice-controls"><label>Orientation <select id="sliceMode" aria-label="Atlas cutting plane"><option value="horizontal">Horizontal: C = constant</option><option value="armline">Along fixed-arm line</option></select></label>
    <label class="slice-follow"><input id="sliceFollow" type="checkbox" checked> Follow active C</label></div>
    <div class="slice-slider"><label for="sliceHeight">Plane height C: <output id="sliceHeightText">0.000</output></label><input type="range" id="sliceHeight" min="-1" max="1" step="0.005" value="0" disabled></div>
    <canvas class="viz" id="atlasSection" role="img" aria-label="Two-dimensional section of the colored square bipyramid"></canvas>
    <div id="sliceReadout" class="readout"></div>
    <p class="slice-note">This cuts <b>mechanism-design space</b>, not the physical robot. Sector color denotes an exact all-assembly predicate for the structured 5R control, not certified child-trace reconstruction.</p>`);
  showplanes.after(slicePanel);
  // The slide shows the solid and its section side-by-side, while dashboard
  // stacks them at readable width. DOM identities stay unchanged.
  const atlasViews=make('div',{class:'atlas-views'}),atlasLeft=make('div',{class:'atlas-left'});
  $('atlas').before(atlasViews);atlasViews.append(atlasLeft,slicePanel);
  atlasLeft.append($('atlas'),$('atlaslegend'),showplanes);
  $('sliceMode').onchange=e=>{settings.sliceMode=e.target.value;updateSliceUI();render()};
  $('sliceFollow').onchange=e=>{settings.sliceFollow=e.target.checked;if(settings.sliceFollow)settings.sliceHeight=contrast(atlas(state.a,state.b,state.c,state.rho))[2];updateSliceUI();render()};
  $('sliceHeight').oninput=e=>{settings.sliceHeight=+e.target.value;settings.sliceFollow=false;$('sliceFollow').checked=false;updateSliceUI();render()};
  function updateSliceUI(){const horizontal=settings.sliceMode==='horizontal';
    $('sliceFollow').parentElement.hidden=!horizontal;
    $('sliceHeight').disabled=!horizontal||settings.sliceFollow;
    $('sliceHeight').value=String(settings.sliceHeight);
    $('sliceHeightText').textContent=settings.sliceHeight.toFixed(3);
    $('sliceHeight').closest('.slice-slider').hidden=!horizontal;
    $('sliceStatus').textContent=horizontal?'horizontal cross-section':'arm-trajectory cross-section';
  }
  updateSliceUI();
  const animation=make('div',{id:'v2play'},'<h2>Animation</h2><div class="v2input"><label for="animMode">Demonstration</label><select id="animMode"><option value="great">Pointing great-circle</option><option value="target">Move the virtual ground</option><option value="morph">Morph physical link lengths</option><option value="story">Guided sequence</option><option value="joint">Isolated joint FK demo</option></select></div><div class="v2buttons"><button id="playpause" class="play">▶ Play</button><button id="resetAnim">↺ Reset</button><button id="stepFrame">Frame +</button></div><div class="v2input"><label for="animSpeed">Speed</label><select id="animSpeed"><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="1.5">1.5×</option><option value="2">2×</option></select></div><input id="progress" type="range" min="0" max="1000" value="0" aria-label="Scrub animation"><div id="v2story">Fixed geometry, fixed target: only the requested pointing direction changes.</div><div class="v2note">Animation is illustrative; points outside the exact feasible set are shown as requests, never false assembled poses. The atlas stays fixed during a direction sweep at fixed geometry and target.</div>');
  $('sliders').after(animation);
  if (preview) $('animMode').append(make('option',{value:'targetOrbit',text:'Move target in 3D'}));
  const orbitNote=make('div',{class:'v2note'},'Rotate any 3D canvas by dragging. The camera is shared across the robot, decompositions, atlas, pointing sphere, and cutaway. Front/Side/Top provide orthographic presets.');
  animation.after(orbitNote);
  const note=make('div',{id:'slideNotes'});decomp.appendChild(note);note.textContent='R₁ and R₂ share O, and R₄ and R₅ share W. The intermediate yokes are rigid bodies. Bearing placement along the axes is illustrative.';
  function refreshSlide(){paneList.forEach((el,i)=>el.classList.toggle('active-slide',i===settings.slide));$('slideTitle').textContent=`${settings.slide+1} · ${scenes[settings.slide][0]}`;$('slidePage').textContent=`${settings.slide+1} / ${scenes.length}`; if(settings.view==='slides')setTimeout(render,20)}
  function setView(which){settings.view=which;document.body.classList.toggle('slide-mode',which==='slides');$('slides').classList.toggle('selected',which==='slides');$('dashboard').classList.toggle('selected',which==='dashboard');refreshSlide();render()}
  $('dashboard').onclick=()=>setView('dashboard');$('slides').onclick=()=>setView('slides');$('slideBack').onclick=()=>{settings.slide=(settings.slide+scenes.length-1)%scenes.length;refreshSlide()};$('slideForward').onclick=()=>{settings.slide=(settings.slide+1)%scenes.length;refreshSlide()};$('slidePrint').onclick=()=>window.print();
  window.addEventListener('keydown',e=>{if(settings.view!=='slides'||/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName))return;if(e.key==='ArrowRight'){settings.slide=(settings.slide+1)%scenes.length;refreshSlide()}if(e.key==='ArrowLeft'){settings.slide=(settings.slide+scenes.length-1)%scenes.length;refreshSlide()}});
  $('armfocus').onchange=e=>{settings.focus=e.target.value;render()};
  $('armaxes').onchange=e=>{settings.showAxes=e.target.checked;render()};
  $('housingScale').onchange=e=>{settings.housingScale=+e.target.value;render()};
  $('planes').onchange=e=>{settings.planes=e.target.checked;render()};
  const views={iso:[-55,26],front:[0,0],side:[-90,0],top:[-55,90]};
  function setCamera(preset){[settings.cam.az,settings.cam.el]=views[preset];document.querySelectorAll('[data-camera]').forEach(b=>b.classList.toggle('selected',b.dataset.camera===preset));render()}
  document.querySelectorAll('[data-camera]').forEach(b=>b.onclick=()=>setCamera(b.dataset.camera));
  function attachOrbit(canvas){let drag=null;canvas.dataset.rotate='true';const workspacePane=()=>canvas.id==='workspace'||canvas.id==='workspaceIdeal';canvas.addEventListener('pointerdown',e=>{if(workspacePane()&&!visualWorkspace.is3d())return;drag={x:e.clientX,y:e.clientY,az:settings.cam.az,el:settings.cam.el};canvas.setPointerCapture(e.pointerId)});canvas.addEventListener('pointermove',e=>{if(!drag)return;settings.cam.az=drag.az+(e.clientX-drag.x)*.58;settings.cam.el=clamp(drag.el+(drag.y-e.clientY)*.45,-89,89);document.querySelectorAll('[data-camera]').forEach(b=>b.classList.remove('selected'));render()});canvas.addEventListener('pointerup',()=>{drag=null});canvas.addEventListener('pointercancel',()=>{drag=null});canvas.addEventListener('wheel',e=>{if(workspacePane()&&!visualWorkspace.is3d())return;e.preventDefault();settings.cam.zoom=clamp(settings.cam.zoom*(e.deltaY>0?.91:1.1),.5,2.4);render()},{passive:false})}
  ['arm','armSkeleton','atlas','sphere','workspaceIdeal','workspace','decomp-axes','decomp-groups','decomp-closure','decomp-slice'].forEach(id=>attachOrbit($(id)));
  // 3D orthographic orbit projection, independent of the analytical geometry.
  const cameraBasis=()=>{const a=angle(settings.cam.az),e=angle(settings.cam.el);const right=[-Math.sin(a),Math.cos(a),0],up=[-Math.sin(e)*Math.cos(a),-Math.sin(e)*Math.sin(a),Math.cos(e)],toward=[Math.cos(e)*Math.cos(a),Math.cos(e)*Math.sin(a),Math.sin(e)];return {right,up,toward}}
  const view=(xyz,w,h,scale,origin=[0,0,0])=>{const b=cameraBasis(),p=sub(xyz,origin);return [w*.5+scale*dot(p,b.right),h*.535-scale*dot(p,b.up),dot(p,b.toward)]};
  const contrast=o=>[(o.v+o.w)/2,(o.v-o.w)/2,o.u];
  function fillPoly(g,points,fill,stroke='#c5d1d5',lineWidth=.7){g.beginPath();points.forEach((pt,i)=>i?g.lineTo(pt[0],pt[1]):g.moveTo(pt[0],pt[1]));g.closePath();g.fillStyle=fill;g.fill();if(stroke){g.strokeStyle=stroke;g.lineWidth=lineWidth;g.stroke()}}
  function stroke3D(g,P,a,b,c,width=2,dash=[]){line(g,P(a),P(b),c,width,dash)}
  function drawRing(g,P,center,axis,r,col,thick=2.4){let n=36,helper=Math.abs(dot(axis,[0,0,1]))>.85?[1,0,0]:[0,0,1],u=unit(cross(axis,helper)),v=unit(cross(axis,u)),points=[];for(let i=0;i<=n;i++){let t=TWO*i/n;points.push(P(add(center,add(mul(u,r*Math.cos(t)),mul(v,r*Math.sin(t))))))}g.save();g.strokeStyle=col;g.lineWidth=thick;g.beginPath();points.forEach((p,i)=>i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1]));g.stroke();g.restore()}
  function axisArrow(g,P,pt,vec,len,col,tag){let p=P(add(pt,mul(vec,len))),q=P(add(pt,mul(vec,-len)));line(g,q,p,col,2.3);circle(g,p,3,col);if(tag)text(g,tag,p[0]+5,p[1]-6,col,10)}
  function chip(g,t,x,y,color='#445b6b'){g.font='10px system-ui';let width=g.measureText(t).width+12;g.fillStyle='rgba(255,255,255,.88)';g.fillRect(x-4,y-13,width,17);text(g,t,x,y,color,10)}
  function drawScene(g,w,h,s,p,d,opts={}){
    const {a,b,c}=state,stage=opts.stage||'all',robot=opts.style==='robot',compact=!!opts.compact;
    const lengths = [a,b,c], request = {target:p,direction:d};
    const shown = globalThis.Uru02F2Lab?.presentation() ?? preview?.resolve(lengths,p,d,s);
    if (shown) ({pose:s,target:p,direction:d} = shown);
    const isReference = shown?.kind==='heading' || shown?.kind==='target';
    const overlay = opts.overlay ? preview?.overlayOptions() : null;
    const overlayRadius = overlay ? PointingV2Overlay.outerRadius(lengths,overlay) : 0;
    const O=[0,0,0],W=s.W,T=s.valid?s.P:p,E=s.E||null;
    const pts=s.valid?[O,E,W,T,add(T,mul(d,.21))]:[O,W,T];
    const arrowLength = overlayRadius ? Math.max(.21,.20*overlayRadius) : .21;
    if (isReference && !compact) pts.push(request.target,add(request.target,mul(request.direction,arrowLength)));
    const basis=cameraBasis(),xx=pts.map(q=>dot(q,basis.right)),yy=pts.map(q=>dot(q,basis.up));
    if (overlayRadius>0) {
      xx.push(-overlayRadius,overlayRadius);
      yy.push(-overlayRadius,overlayRadius);
    }
    const [xmin,xmax]=[Math.min(...xx),Math.max(...xx)], [ymin,ymax]=[Math.min(...yy),Math.max(...yy)];
    // Center the projected span. A centroid can shift to one side when
    // several joints fold together, leaving the pedestal outside the canvas.
    const mid=add(mul(basis.right,(xmin+xmax)/2),mul(basis.up,(ymin+ymax)/2));
    const extentX=xmax-xmin,extentY=ymax-ymin;
    const nominal=Math.min(w,h)*.96/Math.max(1.35,(a+b+c)*.79,norm(p)+c,.6);
    const fit=Math.min((w-65)/Math.max(.4,extentX),(h-60)/Math.max(.4,extentY));
    const scale=Math.min(nominal,fit)*settings.cam.zoom;
    const P=t=>view(t,w,h,scale,mid).slice(0,2);
    const drawReference = () => preview.posedReference(
      g,P,shown,request.target,request.direction,arrowLength);
    g.save();g.lineCap='round';g.lineJoin='round';
    // Minimal orthographic grid and world reference lines.
    for(let k=-2;k<=2;k++){stroke3D(g,P,[-2,k,0],[2,k,0],'#e5ecee',.7);stroke3D(g,P,[k,-2,0],[k,2,0],'#e5ecee',.7)}
    if (overlay) PointingV2Overlay.draw(g,P,basis.toward,lengths,overlay);
    const stages={axes:[0,1,2,3,4],groups:[0,1,2,3,4],shoulder:[0,1],elbow:[2],wrist:[3,4],closure:[0,1,2,3,4],slice:[0,1,2,3,4],all:[0,1,2,3,4]};
    const highlight=stages[stage]||stages.all;
    const showGround=stage==='closure'||stage==='slice'||stage==='all'||opts.showGround;
    if(showGround){stroke3D(g,P,O,p,palettes.v,2,[8,5]);if(!compact&&!overlayRadius)chip(g,shown?.kind==='target'?'virtual ground · preview':'virtual ground ρ',...P(mul(p,.5)),palettes.v)}
    if(!s.valid){stroke3D(g,P,O,W,'#d39379',1.5,[5,4]);circle(g,P(W),4,'#c47b5a');circle(g,P(T),5,palettes.v);chip(g,'No assembled pose for this request',14,23,'#bb633d');chip(g,'P',...P(T));axisArrow(g,P,T,d,.19,'#b86638','request');g.restore();return}
    if (robot) {
      PointingRobot.draw(g,P,basis.toward,[a,b,c],s,{
        showAxes:settings.showAxes,focus:stage,viewport:[w,h],housingScale:settings.housingScale,
      });
      if (stage!=='closure' && stage!=='slice') {
        if (isReference) drawReference();
        else stroke3D(g,P,T,add(T,mul(d,.21)),'#b86638',2.3);
        if(shown?.otherHeading)axisArrow(g,P,T,shown.otherHeading,.30,'#956a5e','request');
        g.restore();
        return;
      }
    }
    const links=[[O,E,palettes.a],[E,W,palettes.b],[W,T,palettes.c]];
    if(!robot) links.forEach(([start,end,color],i)=>stroke3D(g,P,start,end,compact?'#a6adba':color,i===2?3:4));
    const grouped=['groups','closure','slice'].includes(stage);
    const source=PointingMath.sourceFrames(a,b,c,s.jointAngles);
    const tags=['R₁','R₂','R₃','R₄','R₅'];
    const markers=[[O,'O',palettes.a],[E,'E',palettes.b],[W,'W',palettes.c],[T,'P',palettes.v]];
    const occupied=markers.map(([q])=>{const [x,y]=P(q);return [x-7,y-7,x+7,y+7];});
    function label(caption, [x,y], color, offsets){
      g.font='10px system-ui';
      const width=g.measureText(caption).width+12;
      const positions=[...offsets,[width/2+9,4],[-width/2-9,4],[0,23],[0,-23],[width/2+9,-19],[-width/2-9,-19],[0,39],[0,-39],[width/2+10,30],[-width/2-10,30]];
      const bounds=positions.map(([dx,dy])=>[x+dx-width/2,y+dy-8,x+dx+width/2,y+dy+9]);
      const free=bounds.find(([l,t,r,b])=>l>2&&t>2&&r<w-2&&b<h-2
        &&occupied.every(([ol,ot,or,ob])=>r<=ol||b<=ot||l>=or||t>=ob));
      if(!free) return;
      occupied.push(free);
      chip(g,caption,free[0]+4,free[1]+13,color);
    }
    source.joints.forEach(({anchor,axis},i)=>{
      if(!highlight.includes(i)) return;
      const col=i<2?palettes.a:i===2?palettes.b:palettes.c;
      const length=.09+.035*(i%2);
      axisArrow(g,P,anchor,axis,length,grouped?`${col}80`:col);
      if(!grouped){
        const tip=P(add(anchor,mul(axis,length)));
        label(tags[i],tip,col,i%2?[[12,-13],[-12,-13]]:[[-13,13],[13,13]]);
      }
    });
    markers.forEach(([q,name,col])=>{
      const point=P(q);
      circle(g,point,robot?6:4,col);
      circle(g,point,robot?2.3:1.7,'white');
      if(!compact&&!grouped) label(name,point,col,[[14,-14],[-14,-14]]);
    });
    if(grouped){
      [[O,'U shoulder',palettes.a],[E,'R elbow',palettes.b],[W,'U wrist',palettes.c]].forEach(([q,name,col])=>{
        label(name,P(q),col,[[0,-21],[0,21]]);
      });
    } else if(!robot){
      links.forEach(([start,end,color],i)=>{
        const pos=P(mul(add(start,end),.5));
        const p0=P(start),p1=P(end),dx=p1[0]-p0[0],dy=p1[1]-p0[1];
        const length=Math.hypot(dx,dy)||1;
        const normal=[15*dy/length,-15*dx/length];
        label(compact||overlayRadius?`L${i+1}`:`Link ${i+1}`,pos,color,[normal,normal.map(n=>-n)]);
      });
    }
    if(stage==='closure'||stage==='slice'){
      drawRing(g,P,T,[0,0,1],.105,palettes.v,2.4);drawRing(g,P,T,[0,1,0],.105,palettes.v,1.7);drawRing(g,P,T,[1,0,0],.105,palettes.v,1.4);label('Sᵥ (virtual)',P(T),palettes.v,[[0,-22],[0,22]]);
    }
    if(stage==='slice'){
      let ref=norm(T)>1e-8?unit(T):[1,0,0],u=unit(cross(ref,[0,0,1]));if(norm(u)<1e-8)u=[0,1,0];let v=unit(cross(ref,u)),center=mul(T,.48),q=[add(center,mul(u,.4)),sub(center,mul(u,.4)),sub(center,add(mul(u,.4),mul(v,.35))),add(center,add(mul(u,.4),mul(v,.35)))];fillPoly(g,q.map(P),'rgba(195,151,73,.09)','rgba(192,141,62,.35)');if(!compact)chip(g,'λ = const (illustration)',...P(add(T,mul(u,.25))),'#9f773c')
    }
    if (isReference && !compact) drawReference();
    else {
      const head=P(add(T,mul(d,.21)));
      line(g,P(T),head,'#b86638',2.3);
      circle(g,head,3,'#b86638');
    }
    g.restore();
  }
  // V3 exact affine plane / convex-polytope intersection utilities.
  // Coordinates: A=x1-x2, B=x3-x4, C=x1+x2-x3-x4.
  // Assemblability: |C|+2 max(|A|,|B|) <= 1 (closed limit).
  const atlasCorners=[[-.5,-.5,0],[.5,-.5,0],[.5,.5,0],[-.5,.5,0]];
  const atlasTop=[0,0,1],atlasBottom=[0,0,-1],atlasZero=[0,0,0];
  const octaVertices=[atlasTop,atlasBottom,...atlasCorners];
  const octaEdges=[];
  for(let i=0;i<4;i++){
    octaEdges.push([0,i+2],[1,i+2],[i+2,(i+1)%4+2]);
  }
  const tetraEdges=[[0,1],[0,2],[0,3],[1,2],[1,3],[2,3]];
  const xyzDistance=(a,b)=>norm(sub(a,b));
  function sectionPlane(a,b,c,query){
    if(settings.sliceMode==='horizontal'){
      let z=settings.sliceFollow?contrast(query)[2]:settings.sliceHeight;
      return {kind:'horizontal',anchor:[0,0,z],normal:[0,0,1],axisX:[1,0,0],axisY:[0,1,0],height:z};
    }
    // Both endpoints of the fixed-(a,b,c) line belong to the plane.
    const start=contrast(atlas(a,b,c,0)),end=[0,-1,-1];
    const axisX=unit(sub(end,start));
    let normal=cross(start,end);
    if(norm(normal)<1e-10){normal=cross(axisX,[1,0,0]);if(norm(normal)<1e-10)normal=cross(axisX,[0,1,0]);}
    normal=unit(normal);
    const axisY=unit(cross(normal,axisX));
    return {kind:'armline',anchor:atlasZero,normal,axisX,axisY,start,end};
  }
  const secSigned=(p,s)=>dot(sub(p,s.anchor),s.normal);
  const sectionUV=(p,s)=>[dot(sub(p,s.anchor),s.axisX),dot(sub(p,s.anchor),s.axisY)];
  function planeEdgePolygon(vertices,edges,s){
    const tol=2e-10,points=[];
    const insert=p=>{if(points.every(q=>xyzDistance(p,q)>1e-8))points.push(p)};
    vertices.forEach(p=>{if(Math.abs(secSigned(p,s))<=tol)insert(p)});
    for(let [i,j] of edges){let a=vertices[i],b=vertices[j],da=secSigned(a,s),db=secSigned(b,s);
      if(da*db < -tol*tol){let t=da/(da-db);if(t>=-1e-12&&t<=1+1e-12)insert(add(mul(a,1-t),mul(b,t)))}
    }
    if(points.length>=3){let center=mul(points.reduce(add,[0,0,0]),1/points.length);points.sort((p,q)=>{
      let x=sectionUV(sub(p,center),{...s,anchor:[0,0,0]});let y=sectionUV(sub(q,center),{...s,anchor:[0,0,0]});
      return Math.atan2(x[1],x[0])-Math.atan2(y[1],y[0]);
    });}
    return points;
  }
  function sliceRegions(s){if(s.kind==='horizontal'&&Math.abs(s.height)<1e-9)return [];let arr=[];for(let side of [1,-1])for(let i=0;i<4;i++){
      const verts=[atlasZero,side>0?atlasTop:atlasBottom,atlasCorners[i],atlasCorners[(i+1)%4]];
      const poly=planeEdgePolygon(verts,tetraEdges,s);
      if(poly.length<3)continue;
      const d=xyzDistance(poly[0],poly[1]),axis=sectionUV(poly[2],s),l=sectionUV(poly[0],s),r=sectionUV(poly[1],s);
      const area=Math.abs((r[0]-l[0])*(axis[1]-l[1])-(r[1]-l[1])*(axis[0]-l[0]));
      if(d<1e-9||area<1e-11)continue;
      const bDominant=i%2===0;
      arr.push({poly,kind:side>0?(bDominant?'full':'non'):(bDominant?'non':'other')});
    }return arr;}
  const slicePalette={full:'#23a194',other:'#9080c4',non:'#e2ac7f'};
  function drawPlaneOverlay(g,P,s){
    let outline=planeEdgePolygon(octaVertices,octaEdges,s);
    if(outline.length>=3){fillPoly(g,outline.map(P),'rgba(235,185,69,.16)','rgba(107,84,32,.92)',2.0);
      for(let i=0;i<outline.length;i++){let p=outline[i],q=outline[(i+1)%outline.length];line(g,P(p),P(q),'rgba(171,116,46,.85)',1.3)}
    }else if(outline.length===2)line(g,P(outline[0]),P(outline[1]),'#b27d43',2.0);
    else if(outline.length===1)circle(g,P(outline[0]),4,'#b27d43');
  }
  function drawSection(g,w,h,s,query,a,b,c){
    const sphereStatus=PointingMath.directionCoverage(a,b,c,point()).status;
    let boundary=planeEdgePolygon(octaVertices,octaEdges,s),zones=sliceRegions(s),current=contrast(query);
    let coords=[...boundary,...(s.kind==='armline'?[s.start,s.end]:[])].map(p=>sectionUV(p,s));
    if(!coords.length)coords=[[0,0]];
    let maxX=Math.max(.08,...coords.map(p=>Math.abs(p[0]))),maxY=Math.max(.08,...coords.map(p=>Math.abs(p[1])));
    // Preserve an aspect-correct, physical length scale for both section axes.
    let scale=Math.min((w-50)/(2*maxX),(h-68)/(2*maxY));
    const cx=w/2,cy=h*.49;
    const Q=p=>{let t=sectionUV(p,s);return[cx+scale*t[0],cy-scale*t[1]]};
    g.save();g.fillStyle='#fafcfd';g.fillRect(0,0,w,h);
    const O=Q(s.anchor);
    line(g,[10,O[1]],[w-10,O[1]],'#d1dce1',1,[4,5]);line(g,[O[0],8],[O[0],h-32],'#d1dce1',1,[4,5]);
    if(s.kind==='horizontal'&&Math.abs(s.height)<1e-9){
      if(boundary.length>=3)fillPoly(g,boundary.map(Q),'rgba(174,191,199,.18)','#7b929e',1.5);
      // At C=0 all points lie on a Grashof equality plane, but the exact
      // all-output reachability predicate still includes the two |B|>=|A|
      // triangular sectors. Show them as translucent boundary candidates,
      // not as strict Grashof class regions.
      for(const j of [0,2]){
        let tri=[atlasZero,atlasCorners[j],atlasCorners[(j+1)%4]];
        fillPoly(g,tri.map(Q),'rgba(35,161,148,.19)',null);
      }
      for(let j=0;j<2;j++){
        let A=j===0?atlasCorners[0]:atlasCorners[1],B=atlasCorners[j+2];
        line(g,Q(A),Q(B),'#758c9c',1.3,[4,4]);
      }
      text(g,'C = 0 · equality; teal = full pointing on boundary',13,22,'#657d8d',11);
    }else{
      for(const z of zones){fillPoly(g,z.poly.map(Q),slicePalette[z.kind]+'b8','rgba(86,108,115,.46)',.85)}
      if(boundary.length>=3)fillPoly(g,boundary.map(Q),'rgba(255,255,255,.008)','#566c79',1.8);
    }
    if(s.kind==='armline'){
      // This is the full fixed-arm query trajectory; its direction follows rho increasing.
      let maxR=a+b+c+1.0,last=null;
      for(let k=0;k<=200;k++){let r=maxR*k/200,pt=atlas(a,b,c,r),pos=Q(contrast(pt));
        if(last){let col=pt.assembly&&pt.full&&last.full&&last.assembly?'#087e7c':pt.assembly&&last.assembly?'#a75d3f':'#9cadb6';line(g,last.pos,pos,col,2.6)}
        last={pos,full:pt.full,assembly:pt.assembly};
      }
      let sP=Q(s.start),eP=Q(s.end);circle(g,sP,3.6,'#617788');
      text(g,'ρ = 0',Math.min(sP[0]+8,w-48),sP[1]-8,'#596e7b',10);
      let endY=Math.max(20,Math.min(h-42,eP[1]-7));text(g,'ρ → ∞',Math.max(8,Math.min(w-55,eP[0]-8)),endY,'#596e7b',10);
    }
    if(s.kind==='horizontal'&&Math.abs(secSigned(current,s))>1e-8){
      let ghost=[current[0],current[1],s.height];let p=Q(ghost);
      if (preview) preview.mark(g,p,preview.coverage(query,sphereStatus));
      else {
        circle(g,p,5,'#fff');g.strokeStyle='#aa6c3e';g.lineWidth=1.5;g.beginPath();g.arc(p[0],p[1],5,0,TWO);g.stroke();
      }
      text(g,'query projected (off plane)',13,h-18,'#9c633f',10);
    }else{let p=Q(current);
      if (preview) preview.mark(g,p,preview.coverage(query,sphereStatus));
      else {circle(g,p,6.5,'#203849');circle(g,p,3,'white');}
      text(g,preview?'request':'active',Math.min(w-46,p[0]+9),Math.max(17,p[1]-11),'#243e4f',10);
    }
    if(s.kind==='horizontal'){
      text(g,'A = x₁ − x₂ →',w-12,h-15,'#456371',11,'right');
      text(g,'B ↑',12,20,'#456371',11);
    }else{
      text(g,'horizontal → increasing virtual ground ρ',13,h-15,'#456371',10);
      text(g,'vertical = within the cutting plane',13,20,'#456371',10);
    }
    g.restore();
  }

  function drawColoredAtlas(g,w,h,query,a,b,c){
    const P=q=>view(q,w,h,Math.min(w*.36,h*.43)*settings.cam.zoom,[0,0,0]).slice(0,2);const origin=[0,0,0],top=atlasTop,bot=atlasBottom,ring=atlasCorners.map(v=>[v[0],v[1]]);
    const wedges=[];function rule(i,positive){let bdominant=i%2===0;return positive?(bdominant?'full':'non'):(bdominant?'non':'other')}
    for(let i=0;i<4;i++){let r0=[...ring[i],0],r1=[...ring[(i+1)%4],0];for(let side of [1,-1]){let apex=side===1?top:bot,kind=rule(i,side===1),cs={full:'#159587',other:'#8870be',non:'#d9a079'};let poly=[apex,r0,r1],depth=poly.reduce((v,z)=>v+dot(z,cameraBasis().toward),0)/3;wedges.push({poly,depth,kind,color:cs[kind]})}}
    wedges.sort((a,b)=>a.depth-b.depth);for(let face of wedges){fillPoly(g,face.poly.map(P),face.kind==='full'?'rgba(30,154,139,.42)':face.kind==='other'?'rgba(141,115,192,.33)':'rgba(211,150,100,.25)','rgba(80,105,117,.45)',1)}
    if(settings.planes){for(const k of [0,2]){let q0=[...ring[k],0],q1=[...ring[(k+2)%4],0];fillPoly(g,[top,q0,bot,q1].map(P),'rgba(91,111,130,.10)','rgba(76,98,119,.25)',.9)}fillPoly(g,ring.map(([x,y])=>P([x,y,0])),'rgba(210,180,118,.09)','rgba(130,121,100,.3)')}
    drawPlaneOverlay(g,P,sectionPlane(a,b,c,query));
    const params={A:[1,0,0],B:[0,1,0],C:[0,0,1]};for(let [label,axis] of Object.entries(params)){stroke3D(g,P,[0,0,0],mul(axis,label==='C'?1.13:.64),'#8297a0',1.1,[3,4]);chip(g,label,...P(mul(axis,label==='C'?1.18:.69)))}
    let max=a+b+c+1.5,ns=160;let prev=null;for(let i=0;i<=ns;i++){let r=max*i/ns,pt=atlas(a,b,c,r);let pp=P(contrast(pt));if(prev){line(g,prev[0],pp,prev[1]&&pt.full&&pt.assembly?'#116f79':'#ad6346',3.4)}prev=[pp,pt.full&&pt.assembly]}
    const pt=P(contrast(query));
    if (preview) preview.mark(g,pt,preview.coverage(query,
      PointingMath.directionCoverage(a,b,c,point()).status));
    else {circle(g,pt,7,'#263844');circle(g,pt,3,'#fff');}
    chip(g,preview?'request (a,b,c,ρ)':'active (a,b,c,ρ)',pt[0]+10,pt[1]-13);
    chip(g,'8 mechanism-behavior sectors',13,h-15,'#59717c');
  }
  drawArm=function(g,w,h,a,b,c,p,d,s){drawScene(g,w,h,s,p,d,{style:'robot',stage:settings.focus,overlay:true})};
  drawAtlas=function(g,w,h,q,a,b,c){drawColoredAtlas(g,w,h,q,a,b,c)};
  drawWorkspace=function(g,w,h) {
    visualWorkspace.draw(g,w,h,{azimuth:angle(settings.cam.az),elevation:angle(settings.cam.el),zoom:settings.cam.zoom,
      nativeAngles:[settings.cam.az,settings.cam.el]});
  };
  const previousRender=render;
  render=function(){previousRender();renderPointing();visualWorkspace.update();visualWorkspace.updateReadout();
    if(globalThis.Uru02F2Lab?.matches())syncWorkspaceLinks();
    const query=atlas(state.a,state.b,state.c,norm(point()));
    if(settings.sliceFollow){settings.sliceHeight=contrast(query)[2];$('sliceHeight').value=String(settings.sliceHeight);}
    updateSliceUI();const plane=sectionPlane(state.a,state.b,state.c,query),section=ctx('atlasSection');
    drawSection(section.x,section.w,section.h,plane,query,state.a,state.b,state.c);
    const activeSigned=secSigned(contrast(query),plane),outline=planeEdgePolygon(octaVertices,octaEdges,plane);
    $('sliceReadout').textContent=plane.kind==='horizontal'
      ? `C = ${plane.height.toFixed(3)} · square width ${(1-Math.abs(plane.height)).toFixed(3)} in each axis · ${Math.abs(activeSigned)<1e-8?'active query lies on section':'active query is off section by ΔC = '+activeSigned.toFixed(3)}${Math.abs(plane.height)<1e-9?' · equality/change-point plane':''}`
      : `Contains the fixed (a,b,c) trajectory as ρ varies · ${outline.length}-vertex planar intersection · teal = full pointing, purple = other Grashof, orange = non-Grashof.`;
    const {a,b,c}=state,p=point(),d=pointing(),s=ik(a,b,c,p,d);
    let C=ctx('armSkeleton');
    drawScene(C.x,C.w,C.h,s,p,d,{style:'skeleton',stage:settings.focus,overlay:true});
    for (const [name] of cards) {
      C=ctx('decomp-'+name);
      drawScene(C.x,C.w,C.h,s,p,d,{style:'skeleton',stage:name,compact:true});
    }
    for (const k of Object.keys(limits)) {
      const n=state[k],units=['phi','theta','az','el'].includes(k)?'°':'';
      const displayed=!units&&n!==0&&Math.abs(n)<1e-4?n.toExponential(2)
        : Math.abs(n)<1e-10?'0':Number(n.toFixed(units?1:3)).toString();
      $('v_'+k).textContent=displayed+units;
    }
    if(settings.playing)$('progress').value=Math.round((settings.phase%1)*1000);
    const pinned=globalThis.Uru02F2Lab?.presentation();
    preview?.update([a,b,c],p,d,s,query,pinned);
    if(pinned){
      const request=globalThis.Uru02F2Lab.directionPresentation();
      const heading=request?.requested?(request.heading?.status??"OPEN"):"No heading selected";
      $("status").firstElementChild.textContent="IDEAL · "+$("status").firstElementChild.textContent;
      $("status").children[1].textContent="Limited requested heading · "+heading;
    }
    globalThis.Uru02F2Lab?.readArm();
  };
  // Requested sweep angles and measured replay samples are separate state.
  let directionMode = "direction";
  const sweep = { lambda: 0, beta: 0, turn: 0, lambdaUncertaintyRad: 0 };
  let trace = null, traceIndex = 0, preReplay = null;
  let baseline = null, clock = null, frame = null, demoEntry = null;
  const traces = window.PointingReplay || [];
  const controls = make("section", { class: "sweep-controls" });
  controls.innerHTML = '<div class="v2input"><label for="directionMode">Pointing input</label>'
    + '<select id="directionMode"><option value="direction">Polar / azimuth</option>'
    + '<option value="sweep">Directed circle</option><option value="replay">Saved trace</option></select></div>'
    + '<div class="control"><label for="lambda">Plane azimuth λ <output id="lambdaValue"></output></label>'
    + '<input type="range" id="lambda" min="0" max="360" step="any"></div>'
    + '<div class="control"><label for="beta">Requested β <output id="betaValue"></output></label>'
    + '<input type="range" id="beta" min="0" max="360" step="any"></div>'
    + '<div class="v2note" id="sweepPhase"></div>'
    + '<div class="v2input" id="tracePicker" hidden><label for="traceChoice">Saved reference</label>'
    + '<select id="traceChoice"></select></div>';
  animation.before(controls);
  for (const record of traces) {
    $("traceChoice").append(make("option", {value: record.case_id, text: record.case_id}));
  }
  if (!traces.length) $("directionMode").querySelector('[value="replay"]').disabled = true;

  const degrees = a => a*180/PI;
  const angularText = value => Number(value.toFixed(2)) + "°";
  const lambdaInput = () => {
    const value=angle(sweep.lambda),radius=sweep.lambdaUncertaintyRad;
    return radius>0
      ? PointingMath.derived(value,value-radius,value+radius,"linked derived plane angle")
      : value;
  };
  const sweepDirection = beta => PointingMath.direction(lambdaInput(),angle(beta));
  const formatSet = set => [
    ...set.intervals.map(([a,b]) => "[" + angularText(degrees(a)) + ", " + angularText(degrees(b)) + "]"),
    ...set.singletons.map(a => "{" + angularText(degrees(a)) + "}"),
  ].join(" ∪ ") || "∅";

  function displayedDirection(d) {
    requestedDirection = d;
    const [theta,phi] = PointingMath.polar(d, angle(state.phi));
    state.theta = degrees(theta);
    state.phi = degrees(phi);
  }

  const workspaceExamples=[{id:"W",name:"Work 02 control",lengths_decimal:[1,1,.25]},...PointingCases];
  const examples = $("workspaceExample");
  for (const item of workspaceExamples) examples.append(make("option",{
    value:item.id,text:item.id+" · "+item.name,
  }));

  function setTarget(p) {
    physicalTarget = p;
    state.rho = norm(p);
    state.az = degrees(Math.atan2(p[1],p[0]));
    state.el = degrees(Math.atan2(p[2],Math.hypot(p[0],p[1])));
  }

  function setExample(id,{target,direction}={}) {
    const item = workspaceExamples.find(entry => entry.id===id);
    if (!item) return;
    setPlaying(false);
    restoreReplay();
    restoreDemo();
    [state.a,state.b,state.c] = item.lengths_decimal.map(Number);
    if (target) setTarget(target);
    if (direction) {
      directionMode = "direction";
      displayedDirection(direction);
    }
    baseline = null;
    render();
  }

  function linkedExample() {
    const query = new URLSearchParams(location.search);
    const vector = key => {
      if (!query.has(key)) return undefined;
      const pieces = query.get(key).split(",");
      if (pieces.length!==3 || pieces.some(value => !value.trim())) return undefined;
      const values = pieces.map(Number);
      return values.every(Number.isFinite) && Number.isFinite(norm(values)) ? values : undefined;
    };
    const d = linkedUruRequest?.direction || vector("direction");
    const target = linkedUruRequest?.target || vector("target");
    if(linkedUruRequest){
      const exact=workspaceExamples.find(item=>item.lengths_decimal.every(
        (value,index)=>Number(value)===linkedUruRequest.lengths[index]));
      if(exact)setExample(exact.id,{target,direction:d});
      [state.a,state.b,state.c]=linkedUruRequest.lengths;
      setTarget(target);
      directionMode="direction";
      displayedDirection(d);
      baseline=null;
      return;
    }
    setExample(query.get("example"),{
      target,direction:d && norm(d)>0 ? unit(d) : undefined,
    });
    const linkedLengths = vector("lengths");
    if (linkedLengths && linkedLengths[0]>0 && linkedLengths[1]>0 && linkedLengths[2]>=0) {
      [state.a,state.b,state.c] = linkedLengths;
    }
    if (target) setTarget(target);
    if (d && norm(d)>0) {
      directionMode = "direction";
      displayedDirection(unit(d));
    }
    if (query.get("mode") === "sweep") {
      const lambda = Number(query.get("lambda"));
      const beta = Number(query.get("beta"));
      if (Number.isFinite(lambda) && Number.isFinite(beta)) {
        directionMode = "sweep";
        sweep.lambda = clamp(lambda,0,360);
        sweep.beta = clamp(beta,0,360);
        sweep.turn = 0;
        const uncertainty=Number(query.get("lambdaUncertaintyRad"));
        sweep.lambdaUncertaintyRad=Number.isFinite(uncertainty)&&uncertainty>0
          ? uncertainty:0;
        settings.mode = "great";
        settings.phase = sweep.beta/360;
        $("animMode").value = "great";
        displayedDirection(sweepDirection(sweep.beta));
      }
    }
    baseline = null;
  }

  examples.onchange = () => setExample(examples.value);
  function syncInputs() {
    for (const key of Object.keys(limits)) {
      $(key).value = state[key];
      $(key).disabled = !!trace || !!demoEntry || (directionMode === "sweep" && ["theta","phi"].includes(key));
    }
    for (const button of document.querySelectorAll("[data-preset]")) button.disabled = !!trace || !!demoEntry;
    $("animMode").disabled = !!trace;
    $("lambda").value = sweep.lambda;
    $("beta").value = sweep.beta;
    $("lambda").disabled = !!trace || !!demoEntry;
    $("beta").disabled = !!demoEntry || directionMode !== "sweep";
    $("lambdaValue").textContent = angularText(sweep.lambda)
      +(sweep.lambdaUncertaintyRad>0?" ± "+sweep.lambdaUncertaintyRad.toExponential(1)+" rad":"");
    $("betaValue").textContent = trace ? "saved phase" : angularText(sweep.beta);
    $("sweepPhase").textContent = trace
      ? "Read-only samples. Scrub or step through the saved ray."
      : directionMode === "sweep"
        ? "Requested phase " + angularText(sweep.turn*360+sweep.beta) + " · changing λ rotates the selected request."
        : "λ selects the plane independently of the ordinary direction request.";
    $("directionMode").value = directionMode;
    $("tracePicker").hidden = !trace;
    examples.disabled = Boolean(trace || demoEntry);
    const current = workspaceExamples.find(item => item.lengths_decimal.every(
      (length,i) => Number(length)===[state.a,state.b,state.c][i]));
    examples.value = current?.id || "";
    syncWorkspaceLinks();
  }
  function syncWorkspaceLinks() {
    const request=visualWorkspace.request();
    if(!visualWorkspace.syncStudyLinks()){
      const search=UruRequest.toSearch(request);
      $("workspaceGallery").href = Uru02D2Route.link("workspace_atlas/index.html"+search,request);
      $("uruCompare").href=$("uruProfile").href=Uru02D2Route.link("uru.html"+search,request);
    }
    Uru02D2Route.render(request);
  }

  function restoreReplay() {
    if (!trace) return;
    Object.assign(state,preReplay.state);
    Object.assign(sweep,preReplay.sweep);
    physicalTarget = preReplay.target;
    directionMode = preReplay.mode;
    trace = null;
    savedPose = null;
    requestedDirection = preReplay.direction;
    preReplay = null;
  }

  function restoreDemo() {
    if (!demoEntry) return;
    Object.assign(state,demoEntry.state);
    physicalTarget = demoEntry.target;
    requestedDirection = demoEntry.direction;
    directionMode = demoEntry.directionMode;
    Object.assign(sweep,demoEntry.sweep);
    demoEntry = null;
    savedPose = null;
    settings.mode = "great";
    $("animMode").value = "great";
    settings.phase = sweep.beta/360;
    baseline = null;
  }

  function enterSweep(d) {
    sweep.lambdaUncertaintyRad=0;
    const h = Math.hypot(d[0],d[1]);
    if (h <= PointingMath.EPS) {
      sweep.beta = d[2]<0?180:(sweep.beta===360?360:0);
    } else {
      const e = PointingMath.direction(lambdaInput(),PI/2);
      const displacement = Math.abs(d[0]*e[1]-d[1]*e[0]);
      if (displacement <= 1e-12) {
        sweep.beta = (degrees(Math.atan2(dot(d,e),d[2]))+360)%360;
      } else {
        sweep.lambda = (degrees(Math.atan2(d[1],d[0]))+360)%360;
        sweep.beta = degrees(Math.atan2(h,d[2]));
      }
    }
    directionMode = "sweep";
    displayedDirection(sweepDirection(sweep.beta));
  }

  function selectMode(mode) {
    setPlaying(false);
    restoreDemo();
    if (mode === "replay") {
      loadReplay($("traceChoice").value);
      return;
    }
    if (!["direction","sweep"].includes(mode)) throw new Error("Unknown direction mode");
    restoreReplay();
    const current = pointing();
    if (mode === "sweep" && directionMode !== "sweep") enterSweep(current);
    if (mode === "direction") {
      directionMode = mode;
      displayedDirection(current);
      requestedDirection = null;
    }
    if (mode === "sweep") {settings.mode="great";settings.phase=sweep.beta/360;$("animMode").value="great";}
    baseline = null;
    syncInputs();
    render();
  }

  function setSweep(lambda,beta) {
    setPlaying(false);
    restoreDemo();
    if (trace || settings.mode !== "great") baseline = null;
    restoreReplay();
    directionMode = "sweep";
    settings.mode = "great";
    $("animMode").value = "great";
    sweep.lambda = clamp(lambda,0,360);
    sweep.beta = clamp(beta,0,360);
    sweep.lambdaUncertaintyRad=0;
    displayedDirection(sweepDirection(sweep.beta));
    settings.phase = sweep.beta/360;
    render();
  }

  function loadReplay(id) {
    setPlaying(false);
    restoreDemo();
    const record = traces.find(candidate => candidate.case_id === id);
    if (!record) return;
    if (!trace) {
      preReplay = {state:{...state}, sweep:{...sweep}, target:physicalTarget,
        mode:directionMode, direction:requestedDirection};
    }
    trace = record;
    directionMode = "replay";
    $("traceChoice").value = id;
    [state.a,state.b,state.c] = record.lengths;
    physicalTarget = record.target;
    state.rho = norm(record.target);
    state.az = degrees(Math.atan2(record.target[1],record.target[0]));
    state.el = degrees(Math.atan2(record.target[2],Math.hypot(record.target[0],record.target[1])));
    sweep.lambda = degrees(record.lambda);
    sweep.lambdaUncertaintyRad=0;
    traceIndex = 0;
    settings.phase = 0;
    applyReplay();
    render();
  }

  function applyReplay() {
    const sample = trace.samples[traceIndex];
    displayedDirection(sample.d);
    const fk = PointingMath.sourceFK(state.a,state.b,state.c,sample.q);
    const positionError = norm(sub(fk.P,point()));
    const pointingError = norm(sub(fk.d,sample.d));
    savedPose = {...fk,jointAngles:sample.q,
      valid:positionError<=1e-8 && pointingError<=1e-8,positionError,pointingError};
  }

  const animationDescriptions = {
    great: "Fixed arm and Cartesian target · directed great-circle request.",
    target: "Fixed links · change target radius and virtual ground.",
    targetOrbit: "Fixed links and requested heading · target radius, azimuth and elevation change.",
    morph: "Design morph · the Cartesian target stays fixed.",
  };

  function renderPointing() {
    syncInputs();
    jointDemoStamp.hidden = !demoEntry;
    jointDemoStamp.textContent = demoEntry
      ? "Isolated "+savedPose?.activeJoint+" articulation · target follows source FK."
      : "";
    if (trace) $("v2story").textContent = "Playback follows the recorded positive ray.";
    else if (demoEntry) $("v2story").textContent = "FK demo · "+savedPose?.activeJoint
      +" articulates in isolation. The target follows the tool.";
    else if (settings.mode !== "story") $("v2story").textContent = animationDescriptions[settings.mode];
    const {a,b,c} = state, p = point(), d = pointing();
    const lam = angle(sweep.lambda),lamDecision=lambdaInput();
    const section = PointingMath.circleCoverage(a,b,c,p,lamDecision);
    const format = number => number!==0&&Math.abs(number)<1e-4
      ? number.toExponential(2) : String(Number(number.toFixed(4)));
    $("pointingQuery").textContent = "(a, b, c) = ("+[a,b,c].map(format).join(", ")
      +")   ·   p = ("+p.map(format).join(", ")+")   ·   ρ = "+format(norm(p));
    let beta = null;
    if (trace) {
      const value = trace.beta_anchor+trace.samples[traceIndex].axis_a;
      beta = ((value%TWO)+TWO)%TWO;
    } else if (directionMode === "sweep") beta = angle(sweep.beta);
    else {
      const e = PointingMath.direction(lamDecision,PI/2);
      if (Math.abs(d[0]*e[1]-d[1]*e[0])<1e-12) beta = (Math.atan2(dot(d,e),d[2])+TWO)%TWO;
    }
    const sphereSet = PointingMath.directionCoverage(a,b,c,p);
    const sphere = sphereSet.status;
    const request = shell(a,b,c,p,d);
    const requestText = request.decision === "yes" ? "feasible"
      : request.decision === "unknown" ? "unresolved inequality" : "infeasible";
    const sphereArea = sphere === "unknown"
      ? "sphere area unresolved · guard interval "+sphereSet.fractionInterval
        .map(value=>(100*value).toFixed(1)+"%").join("–")
      : (100*sphereSet.fraction).toFixed(1)+"% sphere area";
    $("circleCoverage").textContent = section.status === "partial" && section.measure === 0
      ? "Partial · contact only" : section.status === "unknown" ? "Unresolved"
        : section.status[0].toUpperCase()+section.status.slice(1);
    const circleFraction = section.status==="unknown"
      ? "bounded fraction "+section.fractionInterval.map(value=>(100*value).toFixed(1)+"%").join("–")
      : (100*section.fraction).toFixed(1)+"%";
    $("circleArc").textContent = angularText(degrees(section.measure))+" of 360° · "
      +circleFraction+(section.status==="unknown"?" · classification unresolved":"");
    $("sphereCoverage").textContent = sphere[0].toUpperCase()+sphere.slice(1);
    $("requestCoverage").textContent = sphereArea+" · "
      +(trace ? "saved direction " : "selected direction ")
      +requestText+(request.referenceContact&&request.decision==="yes"?" · shell contact":"");
    $("circleIntervals").textContent = (section.status==="unknown"
      ? "Nominal drawing intervals (not a certificate)  ":"Closed feasible intervals  ")+formatSet(section)
      +(section.constantContact?(section.status==="unknown"
        ? " · the unresolved enclosure includes a whole-section contact"
        : " · the whole section is a shell contact"):"");
    const anglesReadout = beta===null
      ? "Current direction lies outside the selected plane."
      : "Plane λ "+angularText(sweep.lambda)+" · circle β "+angularText(degrees(beta))+".";
    $("sphereread").textContent = anglesReadout+" Analytical poses are independent assemblies.";
    $("replayNote").hidden = !trace;
    if (trace) {
      const sample = trace.samples[traceIndex];
      $("replayNote").textContent = trace.case_id+" · saved positive h/4 ray · sample "
        +(traceIndex+1)+"/"+trace.samples.length+" · measured A "+sample.axis_a.toFixed(4)
        +" rad · span "+trace.span.toFixed(3)+" rad · qualified winding "
        +trace.winding+" · A is the verified β increment from "+trace.beta_anchor.toFixed(4)
        +" rad · confirmation run "+trace.run;
    }
    const orbit = ctx("sphere"), face = ctx("faceCircle"), strip = ctx("circleStrip");
    const basis = cameraBasis();
    const limited=globalThis.Uru02F2Lab?.directionPresentation();
    const work03=globalThis.Uru02F2Lab?.syncPointwise(sweep.lambda,{
      basis,zoom:settings.cam.zoom,setPlane:value=>{sweep.lambda=value;render();}
    });
    if(limited){
      $("sphereCoverage").textContent="Ideal · "+$("sphereCoverage").textContent;
      $("circleCoverage").textContent="Ideal · "+$("circleCoverage").textContent;
      $("requestCoverage").textContent+=" · limited full coverage "+(limited.coverage?.status??"OPEN");
      $("sphereread").textContent+=" Shading shows ideal coverage. "+(limited.requested?
        "Selected limited heading "+(limited.heading?.status??"OPEN")+".":"No limited heading selected.");
    }
    let shownSection=section;
    if(work03){
      const record=work03.circle, full=work03.full;
      shownSection=Uru02F3UI.circleView(record);
      $("sphereCoverage").textContent="Limited full pointing · "+(full?.status??"UNCOMPUTED");
      $("circleCoverage").textContent=record?.strict_status==="NO"&&record.trace_status==="OPEN"?
        "Incomplete circle · remaining arcs unresolved":"Limited circle · "+(record?.trace_status??"UNCOMPUTED");
      $("requestCoverage").textContent=full?.reason??"Awaiting a checked full-pointing result.";
      $("circleArc").textContent=record?"Source plane λ "+angularText(sweep.lambda):"Circle evidence pending";
      const n=record?.contacts?.filter(c=>c.status==="YES").length??0;
      const blocked=record?.contacts?.filter(c=>c.status==="NO").length??0;
      $("circleIntervals").textContent=record?
        (record.reason??"Checked circle evidence.")+(n?" "+n+" admitted contact"+(n===1?"":"s")+".":"")+
        (blocked?" "+blocked+" excluded direction"+(blocked===1?"":"s")+".":""):
        "No checked circle data for this plane yet.";
      $("sphereread").textContent=anglesReadout+" "+
        (work03.branch==="union"?"Admitted union.":"Inspecting the "+work03.branch+" elbow only. Union verdict remains above.")+
        " Hatched arcs are unresolved. Orange marks checked exclusions.";
    }
    if (preview) {
      plotV2DirectionSphere(orbit.x,orbit.w,orbit.h,basis,settings.cam.zoom,a,b,c,p,d,trace?.samples,
        work03?{...limited,work03}:limited);
    } else {
      plotDirectionSphere(orbit.x,orbit.w,orbit.h,basis,settings.cam.zoom,lam,d,section,trace?.samples);
    }
    plotFaceCircle(face.x,face.w,face.h,shownSection,beta);
    plotIntervalStrip(strip.x,strip.w,strip.h,shownSection,beta);
    $("progress").value = Math.round((directionMode==="sweep"&&settings.mode==="great"
      ? sweep.beta/360 : settings.phase)*1000);
    const displayedAssembly=ik(a,b,c,p,d);
    $("arm").dataset.assembled=String(displayedAssembly.valid);
    $("arm").dataset.decision=displayedAssembly.decision;
    $("arm").dataset.verified=String(displayedAssembly.valid&&displayedAssembly.decision==="yes");
  }

  function initial() {
    baseline = {state:{...state}, target:point(), direction:pointing()};
  }

  function scrub(t) {
    t = clamp(t,0,1);
    setPlaying(false);
    settings.phase = t;
    applyAnimation();
  }

  function animateTargetOrbit(start,t) {
    requestedDirection = baseline.direction;
    if (t===0 || t===1) return;
    const extent = Math.min(limits.rho[1],start.a+start.b+start.c+.35);
    const radius = (start.rho<=.5*extent ? .8 : .25)*extent;
    const elevation = start.el>=0 ? -28 : 28;
    const excursion = (1-Math.cos(TWO*t))/2;
    physicalTarget = null;
    state.rho = start.rho+(radius-start.rho)*excursion;
    state.az = ((start.az+360*t+180)%360+360)%360-180;
    state.el = start.el+(elevation-start.el)*excursion;
  }

  function applyAnimation() {
    if (trace) {
      traceIndex = Math.round(settings.phase*(trace.samples.length-1));
      applyReplay();
      render();
      return;
    }
    if (demoEntry) {
      const pose = PointingRobot.demo([state.a,state.b,state.c],settings.phase);
      setTarget(pose.P);
      displayedDirection(pose.d);
      savedPose = {...pose,positionError:0,pointingError:0};
      render();
      return;
    }
    if (!baseline) initial();
    let t = settings.phase, mode = settings.mode;
    const b = baseline.state;
    Object.assign(state,b);
    const story = mode==="story";
    if (story) {
      const part = Math.min(2,Math.floor(t*3));
      mode = ["great","target","morph"][part];
      t = t*3-part;
    }
    physicalTarget = baseline.target;
    if (mode === "great") {
      directionMode = "sweep";
      sweep.beta = 360*t;
      displayedDirection(sweepDirection(sweep.beta));
      if (story) $("v2story").textContent = animationDescriptions.great;
    } else if (mode === "targetOrbit") {
      animateTargetOrbit(b,t);
    } else {
      if (story) {
        directionMode = "direction";
        displayedDirection(baseline.direction);
      }
      if (mode === "target") {
        const maximum = Math.min(limits.rho[1], b.a+b.b+b.c+.35);
        physicalTarget = null;
        state.rho = maximum*(1-Math.cos(TWO*t))/2;
        if (story) $("v2story").textContent = animationDescriptions.target;
      } else {
        state.a=clamp(b.a*(1+.18*Math.sin(TWO*t)),limits.a[0],limits.a[1]);
        state.b=clamp(b.b*(1+.22*Math.cos(TWO*t)),limits.b[0],limits.b[1]);
        state.c=clamp(b.c*(1+.28*Math.sin(TWO*t+1)),limits.c[0],limits.c[1]);
        if (story) $("v2story").textContent = animationDescriptions.morph;
      }
    }
    render();
  }

  function tick(now) {
    frame = null;
    if (!settings.playing) return;
    if (clock !== null) {
      settings.phase += Math.min(.1,(now-clock)/1000)*settings.speed/12;
      if (trace && settings.phase>=1) {
        settings.phase=1;
        applyAnimation();
        setPlaying(false);
        return;
      }
      if (settings.phase>1) {
        settings.phase %= 1;
        if (settings.mode==="great") sweep.turn++;
      }
      applyAnimation();
    }
    clock=now;
    frame=requestAnimationFrame(tick);
  }

  function setPlaying(on) {
    if (frame !== null) cancelAnimationFrame(frame);
    frame = null;
    clock = null;
    settings.playing = on;
    $("playpause").textContent = on ? "Ⅱ Pause" : "▶ Play";
    if (on) {
      if (!trace && !baseline) initial();
      if (!trace && settings.mode==="great") {
        if (directionMode!=="sweep") enterSweep(pointing());
        settings.phase=sweep.beta/360;
      }
      if (trace && settings.phase>=1) settings.phase=0;
      frame=requestAnimationFrame(tick);
    }
  }

  function setAnimationMode(mode) {
    setPlaying(false);
    if (trace) return;
    const modes = ["great","target","morph","story","joint"];
    if (preview) modes.push("targetOrbit");
    if (!modes.includes(mode)) throw new Error("Unknown animation mode");
    const restored = Boolean(demoEntry);
    restoreDemo();
    if (mode==="joint") {
      demoEntry = {state:{...state},target:physicalTarget,direction:requestedDirection,
        directionMode,sweep:{...sweep}};
      settings.mode=mode;
      $("animMode").value=mode;
      settings.phase=0;
      directionMode="direction";
      applyAnimation();
      return;
    }
    settings.mode=mode;
    $("animMode").value=mode;
    initial();
    if (!restored && mode==="great" && directionMode!=="sweep") enterSweep(pointing());
    settings.phase=mode==="great"?sweep.beta/360:0;
    render();
  }

  $("directionMode").onchange = e=>selectMode(e.target.value);
  $("traceChoice").onchange = e=>loadReplay(e.target.value);
  $("lambda").oninput = e=>{
    setPlaying(false);
    sweep.lambda=+e.target.value;
    sweep.lambdaUncertaintyRad=0;
    if (settings.mode==="targetOrbit") baseline=null;
    if(directionMode==="sweep") displayedDirection(sweepDirection(sweep.beta));
    render();
  };
  $("beta").oninput=e=>setSweep(sweep.lambda,+e.target.value);
  $("playpause").onclick=()=>setPlaying(!settings.playing);
  $("animMode").onchange=e=>setAnimationMode(e.target.value);
  $("animSpeed").onchange=e=>settings.speed=+e.target.value;
  $("resetAnim").onclick=()=>{
    setPlaying(false);
    sweep.turn=0;
    settings.phase=0;
    if (!trace && baseline) {
      Object.assign(state,baseline.state);
      physicalTarget=baseline.target;
      displayedDirection(baseline.direction);
      if (directionMode==="direction") requestedDirection=null;
    }
    if (trace || demoEntry || ["great","targetOrbit"].includes(settings.mode)) applyAnimation();
    else render();
  };
  $("stepFrame").onclick=()=>{
    if (trace) scrub(Math.min(1,(traceIndex+1)/(trace.samples.length-1)));
    else if (settings.mode==="great") {
      const beta = directionMode==="sweep" ? sweep.beta : 0;
      if(beta===360) sweep.turn++;
      setSweep(sweep.lambda,beta===360?7.5:Math.min(360,beta+7.5));
    } else scrub(Math.min(1,settings.phase+1/48));
  };
  $("progress").oninput=e=>scrub(+e.target.value/1000);
  beforeEdit=k=>{
    setPlaying(false);
    baseline=null;
    if (["theta","phi"].includes(k)) {
      directionMode="direction";
      requestedDirection=null;
    }
  };
  // Do not silently change pose, geometry, or the exact oracle when switching views.
  $('capture').onclick=()=>{if(settings.view==='slides'&&settings.slide===6){window.print();return}let focus=settings.view==='slides'?paneList[settings.slide].querySelector('canvas'):$('arm');if(!focus)return;let link=document.createElement('a');link.href=focus.toDataURL('image/png');link.download=`pointing-${settings.view}-${scenes[settings.slide][0].replaceAll(' ','-')}.png`;link.click()};
  refreshSlide();linkedExample();
  globalThis.Uru02F2Lab?.start({
    setTarget,setExample,
    setLengths:abc=>{restoreReplay();restoreDemo();[state.a,state.b,state.c]=abc;baseline=null;},
    setDirection:d=>{restoreReplay();restoreDemo();directionMode="direction";displayedDirection(d);},
    setWorkspaceCamera:camera=>{
      [settings.cam.az,settings.cam.el]=camera.nativeAngles??[degrees(camera.azimuth),degrees(camera.elevation)];
      settings.cam.zoom=camera.zoom;
      document.querySelectorAll('[data-camera]').forEach(button=>button.classList.remove("selected"));
    }
  });
  render();
  window.pointingLab={getState:()=>({...state}),getView:()=>({...settings}),setView,goToSlide:i=>{settings.slide=clamp(i,0,scenes.length-1);refreshSlide()},setCamera,setAnimationMode,play:()=>setPlaying(true),pause:()=>setPlaying(false),scrub,
    selectMode, setSweep, loadReplay, setExample,
    getPointing:()=>{const target=point(),direction=pointing();
      const sphereSet=PointingMath.directionCoverage(state.a,state.b,state.c,target);
      return {mode:directionMode,lambda:sweep.lambda,beta:sweep.beta,turn:sweep.turn,
        lambdaUncertaintyRad:sweep.lambdaUncertaintyRad,
        direction,target,pose:ik(state.a,state.b,state.c,target,direction),
        sphere:sphereSet.status,sphereSet,
        circle:PointingMath.circleCoverage(state.a,state.b,state.c,target,lambdaInput()),
        replay:trace?{id:trace.case_id,index:traceIndex,a:trace.samples[traceIndex].axis_a,winding:trace.winding}:null,
        atlas:atlas(state.a,state.b,state.c,norm(target)),workspace:intervalSet(state.a,state.b,state.c)};},
    setSectionMode:m=>{if(!['horizontal','armline'].includes(m))throw new Error('unknown section orientation');settings.sliceMode=m;$('sliceMode').value=m;updateSliceUI();render()},
    setSectionHeight:z=>{settings.sliceHeight=clamp(z,-1,1);settings.sliceFollow=false;$('sliceFollow').checked=false;updateSliceUI();render()},
    setSectionFollow:on=>{settings.sliceFollow=!!on;$('sliceFollow').checked=!!on;updateSliceUI();render()},
    getSection:()=>{let query=atlas(state.a,state.b,state.c,norm(point())),s=sectionPlane(state.a,state.b,state.c,query);return {kind:s.kind,height:s.height??null,normal:s.normal,axisX:s.axisX,axisY:s.axisY,origin:s.anchor,activeSignedDistance:secSigned(contrast(query),s),outline:planeEdgePolygon(octaVertices,octaEdges,s),zones:sliceRegions(s).map(t=>({kind:t.kind,vertices:t.poly})),query:contrast(query),lineEndpoints:s.kind==='armline'?[s.start,s.end]:null}}};
  if (preview) window.pointingLab.getDisplayedPose = () => {
    const {a,b,c}=state,p=point(),d=pointing();
    return globalThis.Uru02F2Lab?.presentation() ?? preview.resolve([a,b,c],p,d,ik(a,b,c,p,d));
  };
})();
