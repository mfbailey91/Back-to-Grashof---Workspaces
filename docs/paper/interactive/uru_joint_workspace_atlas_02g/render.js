"use strict";
window.UruGraphics = (() => {
  const sub = (a,b) => a.map((v,i)=>v-b[i]);
  const dot = (a,b) => a.reduce((sum,v,i)=>sum+v*b[i],0);
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const unit = a => {const n=Math.hypot(...a)||1;return a.map(v=>v/n);};
  const mat = (m,v) => m.map(row=>dot(row,v));
  const mul = (a,b) => a.map(row=>b[0].map((_,j)=>row.reduce((s,v,i)=>s+v*b[i][j],0)));
  const eye=()=>[[1,0,0],[0,1,0],[0,0,1]];
  function rotation(axis,deg) {
    const a=deg*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
    return axis==="Z"?[[c,-s,0],[s,c,0],[0,0,1]]:axis==="Y"?[[c,0,s],[0,1,0],[-s,0,c]]:[[1,0,0],[0,c,-s],[0,s,c]];
  }
  function quaternion([x,y,z,w]) {
    return [[1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w],
            [2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w],
            [2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y]];
  }
  function fk(abc,angles) {
    const [a,b,c]=abc;
    const shifts=[[0,0,0],[0,0,0],[a,0,0],[b,0,0],[0,0,0],[c,0,0]];
    const pivots=[];
    let p=[0,0,0],r=eye();
    for(let j=0;j<6;j++){
      p=mat(r,shifts[j]).map((v,k)=>v+p[k]);
      pivots.push(p);
      r=mul(r,rotation("ZYYZYX"[j],angles[j]));
    }
    return {pivots,tip:p,tool_axis:r.map(row=>row[0])};
  }
  function projection(degrees,plane) {
    if(plane==="XY")return [[1,0,0],[0,1,0],[0,0,1]];
    if(plane==="XZ")return [[1,0,0],[0,0,1],[0,-1,0]];
    if(plane==="YZ")return [[0,1,0],[0,0,1],[1,0,0]];
    const a=degrees*Math.PI/180,e=.37;
    const right=[Math.cos(a),-Math.sin(a),0];
    const up=[Math.sin(a)*Math.sin(e),Math.cos(a)*Math.sin(e),Math.cos(e)];
    return [right,up,cross(right,up)];
  }
  function coords(mesh,i) {return [mesh.vertices[i*3],mesh.vertices[i*3+1],mesh.vertices[i*3+2]];}
  function position(values,i){return [values[i],values[i+1],values[i+2]];}
  function projector(canvas,view){
    const [r,u,d]=projection(view.angle,view.plane);
    const cx=canvas.width/2,cy=canvas.height/2,k=Math.min(cx,cy)/view.span;
    return p=>{const q=sub(p,view.center);return [cx+k*dot(q,r),cy-k*dot(q,u),dot(q,d)];};
  }
  function cut(mesh,axis,offset){
    const tol=1e-9*Math.max(1,Math.abs(offset));
    const sections=new Map(),flat=new Map(),points=[];
    const k = p=>p.map(v=>Math.round(v/tol)).join(",");
    const edge=(a,b)=>{const keys=[k(a),k(b)].sort();return keys[0]===keys[1]?null:keys.join("|");};
    for(let i=0;i<mesh.faces.length;i+=3){
      const vals=[0,1,2].map(j=>coords(mesh,mesh.faces[i+j]));
      const distances=vals.map(p=>p[axis]-offset);
      const zeros=distances.map(d=>Math.abs(d)<=tol);
      if(distances.every(d=>d>tol)||distances.every(d=>d< -tol))continue;
      const hits=new Map();
      for(let j=0;j<3;j++){
        const n=(j+1)%3, a=vals[j],b=vals[n];
        if(zeros[j]){a[axis]=offset;hits.set(k(a),a);}
        if(zeros.every(Boolean)){
          const name=edge(a,b);
          if(name){const previous=flat.get(name);flat.set(name,[previous?previous[0]+1:1,a,b]);}
        } else if(!zeros[j]&&!zeros[n]&&(distances[j]<0)!==(distances[n]<0)){
          const t=distances[j]/(distances[j]-distances[n]);
          const p=a.map((v,l)=>v+t*(b[l]-v));p[axis]=offset;hits.set(k(p),p);
        }
      }
      if(hits.size===2){const [a,b]=hits.values();const name=edge(a,b);if(name)sections.set(name,[a,b]);}
    }
    for(const [name,[n,a,b]] of flat)if(n===1)sections.set(name,[a,b]);
    for(let i=0;i<mesh.points.length;i+=3){const p=position(mesh.points,i);if(Math.abs(p[axis]-offset)<=tol){p[axis]=offset;points.push(p);}}
    return {axis,offset,segments:[...sections.values()],points};
  }
  function css(color,alpha=1){return `rgba(${color.map(v=>Math.round(v*255)).join(",")},${alpha})`;}
  function drawPoints(ctx,locations,project,radius=3){
    for(const p of locations){const [x,y]=project(p);ctx.beginPath();ctx.arc(x,y,radius,0,2*Math.PI);ctx.fill();}
  }
  function markQuery(ctx,view,project){
    if(!view.query)return;
    ctx.fillStyle="#d27625";drawPoints(ctx,[view.query],project,3.5);
    if(!view.ray)return;
    const a=project(view.query),b=project(view.query.map((v,i)=>v+.43*view.span*view.ray[i]));
    const length=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(length<2)return;
    const u=(b[0]-a[0])/length,v=(b[1]-a[1])/length;
    ctx.strokeStyle="#d27625";ctx.lineWidth=2;ctx.beginPath();
    ctx.moveTo(a[0],a[1]);ctx.lineTo(b[0],b[1]);
    ctx.moveTo(b[0]-8*u+4*v,b[1]-8*v-4*u);ctx.lineTo(b[0],b[1]);ctx.lineTo(b[0]-8*u-4*v,b[1]-8*v+4*u);ctx.stroke();
  }
  function drawSections(canvas,layers,view){
    const ctx=canvas.getContext("2d");
    const project=projector(canvas,view);
    const axis={XY:2,XZ:1,YZ:0}[view.plane];
    ctx.clearRect(0,0,canvas.width,canvas.height);
    const output={};
    for(const layer of layers){
      const part=cut(layer.mesh,axis,view.offset);
      ctx.strokeStyle=ctx.fillStyle=css(layer.color,layer.alpha);ctx.lineWidth=layer.alpha<1?1.8:2.7;
      ctx.beginPath();
      for(const [a,b] of part.segments){const p=project(a),q=project(b);ctx.moveTo(p[0],p[1]);ctx.lineTo(q[0],q[1]);}
      ctx.stroke();drawPoints(ctx,part.points,project,3.6);
      output[layer.key]=part;
    }
    if(view.query&&Math.abs(view.query[axis]-view.offset)<1e-8)markQuery(ctx,view,project);
    return output;
  }
  function draw2d(canvas,layers,view){
    const ctx=canvas.getContext("2d");
    const project=projector(canvas,view);
    ctx.clearRect(0,0,canvas.width,canvas.height);
    const triangles=[];
    for(const layer of layers){
      const {mesh}=layer;
      for(let i=0;i<mesh.faces.length;i+=3){
        const tri=[0,1,2].map(j=>coords(mesh,mesh.faces[i+j]));
        const polygons=view.quarter?subtractQuarter(tri):[tri];
        const normal=unit(cross(sub(tri[1],tri[0]),sub(tri[2],tri[0])));
        const light=.48+.52*Math.abs(dot(normal,unit([-.4,.34,.84])));
        for(const part of polygons){
          const list=part.map(project),z=list.reduce((v,p)=>v+p[2],0)/list.length;
          triangles.push([z,list,css(layer.color.map(v=>v*light),layer.alpha)]);
        }
      }
    }
    triangles.sort((a,b)=>a[0]-b[0]);
    for(const [,points,color] of triangles){
      ctx.fillStyle=color;ctx.beginPath();
      for(const [i,p] of points.entries()) i?ctx.lineTo(p[0],p[1]):ctx.moveTo(p[0],p[1]);
      ctx.closePath();ctx.fill();
    }
    for(const layer of layers){ctx.fillStyle=css(layer.color,layer.alpha);drawPoints(ctx,layer.mesh.points.reduce(
      (list,_,i)=>{if(i%3===0)list.push(position(layer.mesh.points,i));return list;},[]),project);}
    markQuery(ctx,view,project);
  }
  function clipHalf(poly,axis,sign){
    const out=[];
    for(let j=0;j<poly.length;j++){
      const a=poly[j],b=poly[(j+1)%poly.length],u=a[axis]*sign>=0,v=b[axis]*sign>=0;
      if(u)out.push(a);
      if(u!==v){const t=-a[axis]/(b[axis]-a[axis]);out.push(a.map((w,k)=>w+t*(b[k]-w)));}
    }
    return out;
  }
  function subtractQuarter(tri){return [clipHalf(tri,0,1),clipHalf(clipHalf(tri,0,-1),1,1)].filter(p=>p.length>=3);}
  const offscreen=document.createElement("canvas");
  const gl=new URLSearchParams(location.search).has("canvas")?null:offscreen.getContext("webgl2",{alpha:true,preserveDrawingBuffer:true,antialias:true});
  const slots=new WeakMap();
  function normals(mesh){
    const out=new Float32Array(mesh.vertices.length);
    for(let i=0;i<mesh.faces.length;i+=3){
      const ids=[mesh.faces[i],mesh.faces[i+1],mesh.faces[i+2]],p=ids.map(j=>coords(mesh,j));
      const n=cross(sub(p[1],p[0]),sub(p[2],p[0]));
      for(const k of ids)for(let j=0;j<3;j++)out[k*3+j]+=n[j];
    }
    return out;
  }
  function shader(type,source){
    const sh=gl.createShader(type);gl.shaderSource(sh,source);gl.compileShader(sh);
    if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw new Error(gl.getShaderInfoLog(sh));return sh;
  }
  let program,loc;
  function init(){
    program=gl.createProgram();
    gl.attachShader(program,shader(gl.VERTEX_SHADER,`#version 300 es
    in vec3 position; in vec3 normal; out vec3 p; out vec3 n;
    uniform vec3 origin, dx, dy, dz; uniform vec2 scaling; uniform float amplitude;
    void main(){vec3 q=position-origin;p=position;n=normal;gl_Position=vec4(dot(q,dx)*scaling.x,dot(q,dy)*scaling.y,-dot(q,dz)/amplitude,1.0);gl_PointSize=7.0;}`));
    gl.attachShader(program,shader(gl.FRAGMENT_SHADER,`#version 300 es
    precision highp float; in vec3 p; in vec3 n; uniform vec4 tint; uniform bool halfcut; out vec4 ink;
    void main(){if(halfcut && p.x<0.0 && p.y<0.0)discard;float j=length(n)<1e-8?1.0:0.54+0.46*abs(dot(normalize(n),normalize(vec3(-0.45,0.28,0.85))));ink=vec4(tint.rgb*j,tint.a);}`));
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw new Error(gl.getProgramInfoLog(program));
    loc=Object.fromEntries(["origin","dx","dy","dz","scaling","amplitude","tint","halfcut"].map(n=>[n,gl.getUniformLocation(program,n)]));
    for(const n of ["position","normal"])loc[n]=gl.getAttribLocation(program,n);
  }
  function pushBuffer(target,data){
    const buffer=gl.createBuffer();gl.bindBuffer(target,buffer);gl.bufferData(target,data,gl.STATIC_DRAW);return buffer;
  }
  function buffers(mesh){
    if(!slots.has(mesh))slots.set(mesh,{vertices:pushBuffer(gl.ARRAY_BUFFER,mesh.vertices),normals:pushBuffer(gl.ARRAY_BUFFER,normals(mesh)),
       faces:pushBuffer(gl.ELEMENT_ARRAY_BUFFER,mesh.faces),points:pushBuffer(gl.ARRAY_BUFFER,mesh.points)});
    return slots.get(mesh);
  }
  function drawGL(canvas,layers,view){
    if(!program)init();
    if(offscreen.width!==canvas.width||offscreen.height!==canvas.height){offscreen.width=canvas.width;offscreen.height=canvas.height;}
    gl.viewport(0,0,canvas.width,canvas.height);gl.clearColor(0,0,0,0);
    gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);
    gl.enable(gl.BLEND);gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA);
    gl.useProgram(program);
    const [rx,ry,rz]=projection(view.angle,view.plane);
    const min=Math.min(canvas.width,canvas.height);
    gl.uniform3fv(loc.origin,view.center);gl.uniform3fv(loc.dx,rx);gl.uniform3fv(loc.dy,ry);gl.uniform3fv(loc.dz,rz);
    gl.uniform2fv(loc.scaling,[min/(canvas.width*view.span),min/(canvas.height*view.span)]);
    gl.uniform1f(loc.amplitude,9+view.span);gl.uniform1i(loc.halfcut,view.quarter?1:0);
    for(const layer of layers.slice().sort((a,b)=>b.alpha-a.alpha)){
      const {mesh}=layer,buf=buffers(mesh);
      gl.uniform4fv(loc.tint,[...layer.color,layer.alpha]);gl.depthMask(layer.alpha===1);
      if(mesh.faces.length){
        for(const [tag,name] of [["vertices","position"],["normals","normal"]]){
          gl.bindBuffer(gl.ARRAY_BUFFER,buf[tag]);gl.enableVertexAttribArray(loc[name]);gl.vertexAttribPointer(loc[name],3,gl.FLOAT,false,0,0);
        }
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,buf.faces);gl.drawElements(gl.TRIANGLES,mesh.faces.length,gl.UNSIGNED_INT,0);
      }
      if(mesh.points.length){gl.bindBuffer(gl.ARRAY_BUFFER,buf.points);gl.enableVertexAttribArray(loc.position);
        gl.vertexAttribPointer(loc.position,3,gl.FLOAT,false,0,0);gl.disableVertexAttribArray(loc.normal);gl.vertexAttrib3f(loc.normal,0,0,0);
        gl.drawArrays(gl.POINTS,0,mesh.points.length/3);}
      if(view.transient){for(const item of Object.values(buf))gl.deleteBuffer(item);slots.delete(mesh);}
    }
    gl.depthMask(true);
    const ctx=canvas.getContext("2d");ctx.clearRect(0,0,canvas.width,canvas.height);ctx.drawImage(offscreen,0,0);
    markQuery(ctx,view,projector(canvas,view));
  }
  function draw(canvas,layers,view){
    if(view.plane!=="orbit")return drawSections(canvas,layers,view);
    (gl?drawGL:draw2d)(canvas,layers,view);return null;
  }
  function diagram(canvas,pivots,angle=0){
    const ctx=canvas.getContext("2d"),points=[0,2,3,5].map(i=>pivots[i]);
    const project=projector(canvas,{angle,plane:"XZ",span:1.67,center:[.85,0,.7]});
    ctx.clearRect(0,0,canvas.width,canvas.height);
    const scaled=points.map(project);
    ["#173044","#077064","#d17d35"].forEach((col,i)=>{
      ctx.strokeStyle=col;ctx.lineWidth=6;ctx.lineCap="round";ctx.beginPath();
      ctx.moveTo(scaled[i][0],scaled[i][1]);ctx.lineTo(scaled[i+1][0],scaled[i+1][1]);ctx.stroke();
    });
    for(const [x,y] of scaled){ctx.strokeStyle="#173044";ctx.fillStyle="#fff";ctx.lineWidth=3;ctx.beginPath();ctx.arc(x,y,4.2,0,Math.PI*2);ctx.fill();ctx.stroke();}
  }
  function schematic(pivots) {
    const pieces=[];
    function cylinder(a,b,r,color){
      const direction=unit(sub(b,a)),u=unit(cross(direction,Math.abs(direction[2])>.96?[1,0,0]:[0,0,1])),v=cross(direction,u);
      const vertices=[],faces=[],count=16;
      for(const center of [a,b])for(let i=0;i<count;i++){
        const t=2*Math.PI*i/count;
        vertices.push(...center.map((x,j)=>x+r*(Math.cos(t)*u[j]+Math.sin(t)*v[j])));
      }
      vertices.push(...a,...b);
      for(let i=0;i<count;i++){
        const j=(i+1)%count;
        faces.push(i,j,count+i,count+i,j,count+j,2*count,j,i,2*count+1,count+i,count+j);
      }
      pieces.push({mesh:{vertices:Float32Array.from(vertices),faces:Uint32Array.from(faces),points:new Float32Array(0)},
                   color,alpha:1});
    }
    const path=[0,2,3,5].map(i=>pivots[i]);
    for(let i=1;i<path.length;i++){
      const a=path[i-1],b=path[i],len=Math.hypot(...sub(b,a)),r=Math.min(.055,.25*len);
      cylinder(a,b,r,i===3?[.76,.45,.18]:[.76,.81,.81]);
    }
    for(let i=0;i<3;i++){
      const c=path[i],r=i===0?.115:i===1?.084:.068;
      cylinder(c.map((v,j)=>v-(j===1?r*.55:0)),c.map((v,j)=>v+(j===1?r*.55:0)),r,[.15,.27,.36]);
    }
    cylinder([0,0,-.19],[0,0,-.10],.20,[.15,.26,.32]);
    cylinder([0,0,-.10],[0,0,0],.12,[.07,.53,.47]);
    return pieces;
  }
  function parseGLB(buffer){
    const view=new DataView(buffer);
    if(view.getUint32(0,true)!==0x46546c67||view.getUint32(8,true)!==buffer.byteLength)throw new Error("Invalid GLB");
    const n=view.getUint32(12,true),body=JSON.parse(new TextDecoder().decode(buffer.slice(20,20+n))),start=28+n;
    function accessor(i){
      const a=body.accessors[i],b=body.bufferViews[a.bufferView],offset=start+(b.byteOffset||0)+(a.byteOffset||0);
      const Type={5123:Uint16Array,5125:Uint32Array,5126:Float32Array}[a.componentType];
      return new Type(buffer,offset,a.count*(a.type==="VEC3"?3:1));
    }
    return {body,accessor};
  }
  function articulated(model,angles){
    const {body,accessor}=model,parts=[],pivots=[];
    const root=body.scenes[body.scene].nodes[0];
    function visit(i,base,frame){
      const node=body.nodes[i],shift=mat(frame,node.translation||[0,0,0]);
      const p=base.map((v,k)=>v+shift[k]);
      const joint=/^J([1-6])$/.exec(node.name);
      const local=joint?rotation(node.extras.axis,angles[Number(joint[1])-1]):i===root?eye():quaternion(node.rotation||[0,0,0,1]);
      const orientation=mul(frame,local);
      if(joint)pivots[Number(joint[1])-1]=p;
      for(const primitive of body.meshes[node.mesh]?.primitives||[]){
        const positions=accessor(primitive.attributes.POSITION), vertices=new Float32Array(positions.length);
        for(let k=0;k<positions.length;k+=3)vertices.set(mat(orientation,position(positions,k)).map((v,j)=>v+p[j]),k);
        const color=body.materials[primitive.material].pbrMetallicRoughness.baseColorFactor.slice(0,3).map(v=>Math.pow(v,1/2.2));
        parts.push({mesh:{vertices,faces:Uint32Array.from(accessor(primitive.indices)),points:new Float32Array(0)},color,alpha:1});
      }
      for(const child of node.children||[])visit(child,p,orientation);
    }
    visit(root,[0,0,0],eye());
    return {parts,pivots};
  }
  return {fk,articulated,schematic,parseGLB,draw,diagram,projector,cut,mode:gl?"webgl":"canvas"};
})();
