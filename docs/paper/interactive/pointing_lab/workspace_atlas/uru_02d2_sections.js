/* Review only: cut the serialized triangles on the selected physical axes. */
"use strict";
const Uru02D2Sections = (() => {
  const sub=(a,b)=>a.map((v,i)=>v-b[i]), mul=(a,s)=>a.map(v=>v*s);
  const dot=(a,b)=>a.reduce((sum,v,i)=>sum+v*b[i],0);
  const cross=([a,b,c],[d,e,f])=>[b*f-c*e,c*d-a*f,a*e-b*d];
  const norm=v=>Math.hypot(...v);
  const colors={ideal:"#9cacb8",reach:"#137c70",loss:"#a54535",open:"#9b6816",
    outside:"#8a9aa6",full:"#8648a4",contact:"#4652a2"};
  function readObj(text) {
    const vertices=[],faces=[];
    for(const line of text.split(/\r?\n/)){
      const [kind,...parts]=line.trim().split(/\s+/);
      if(kind==="v"){
        const point=parts.map(Number);
        if(point.length!==3||!point.every(Number.isFinite))throw Error("Nonfinite OBJ vertex");
        vertices.push(point);
      } else if(kind==="f"){
        const face=parts.map(s=>Number(s.split("/")[0])-1);
        if(face.length!==3||!face.every(v=>Number.isInteger(v)&&v>=0))throw Error("Invalid OBJ face");
        faces.push(face);
      }
    }
    if(!vertices.length||!faces.length||faces.some(face=>face.some(v=>v>=vertices.length)))
      throw Error("OBJ must be a nonempty indexed triangle mesh");
    const triangles=faces.map(face=>face.map(index=>vertices[index]));
    const edges=new Map();
    let usable=true;
    for(const [i,face] of faces.entries()){
      const [a,b,c]=triangles[i];
      if(vectorsEqual(a,b)||vectorsEqual(b,c)||vectorsEqual(a,c)||norm(cross(sub(b,a),sub(c,a)))===0)usable=false;
      for(let j=0;j<3;j++){
        const from=face[j],to=face[(j+1)%3], key=from<to?`${from}/${to}`:`${to}/${from}`;
        const edge=edges.get(key)||[0,0];
        edge[0]++;edge[1]+=from<to?1:-1;edges.set(key,edge);
      }
    }
    if([...edges.values()].some(([count,signed])=>count!==2||signed!==0))usable=false;
    const scale=vertices.reduce((max,v)=>Math.max(max,norm(v)),Number.MIN_VALUE);
    return {triangles,usable,scale};
  }
  const vectorsEqual=(a,b)=>a.every((v,i)=>v===b[i]);
  function membership(mesh,point){
    if(!mesh.usable)return "AMBIGUOUS";
    const rays=[[.173,.259,1],[-.346,-.277,1],[.4,-.32,1]],votes=[0,0,0];
    let angle=0;
    for(const triangle of mesh.triangles){
      const [a,b,c]=triangle.map(p=>mul(sub(p,point),1/mesh.scale));
      const ab=sub(b,a),ac=sub(c,a),q=cross(mul(a,-1),ab);
      for(const [i,ray] of rays.entries()){
        const h=cross(ray,ac),det=dot(ab,h);
        if(Math.abs(det)<1e-16)continue;
        const u=dot(mul(a,-1),h)/det,v=dot(ray,q)/det,t=dot(ac,q)/det;
        const margin=Math.min(u,v,1-u-v,t);
        if(margin<-2e-10)continue;
        if(margin<=2e-10)return "AMBIGUOUS";
        votes[i]^=1;
      }
      const ra=norm(a),rb=norm(b),rc=norm(c);
      angle+=Math.atan2(dot(a,cross(b,c)), ra*rb*rc+dot(a,b)*rc+dot(b,c)*ra+dot(c,a)*rb);
    }
    return votes.every(v=>v===votes[0])&&Math.abs(Math.abs(angle)/(2*Math.PI)-votes[0])<1e-7
      ? votes[0]?"IN":"OUT" : "AMBIGUOUS";
  }
  function section(mesh,plane){
    const normal=cross(plane.u,plane.v),segments=[];
    for(const triangle of mesh.triangles){
      const vertices=triangle.map(p=>sub(p,plane.origin));
      const distances=vertices.map(p=>dot(normal,p));
      if(distances.every(v=>v>0)||distances.every(v=>v<0)||distances.every(v=>!v))continue;
      const hits=[];
      for(let i=0;i<3;i++){
        const j=(i+1)%3,a=distances[i],b=distances[j];
        if(a===0)hits.push(vertices[i]);
        if((a<0&&b>0)||(a>0&&b<0))hits.push(sub(vertices[i],mul(sub(vertices[i],vertices[j]),a/(a-b))));
      }
      if(hits.length===2&&!vectorsEqual(...hits))segments.push(hits.map(p=>[dot(p,plane.u),dot(p,plane.v)]));
    }
    return segments;
  }
  function trace(mesh,line){
    if(!mesh.usable||!line)return [];
    const origin=line[0],end=line.at(-1),delta=sub(end,origin),size=norm(delta);
    if(!size)return [];
    const direction=mul(delta,1/size),eps=2e-10,hits=[];
    for(const triangle of mesh.triangles){
      const [a,b,c]=triangle.map(p=>mul(sub(p,origin),1/mesh.scale));
      const ab=sub(b,a),ac=sub(c,a),h=cross(direction,ac),det=dot(ab,h);
      if(Math.abs(det)<1e-16)continue;
      const q=cross(mul(a,-1),ab),u=dot(mul(a,-1),h)/det,v=dot(direction,q)/det,t=dot(ac,q)/det;
      const margin=Math.min(u,v,1-u-v);
      if(margin>=-eps&&t>=-eps&&t<=size/mesh.scale+eps)
        hits.push({distance:t*mesh.scale,sense:margin<=eps||t<=eps||t>=size/mesh.scale-eps?
          "AMBIGUOUS":det>0?"OUT→IN":"IN→OUT"});
    }
    const sorted=hits.sort((a,b)=>a.distance-b.distance),distinct=[];
    for(const event of sorted){
      if(distinct.length&&Math.abs(event.distance-distinct.at(-1).distance)<eps*mesh.scale)
        distinct.at(-1).sense="AMBIGUOUS";
      else distinct.push(event);
    }
    return distinct;
  }
  function project(point,plane){const p=sub(point,plane.origin);return [dot(p,plane.u),dot(p,plane.v)];}
  function viewport(cut,canvas,zoom){
    const positions=cut.points.map(p=>project(p.request.target,cut.plane));
    const scale=Math.min(canvas.width,canvas.height);
    const total=cut.lengths.reduce((sum,length)=>sum+length,0);
    const center=positions[zoom?Math.floor(positions.length/2):0].map((v,i)=>zoom?v:-dot(cut.plane.origin,[cut.plane.u,cut.plane.v][i]));
    const extent = zoom ? cut.id==="09-gap"?.2:cut.id==="10-pocket"?.32:total*1.12 : total*1.12;
    const pixel=scale/(2*extent);
    return {pixel,center,to:([u,v])=>[canvas.width/2+(u-center[0])*pixel,canvas.height/2-(v-center[1])*pixel]};
  }
  function draw(canvas,cut,{zoom,show,trial,active,segments,probes,unavailable}){
    const g=canvas.getContext("2d"),view=viewport(cut,canvas,zoom),{width,height}=canvas;
    const {origin,u,v}=cut.plane,dist=Math.abs(dot(origin,cross(u,v)));
    const circleCenter=view.to([-dot(origin,u),-dot(origin,v)]);
    function bands(data,kind){
      if(!data)return;
      for(const [lower,upper] of data){
        if(upper<dist)continue;
        const hi=Math.sqrt(Math.max(0,(upper-dist)*(upper+dist)))*view.pixel;
        const lo=Math.sqrt(Math.max(0,(lower-dist)*(lower+dist)))*view.pixel;
        if(lower===upper&&!show.contacts)continue;
        g.beginPath();g.arc(...circleCenter,hi||2,0,2*Math.PI);
        if (lo>0&&lo<hi){g.moveTo(circleCenter[0]+lo,circleCenter[1]);g.arc(...circleCenter,lo,0,2*Math.PI);}
        if(lower!==upper){g.save();g.globalAlpha=.16;g.fillStyle=colors[kind];g.fill("evenodd");g.restore();}
        g.strokeStyle=lower===upper?colors.contact:colors[kind];g.lineWidth=1.2;g.stroke();
      }
    }
    g.clearRect(0,0,width,height);g.fillStyle="#f8fbfc";g.fillRect(0,0,width,height);
    if(show.ideal)bands(cut.reference_bands.reach,"ideal");
    if(show.limited&&cut.analytical_bands)bands(cut.analytical_bands.reach,"reach");
    if(show.full)bands(trial?cut.analytical_bands?.full:cut.reference_bands.full,"full");
    if(show.contacts&&!show.full)bands((cut.contacts||[]).map(r=>[r,r]),"contact");
    if(show.limited&&segments?.length){
      g.beginPath();
      for(const [a,b] of segments){g.moveTo(...view.to(a));g.lineTo(...view.to(b));}
      g.strokeStyle=colors.reach;g.lineWidth=2;g.stroke();
    }
    const measure=zoom&&cut.id==="09-gap"?.05:zoom&&cut.id==="10-pocket"?.1: .5;
    const axis=(delta,center)=>Math.floor((center-delta/view.pixel)/measure)*measure;
    const [cx,cy]=view.center;
    g.font="11px system-ui";
    for(let a=axis(width/2,cx);a<=cx+width/(2*view.pixel);a+=measure){
      const [x]=view.to([a,0]);g.beginPath();g.moveTo(x,0);g.lineTo(x,height);
      g.strokeStyle="#d8e4eb";g.lineWidth=.8;g.stroke();g.fillStyle="#486174";g.fillText(Number(a.toFixed(2)),x+3,height-8);
    }
    for(let a=axis(height/2,cy);a<=cy+height/(2*view.pixel);a+=measure){
      const [,y]=view.to([0,a]);g.beginPath();g.moveTo(0,y);g.lineTo(width,y);
      g.strokeStyle="#d8e4eb";g.lineWidth=.8;g.stroke();g.fillStyle="#486174";g.fillText(Number(a.toFixed(2)),4,y-3);
    }
    if(cut.plane.cursorLine){
      const path=cut.plane.cursorLine.map(p=>view.to(project(p,cut.plane)));
      g.beginPath();g.moveTo(...path[0]);for(const p of path.slice(1))g.lineTo(...p);
      g.strokeStyle="#527486";g.setLineDash([4,4]);g.stroke();g.setLineDash([]);
    }
    for(const [i,p] of cut.points.entries()){
      const row=probes[i]||{}, status=trial&&cut.kind==="candidate"?row.partition||"UNAVAILABLE":p.decision.position;
      const kind=p.decision.position==="NO"&&p.ideal==="YES"&&!trial ? "loss" :
        ["YES","IN"].includes(status)?"reach":["NO","OUT"].includes(status)?"outside":"open";
      if(!show[kind]&&kind!=="outside"&&!(kind==="reach"&&show.limited))continue;
      const center=view.to(project(p.request.target,cut.plane));
      g.beginPath();g.arc(...center,i===active?8:5,0,2*Math.PI);g.fillStyle=colors[kind];g.fill();
      g.strokeStyle=i===active?"#172f42":"white";g.lineWidth=i===active?2:1.2;g.stroke();
      if(cut.kind==="candidate"){
        g.font="600 12px system-ui";g.fillStyle="#21394a";
        g.fillText(trial?status:p.label,center[0]+11,center[1]-6);
      }
    }
    g.font="600 12px system-ui";g.fillStyle="#21394a";
    g.fillText(cut.plane.axes[1]+" ↑",12,18);
    const axisLabel=cut.plane.axes[0]+" →";
    g.fillText(axisLabel,width-g.measureText(axisLabel).width-10,height-24);
    if(trial&&unavailable){g.fillText("No selected OBJ contour",12,38);}
  }
  return {readObj,membership,section,trace,draw,project,viewport};
})();
