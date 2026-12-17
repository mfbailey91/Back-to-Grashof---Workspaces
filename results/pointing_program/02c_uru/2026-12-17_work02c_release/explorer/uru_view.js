/* Shared orthographic renderer for the offline lab, review plates and atlas.
   A depth buffer keeps nonconvex/re-entrant surfaces visible in the right order. */
(function(root,factory){
  if(typeof module==="object" && module.exports)module.exports=factory();
  else root.UruView=factory();
})(globalThis,function(){
  "use strict";
  const normals=new WeakMap();
  function unit(a,b,c){const k=1/(Math.hypot(a,b,c)||1);return [a*k,b*k,c*k];}
  function normalData(m){
    if(normals.has(m))return normals.get(m);
    const v=m.vertices, nn=v.map(()=>[0,0,0]);
    for(const f of m.faces){
      const a=v[f[0]],b=v[f[1]],c=v[f[2]];
      const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2],i=c[0]-a[0],j=c[1]-a[1],k=c[2]-a[2];
      const nx=y*k-z*j,ny=z*i-x*k,nz=x*j-y*i;
      for(let t=0;t<3;t++){const q=nn[f[t]];q[0]+=nx;q[1]+=ny;q[2]+=nz;}
    }
    const result=nn.map(q=>unit(...q));normals.set(m,result);return result;
  }
  function render(g,w,h,mesh,camera,opt={}){
    const {azimuth:az,elevation:el,zoom}=camera;
    const radius=opt.extent||mesh.meta.extent;
    const size=Math.min(w,h)*.46*zoom/radius;
    const ca=Math.cos(az),sa=Math.sin(az),ce=Math.cos(el),se=Math.sin(el);
    function project(x,y,z) {
      const r=ca*x+sa*y;
      return [w/2+size*(-sa*x+ca*y),h/2+size*(se*r-ce*z),ce*r+se*z];
    }
    const image=g.createImageData(w,h),pix=image.data,zbuf=new Float32Array(w*h).fill(-Infinity);
    const layer=opt.mode||"combined",cut=opt.cutaway!==false,transparent=opt.transparent===true;
    const probe=!!mesh.meta.directions;
    const layers=transparent&&layer==="combined"?["full_pointing","reachable"]:
      ["reachable","full_pointing"];
    for(const name of layers){
      if(layer!=="combined"&&name!==layer)continue;
      const m=mesh[name],green=name==="full_pointing";
      if(!m.faces.length)continue;
      const tone=green?(probe?[133,97,183]:[9,120,109]):[120,139,159];
      const opacity=transparent?(layer==="combined"?(green ? .95 : .20):(green ? .98 : .94)):1;
      const projected=m.vertices.map(v=>project(...v));
      const nn=normalData(m);
      // Eye-space key light, soft hemispheric fill.
      for(let j=0;j<projected.length;j++){
        const q=nn[j],p=projected[j],a=ca*q[0]+sa*q[1],u=-sa*q[0]+ca*q[1],v=q[2]*ce-se*a,t=ce*a+se*q[2];
        p.push(-.41*u+.58*v+.70*t,t);
      }
      const slice=cut&&(!green||layer!=="combined");
      for(const face of m.faces){
        const A=projected[face[0]],B=projected[face[1]],C=projected[face[2]];
        const bx=B[0]-A[0],by=B[1]-A[1],cx=C[0]-A[0],cy=C[1]-A[1],det=bx*cy-by*cx;
        if(Math.abs(det)<1e-10)continue;
        const x0=Math.max(0,Math.ceil(Math.min(A[0],B[0],C[0]))),x1=Math.min(w-1,Math.floor(Math.max(A[0],B[0],C[0])));
        const y0=Math.max(0,Math.ceil(Math.min(A[1],B[1],C[1]))),y1=Math.min(h-1,Math.floor(Math.max(A[1],B[1],C[1])));
        const back=det>0;
        for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
          const u=((x-A[0])*cy-(y-A[1])*cx)/det,v=(bx*(y-A[1])-by*(x-A[0]))/det,t=1-u-v;
          if(u< -1e-7||v< -1e-7||t< -1e-7)continue;
          const depth=A[2]*t+B[2]*u+C[2]*v;
          // A camera-relative front cut removes the near shell, independent of orientation.
          if(slice&&depth>(layer==="combined"?-.04:.18)*radius)continue;
          const k=y*w+x;
          if(zbuf[k]>=depth-1e-7*radius)continue;
          zbuf[k]=depth;
          const light=(back?-1:1)*(A[3]*t+B[3]*u+C[3]*v),toward=Math.abs(A[4]*t+B[4]*u+C[4]*v);
          let intensity=(back?.58:.68)+.44*Math.max(0,light);
          let fill=(back?12:10)+Math.pow(Math.max(0,light),10)*25+16*(1-toward);
          if(opt.wire && Math.min(u,v,t)*Math.sqrt(Math.abs(det))<.44){intensity*=.62;fill*=.6;}
          const source=tone.map(value=>Math.min(255,value*intensity+fill));
          if(opacity===1){
            for(let j=0;j<3;j++)pix[k*4+j]=source[j];
            pix[k*4+3]=255;
          }else{
            const destinationAlpha=pix[k*4+3]/255;
            const outputAlpha=opacity+destinationAlpha*(1-opacity);
            for(let j=0;j<3;j++)pix[k*4+j]=outputAlpha?
              (source[j]*opacity+pix[k*4+j]*destinationAlpha*(1-opacity))/outputAlpha:0;
            pix[k*4+3]=255*outputAlpha;
          }
        }
      }
    }
    g.save();g.setTransform(1,0,0,1,0,0);g.putImageData(image,0,0);
    const scale=opt.pixelRatio||1;
    const line=(a,b,color,width)=>{g.beginPath();g.moveTo(a[0],a[1]);g.lineTo(b[0],b[1]);g.strokeStyle=color;g.lineWidth=width*scale;g.stroke();};
    const dot=(x,y,r,c)=>{g.fillStyle=c;g.beginPath();g.arc(x,y,r*scale,0,Math.PI*2);g.fill();};
    g.save();g.lineCap="round";
    for(const name of ["reachable","full_pointing"]){
      if(layer!=="combined"&&name!==layer)continue;
      for(const radius of mesh[name].contacts||[]){
        if(!radius){dot(w/2,h/2,4,"#0a645c");continue;}
        g.save();g.strokeStyle="#085c55";g.setLineDash([5*scale,4*scale]);g.lineWidth=1.5*scale;
        for(let axis=0;axis<3;axis++){
          g.beginPath();
          for(let j=0;j<=128;j++){
            const v=[0,0,0];v[axis]=radius*Math.cos(j*Math.PI/64);v[(axis+1)%3]=radius*Math.sin(j*Math.PI/64);
            const xy=project(...v);g.lineTo(xy[0],xy[1]);
          }
          g.stroke();
        }
        g.restore();
      }
    }
    if(opt.pose && opt.pose.points){
      const points=opt.pose.points.map(p=>project(...p));
      for(let i=1;i<4;i++){
        line(points[i-1],points[i],"#fffefa",6);
        line(points[i-1],points[i],i===3?"#ed8731":"#163352",3.5);
      }
      for(let i=0;i<3;i++){dot(...points[i].slice(0,2),5,"#fff");dot(...points[i].slice(0,2),3.5,"#183348");}
    }
    if(opt.target){
      const p=project(...opt.target);
      if(opt.direction){
        const v=project(...opt.target.map((x,i)=>x+opt.direction[i]*radius*.17));
        const theta=Math.atan2(v[1]-p[1],v[0]-p[0]);
        line(p,v,"#fff",4);line(p,v,"#c86b10",2.4);
        if(Math.hypot(p[0]-v[0],p[1]-v[1])>4*scale)for(const s of [-1,1])
          line(v,[v[0]-scale*7*Math.cos(theta+s*.51),v[1]-scale*7*Math.sin(theta+s*.51)],"#c86b10",2.3);
      }
      dot(p[0],p[1],6,"white");dot(p[0],p[1],4.4,"#f28b24");
    }
    if(opt.axes!==false){
      g.font="bold "+10*scale+"px sans-serif";g.textAlign="center";g.textBaseline="middle";
      const o=[39*scale,h-37*scale];
      for(let i=0;i<3;i++){
        const p=project(...[0,1,2].map(j=>i===j?1:0)), dx=(p[0]-w/2)*scale/size,dy=(p[1]-h/2)*scale/size;
        if(Math.hypot(dx,dy)<.15)continue;
        const col=["#ab5037","#12786c","#375b93"][i];line(o,[o[0]+dx*22,o[1]+dy*22],col,1.6);
        g.fillStyle=col;g.fillText("xyz"[i],o[0]+dx*31,o[1]+dy*31);
      }
      dot(...o,2.1,"#192e45");
    }
    g.restore();g.restore();
  }
  return {render};
});
