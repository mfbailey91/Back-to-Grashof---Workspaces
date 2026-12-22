/* Shaded all-direction coverage on the orbiting unit sphere. */
'use strict';

const plotV2DirectionSphere = (() => {
  const size = 192;
  const feasible = [20,141,134], blocked = [212,222,224], uncertain = [173,154,69];
  const rings = Array.from({length:5},(_,i) => {
    const latitude = (i-2)*Math.PI/6;
    const radius = Math.cos(latitude), z = Math.sin(latitude);
    return Array.from({length:97},(_,j) => {
      const azimuth = j*Math.PI/48;
      return [radius*Math.cos(azimuth),radius*Math.sin(azimuth),z];
    });
  });

  // Cache front-hemisphere pixel directions and lighting in camera coordinates.
  let surface, context, image, pixels, pixelsKey, polar, polarKey;
  function prepareSurface() {
    surface = document.createElement('canvas');
    surface.width = surface.height = size;
    context = surface.getContext('2d');
    image = context.createImageData(size,size);
    pixels = [];
    for (let row=0; row<size; row++) {
      for (let col=0; col<size; col++) {
        const x = (2*col+1)/size-1, y = 1-(2*row+1)/size;
        const depthSquared = 1-x*x-y*y;
        if (depthSquared<=0) continue;
        const z = Math.sqrt(depthSquared);
        const shade = .70+.29*Math.max(0,-.43*x+.69*y+.58*z);
        const i = 4*(row*size+col);
        image.data[i+3] = 255*Math.min(1,depthSquared*size/4);
        pixels.push({i,x,y,z,shade});
      }
    }
  }

  function surfaceCoverage(a,b,c,rho,axis) {
    if (!surface) prepareSurface();
    const key = [a,b,c,rho].join(',');
    if (key!==polarKey) {
      // Rotational symmetry about the target ray makes the half great circle
      // through that ray equivalent to every meridian on the unit sphere. The
      // circle decision is used only for this physical meridian query.
      const section = PointingMath.circleCoverage(a,b,c,[0,0,rho],0);
      const bands = [];
      for (const [low,high] of section.intervals) {
        if (low<=Math.PI) bands.push([Math.cos(Math.min(high,Math.PI)),Math.cos(low)]);
      }
      polar = {bands,poles:section.singletons.filter(beta => beta<=Math.PI),
        unknown:section.status==="unknown"};
      polarKey = key;
    }

    const viewKey = [key,...axis].join(',');
    if (viewKey!==pixelsKey) {
      const {data} = image;
      for (const {i,x,y,z,shade} of pixels) {
        const cosine = x*axis[0]+y*axis[1]+z*axis[2];
        const color = polar.unknown ? uncertain
          : polar.bands.some(([low,high]) => low<=cosine && cosine<=high) ? feasible : blocked;
        data[i] = shade*color[0];
        data[i+1] = shade*color[1];
        data[i+2] = shade*color[2];
      }
      context.putImageData(image,0,0);
      pixelsKey = viewKey;
    }
    return polar.poles;
  }

  function pointwiseSurface(state,basis){
    if(!surface)prepareSurface();
    const map=state.map;
    const whole=state.branch==="union"&&state.full?.status==="YES";
    const tag=["02f3",map?.certificate?.sha256??null,whole,state.branch,
      ...basis.right,...basis.up,...basis.toward].join(",");
    if(pixelsKey===tag)return;
    const classify=globalThis.Uru02F3UI.cellClassifier(map);
    const palette={COVERED:feasible,EXCLUDED:[198,123,88],OPEN:uncertain,UNVISITED:[177,192,194]};
    for(const {i,x,y,z,shade} of pixels){
      const d=basis.right.map((v,j)=>x*v+y*basis.up[j]+z*basis.toward[j]);
      const color=palette[whole?"COVERED":classify(d)];
      for(let channel=0;channel<3;channel++)image.data[i+channel]=shade*color[channel];
    }
    pixelsKey=tag;context.putImageData(image,0,0);
  }

  function drawLatitudes(g,project,toward) {
    g.beginPath();
    for (const ring of rings) {
      let previous = ring[0], previousDepth = dot(previous,toward);
      if (previousDepth>=0) g.moveTo(...project(previous));
      for (const direction of ring.slice(1)) {
        const depth = dot(direction,toward);
        if ((depth>=0)!==(previousDepth>=0)) {
          const limb = add(previous,mul(sub(direction,previous),previousDepth/(previousDepth-depth)));
          if (depth>=0) g.moveTo(...project(limb));
          else g.lineTo(...project(limb));
        }
        if (depth>=0) g.lineTo(...project(direction));
        previous = direction;
        previousDepth = depth;
      }
    }
    g.lineWidth = .75;
    g.strokeStyle = 'rgba(255,255,255,.34)';
    g.stroke();
  }

  function drawIsolatedDirection(g,beta,axis,project,toward) {
    if (beta===0 || beta===Math.PI) {
      const pole = mul(axis,Math.cos(beta));
      if (dot(pole,toward)>=0) circle(g,project(pole),2.8,'#0b7878');
      return;
    }
    // If the feasible set is a single latitude, it has no area to shade.
    const radial = unit(cross(Math.abs(axis[2])>.9 ? [1,0,0] : [0,0,1],axis));
    const tangent = cross(axis,radial), center = mul(axis,Math.cos(beta));
    const r = Math.sin(beta);
    let previous = null;
    for (let i=0; i<=96; i++) {
      const t = i*Math.PI/48;
      const direction = add(center,add(mul(radial,r*Math.cos(t)),mul(tangent,r*Math.sin(t))));
      const point = dot(direction,toward)>=0 ? project(direction) : null;
      if (point && previous) line(g,previous,point,'#0b7878',1.5);
      previous = point;
    }
  }

  return function draw(g,w,h,basis,zoom,a,b,c,p,d,saved,limited) {
    const radius = Math.min(w,h)*.41*zoom, center = [w/2,h*.51];
    const project = v => [
      center[0]+radius*dot(v,basis.right),
      center[1]-radius*dot(v,basis.up),
    ];
    const rho = norm(p), axis = rho>0 ? mul(p,1/rho) : [0,0,1];
    const cameraAxis = [basis.right,basis.up,basis.toward].map(v => dot(axis,v));
    const work03=limited?.work03;
    const poles=work03?[]:surfaceCoverage(a,b,c,rho,cameraAxis);
    if(work03)pointwiseSurface(work03,basis);
    g.save();
    g.drawImage(surface,center[0]-radius,center[1]-radius,2*radius,2*radius);
    drawLatitudes(g,project,basis.toward);
    g.lineWidth = 1;
    circle(g,center,radius,'#9aadb1',false);
    for (const beta of poles) drawIsolatedDirection(g,beta,axis,project,basis.toward);

    for (const sample of saved ?? []) {
      const [x,y] = project(sample.d);
      g.fillStyle = dot(sample.d,basis.toward)>=0 ? '#202b61' : 'rgba(32,43,97,.40)';
      g.fillRect(x-.7,y-.7,1.4,1.4);
    }
    if(work03){
      const missing=work03.map?.certificate?.missing_ray?
        Uru02F3UI.vector(work03.map.certificate.missing_ray):work03.branch==="union"?work03.full?.missing_direction:null;
      if(missing){
        g.lineWidth=2;g.setLineDash(dot(missing,basis.toward)>=0?[]:[3,2]);
        circle(g,project(missing),8,"#a44924",false);
        g.setLineDash([]);
      }
    }
    const marker = project(d);
    const decision = PointingMath.shell(a,b,c,p,d).decision;
    const checked=limited?.heading?.status;
    const grades={YES:'#138576',NO:'#ae563a',OPEN:'#b69239',CONFLICT:'#8d3b87'};
    const color=limited?.requested?grades[checked??'OPEN']:
      decision==='yes'?'#062c39':decision==='unknown'?'#756516':'#b14d33';
    circle(g,marker,6.5,'#fff');
    circle(g,marker,5.2,color);
    circle(g,marker,dot(d,basis.toward)>=0 ? 1.7 : 3,'#fff');
    g.restore();
  };
})();
