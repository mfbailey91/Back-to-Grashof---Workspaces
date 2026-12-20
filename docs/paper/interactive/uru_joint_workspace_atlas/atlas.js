"use strict";
(() => {
  const db=window.URU_ATLAS, byId=id=>document.getElementById(id);
  const keys=["R0","F0","RL","FL"];
  const labels=["Reachable","Ideal pointing","Joint-limited reach","Joint-limited pointing"];
  const color={R0:[.44,.57,.69],F0:[.18,.57,.51],RL:[.28,.44,.60],FL:[.04,.48,.39]};
  const groups={original:"Ordered link comparisons",balanced:"Shoulder pairs",sweep:"Elbow travel"};
  const descriptors={original:[["P047","P155"],["P046","P154"],["P001","P163"],["W5-13","W5-14","W5-15"]]};
  const atlas=db.rows, sourceCache=new Map(), geometry=new Map(), lookup=new Map(), inWire=new Map(), inLookup=new Map();
  const state={group:db.cohorts.original?"original":Object.keys(db.cohorts)[0],arm:"",elbow:"all",view:"orbit",az:36,cut:0,scale:"common",overlay:false};
  let current=null, generation=0, settle=Promise.resolve(), drawn=[];
  const radial=r=>typeof r==="object"?r.value:fraction(r).number;
  window.UruAsset=(id,data)=>inWire.set(id,data);
  window.UruLookup=(id,data)=>inLookup.set(id,data);
  let frameTimer=0;

  function el(tag,text,cls) {
    const node=document.createElement(tag);
    if(text!==undefined)node.textContent=text;
    if(cls)node.className=cls;
    return node;
  }

  function fraction(input) {
    const text=String(input).trim(), parts=text.split("/");
    let top,bottom;
    if(parts.length===2 && /^-?\d+$/.test(parts[0]) && /^\d+$/.test(parts[1])){
      top=BigInt(parts[0]); bottom=BigInt(parts[1]);
    }else if(parts.length===1 && /^[-+]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(text)){
      const str=text.replace(/^\+/,""), sign=str.startsWith("-")?-1n:1n;
      const [whole,after=""]=str.replace(/^-/,"").split(".");
      top=sign*BigInt((whole||"0")+after);bottom=10n**BigInt(after.length);
    }else throw Error("Use finite decimals or exact fractions.");
    if(bottom===0n || !Number.isFinite(Number(top)/Number(bottom)))throw Error("Use a nonzero denominator.");
    return {top,bottom,number:Number(top)/Number(bottom),literal:text};
  }

  function loadScript(url) {
    if(!sourceCache.has(url))sourceCache.set(url,new Promise((pass,fail)=>{
      const script=el("script");script.src=url;script.onload=pass;
      script.onerror=()=>fail(Error("Missing offline asset "+url));
      document.head.append(script);
    }));
    return sourceCache.get(url);
  }

  async function unzip(code,Type) {
    const bytes=Uint8Array.from(atob(code),a=>a.charCodeAt(0));
    const decoded=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    return new Type(decoded);
  }

  function mesh(layer) {
    if(!geometry.has(layer.asset))geometry.set(layer.asset,(async()=>{
      await loadScript(layer.asset);
      const data=inWire.get(layer.asset.split("/").at(-1).replace(".js",""));
      if(!data)throw Error("Malformed model-unit geometry asset.");
      const [v,f,p]=await Promise.all([unzip(data.vertices,Float32Array),unzip(data.faces,Uint32Array),unzip(data.points,Float32Array)]);
      const normals=new Float32Array(v.length);
      for(let i=0;i<f.length;i+=3){
        const a=f[i]*3,b=f[i+1]*3,c=f[i+2]*3;
        const u=[v[b]-v[a],v[b+1]-v[a+1],v[b+2]-v[a+2]],w=[v[c]-v[a],v[c+1]-v[a+1],v[c+2]-v[a+2]];
        const n=[u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0]];
        for(const base of [a,b,c])for(let j=0;j<3;j++)normals[base+j]+=n[j];
      }
      return {v,f,p,normals};
    })());
    return geometry.get(layer.asset);
  }

  async function grids(row) {
    if(!row.lookup)return [];
    if(!lookup.has(row.id))lookup.set(row.id,(async()=>{
      await loadScript(row.lookup);
      const data=inLookup.get(row.id);
      if(!Array.isArray(data))throw Error("Missing registered query evidence.");
      return Promise.all(data.map(async g=>({...g,finite:await unzip(g.codes.finite,Uint8Array),
        position_direct:await unzip(g.codes.position_direct,Uint8Array)})));
    })());
    return lookup.get(row.id);
  }

  function rowGroups(cohort) {
    const items=atlas.filter(v=>v.cohort===cohort);
    if(cohort==="original")return descriptors.original.filter(g=>g.some(x=>items.some(a=>a.id===x)))
      .map(g=>[g[0],g.join(" / "),items.filter(x=>g.includes(x.id))]);
    if(cohort==="balanced"){
      const sections=[...new Set(items.map(x=>x.abc[2]))];
      return sections.map(c=>[c,"Finger c = "+c,items.filter(x=>x.abc[2]===c)]);
    }
    return [...new Set(items.map(x=>x.arm||x.id))].map(arm=>[arm,"Arm "+arm,items.filter(x=>(x.arm||x.id)===arm)]);
  }

  function currentRows(){
    const group=rowGroups(state.group).find(v=>v[0]===state.arm);
    return (group?.[2]??[]).filter(v=>state.group!=="sweep" || state.elbow==="all" || Number(v.elbow_deg)===Number(state.elbow));
  }

  function selectOptions(){
    const menu=byId("mechanism");
    menu.replaceChildren();
    const g=rowGroups(state.group);
    for(const [key,label] of g){const option=el("option",label);option.value=key;menu.append(option);}
    if(!g.some(v=>v[0]===state.arm))state.arm=g[0]?.[0]??"";
    menu.value=state.arm;
    byId("limit-control").hidden=state.group!=="sweep";
    byId("elbow").value=state.elbow;
    byId("scope").textContent=db.fixture?"Engineering fixture":"Shoulder frame · model units";
    for(const b of document.querySelectorAll("#cohorts button"))b.setAttribute("aria-pressed",b.dataset.group===state.group);
  }

  function evidence(layer){
    return layer.evidence.map(tag=>({"analytic-rule":"Analytic rule","verified-center":"Verified centers",
      "independent-numerical-proposal":"Numerical contour","unknown":"Unknown"})[tag]??tag).join(" · ");
  }

  function layerSummary(d){
    if(d.geometry==="empty")return "Empty set";
    if(d.geometry==="unknown")return "Unresolved";
    if(d.geometry==="samples")return "Registered centers";
    if(d.intervals)return d.intervals.map(({lo,hi},i)=>{
      const L=String(Number(radial(lo).toPrecision(4))), H=String(Number(radial(hi).toPrecision(4)));
      if(d.dimensions[i]==="point")return "{0}";
      if(d.dimensions[i]==="sphere")return "r = "+H;
      return "["+(L||"0")+", "+(H||"0")+"]";
    }).join(" ∪ ");
    return d.mesh_scope?.includes("open")?"Unresolved feature":"Audited surface";
  }

  function diagram(abc){
    const shape=el("canvas",undefined,"arm-diagram");
    shape.width=128;shape.height=64;shape.style.width="108px";shape.style.height="54px";
    shape.setAttribute("aria-hidden","true");
    let x=9,y=55;
    const ctx=shape.getContext("2d"), length=abc.map(fraction), scale=105/length.reduce((v,w)=>v+w.number,0);
    for(const [i,value] of length.entries()){
      const a=[-.77,.62,.08][i], end=[x+scale*value.number*Math.cos(a),y+scale*value.number*Math.sin(a)];
      ctx.strokeStyle=["#496884","#098675","#b47339"][i];ctx.lineWidth=3;
      ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(...end);ctx.stroke();[x,y]=end;
    }
    return shape;
  }

  function paintGains() {
    const panel=byId("balanced-gains"), groups=rowGroups("balanced");
    panel.hidden=state.group!=="balanced" || !Object.keys(db.balanced_gains??{}).length;
    panel.replaceChildren();
    if(panel.hidden)return;
    panel.append(el("h2","What a wider shoulder adds"));
    panel.append(el("p","Both shoulders evaluated on the same exact 89³ lattice. The counts compare the ±90° shoulder with ±180° at each finger length."));
    const table=el("table"), head=el("tr");
    for(const label of ["Finger c (model units)","Additional reachable centers","Additional full-pointing centers"]){
      const th=el("th",label);th.scope="col";head.append(th);
    }
    const header=el("thead"), body=el("tbody");
    header.append(head);table.append(header,body);
    for(const [key,,rows] of groups){
      const narrow=rows.find(r=>Number(r.stops[1][1])===90);
      const delta=db.balanced_gains[narrow?.id];
      if(!delta)continue;
      const line=el("tr");
      line.classList.toggle("selected-gain",key===state.arm);
      for(const value of [key,"+"+delta.RL.toLocaleString("en-US"),"+"+delta.FL.toLocaleString("en-US")])line.append(el("td",value));
      body.append(line);
    }
    panel.append(table);
  }

  function renderRows(){
    generation++;drawn=[];paintGains();
    const root=byId("rows");
    root.replaceChildren();
    for(const row of currentRows()){
      const section=el("article",undefined,"grid row"), arm=el("div",undefined,"arm");
      arm.append(el("h2",row.arm?"Arm "+row.arm+" · J3 ±"+row.elbow_deg+"°":row.id),diagram(row.abc),
        el("p",row.abc.join(" / ")+" model units"),el("p",row.stops.map((s,i)=>"J"+(i+1)+" "+JSON.stringify(s)).join(" · ")));
      section.append(arm);
      for(const [i,tag] of keys.entries()){
        const meta=row.layers[tag], container=el("figure",undefined,"view"), button=el("button");
        button.setAttribute("aria-label",row.id+" "+labels[i]);
        const canvas=el("canvas");canvas.width=230;canvas.height=209;
        button.append(canvas);
        if(["empty","unknown"].includes(meta.geometry))button.append(el("span",meta.geometry==="empty"?"∅":"Unresolved",meta.geometry==="empty"?"empty-mark":"unknown-mark"));
        button.onclick=()=>inspect(row,tag);
        container.append(button,el("strong",labels[i]),el("p",layerSummary(meta)),el("p",evidence(meta)));
        section.append(container);drawn.push({row,tag,canvas});
      }
      root.append(section);
    }
    paint();
  }

  function dist(entry){
    const reach=Math.max(...currentRows().map(row=>row.abc.reduce((s,x)=>s+fraction(x).number,0)),1);
    if(state.scale==="common")return reach;
    const limits=entry.row.layers[entry.tag].topology.bounds;
    if(!limits)return reach;
    const r=Math.max(...limits.flat().map(Math.abs));
    return r>0?r:reach;
  }

  const scratch=el("canvas");
  let gl=scratch.getContext("webgl2",{alpha:false,antialias:true,preserveDrawingBuffer:true});
  let program, uniform, vertexBuffers=new WeakMap();

  function shader(type,src){
    const sh=gl.createShader(type);
    gl.shaderSource(sh,src);gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh));
    return sh;
  }
  if(gl){
    const vs=shader(gl.VERTEX_SHADER,`#version 300 es
    layout(location=0) in vec3 point;layout(location=1) in vec3 normal;
    uniform float az;uniform float scale;uniform float aspect;
    out vec3 location;out vec3 surfaceNormal;
    vec3 turn(vec3 v){float c=cos(az),s=sin(az),t=.40;
      vec3 q=vec3(c*v.x-s*v.y,s*v.x+c*v.y,v.z);
      return vec3(q.x,sin(t)*q.y+cos(t)*q.z,cos(t)*q.y-sin(t)*q.z);}
    void main(){location=turn(point);surfaceNormal=turn(normal);
      gl_Position=vec4(location.x/scale*min(1.,1./aspect),location.y/scale*min(1.,aspect),location.z/(2.*scale),1.);
      gl_PointSize=6.;}`);
    const fs=shader(gl.FRAGMENT_SHADER,`#version 300 es
    precision mediump float;in vec3 location;in vec3 surfaceNormal;
    uniform vec3 tint;uniform float opacity;uniform bool cut;out vec4 derivedColor;
    void main(){if(cut && location.x>0. && location.z<0.)discard;
      vec3 n=normalize(surfaceNormal);float shade=.64+.36*max(0.,dot(n,normalize(vec3(-.3,.8,-1.))));
      if(length(surfaceNormal)<1.e-8)shade=1.;
      derivedColor=vec4(tint*shade,opacity);}`);
    program=gl.createProgram();gl.attachShader(program,vs);gl.attachShader(program,fs);gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
    uniform=Object.fromEntries(["az","scale","aspect","tint","opacity","cut"].map(n=>[n,gl.getUniformLocation(program,n)]));
  }

  function bindMesh(data){
    if(!vertexBuffers.has(data)){
      const buffers={};
      for(const key of ["v","f","p","normals"]){
        const target=key==="f"?gl.ELEMENT_ARRAY_BUFFER:gl.ARRAY_BUFFER;
        const buffer=gl.createBuffer();gl.bindBuffer(target,buffer);gl.bufferData(target,data[key],gl.STATIC_DRAW);buffers[key]=buffer;
      }
      vertexBuffers.set(data,buffers);
    }
    return vertexBuffers.get(data);
  }

  function triangles(data,tint,opacity){
    const b=bindMesh(data);
    gl.uniform3fv(uniform.tint,tint);gl.uniform1f(uniform.opacity,opacity);
    if(data.f.length){
      gl.enableVertexAttribArray(0);gl.bindBuffer(gl.ARRAY_BUFFER,b.v);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
      gl.enableVertexAttribArray(1);gl.bindBuffer(gl.ARRAY_BUFFER,b.normals);gl.vertexAttribPointer(1,3,gl.FLOAT,false,0,0);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,b.f);gl.drawElements(gl.TRIANGLES,data.f.length,gl.UNSIGNED_INT,0);
    }
    if(data.p.length){
      gl.enableVertexAttribArray(0);gl.bindBuffer(gl.ARRAY_BUFFER,b.p);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0);
      gl.disableVertexAttribArray(1);gl.vertexAttrib3f(1,0,0,0);gl.drawArrays(gl.POINTS,0,data.p.length/3);
    }
  }

  function projectFallback(ctx,entry,data,opacity,extent){
    const a=state.az*Math.PI/180,s=Math.sin(a),c=Math.cos(a),size=.46*Math.min(ctx.canvas.width,ctx.canvas.height)/extent;
    const turn=(x,y,z)=>[c*x-s*y,(s*x+c*y)*.39+z*.92,(s*x+c*y)*.92-z*.39];
    const points=[];
    for(let i=0;i<data.v.length;i+=3)points.push(turn(data.v[i],data.v[i+1],data.v[i+2]));
    ctx.globalAlpha=opacity;
    ctx.fillStyle="rgb("+color[entry.tag].map(v=>Math.round(v*255)).join(",")+")";
    const stride=Math.max(1,Math.floor(data.f.length/45000))*3;
    for(let i=0;i<data.f.length;i+=stride){
      const all=[points[data.f[i]],points[data.f[i+1]],points[data.f[i+2]]];
      if(state.view==="quarter"&&all.every(p=>p[0]>0&&p[2]<0))continue;
      ctx.beginPath();for(const p of all)ctx.lineTo(ctx.canvas.width/2+p[0]*size,ctx.canvas.height/2-p[1]*size);
      ctx.closePath();ctx.fill();
    }
    for(let i=0;i<data.p.length;i+=3){const [x,y]=turn(...data.p.slice(i,i+3));ctx.fillRect(ctx.canvas.width/2+x*size-2,ctx.canvas.height/2-y*size-2,4,4);}
    ctx.globalAlpha=1;
  }

  function sectionDraw(ctx, entry, data, opacity, extent){
    const normal={"XY":2,"XZ":1,"YZ":0}[state.view], uv=[0,1,2].filter(v=>v!==normal);
    const size=.46*Math.min(ctx.canvas.width,ctx.canvas.height)/extent;
    const X=x=>ctx.canvas.width/2+x*size,Y=y=>ctx.canvas.height/2-y*size;
    ctx.strokeStyle="#d1dee6";ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(X(-extent),Y(0));ctx.lineTo(X(extent),Y(0));ctx.moveTo(X(0),Y(-extent));ctx.lineTo(X(0),Y(extent));ctx.stroke();
    ctx.globalAlpha=opacity;ctx.strokeStyle="rgb("+color[entry.tag].map(v=>Math.round(v*255)).join(",")+")";ctx.lineWidth=1.5;
    ctx.beginPath();
    for(let i=0;i<data.f.length;i+=3){
      const vs=[data.f[i],data.f[i+1],data.f[i+2]].map(v=>data.v.slice(3*v,3*v+3));
      const z=vs.map(v=>v[normal]-state.cut),p=[];
      if(Math.min(...z)>0||Math.max(...z)<0)continue;
      for(let j=0;j<3;j++){
        const k=(j+1)%3;
        if(z[j]===0)p.push(uv.map(u=>vs[j][u]));
        if(z[j]*z[k]<0){
          const t=z[j]/(z[j]-z[k]);p.push(uv.map(u=>vs[j][u]+t*(vs[k][u]-vs[j][u])));
        }
      }
      if(p.length>1){ctx.moveTo(X(p[0][0]),Y(p[0][1]));for(const [x,y] of p.slice(1))ctx.lineTo(X(x),Y(y));}
    }
    ctx.stroke();
    ctx.fillStyle=ctx.strokeStyle;
    for(let i=0;i<data.p.length;i+=3)if(data.p[i+normal]===state.cut)ctx.fillRect(X(data.p[i+uv[0]])-2,Y(data.p[i+uv[1]])-2,4,4);
    ctx.globalAlpha=1;
  }

  function draw(entry,data,over){
    const ctx=entry.canvas.getContext("2d"),extent=dist(entry);
    ctx.clearRect(0,0,entry.canvas.width,entry.canvas.height);
    if(!["orbit","quarter"].includes(state.view)){
      if(over)sectionDraw(ctx,{...entry,tag:entry.tag==="FL"?"RL":"R0"},over,.35,extent);
      sectionDraw(ctx,entry,data,1,extent);return;
    }
    if(gl){
      scratch.width=entry.canvas.width;scratch.height=entry.canvas.height;
      gl.viewport(0,0,scratch.width,scratch.height);
      gl.clearColor(1,1,1,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.enable(gl.DEPTH_TEST);gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(program);
      gl.uniform1f(uniform.az,state.az*Math.PI/180);
      gl.uniform1f(uniform.scale,extent*1.11);
      gl.uniform1f(uniform.aspect,scratch.width/scratch.height);
      gl.uniform1i(uniform.cut,state.view==="quarter");
      triangles(data,color[entry.tag],1);
      if(over){
        gl.depthMask(false);triangles(over,color[entry.tag==="FL"?"RL":"R0"],.17);gl.depthMask(true);
      }
      ctx.drawImage(scratch,0,0);
    }else{
      if(over)projectFallback(ctx,{...entry,tag:entry.tag==="FL"?"RL":"R0"},over,.25,extent);
      projectFallback(ctx,entry,data,1,extent);
    }
  }

  function paint(){
    const before=generation, entries=current?[...drawn,current]:drawn;
    settle=Promise.all(entries.map(async entry=>{
      const data=await mesh(entry.row.layers[entry.tag]);
      const over=state.overlay&&["F0","FL"].includes(entry.tag)?await mesh(entry.row.layers[entry.tag==="FL"?"RL":"R0"]):null;
      if(generation===before)draw(entry,data,over);
    })).catch(error=>{byId("scope").textContent=error.message;});
    return settle;
  }

  function soon(){
    if(!frameTimer)frameTimer=requestAnimationFrame(()=>{frameTimer=0;paint();});
  }

  function inspect(row,tag){
    current={row,tag,canvas:byId("hero")};
    const m=row.layers[tag], k=keys.indexOf(tag), values=[
      ["Source",m.authority],["Boundary",layerSummary(m)],["Scope",m.mesh_scope??"Parameterization in model units"],
      ["Surface faces",m.topology.triangles.toLocaleString()],["Uncut geometry",row.id],
    ];
    if(m.analytic_volume!==undefined)values.push(["Analytic volume",m.analytic_volume.toPrecision(7)+" units³"]);
    if(m.geometry==="mesh"&&m.topology.signed_volume_estimate!==null)values.push(["Mesh volume estimate",m.topology.signed_volume_estimate.toPrecision(6)+" units³"]);
    const delta=m.resolution_comparison;
    if(delta)values.push(["Mesh vertex convergence p95",delta.fine_to_coarse.p95.toPrecision(4)+" units"]);
    const spec=el("dl");
    for(const [label,value] of values)spec.append(el("dt",label),el("dd",value));
    byId("i-facts").replaceChildren(spec);byId("i-tag").textContent=row.id+" · "+labels[k];
    byId("i-title").textContent="Workspace inspection";byId("i-evidence").textContent=evidence(m);
    byId("hero-caption").textContent="Shared shoulder XYZ · "+state.scale+" scale · "+state.view;
    byId("obj").href=row.geometry;byId("mtl").href=row.geometry.replace(".obj",".mtl");byId("sections").href=row.sections;
    byId("i-query").textContent="Enter coordinates or use the shoulder origin to query.";
    if(!byId("inspect").open)byId("inspect").showModal();
    paint();
  }

  function exactRadial(p, intervals){
    const radius=Math.hypot(...p.map(x=>x.number));
    let sumTop=0n,sumBottom=1n;
    for(const f of p){sumTop=sumTop*f.bottom**2n+f.top**2n*sumBottom;sumBottom*=f.bottom**2n;}
    const side=(endpoint,notation)=>{
      const rational=typeof endpoint==="object"?endpoint.rational:endpoint;
      if(rational!==null&&rational!==undefined){
        const t=fraction(rational),delta=sumTop*t.bottom**2n-t.top**2n*sumBottom;
        return delta===0n?0:delta>0n?1:-1;
      }
      const v=radius-radial(endpoint);
      return Math.abs(v)<2e-12?null:Math.sign(v);
    };
    let pending=false;
    for(const {lo,hi} of intervals){
      const a=side(lo),b=side(hi);
      if(a!==null&&b!==null&&a>=0&&b<=0)return "YES";
      if(a!==-1&&b!==1&&(a===null||b===null))pending=true;
    }
    return pending?"Boundary requires exact proof readback":"NO";
  }

  async function query(){
    if(!current)return;
    const selected=current, {row,tag}=selected, m=row.layers[tag], out=byId("i-query");
    try{
      const p=["x","y","z"].map(axis=>fraction(byId("tip-"+axis).value));
      const where="("+p.map(a=>a.literal).join(", ")+")";
      for(const g of await grids(row)){
        if(!["RL","FL"].includes(tag))break;
        const positions=p.map((f,ix)=>{
          const scaled=f.top*BigInt(g.denominator);
          return scaled%f.bottom===0n?g.ticks[ix].indexOf(Number(scaled/f.bottom)):-1;
        });
        if(positions.every(p=>p>=0)){
          const [i,j,k]=positions, index=i+g.ticks[0].length*(j+g.ticks[1].length*k);
          const code=(tag==="RL"?g.position_direct:g.finite)[index];
          if(current===selected)out.textContent=where+" · "+({"89":"YES","78":"NO","79":"OPEN"})[code]+" · "+g.id+" ["+index+"] verified center. Proof "+g.proof;
          return;
        }
      }
      if(current!==selected)return;
      if(m.intervals){
        out.textContent=where+" · "+exactRadial(p,m.intervals)+" · Analytic radial rule. Radius "+Math.hypot(...p.map(f=>f.number)).toPrecision(9);
      }else if(m.rule){
        out.textContent=where+" · Analytic rule linked. Use exact solver readback for nonregistered tip. Proof "+m.rule.proof;
      }else{
        out.textContent=where+" · Uncomputed at this exact tip. Contour proximity supplies no grade.";
      }
    }catch(error){out.textContent=error.message;}
  }

  const nav=byId("cohorts");
  for(const [name,label] of Object.entries(groups))if(db.cohorts[name]){
    const b=el("button",label);b.dataset.group=name;b.onclick=()=>{
      state.group=name;state.arm="";selectOptions();renderRows();
    };nav.append(b);
  }
  byId("mechanism").onchange=e=>{state.arm=e.target.value;renderRows();};
  byId("elbow").onchange=e=>{state.elbow=e.target.value;renderRows();};
  byId("scale").onchange=e=>{state.scale=e.target.value;paint();};
  byId("overlay").onchange=e=>{state.overlay=e.target.checked;paint();};
  byId("azimuth").oninput=e=>{state.az=Number(e.target.value);byId("azimuth-value").value=state.az+"°";soon();};
  byId("offset").oninput=e=>{state.cut=Number(e.target.value);byId("offset-value").value=state.cut;soon();};
  function view(mode){
    state.view=mode;
    for(const b of byId("views").querySelectorAll("button"))b.setAttribute("aria-pressed",b.dataset.mode===mode);
    byId("cut-label").hidden=["orbit","quarter"].includes(mode);
    byId("az-label").hidden=!byId("cut-label").hidden;
    paint();
  }
  for(const b of byId("views").querySelectorAll("button"))b.onclick=()=>view(b.dataset.mode);
  byId("reset").onclick=()=>{
    state.az=36;state.cut=0;state.scale="common";state.overlay=false;
    byId("azimuth").value=36;byId("azimuth-value").value="36°";byId("offset").value=0;byId("offset-value").value=0;
    byId("scale").value="common";byId("overlay").checked=false;view("orbit");
  };
  byId("close").onclick=()=>byId("inspect").close();
  byId("inspect").onclose=()=>{current=null;};
  byId("point-query").onsubmit=e=>{e.preventDefault();query();};
  byId("snapshot").onclick=()=>{
    const a=el("a");a.href=byId("hero").toDataURL("image/png");a.download=current.row.id+"-"+current.tag+".png";a.click();
  };
  let drag=null;
  document.addEventListener("pointerdown",e=>{
    if(e.target instanceof HTMLCanvasElement && !e.target.classList.contains("arm-diagram") && ["orbit","quarter"].includes(state.view))drag=e.clientX;
  });
  document.addEventListener("pointerup",()=>{drag=null;});
  document.addEventListener("pointermove",e=>{
    if(drag===null)return;
    state.az=((state.az+(e.clientX-drag)*.65+540)%360)-180;drag=e.clientX;
    byId("azimuth").value=state.az;byId("azimuth-value").value=Math.round(state.az)+"°";soon();
  });
  window.UruWorkspace={state:()=>({...state}),rows:currentRows,ready:()=>settle};
  selectOptions();renderRows();
})();
