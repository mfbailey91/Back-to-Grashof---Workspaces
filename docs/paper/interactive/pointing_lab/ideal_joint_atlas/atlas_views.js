/* All plot shading is a local display of the separate reviewed evidence records. */
"use strict";
const IdealAtlasViews=(()=>{
  const M=IdealMath,{tau,pi}=M;
  const color={ink:"#233d43",muted:"#5b706e",teal:"#177a68",light:"#d6eae2",orange:"#b46533",
    plum:"#76518b",gray:"#91a09a",blue:"#4f7191",red:"#a34d3b",grid:"#dce9e3"};
  const axis=[[1,0,0],[0,1,0],[0,0,1]];
  const font="600 13px system-ui";
  const deg=t=>Math.round(t*180/pi);
  const short=x=>Number(x.toPrecision(5)).toString();
  function line(g,p,q,tone,width=1,dash=[]){
    g.beginPath();g.moveTo(...p);g.lineTo(...q);g.strokeStyle=tone;g.lineWidth=width;
    g.setLineDash(dash);g.stroke();g.setLineDash([]);
  }
  function mark(g,p,tone,r,edge="#fff"){
    g.beginPath();g.arc(...p,r,0,tau);g.fillStyle=tone;g.fill();g.lineWidth=1.3;g.strokeStyle=edge;g.stroke();
  }
  function text(g,content,x,y,tone=color.ink,align="left"){
    g.font=font;g.fillStyle=tone;g.textAlign=align;g.fillText(content,x,y);g.textAlign="left";
  }
  function path(g,pts,tone,stroke="",width=1){
    if(!pts.length)return;
    g.beginPath();g.moveTo(...pts[0]);for(const p of pts.slice(1))g.lineTo(...p);
    if(tone){g.closePath();g.fillStyle=tone;g.fill();}
    if(stroke){g.strokeStyle=stroke;g.lineWidth=width;g.stroke();}
  }
  function dial(canvas,image,current,request){
    const g=canvas.getContext("2d"),c=canvas.width/2,r=c*.65;
    g.clearRect(0,0,canvas.width,canvas.height);
    const tile=(t,d=r)=>[c+d*Math.sin(t),c-d*Math.cos(t)];
    for(const a of [0,pi/2,pi,3*pi/2])line(g,tile(a,r-4),tile(a,r+8),color.gray);
    g.beginPath();g.arc(c,c,r,0,tau);g.strokeStyle="#d8e5e1";g.lineWidth=7;g.stroke();
    for(const [lo,hi] of image.arcs){
      if(lo===hi){mark(g,tile(lo),color.plum,5);continue;}
      g.beginPath();g.arc(c,c,r,lo-pi/2,hi-pi/2);g.lineWidth=7;
      g.strokeStyle=color.teal;g.stroke();
      if(image.kind!=="FULL"){
        for(const edge of [lo,hi])if(edge!==0&&edge!==tau)mark(g,tile(edge),color.teal,3.5);
      }
    }
    if(Number.isFinite(current))mark(g,tile(current),color.orange,5.5);
    if(Number.isFinite(request)&&(!Number.isFinite(current)||M.angleError(request,current)>1e-9)){
      g.beginPath();g.arc(...tile(request),7,0,tau);g.strokeStyle=color.red;g.lineWidth=1.6;g.stroke();
    }
    text(g,"0°",c,13,color.muted,"center");
  }
  function orbitProject(width,height,camera,extent,center=[0,0,0]){
    const view=WorkspaceMeshView.projection(width,height,camera,extent);
    return {...view,project:p=>view.project(M.sub(p,center))};
  }
  function vector(g,project,origin,d,tone,label){
    const end=M.add(origin,d),a=project(origin),b=project(end);
    line(g,a,b,tone,2.5);
    const angle=Math.atan2(b[1]-a[1],b[0]-a[0]);
    const arrow=t=>[b[0]-8*Math.cos(angle+t),b[1]-8*Math.sin(angle+t)];
    path(g,[b,arrow(.5),arrow(-.5)],tone);
    if(label)text(g,label,b[0]+6,b[1]-5,tone);
  }
  function robot(canvas,q,pose,camera,{axes,sphere,toolFrame,retained}){
    const g=canvas.getContext("2d"),{width,height}=canvas;
    const center=M.mul(q.target,.32),base=Math.max(q.scale,...q.target.map(Math.abs));
    const orientation=WorkspaceMeshView.projection(width,height,camera,base);
    const extent=Math.max(base*.62,Math.abs(M.dot(orientation.up,q.target))*.81);
    const {project,toward}=orbitProject(width,height,camera,extent,center);
    g.clearRect(0,0,width,height);
    const step=q.scale/5,space=q.scale*.9;
    for(let i=-5;i<=5;i++){
      const v=i*step;
      line(g,project([-space,v,0]),project([space,v,0]),color.grid,.75);
      line(g,project([v,-space,0]),project([v,space,0]),color.grid,.75);
    }
    if(sphere&&q.c){
      const base=project(q.target),edge=project(M.add(q.target,M.mul(axis[2],q.c*q.scale)));
      const radius=M.norm(M.sub(edge,base))/Math.max(.01,Math.cos(camera.elevation));
      g.beginPath();g.arc(...base,radius,0,tau);g.fillStyle="rgba(29,136,112,.12)";g.fill();
      for(let i=0;i<3;i++){
        const points=Array.from({length:73},(_,k)=>{
          const t=k*tau/72;
          return project(M.add(q.target,axis[i].map((_,j)=>j===i?0:q.c*q.scale*(j===(i+1)%3?Math.cos(t):Math.sin(t)))));
        });
        path(g,points,"","rgba(36,107,101,.43)",.8);
      }
    }
    if(pose){
      line(g,project([0,0,0]),project(q.target),color.orange,1.4,[5,5]);
      if(retained)g.globalAlpha=.55;
      const view=PointingRobot.draw(g,project,toward,q.lengths,{valid:true,jointAngles:pose.angles},
        {showAxes:axes,showLabels:axes,showTool:false,viewport:[width,height]});
      const target=view.P,frame=view.joints[4].basis;
      if(toolFrame)for(const [i,label] of ["tool +X","+Y","+Z"].entries()){
        vector(g,project,target,M.mul(frame[i],q.scale*.14),[color.teal,color.plum,color.blue][i],label);
      }else vector(g,project,target,M.mul(view.d,q.scale*.15),color.teal,"+X");
      g.globalAlpha=1;
      const jointLabels=["O","E","W"];
      for(const [i,p] of [[0,0,0],view.E,view.W].entries()){
        const [x,y]=project(p);mark(g,[x,y],color.ink,3);
        if(!axes)text(g,jointLabels[i],x+6,y-8);
      }
    }else text(g,"No verified assembly for this pin",width/2,height*.64,color.muted,"center");
    const pin=project(q.target);mark(g,pin,color.orange,5.8);
    text(g,"Pinned P",pin[0]+8,pin[1]+15,color.orange);
    for(const [i,label] of ["x","y","z"].entries()){
      const d=M.sub(project(M.mul(axis[i],q.scale*.13)),project([0,0,0])),o=[35,height-28],p=M.add(o,d);
      line(g,o,p,[color.orange,color.teal,color.blue][i],1.5);text(g,label,p[0]+4,p[1]);
    }
    if(retained)text(g,"Last verified pose",13,23,color.orange);
  }
  const bounds=canvas=>({left:52,top:28,width:canvas.width-79,height:canvas.height-80});
  function plotCoords(box,x,y){return [box.left+x/tau*box.width,box.top+(1-y/tau)*box.height];}
  function plotGrid(g,box,xLabel,yLabel){
    const {left,top,width,height}=box;
    for(let i=0;i<5;i++){
      const t=i*tau/4,[x,y]=plotCoords(box,t,t);
      line(g,[x,top],[x,top+height],color.grid);line(g,[left,y],[left+width,y],color.grid);
      text(g,`${deg(t)}°`,x,top+height+20,color.muted,"center");text(g,`${deg(t)}°`,left-7,y+5,color.muted,"right");
    }
    for(const x of [left,left+width])line(g,[x,top],[x,top+height],color.plum,1,[4,4]);
    for(const y of [top,top+height])line(g,[left,y],[left+width,y],color.plum,1,[4,4]);
    text(g,xLabel,left+width/2,top+height+39,color.ink,"center");text(g,yLabel,left,17);
  }
  const pathAngles=pathData=>pathData?.samples?.map(record=>record.angles)||[];
  function yawChart(canvas,q,pose,record,{overlay,alternative}){
    const g=canvas.getContext("2d"),{width,height}=canvas,box=bounds(canvas);
    g.clearRect(0,0,width,height);
    plotGrid(g,box,"Shoulder yaw q₁","Elbow q₃");
    const steps=160,dx=box.width/steps;
    for(let i=0;i<=steps;i++){
      const yaw=tau*i/steps,arcs=M.elbow(q,M.proximal(q,Math.abs(q.r*Math.sin(q.theta-yaw))));
      const [x]=plotCoords(box,yaw,0);
      for(const [lo,hi] of arcs){
        const [,y0]=plotCoords(box,yaw,lo),[,y1]=plotCoords(box,yaw,hi);
        g.fillStyle="rgba(29,132,109,.22)";
        g.fillRect(Math.min(x,box.left+box.width-1),y1,dx+1,Math.max(1,y0-y1));
      }
    }
    if(overlay){
      let previous=null;
      for(const angles of pathAngles(record.path)){
        const t=[M.wrap(angles[0]),M.wrap(angles[2])];
        if(previous&&t.every((v,i)=>Math.abs(v-previous[i])<pi))
          line(g,plotCoords(box,...previous),plotCoords(box,...t),color.orange,2.1);
        previous=t;
      }
    }
    if(alternative)for(const row of alternative){
      const [yaw,,elbow]=row.angles;
      mark(g,plotCoords(box,M.wrap(yaw),M.wrap(elbow)),color.plum,2.2);
    }
    if(pose){
      const [yaw,,bend]=pose.angles,axes=[M.wrap(yaw),M.wrap(bend)].map(t=>t<1e-10?[0,tau]:[t]);
      for(const x of axes[0])for(const y of axes[1])mark(g,plotCoords(box,x,y),color.orange,5.4);
    }
    return ({x,y})=>[tau*(x-box.left)/box.width,tau*(1-(y-box.top)/box.height)];
  }
  function wristChart(canvas,q,pose,record,{overlay,joint,angle}){
    const g=canvas.getContext("2d"),{width,height}=canvas;
    const {a,b,c,r,rho}=q,mid=[width/2,height/2],extent=Math.max(1.2*c,.1),scale=Math.min(width,height)*.405/extent;
    const to=([x,y])=>[mid[0]+x*scale,mid[1]-y*scale];
    const B=(rho*rho+a*a-b*b-c*c)/2;
    g.clearRect(0,0,width,height);
    for(let k=-4;k<=4;k++){
      const t=k*extent/4;
      line(g,to([-extent,t]),to([extent,t]),color.grid);
      line(g,to([t,-extent]),to([t,extent]),color.grid);
    }
    line(g,to([-extent,0]),to([extent,0]),color.gray);line(g,to([0,-extent]),to([0,extent]),color.gray);
    if(c>0){
      g.save();g.beginPath();g.arc(...mid,c*scale,0,tau);g.clip();
      const p=to([-c,r]);g.fillStyle="rgba(118,81,139,.08)";g.fillRect(...p,2*c*scale,2*r*scale);
      g.beginPath();
      const C=to([B/b,0]);
      if(rho>0)g.ellipse(...C,a*rho/b*scale,rho*scale,0,0,tau);
      else g.arc(...C,1,0,tau);
      g.strokeStyle=color.plum;g.lineWidth=1.6;g.stroke();g.restore();
      g.beginPath();g.arc(...mid,c*scale,0,tau);g.strokeStyle=color.gray;g.lineWidth=1.4;g.stroke();
      for(const y of r===0?[0]:[-r,r]){
        if(Math.abs(y)>c)continue;
        const x=Math.sqrt(Math.max(0,c*c-y*y));
        line(g,to([-x,y]),to([x,y]),color.blue,1,[4,4]);
      }
      const lo=Math.max(-c,(B-a*rho)/b),hi=Math.min(c,(B+a*rho)/b),upper=[],lower=[];
      for(let i=0;i<=260&&lo<=hi;i++){
        const x=lo+(hi-lo)*i/260;
        const y=Math.sqrt(Math.max(0,Math.min(c*c-x*x,r*r,rho*rho-((b*x-B)/a)**2)));
        upper.push(to([x,y]));lower.push(to([x,-y]));
      }
      if(upper.length===1)mark(g,upper[0],color.teal,4);
      if(upper.length)path(g,[...upper,...lower.reverse(),upper[0]],"rgba(32,145,110,.34)",color.teal,1.85);
      if(joint===4&&Number.isFinite(angle)){
        const d=[c*Math.cos(angle),c*Math.sin(angle)];line(g,to(M.mul(d,-1)),to(d),color.orange,2,[5,3]);
      }
      if(joint===5&&Number.isFinite(angle)){
        const s=c*Math.abs(Math.cos(angle))*scale;
        if(s<1e-8)mark(g,mid,color.orange,4);
        else{g.beginPath();g.arc(...mid,s,0,tau);g.strokeStyle=color.orange;g.lineWidth=2;g.setLineDash([5,3]);g.stroke();g.setLineDash([]);}
      }
      if(overlay&&record.path){
        const points=pathAngles(record.path).map(t=>to(M.wristXY(q,t[3],t[4])));
        path(g,points,"",color.orange,2);
      }
      if(pose)mark(g,to(M.wristXY(q,pose.angles[3],pose.angles[4])),color.orange,5.5);
    }else mark(g,mid,color.teal,5);
    text(g,"Y",mid[0]+8,24);text(g,"X",width-24,mid[1]-8);
    text(g,`Shared physical scale · c = ${short(c*q.scale)}`,12,height-13,color.muted);
    return ({x,y})=>[(x-mid[0])/scale,(mid[1]-y)/scale];
  }
  const axes3=[...axis,...axis.map(v=>M.mul(v,-1))];
  const faces=[];
  for(const sx of [-1,1])for(const sy of [-1,1])for(const sz of [-1,1])faces.push([[sx,0,0],[0,sy,0],[0,0,sz]]);
  const uv=(lengths,rho)=>{
    const [a,b,c]=lengths,T=a+b+c+rho;
    return [(a+b-c-rho)/T,(a-b+c-rho)/T,(a-b-c+rho)/T];
  };
  const statusColor={YES:color.teal,FULL:color.teal,PARTIAL:color.orange,ARCS:color.orange,
    FINITE:color.plum,NO:color.red,UNKNOWN:color.plum,NOT_APPLICABLE:color.gray,EMPTY:color.gray};
  function designSamples(w,elevation,observable){
    const points=[],n=16,r=Math.max(0,1-Math.abs(w));
    for(let ix=-n;ix<=n;ix++)for(let iy=-n;iy<=n;iy++){
      if(Math.abs(ix)+Math.abs(iy)>n)continue;
      const u=r*ix/n,v=r*iy/n;
      const L=[(1+u+v+w)/4,(1+u-v-w)/4,(1-u+v-w)/4],rho=(1-u-v+w)/4;
      if(L[0]<=0||L[1]<=0||L[2]<0||rho<0)continue;
      const p=[rho*Math.cos(elevation),0,rho*Math.sin(elevation)];
      const a=M.analyze(L,p),kind=observable==="tool"?a.tool:a.images[+observable-1].kind;
      points.push({coordinates:[u,v,w],kind});
    }
    return points;
  }
  let designCache={};
  function parameter(canvas,q,record,{observable,property,records,design}){
    const g=canvas.getContext("2d"),{width,height}=canvas;
    const camera={azimuth:-.92,elevation:.47,zoom:1};
    const {project,toward}=orbitProject(width,height,camera,1.13);
    const xyz=uv(q.lengths,q.rho*q.scale),elevation=Math.atan2(q.p[2],q.r);
    g.clearRect(0,0,width,height);
    const depth=p=>M.dot(toward,p);
    for(const face of [...faces].sort((a,b)=>a.reduce((s,v)=>s+depth(v),0)-b.reduce((s,v)=>s+depth(v),0))){
      const points=face.map(project);path(g,[...points,points[0]],"rgba(129,176,165,.10)","#bdcfc9",.9);
    }
    if(observable==="tool"||observable==="3"){
      const planes=[[0,"#8cb6ab"],[1,"#b8a7c6"],[2,"#d5ba9a"]];
      for(const [axis,color] of planes){
        const p=Array.from({length:4},(_,i)=>{
          const v=[0,0,0];v[(axis+(i%2)+1)%3]=i<2?1:-1;return project(v);
        });
        path(g,[...p,p[0]],"",color,1.25);
      }
    }
    if(property==="image"){
      const key=JSON.stringify([xyz[2],elevation,observable]);
      if(designCache.key!==key){
        designCache={key,points:designSamples(xyz[2],elevation,observable)};
      }
      const supplied=design?.sections?.find(section=>Math.abs(section.elevation-elevation*180/pi)<1e-8);
      const index=observable==="tool"?0:+observable;
      const data=supplied?.points?.map(row=>({coordinates:row.uvw,kind:row.labels[index]}))||designCache.points;
      for(const row of data){
        if(row.coordinates?.length!==3)continue;
        mark(g,project(row.coordinates),statusColor[row.kind]||color.gray,row.kind==="EMPTY"?1.7:2.15,"rgba(255,255,255,.25)");
      }
    }else if(observable!=="tool"){
      for(const point of records){
        const length=point.lengths,rho=M.norm(point.target),state=point.images[+observable-1]?.motion?.[property];
        if(!["YES","NO","UNKNOWN"].includes(state))continue;
        if(Math.abs(Math.atan2(point.target[2],Math.hypot(...point.target.slice(0,2)))-elevation)>1e-10)continue;
        mark(g,project(uv(length,rho)),state==="UNKNOWN"?"#fff":statusColor[state],3.6,statusColor[state]);
      }
    }
    const max=Math.max(1.1*q.scale,q.rho*q.scale);
    const ray=Array.from({length:67},(_,i)=>project(uv(q.lengths,max*i/66)));
    path(g,ray,"",color.orange,2.15);
    mark(g,project(xyz),color.orange,6);
    for(const [i,name] of ["u","v","w"].entries()){
      const [x,y]=project(axes3[i]);text(g,name,x+4,y-6);
    }
    text(g,property==="image"?"Elevation slice · sampled display":"Motion evidence at recorded points",12,22,color.muted);
    text(g,`u ${short(xyz[0])}    v ${short(xyz[1])}    w ${short(xyz[2])}`,12,height-14,color.muted);
    return xyz;
  }
  return {dial,robot,yawChart,wristChart,parameter,statusColor};
})();
