'use strict';
// V2 PRESENTATION LAYER. Existing exact geometry, atlas and IK functions stay authoritative.
(function(){
  const palettes={base:'#53687a', a:'#8261b3', b:'#14848d', c:'#d08345', v:'#d2a43a', positive:'#087e7c', other:'#886bb0', partial:'#cf8453', non:'#96a5b2'};
  const settings={view:'dashboard',slide:0,mode:'great',playing:false,phase:0,speed:1,focus:'all',cam:{az:-55,el:26,zoom:1},workspace3d:false,planes:false,sliceMode:'horizontal',sliceFollow:true,sliceHeight:0};
  const scenes=[
    ['Physical 5R arm','The assembled robot-like shell and the simple five-axis joint/link model show the same configuration.'],
    ['Individual decompositions','R₁–R₅, their U–R–U grouping, virtual Sᵥ closure, and an illustrative single-coordinate slice.'],
    ['Four normalized radii','These are geometry parameters, not physical links arranged on four Cartesian axes.'],
    ['Square-bipyramid atlas + plane section','A gold cutting plane exposes the colored cross-section. Choose C=constant or a plane containing the fixed-arm trajectory.'],
    ['Pointing workspace','The atlas-line intersections pull back to exact radial balls and shells for the specified 5R family.'],
    ['Pointing sphere','The colored directions are existence over assemblies, not a verified single-component numerical UURU image.']
  ];
  const clamp=(v,l,h)=>Math.max(l,Math.min(h,v));
  function make(tag,attrs,contents){let el=document.createElement(tag);for(let [k,v] of Object.entries(attrs||{})){if(k==='class')el.className=v;else if(k==='text')el.textContent=v;else el.setAttribute(k,v)}if(contents!==undefined)el.innerHTML=contents;return el}
  const panelArm=$('arm').closest('.panel'),topgrid=document.querySelector('.topgrid'),main=document.querySelector('.main');
  const armCanvas=$('arm'),armOldParent=armCanvas.parentNode;
  const duo=make('div',{class:'armduo'});
  const fac=make('div',{},'<div class="vizlabel">Robot-like facsimile · illustrative housing</div>');
  const axis=make('div',{},'<div class="vizlabel">Original links and five revolute joint axes</div>');
  armOldParent.insertBefore(duo,armCanvas);fac.appendChild(armCanvas);duo.append(fac,axis);axis.appendChild(make('canvas',{id:'armSkeleton',class:'viz tall'}));
  const pa=panelArm.querySelector('.sub');pa.innerHTML='Same 5R kinematics, two render styles. <span class="cam-hint">Drag a 3D canvas to rotate · scroll to zoom.</span>';
  const focusRow=make('div',{class:'panellabels'});focusRow.style.marginBottom='8px';focusRow.innerHTML='<span class="cam-hint">Inspect joints: <select id="armfocus"><option value="all">All R₁–R₅</option><option value="shoulder">R₁ + R₂ · Shoulder U</option><option value="elbow">R₃ · Elbow R</option><option value="wrist">R₄ + R₅ · Wrist U</option><option value="closure">Virtual Sᵥ closure</option><option value="slice">Frozen-λ illustration</option></select></span><span class="cam-hint">Joint axes are shown at the selected pose.</span>';
  duo.before(focusRow);
  const decomp=make('section',{class:'panel decomp-panel'},'<h2>Decomposing the five-joint manipulator</h2><p class="sub">Each miniature shares the same lengths, target, pose, and camera. Colors identify physical joint groups; dashed gold is virtual ground.</p><div id="decompgrid" class="decompgrid"></div><div class="decompfoot">Grouping five physical revolutes as shoulder U + elbow R + wrist U does <b>not</b> remove a degree of freedom. Fixing the tool position and introducing a virtual spherical joint gives the 2-DOF parent closure. A further valid independent slice may produce 1 DOF; the final card is an illustration, <b>not</b> a certified UURU child.</div>');
  topgrid.after(decomp);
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
  paneList.forEach((e,i)=>e.dataset.slide=String(i));
  const azlegend=make('div',{id:'atlaslegend'},'<span><b style="background:#13877d"></b>Full pointing</span><span><b style="background:#886bb0"></b>Other Grashof region</span><span><b style="background:#d9a178"></b>Assemblable, not Grashof</span><span><b style="background:#bdcbd2"></b>Equality planes</span>');
  $('atlas').after(azlegend);
  $('atlas').closest('.panel').querySelector('.sub').textContent='Colored behavior sectors, with an interactive gold cutting plane and its exact 2D cross-section below.';
  $('workspace').closest('.panel').querySelector('.sub').innerHTML='Full pointing from atlas-line pullback. <label class="cam-hint"><input id="workspace3d" type="checkbox"> 3D cutaway</label>';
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
  const animation=make('div',{id:'v2play'},'<h2>Animation</h2><div class="v2input"><label for="animMode">Demonstration</label><select id="animMode"><option value="great">Pointing great-circle</option><option value="target">Move the virtual ground</option><option value="morph">Morph physical link lengths</option><option value="story">Guided sequence</option></select></div><div class="v2buttons"><button id="playpause" class="play">▶ Play</button><button id="resetAnim">↺ Reset</button><button id="stepFrame">Frame +</button></div><div class="v2input"><label for="animSpeed">Speed</label><select id="animSpeed"><option value="0.5">0.5×</option><option value="1" selected>1×</option><option value="1.5">1.5×</option><option value="2">2×</option></select></div><input id="progress" type="range" min="0" max="1000" value="0" aria-label="Scrub animation"><div id="v2story">Fixed geometry, fixed target: only the requested pointing direction changes.</div><div class="v2note">Animation is illustrative; points outside the exact feasible set are shown as requests, never false assembled poses. The atlas stays fixed during a direction sweep at fixed geometry and target.</div>');
  $('sliders').after(animation);
  const orbitNote=make('div',{class:'v2note'},'Rotate any 3D canvas by dragging. The camera is shared across the robot, decompositions, atlas, pointing sphere, and cutaway. Front/Side/Top provide orthographic presets.');
  animation.after(orbitNote);
  const note=make('div',{id:'slideNotes'});decomp.appendChild(note);note.textContent='The colored link casings are conceptual robot housings, not a manufacturable CAD architecture.';
  function refreshSlide(){paneList.forEach((el,i)=>el.classList.toggle('active-slide',i===settings.slide));$('slideTitle').textContent=`${settings.slide+1} · ${scenes[settings.slide][0]}`;$('slidePage').textContent=`${settings.slide+1} / ${scenes.length}`; if(settings.view==='slides')setTimeout(render,20)}
  function setView(which){settings.view=which;document.body.classList.toggle('slide-mode',which==='slides');$('slides').classList.toggle('selected',which==='slides');$('dashboard').classList.toggle('selected',which==='dashboard');refreshSlide();render()}
  $('dashboard').onclick=()=>setView('dashboard');$('slides').onclick=()=>setView('slides');$('slideBack').onclick=()=>{settings.slide=(settings.slide+scenes.length-1)%scenes.length;refreshSlide()};$('slideForward').onclick=()=>{settings.slide=(settings.slide+1)%scenes.length;refreshSlide()};$('slidePrint').onclick=()=>window.print();
  window.addEventListener('keydown',e=>{if(settings.view!=='slides'||/INPUT|SELECT|TEXTAREA/.test(document.activeElement.tagName))return;if(e.key==='ArrowRight'){settings.slide=(settings.slide+1)%scenes.length;refreshSlide()}if(e.key==='ArrowLeft'){settings.slide=(settings.slide+scenes.length-1)%scenes.length;refreshSlide()}});
  $('armfocus').onchange=e=>{settings.focus=e.target.value;render()};$('workspace3d').onchange=e=>{settings.workspace3d=e.target.checked;$('workspace').dataset.threeD=String(settings.workspace3d);render()};$('planes').onchange=e=>{settings.planes=e.target.checked;render()};
  const views={iso:[-55,26],front:[0,7],side:[-90,7],top:[-55,89]};
  function setCamera(preset){[settings.cam.az,settings.cam.el]=views[preset];document.querySelectorAll('[data-camera]').forEach(b=>b.classList.toggle('selected',b.dataset.camera===preset));render()}
  document.querySelectorAll('[data-camera]').forEach(b=>b.onclick=()=>setCamera(b.dataset.camera));
  function attachOrbit(canvas){let drag=null;canvas.dataset.rotate='true';canvas.addEventListener('pointerdown',e=>{if(canvas.id==='workspace'&&!settings.workspace3d)return;drag={x:e.clientX,y:e.clientY,az:settings.cam.az,el:settings.cam.el};canvas.setPointerCapture(e.pointerId)});canvas.addEventListener('pointermove',e=>{if(!drag)return;settings.cam.az=drag.az+(e.clientX-drag.x)*.58;settings.cam.el=clamp(drag.el+(drag.y-e.clientY)*.45,-89,89);document.querySelectorAll('[data-camera]').forEach(b=>b.classList.remove('selected'));render()});canvas.addEventListener('pointerup',()=>{drag=null});canvas.addEventListener('pointercancel',()=>{drag=null});canvas.addEventListener('wheel',e=>{if(canvas.id==='workspace'&&!settings.workspace3d)return;e.preventDefault();settings.cam.zoom=clamp(settings.cam.zoom*(e.deltaY>0?.91:1.1),.5,2.4);render()},{passive:false})}
  ['arm','armSkeleton','atlas','sphere','workspace','decomp-axes','decomp-groups','decomp-closure','decomp-slice'].forEach(id=>attachOrbit($(id)));
  // 3D orthographic orbit projection, independent of the analytical geometry.
  const cameraBasis=()=>{const a=angle(settings.cam.az),e=angle(settings.cam.el);const right=[-Math.sin(a),Math.cos(a),0],up=[-Math.sin(e)*Math.cos(a),-Math.sin(e)*Math.sin(a),Math.cos(e)],toward=[Math.cos(e)*Math.cos(a),Math.cos(e)*Math.sin(a),Math.sin(e)];return {right,up,toward}}
  const view=(xyz,w,h,scale,origin=[0,0,0])=>{const b=cameraBasis(),p=sub(xyz,origin);return [w*.5+scale*dot(p,b.right),h*.535-scale*dot(p,b.up),dot(p,b.toward)]};
  const contrast=o=>[(o.v+o.w)/2,(o.v-o.w)/2,o.u];
  function fillPoly(g,points,fill,stroke='#c5d1d5',lineWidth=.7){g.beginPath();points.forEach((pt,i)=>i?g.lineTo(pt[0],pt[1]):g.moveTo(pt[0],pt[1]));g.closePath();g.fillStyle=fill;g.fill();if(stroke){g.strokeStyle=stroke;g.lineWidth=lineWidth;g.stroke()}}
  function tint(hex,scale){const cc=hex.slice(1).match(/../g).map(v=>parseInt(v,16));return `rgb(${cc.map(v=>Math.round(clamp(v*scale,0,255))).join(',')})`}
  function stroke3D(g,P,a,b,c,width=2,dash=[]){line(g,P(a),P(b),c,width,dash)}
  function capsuleMeshes(A,B,r,hex,n=12){let dir=unit(sub(B,A)),helper=Math.abs(dir[2])<.8?[0,0,1]:[0,1,0],side=unit(cross(dir,helper)),side2=unit(cross(dir,side));let faces=[];for(let i=0;i<n;i++){let t0=TWO*i/n,t1=TWO*(i+1)/n;let n0=add(mul(side,Math.cos(t0)),mul(side2,Math.sin(t0))),n1=add(mul(side,Math.cos(t1)),mul(side2,Math.sin(t1))),A0=add(A,mul(n0,r)),A1=add(A,mul(n1,r)),B0=add(B,mul(n0,r)),B1=add(B,mul(n1,r));faces.push({pts:[A0,B0,B1,A1],normal:unit(add(n0,n1)),color:hex});}return faces}
  function axesFor(s){let q=s.jointAngles||[0,0,0,0,0],yaw=q[0],end=q[1]+q[2],wz=q[3];let hx=[Math.cos(yaw),Math.sin(yaw),0],hy=[-Math.sin(yaw),Math.cos(yaw),0],axis4=add(mul(hx,Math.sin(end)),[0,0,Math.cos(end)]),axis5=add(add(mul(hx,-Math.sin(wz)*Math.cos(end)),mul(hy,Math.cos(wz))),[0,0,Math.sin(wz)*Math.sin(end)]);return [[0,0,1],hy,hy,axis4,unit(axis5)]}
  function drawRing(g,P,center,axis,r,col,thick=2.4){let n=36,helper=Math.abs(dot(axis,[0,0,1]))>.85?[1,0,0]:[0,0,1],u=unit(cross(axis,helper)),v=unit(cross(axis,u)),points=[];for(let i=0;i<=n;i++){let t=TWO*i/n;points.push(P(add(center,add(mul(u,r*Math.cos(t)),mul(v,r*Math.sin(t))))))}g.save();g.strokeStyle=col;g.lineWidth=thick;g.beginPath();points.forEach((p,i)=>i?g.lineTo(p[0],p[1]):g.moveTo(p[0],p[1]));g.stroke();g.restore()}
  function axisArrow(g,P,pt,vec,len,col,tag){let p=P(add(pt,mul(vec,len))),q=P(add(pt,mul(vec,-len)));line(g,q,p,col,2.3);circle(g,p,3,col);if(tag)text(g,tag,p[0]+5,p[1]-6,col,10)}
  function chip(g,t,x,y,color='#445b6b'){g.font='10px system-ui';let width=g.measureText(t).width+12;g.fillStyle='rgba(255,255,255,.88)';g.fillRect(x-4,y-13,width,17);text(g,t,x,y,color,10)}
  function drawBase(g,P,sc){let O=P([0,0,-.07]);let a=sc*.22,b=sc*.12;g.fillStyle='#bdc9d0';g.beginPath();g.ellipse(O[0],O[1]+5,a,b,0,0,TWO);g.fill();g.strokeStyle='#82919b';g.stroke();g.fillStyle='#e2e9ed';g.beginPath();g.ellipse(O[0],O[1]-2,a*.82,b*.8,0,0,TWO);g.fill();g.stroke()}
  function drawScene(g,w,h,s,p,d,opts={}){
    const {a,b,c}=state,stage=opts.stage||'all',robot=opts.style==='robot',compact=!!opts.compact;
    const O=[0,0,0],W=s.W,T=s.valid?s.P:p,E=s.E||null;
    const pts=s.valid?[O,E,W,T]:[O,W,T],mid=mul(pts.reduce(add,[0,0,0]),1/pts.length);
    const basis=cameraBasis(),xx=pts.map(q=>dot(q,basis.right)),yy=pts.map(q=>dot(q,basis.up));
    const extentX=Math.max(...xx)-Math.min(...xx),extentY=Math.max(...yy)-Math.min(...yy);
    const nominal=Math.min(w,h)*.96/Math.max(1.35,(a+b+c)*.79,norm(p)+c,.6);
    const fit=Math.min((w-65)/Math.max(.4,extentX),(h-60)/Math.max(.4,extentY));
    const scale=Math.min(nominal,fit)*settings.cam.zoom;
    const P=t=>view(t,w,h,scale,mid).slice(0,2);
    const currentPos=[O,E,W,T],colorFor=[palettes.a,palettes.b,palettes.c];
    const opacity=robot?1:.92; g.save();g.lineCap='round';g.lineJoin='round';
    // Minimal orthographic grid and world reference lines.
    for(let k=-2;k<=2;k++){stroke3D(g,P,[-2,k,0],[2,k,0],'#e5ecee',.7);stroke3D(g,P,[k,-2,0],[k,2,0],'#e5ecee',.7)}
    const stages={axes:[0,1,2,3,4],groups:[0,1,2,3,4],shoulder:[0,1],elbow:[2],wrist:[3,4],closure:[0,1,2,3,4],slice:[0,1,2,3,4],all:[0,1,2,3,4]};
    const highlight=stages[stage]||stages.all;
    const showGround=stage==='closure'||stage==='slice'||stage==='all'||stage==='groups'||opts.showGround;
    if(showGround){stroke3D(g,P,O,p,palettes.v,2,[8,5]);if(!compact)chip(g,'virtual ground ρ',...P(mul(p,.5)),palettes.v)}
    if(!s.valid){stroke3D(g,P,O,W,'#d39379',1.5,[5,4]);circle(g,P(W),4,'#c47b5a');circle(g,P(T),5,palettes.v);chip(g,'No assembled pose for this request',14,23,'#bb633d');chip(g,'P',...P(T));axisArrow(g,P,T,d,.19,'#b86638','request');g.restore();return}
    if(robot){drawBase(g,P,scale);let meshes=[...capsuleMeshes(O,E,.055*a+.027,palettes.a),...capsuleMeshes(E,W,.055*b+.027,palettes.b),...(c>1e-7?capsuleMeshes(W,T,.04*c+.02,palettes.c):[])];let basis=cameraBasis(),light=unit([-.35,-.55,.75]);meshes.sort((f1,f2)=>dot(f1.pts.reduce((p,q)=>add(p,q),[0,0,0]).map(v=>v/4),basis.toward)-dot(f2.pts.reduce((p,q)=>add(p,q),[0,0,0]).map(v=>v/4),basis.toward));meshes.forEach(f=>{const lum=.78+.28*Math.max(0,dot(f.normal,light));fillPoly(g,f.pts.map(P),tint(f.color,lum),'rgba(40,60,80,.08)',.5)})}
    else{stroke3D(g,P,O,E,'#a6adba',4);stroke3D(g,P,E,W,'#a6adba',4);stroke3D(g,P,W,T,'#a6adba',3)}
    if(robot){stroke3D(g,P,O,E,palettes.a,2.2);stroke3D(g,P,E,W,palettes.b,2.2);stroke3D(g,P,W,T,palettes.c,2.2)}
    const joints=[O,O,E,W,W],axs=axesFor(s),tags=['R₁','R₂','R₃','R₄','R₅'];
    for(let i=0;i<5;i++){let pt=joints[i],active=highlight.includes(i),col=i<2?palettes.a:i===2?palettes.b:palettes.c;
      if(robot&&active){drawRing(g,P,pt,axs[i],.065+(i===1||i===4?.012:0),col,2.3)}
      if(active){axisArrow(g,P,pt,axs[i],(.09+.035*(i%2)),col,compact?'':(stage==='axes'||stage==='all'||stage==='shoulder'||stage==='elbow'||stage==='wrist')?tags[i]:'')}
    }
    // Joint centers and physical link labels.
    [[O,'O',palettes.a],[E,'E',palettes.b],[W,'W',palettes.c],[T,'P',palettes.v]].forEach(([p,label,col])=>{let pt=P(p);circle(g,pt,robot?6:4,col);circle(g,pt,robot?2.3:1.7,'white');if(!compact)chip(g,label,pt[0]+8,pt[1]-8,col)});
    if(!compact&&(stage==='groups'||stage==='closure'||stage==='all')){chip(g,'U shoulder',...P(add(O,[0,0,.17])),palettes.a);chip(g,'R elbow',...P(add(E,[0,0,.15])),palettes.b);chip(g,'U wrist',...P(add(W,[0,0,.18])),palettes.c)}
    if(stage==='closure'||stage==='slice'){
      const d1=unit(p.length&&norm(p)>1e-10?p:[1,0,0]);drawRing(g,P,T,[0,0,1],.105,palettes.v,2.4);drawRing(g,P,T,[0,1,0],.105,palettes.v,1.7);drawRing(g,P,T,[1,0,0],.105,palettes.v,1.4);if(!compact)chip(g,'Sᵥ (virtual)',...P(add(T,[0,0,.23])),palettes.v);
    }
    if(stage==='slice'){
      let ref=norm(T)>1e-8?unit(T):[1,0,0],u=unit(cross(ref,[0,0,1]));if(norm(u)<1e-8)u=[0,1,0];let v=unit(cross(ref,u)),center=mul(T,.48),q=[add(center,mul(u,.4)),sub(center,mul(u,.4)),sub(center,add(mul(u,.4),mul(v,.35))),add(center,add(mul(u,.4),mul(v,.35)))];fillPoly(g,q.map(P),'rgba(195,151,73,.09)','rgba(192,141,62,.35)');if(!compact)chip(g,'λ = const (illustration)',...P(add(T,mul(u,.25))),'#9f773c')
    }
    let head=P(add(T,mul(d,.21)));line(g,P(T),head,'#b86638',2.3);circle(g,head,3,'#b86638');g.restore();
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
      circle(g,p,5,'#fff');g.strokeStyle='#aa6c3e';g.lineWidth=1.5;g.beginPath();g.arc(p[0],p[1],5,0,TWO);g.stroke();
      text(g,'query projected (off plane)',13,h-18,'#9c633f',10);
    }else{let p=Q(current);circle(g,p,6.5,'#203849');circle(g,p,3,'white');
      text(g,'active',Math.min(w-46,p[0]+9),Math.max(17,p[1]-11),'#243e4f',10);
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
    let pt=P(contrast(query));circle(g,pt,7,'#263844');circle(g,pt,3,'#fff');chip(g,'active (a,b,c,ρ)',pt[0]+10,pt[1]-13);
    chip(g,'8 mechanism-behavior sectors',13,h-15,'#59717c');
  }
  function drawWorkspace3D(g,w,h,bands,rho,a,b,c){
    let max=Math.max(a+b+c,rho,.5),scale=Math.min(w,h)*.40/max*settings.cam.zoom, P=t=>view(t,w,h,scale).slice(0,2),basis=cameraBasis();
    for(let [lo,hi] of bands){
      for(let rr of [hi,...(lo>0?[lo]:[])]){let color=rr===hi?'#168783':'#a36f57';for(let phi of [0,PI/4,PI/2,3*PI/4]){let dir=unit([Math.cos(phi),Math.sin(phi),0]),prev=null;for(let i=0;i<=65;i++){let th=TWO*i/65,xyz=add(mul(dir,rr*Math.cos(th)),[0,0,rr*Math.sin(th)]),pt=P(xyz);if(prev)line(g,prev,pt,color,rr===hi?1.3:1,[rr===hi?0:3,rr===hi?0:4].filter(Boolean));prev=pt}}
      }
      // cut-away annular radial wedge at z=0 communicates the internal cavity
      let K=48,poly=[];for(let i=0;i<=K;i++){let th=PI*.83*i/K,pt=[hi*Math.cos(th),hi*Math.sin(th),0];poly.push(P(pt))}for(let i=K;i>=0;i--){let th=PI*.83*i/K,pt=[lo*Math.cos(th),lo*Math.sin(th),0];poly.push(P(pt))}fillPoly(g,poly,'rgba(25,141,131,.19)','rgba(25,141,131,.55)',1.1)
    }
    let target=P([rho,0,0]);circle(g,target,6,'#c47847');chip(g,'ρ target',target[0]+10,target[1]-10,'#b76b42');chip(g,'3D radial cutaway',12,h-15,'#617886');
  }
  const originalDrawWorkspace=drawWorkspace;
  drawArm=function(g,w,h,a,b,c,p,d,s){drawScene(g,w,h,s,p,d,{style:'robot',stage:settings.focus})};
  drawAtlas=function(g,w,h,q,a,b,c){drawColoredAtlas(g,w,h,q,a,b,c)};
  drawWorkspace=function(g,w,h,bands,rho,a,b,c){if(settings.workspace3d)drawWorkspace3D(g,w,h,bands,rho,a,b,c);else originalDrawWorkspace(g,w,h,bands,rho,a,b,c)};
  const previousRender=render;
  render=function(){previousRender();renderPointing();
    const query=atlas(state.a,state.b,state.c,norm(point()));
    if(settings.sliceFollow){settings.sliceHeight=contrast(query)[2];$('sliceHeight').value=String(settings.sliceHeight);}
    updateSliceUI();const plane=sectionPlane(state.a,state.b,state.c,query),section=ctx('atlasSection');
    drawSection(section.x,section.w,section.h,plane,query,state.a,state.b,state.c);
    const activeSigned=secSigned(contrast(query),plane),outline=planeEdgePolygon(octaVertices,octaEdges,plane);
    $('sliceReadout').textContent=plane.kind==='horizontal'
      ? `C = ${plane.height.toFixed(3)} · square width ${(1-Math.abs(plane.height)).toFixed(3)} in each axis · ${Math.abs(activeSigned)<1e-8?'active query lies on section':'active query is off section by ΔC = '+activeSigned.toFixed(3)}${Math.abs(plane.height)<1e-9?' · equality/change-point plane':''}`
      : `Contains the fixed (a,b,c) trajectory as ρ varies · ${outline.length}-vertex planar intersection · teal = full pointing, purple = other Grashof, orange = non-Grashof.`;
    let s=ik(state.a,state.b,state.c,point(),pointing()),p=point(),d=pointing();let C=ctx('armSkeleton');drawScene(C.x,C.w,C.h,s,p,d,{style:'skeleton',stage:settings.focus});for(let scene of cards){let [name]=scene,id='decomp-'+name;C=ctx(id);drawScene(C.x,C.w,C.h,s,p,d,{style:'skeleton',stage:name,showGround:name!=='axes',compact:true});}for(let k of Object.keys(limits)){let n=state[k],units=['phi','theta','az','el'].includes(k)?'°':'';$('v_'+k).textContent=(Math.abs(n)<1e-10?'0':Number(n.toFixed(units?1:3)).toString())+units;}if(settings.playing)$('progress').value=Math.round((settings.phase%1)*1000)};
  // Requested sweep angles and measured replay samples are separate state.
  let directionMode = "direction";
  const sweep = { lambda: 0, beta: 0, turn: 0 };
  let trace = null, traceIndex = 0, preReplay = null;
  let baseline = null, clock = null, frame = null;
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

  function syncInputs() {
    for (const key of Object.keys(limits)) {
      $(key).value = state[key];
      $(key).disabled = !!trace || (directionMode === "sweep" && ["theta","phi"].includes(key));
    }
    for (const button of document.querySelectorAll("[data-preset]")) button.disabled = !!trace;
    $("animMode").disabled = !!trace;
    $("lambda").value = sweep.lambda;
    $("beta").value = sweep.beta;
    $("lambda").disabled = !!trace;
    $("beta").disabled = directionMode !== "sweep";
    $("lambdaValue").textContent = angularText(sweep.lambda);
    $("betaValue").textContent = trace ? "saved phase" : angularText(sweep.beta);
    $("sweepPhase").textContent = trace
      ? "Read-only samples. Scrub or step through the saved ray."
      : directionMode === "sweep"
        ? "Requested phase " + angularText(sweep.turn*360+sweep.beta) + " · changing λ rotates the selected request."
        : "λ selects the plane independently of the ordinary direction request.";
    $("directionMode").value = directionMode;
    $("tracePicker").hidden = !trace;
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

  function enterSweep(d) {
    const h = Math.hypot(d[0],d[1]);
    if (h <= PointingMath.EPS) {
      sweep.beta = d[2]<0?180:(sweep.beta===360?360:0);
    } else {
      const e = PointingMath.direction(angle(sweep.lambda),PI/2);
      const displacement = Math.abs(d[0]*e[1]-d[1]*e[0]);
      if (displacement <= 1e-12) {
        sweep.beta = (degrees(Math.atan2(dot(d,e),d[2]))+360)%360;
      } else {
        sweep.lambda = (degrees(Math.atan2(d[1],d[0]))+360)%360;
        sweep.beta = degrees(Math.atan2(h,d[2]));
      }
    }
    directionMode = "sweep";
    displayedDirection(PointingMath.direction(angle(sweep.lambda),angle(sweep.beta)));
  }

  function selectMode(mode) {
    setPlaying(false);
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
    if (trace || settings.mode !== "great") baseline = null;
    restoreReplay();
    directionMode = "sweep";
    settings.mode = "great";
    $("animMode").value = "great";
    sweep.lambda = clamp(lambda,0,360);
    sweep.beta = clamp(beta,0,360);
    displayedDirection(PointingMath.direction(angle(sweep.lambda),angle(sweep.beta)));
    settings.phase = sweep.beta/360;
    render();
  }

  function loadReplay(id) {
    setPlaying(false);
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
    morph: "Design morph · the Cartesian target stays fixed.",
  };

  function renderPointing() {
    syncInputs();
    if (trace) $("v2story").textContent = "Playback follows the recorded positive ray.";
    else if (settings.mode !== "story") $("v2story").textContent = animationDescriptions[settings.mode];
    const {a,b,c} = state, p = point(), d = pointing();
    const lam = angle(sweep.lambda);
    const section = PointingMath.circleCoverage(a,b,c,p,lam);
    const format = number => Number(number.toFixed(4));
    $("pointingQuery").textContent = "(a, b, c) = ("+[a,b,c].map(format).join(", ")
      +")   ·   p = ("+p.map(format).join(", ")+")   ·   ρ = "+format(norm(p));
    let beta = null;
    if (trace) {
      const value = trace.beta_anchor+trace.samples[traceIndex].axis_a;
      beta = ((value%TWO)+TWO)%TWO;
    } else if (directionMode === "sweep") beta = angle(sweep.beta);
    else {
      const e = PointingMath.direction(lam,PI/2);
      if (Math.abs(d[0]*e[1]-d[1]*e[0])<1e-12) beta = (Math.atan2(dot(d,e),d[2])+TWO)%TWO;
    }
    const sphere = PointingMath.radialCoverage(a,b,c,p);
    const request = shell(a,b,c,p,d);
    $("circleCoverage").textContent = section.status === "partial" && section.measure === 0
      ? "Partial · contact only" : section.status[0].toUpperCase()+section.status.slice(1);
    $("circleArc").textContent = angularText(degrees(section.measure))+" of 360° · "
      + (100*section.fraction).toFixed(1)+"%";
    $("sphereCoverage").textContent = sphere[0].toUpperCase()+sphere.slice(1);
    $("requestCoverage").textContent = (trace ? "Saved direction " : "Selected direction ")
      + (request.feasible ? "feasible" : "infeasible")+(request.contact&&request.feasible?" · shell contact":"");
    $("circleIntervals").textContent = "Closed feasible intervals  "+formatSet(section)
      +(section.constantContact?" · the whole section is a shell contact":"");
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
    plotDirectionSphere(orbit.x,orbit.w,orbit.h,cameraBasis(),settings.cam.zoom,lam,d,section,trace?.samples);
    plotFaceCircle(face.x,face.w,face.h,section,beta);
    plotIntervalStrip(strip.x,strip.w,strip.h,section,beta);
    $("progress").value = Math.round((directionMode==="sweep"&&settings.mode==="great"
      ? sweep.beta/360 : settings.phase)*1000);
    $("arm").dataset.assembled = String(ik(a,b,c,p,d).valid);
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

  function applyAnimation() {
    if (trace) {
      traceIndex = Math.round(settings.phase*(trace.samples.length-1));
      applyReplay();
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
      displayedDirection(PointingMath.direction(angle(sweep.lambda),angle(sweep.beta)));
      if (story) $("v2story").textContent = animationDescriptions.great;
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
    if (!["great","target","morph","story"].includes(mode)) throw new Error("Unknown animation mode");
    settings.mode=mode;
    $("animMode").value=mode;
    initial();
    if (mode==="great" && directionMode!=="sweep") enterSweep(pointing());
    settings.phase=mode==="great"?sweep.beta/360:0;
    render();
  }

  $("directionMode").onchange = e=>selectMode(e.target.value);
  $("traceChoice").onchange = e=>loadReplay(e.target.value);
  $("lambda").oninput = e=>{
    setPlaying(false);
    sweep.lambda=+e.target.value;
    if(directionMode==="sweep") displayedDirection(PointingMath.direction(angle(sweep.lambda),angle(sweep.beta)));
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
    if (trace || settings.mode==="great") applyAnimation();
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
  $('capture').onclick=()=>{let focus=settings.view==='slides'?paneList[settings.slide].querySelector('canvas'):$('arm');if(!focus)return;let link=document.createElement('a');link.href=focus.toDataURL('image/png');link.download=`pointing-${settings.view}-${scenes[settings.slide][0].replaceAll(' ','-')}.png`;link.click()};
  refreshSlide();render();
  window.pointingLab={getState:()=>({...state}),getView:()=>({...settings}),setView,goToSlide:i=>{settings.slide=clamp(i,0,5);refreshSlide()},setCamera,setAnimationMode,play:()=>setPlaying(true),pause:()=>setPlaying(false),scrub,
    selectMode, setSweep, loadReplay,
    getPointing:()=>({mode:directionMode,lambda:sweep.lambda,beta:sweep.beta,turn:sweep.turn,
      direction:pointing(),target:point(),pose:ik(state.a,state.b,state.c,point(),pointing()),
      sphere:PointingMath.radialCoverage(state.a,state.b,state.c,point()),
      circle:PointingMath.circleCoverage(state.a,state.b,state.c,point(),angle(sweep.lambda)),
      replay:trace?{id:trace.case_id,index:traceIndex,a:trace.samples[traceIndex].axis_a,winding:trace.winding}:null,
      atlas:atlas(state.a,state.b,state.c,norm(point())),workspace:intervalSet(state.a,state.b,state.c)}),
    setSectionMode:m=>{if(!['horizontal','armline'].includes(m))throw new Error('unknown section orientation');settings.sliceMode=m;$('sliceMode').value=m;updateSliceUI();render()},
    setSectionHeight:z=>{settings.sliceHeight=clamp(z,-1,1);settings.sliceFollow=false;$('sliceFollow').checked=false;updateSliceUI();render()},
    setSectionFollow:on=>{settings.sliceFollow=!!on;$('sliceFollow').checked=!!on;updateSliceUI();render()},
    getSection:()=>{let query=atlas(state.a,state.b,state.c,norm(point())),s=sectionPlane(state.a,state.b,state.c,query);return {kind:s.kind,height:s.height??null,normal:s.normal,axisX:s.axisX,axisY:s.axisY,origin:s.anchor,activeSignedDistance:secSigned(contrast(query),s),outline:planeEdgePolygon(octaVertices,octaEdges,s),zones:sliceRegions(s).map(t=>({kind:t.kind,vertices:t.poly})),query:contrast(query),lineEndpoints:s.kind==='armline'?[s.start,s.end]:null}}};
})();
