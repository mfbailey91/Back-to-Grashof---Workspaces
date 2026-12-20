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
  function robot(canvas,q,pose,camera,{axes,sphere,toolFrame,retained,mechanism,endpoints}){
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
    if(endpoints){
      const sets=[[endpoints.start,color.plum,[5,4],"Start"],[endpoints.end,color.blue,[3,2],"Finish"]];
      for(const [index,[set,tone,dash,label]] of sets.entries()){
        if(!set?.points?.length)continue;
        const points=set.points.map(project);
        for(let i=1;i<points.length;i++)line(g,points[i-1],points[i],tone,3,dash);
        const x=width-145+index*70;
        line(g,[x,19],[x+20,19],tone,3,dash);
        text(g,label,x+26,23,tone);
      }
      if(endpoints.start&&endpoints.end)text(g,"Both recorded endpoints share the pin",12,23,color.muted);
    }
    if(pose){
      if(mechanism?.plane){
        const yaw=pose.angles[0],extent=q.scale*.54;
        const direction=[Math.cos(yaw),Math.sin(yaw),0];
        const points=[[-1,-.65],[1,-.65],[1,.9],[-1,.9]].map(([u,v])=>
          project([u*extent*direction[0],u*extent*direction[1],v*extent]));
        path(g,[...points,points[0]],"rgba(31,122,105,.11)","rgba(31,122,105,.37)",1.1);
      }
      line(g,project([0,0,0]),project(q.target),color.orange,1.4,[5,5]);
      if(retained)g.globalAlpha=.55;
      const view=PointingRobot.draw(g,project,toward,q.lengths,{valid:true,jointAngles:pose.angles},
        {showAxes:axes,showLabels:axes,showTool:false,viewport:[width,height]});
      if(mechanism?.diagonal)line(g,project([0,0,0]),project(view.W),color.plum,2,[4,4]);
      if(mechanism?.axial){
        const direction=view.joints[1].axis,axisReach=q.scale*.7;
        const endpoints=[project(M.mul(direction,-axisReach)),project(M.mul(direction,axisReach))];
        line(g,...endpoints,color.plum,2,[5,4]);
        text(g,"Pitch axis",endpoints[1][0]+4,endpoints[1][1]-7,color.plum);
      }
      if(Number.isInteger(mechanism?.freeJoint)){
        const j=view.joints[mechanism.freeJoint-1];
        if(j)mark(g,project(j.anchor),color.plum,8);
      }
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
  function chartMark(g,point,status,active=false){
    const tone=statusColor[status]||color.plum,x=point[0],y=point[1],r=active?5.5:2.75;
    if(["OPEN","UNKNOWN"].includes(status)){mark(g,point,"#fff",r,tone);return;}
    if(["EMPTY","NA","NOT_APPLICABLE"].includes(status)){
      line(g,[x-r,y-r],[x+r,y+r],color.gray,1.2);line(g,[x+r,y-r],[x-r,y+r],color.gray,1.2);return;
    }
    if(status==="FINITE")path(g,[[x-r,y],[x,y-r],[x+r,y],[x,y+r]],tone);
    else if(["PARTIAL","ARCS"].includes(status))path(g,[[x,y-r],[x+r,y+r],[x-r,y+r]],tone);
    else if(status==="NO"){g.fillStyle=tone;g.fillRect(x-r,y-r,2*r,2*r);}
    else mark(g,point,tone,r,"rgba(255,255,255,.45)");
  }
  function pitchChart(canvas,q,pose,record,{overlay,compact=false}){
    const g=canvas.getContext("2d"),{width,height}=canvas,box=bounds(canvas);
    g.clearRect(0,0,width,height);plotGrid(g,box,"Shoulder yaw q₁","Shoulder pitch q₂");
    const K=(q.rho*q.rho+q.a*q.a-q.b*q.b-q.c*q.c)/2;
    const n=compact?80:142,dx=box.width/n,dy=box.height/n;
    const forbidden=[];
    const data=record.connectivity||record.pitch_connectivity||{};
    for(let i=0;i<n;i++){
      const yaw=tau*(i+.5)/n,t=q.theta-yaw,H=q.r*Math.cos(t),J=q.r*Math.sin(t);
      if(Math.abs(J)>q.c+1e-14){forbidden.push(null);continue;}
      const ell=Math.sqrt(Math.max(0,(q.c-J)*(q.c+J))),ground=Math.atan2(-q.p[2],H);
      for(let j=0;j<n;j++){
        const s=tau*(j+.5)/n;
        const lhs=Math.abs(K+q.a*(q.p[2]*Math.sin(s)-H*Math.cos(s)));
        if(lhs<=q.b*ell){
          const [x,y]=plotCoords(box,yaw,s),side=Math.sin(s-ground)>=0;
          g.fillStyle=side?"rgba(29,132,109,.23)":"rgba(118,81,139,.23)";
          g.fillRect(x-dx/2,y-dy/2,dx+1,dy+1);
        }
      }
      const sign=K<0?-1:1;
      forbidden.push(record.pitch_turn?.status==="NO"&&Math.hypot(H,q.p[2])?
        [yaw,M.wrap(Math.atan2(sign*q.p[2],-sign*H))]:null);
    }
    for(const [i,c] of forbidden.entries()){
      const prev=forbidden[i-1];
      if(prev&&c&&Math.abs(c[1]-prev[1])<pi)line(g,plotCoords(box,...prev),plotCoords(box,...c),color.orange,1.35,[4,2]);
    }
    const angles=overlay?pathAngles(record.path):[];
    if(angles.length){
      let previous=null;
      for(const sample of angles){
        const t=[M.wrap(sample[0]),M.wrap(sample[1])];
        if(previous&&t.every((v,i)=>Math.abs(v-previous[i])<pi))
          line(g,plotCoords(box,...previous),plotCoords(box,...t),color.ink,compact?1.65:2.15);
        previous=t;
      }
      for(const [sample,tone] of [[angles[0],color.plum],[angles.at(-1),color.orange]]){
        mark(g,plotCoords(box,M.wrap(sample[0]),M.wrap(sample[1])),tone,compact?3.5:5);
      }
    }
    for(const event of record.path?.events||[]){
      if(compact||event.kind?.includes("dwell"))continue;
      const sample=record.path?.samples?.[event.sample_indices?.[0]];
      if(!sample)continue;
      const [yaw,pitch]=sample.angles;
      const [x,y]=plotCoords(box,M.wrap(yaw),M.wrap(pitch));
      path(g,[[x,y-4],[x+4,y],[x,y+4],[x-4,y]],color.orange);
    }
    if(pose)mark(g,plotCoords(box,M.wrap(pose.angles[0]),M.wrap(pose.angles[1])),color.orange,compact?4.5:5.1);
    canvas.dataset.sheetBreak=data.separator?"recorded":"";
    return null;
  }
  function rationalValue(value){
    if(typeof value==="number")return value;
    if(typeof value==="string"){
      const [a,b="1"]=value.split("/");return +a/+b;
    }
    if(value&&"numerator" in value)return Number(value.numerator)/Number(value.denominator);
    return NaN;
  }
  function qGraph(canvas,q,info){
    const g=canvas.getContext("2d"),{width,height}=canvas;
    g.clearRect(0,0,width,height);
    const k=(q.a*q.a-q.b*q.b-q.c*q.c+q.rho*q.rho)/2;
    const D=Math.abs(k),delta=q.c*q.c-q.rho*q.rho;
    const coefficient=[-(q.a*q.a-q.b*q.b),2*q.a*D,q.b*q.b*delta-D*D];
    const [a,b,c]=coefficient,low=Math.abs(q.p[2]),high=q.rho;
    const value=x=>(a*x+b)*x+c;
    const at=a<0?Math.max(low,Math.min(high,-b/(2*a))):value(low)>=value(high)?low:high;
    const max=value(at),rest=[value(low),value(high),0];
    const Ylo=Math.min(...rest)-1e-7,Yhi=Math.max(...rest,max)+1e-7;
    const xlo=low-.045*Math.max(1e-8,high-low),xhi=high+.045*Math.max(1e-8,high-low);
    const margin=46, w=width-margin*2,h=height-margin*2;
    const to=(x,y)=>[margin+w*(x-xlo)/(xhi-xlo),margin+h*(Yhi-y)/(Yhi-Ylo)];
    const y0=to(low,0)[1];
    line(g,[margin,y0],[width-margin,y0],color.gray,1.2);
    for(let i=0;i<5;i++){
      const x=low+(high-low)*i/4;
      const [px]=to(x,0);line(g,[px,margin],[px,height-margin],color.grid,.8);
      text(g,short(x*q.scale),px,height-margin+18,color.muted,"center");
    }
    const points=Array.from({length:121},(_,i)=>{const x=low+(high-low)*i/120;return to(x,value(x));});
    path(g,points,"",color.teal,2.25);
    mark(g,to(at,max),color.teal,4.5);
    const detail=info?.quadratic||info?.q||info;
    const roots=detail?.roots||detail?.contact_roots||info?.roots||[];
    const abscissa=candidate=>{
      if(candidate===null||candidate===undefined)return NaN;
      const x=rationalValue(candidate?.g??candidate?.value??candidate);
      return detail?.normalized===true?x:x/q.scale;
    };
    let marked=0;
    for(const candidate of roots){
      const scaled=abscissa(candidate);
      if(Number.isFinite(scaled)&&scaled>=low-1e-9&&scaled<=high+1e-9){
        const [X,Y]=to(scaled,0);path(g,[[X,Y-7],[X+7,Y],[X,Y+7],[X-7,Y]],color.orange);marked++;
      }
    }
    const cx=abscissa(detail?.contact??detail?.selected_contact??info?.contact);
    const chosen=Number.isFinite(cx)&&cx>=low-1e-9&&cx<=high+1e-9;
    if(chosen){
      const [X,Y]=to(cx,value(cx));
      g.beginPath();g.arc(X,Y,8,0,Math.PI*2);g.strokeStyle=color.plum;g.lineWidth=2;g.stroke();
    }
    text(g,"Q(g) · normalized for display",12,20,color.ink);
    text(g,"Diagonal g · physical units",width/2,height-8,color.muted,"center");
    return {max,roots:marked,selected:chosen?{g:cx*q.scale,q:value(cx)*q.scale**4}:null};
  }
  function mechanism(canvas,q,pose,info){
    const g=canvas.getContext("2d"),{width,height}=canvas;
    g.clearRect(0,0,width,height);
    if(info.both){
      const options=[["Meridian M",info.pitch?.meridian],["Transverse T",info.pitch?.transverse]];
      for(const [i,[label,route]] of options.entries()){
        const x=i*width/2;
        text(g,label,x+18,40);
        text(g,route?.passes?"Predicate passes":"Predicate fails",x+18,69,route?.passes?color.teal:color.red);
        text(g,route?.contact?"Equality contact":"",x+18,92,color.plum);
        if(Number.isFinite(route?.clearance))text(g,`Signed clearance ${short(route.clearance)}`,x+18,115);
        const sides=[q.a,q.b,route?.projected_terminal??0,route?.ground??0];
        const n=Math.max(...sides,.1),labels=["a", "b", "Projected terminal", "Projected ground"];
        for(const [j,v] of sides.entries()){
          const y=155+j*40;
          line(g,[x+18,y],[x+18+130*v/n,y],[color.plum,color.teal,color.orange,color.gray][j],6);
          text(g,labels[j],x+19,y+19,color.muted);
        }
      }
      line(g,[width/2,20],[width/2,height-20],color.grid,1);
      return;
    }
    if(!pose){text(g,"Select a recorded assembly to see the projected lengths.",width/2,height/2,color.muted,"center");return;}
    const yaw=pose.angles[0],horizontal=[Math.cos(yaw),Math.sin(yaw),0];
    const xy=p=>[M.dot(horizontal,p),-p[2]];
    const parts=pose.points.map(xy),offset=parts[3];
    const bound=Math.max(q.scale*.72,...parts.flatMap(p=>p.map(Math.abs)));
    const scale=Math.min(width,height)*.43/bound;
    const center=[width*.5,height*.56];
    const to=([x,y])=>[center[0]+x*scale,center[1]-y*scale];
    for(let i=-4;i<=4;i++){
      const v=i*bound/4;
      line(g,to([v,-bound]),to([v,bound]),color.grid,.75);
      line(g,to([-bound,v]),to([bound,v]),color.grid,.75);
    }
    line(g,to([0,0]),to(offset),color.gray,2,[4,4]);
    const tones=[color.plum,color.teal,color.orange];
    for(let i=0;i<3;i++)line(g,to(parts[i]),to(parts[i+1]),tones[i],5);
    if(info.yaw)line(g,to(parts[0]),to(parts[2]),color.plum,2,[4,4]);
    for(const [i,p] of parts.entries()){
      const [x,y]=to(p);mark(g,[x,y],tones[i]||color.orange,5);
      const label=["Shoulder","Elbow","Wrist","Projected pin"][i];
      if(i===3)text(g,label,x-8,y-14,color.ink,"right");
      else text(g,label,x+8,y+(i===2?14:-8));
    }
    const title=info.yaw?"Yaw plane · constant shoulder to wrist diagonal":
      info.axial?"Transverse projection · pitch axis through the pinned tip":"Downward-positive projected four-bar";
    text(g,title,12,22,color.muted);
    text(g,`Physical yaw ${short(yaw*180/pi)}°`,12,height-13);
    if(info.freeJoint)text(g,`Free q${info.freeJoint} moving`,width-13,height-13,color.plum,"right");
  }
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
    const angle=elevation*180/pi;
    const selected=(design?.sections||[]).reduce((best,row)=>!best||Math.abs(row.elevation-angle)<Math.abs(best.elevation-angle)?row:best,null);
    const index=observable==="tool"?0:+observable;
    const key={component:"component",monotone_sweep:"sweep",closed_winding:"winding",one_turn:"motion",monotone:"monotone",regular:"regular"}[property];
    for(const row of selected?.points||[]){
      if(row.uvw?.length!==3)continue;
      const raw=property==="image"?row.labels?.[index]:row[key]?.[index];
      const status=typeof raw==="object"&&raw?raw.status||raw.decision:raw;
      chartMark(g,project(row.uvw),status||"UNKNOWN");
    }
    canvas.dataset.pointCount=String(selected?.points?.length||0);
    canvas.dataset.sectionElevation=String(selected?.elevation??"");
    const max=Math.max(1.1*q.scale,q.rho*q.scale);
    const ray=Array.from({length:67},(_,i)=>project(uv(q.lengths,max*i/66)));
    path(g,ray,"",color.orange,2.15);
    mark(g,project(xyz),color.orange,6);
    for(const [i,name] of ["u","v","w"].entries()){
      const [x,y]=project(axes3[i]);text(g,name,x+4,y-6);
    }
    text(g,selected?`Whole ${selected.elevation}° design section · ${selected.points.length} ordered records`:
      "No archived design section",12,22,color.muted);
    if(selected&&Math.abs(selected.elevation-angle)>1e-5)text(g,"Active pin shown at its requested elevation",12,41,color.muted);
    text(g,`u ${short(xyz[0])}    v ${short(xyz[1])}    w ${short(xyz[2])}`,12,height-14,color.muted);
    return xyz;
  }
  return {dial,robot,yawChart,pitchChart,wristChart,parameter,mechanism,qGraph,statusColor};
})();
