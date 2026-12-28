/* URU pointwise kinematics, degrees at the UI boundary. No DOM or server. */
(function(root, factory) {
  "use strict";
  if(typeof module==="object" && module.exports)
    module.exports=factory(require("./pointing_math.js"),require("./uru_surface.js"),
      require("./uru_inverse.js"),require("./uru_position.js"));
  else root.UruModel=factory(PointingMath,root.UruSurface,root.UruInverse,root.UruPosition);
})(globalThis,function(PM,Surface,IK,Position) {
  "use strict";
  const rad=Math.PI/180, free=[null,null,null,null,null];
  const profiles={
    sector:[[-45,45],null,[15,145],null,null],
    worked:[[-15,15],null,[80,140],null,null],
    yaw:[[-45,45],null,null,null,null],
    elbow:[null,null,[15,145],null,null],
    five:[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]],
    free
  };
  const version="uru-02c-position-v3";
  const intervalSpan=pair=>pair===null?Infinity:pair[1]-pair[0];
  const unrestricted=pair=>intervalSpan(pair)>=360;
  const lockedModulo=(pair,angle)=>pair!==null&&pair[0]===pair[1]&&(pair[0]-angle)%360===0;
  const spansAngle=(pair,a)=>!pair||Math.ceil((pair[0]-a)/360)<=Math.floor((pair[1]-a)/360);
  function reviewedLockedPitchExclusion([a,b,c],stops) {
    // In a vertical meridian an in-plane tool heading requires q4=0 or pi.
    // If p!=0 and b!=c, the two equations for p dot d have finite solutions.
    // At p=0 require a!=|b±c|, allowing for equality rounding.
    const guard=1e-12*(a+b+c);
    return c>0&&Math.abs(b-c)>guard&&Math.abs(a-(b+c))>guard&&
      Math.abs(a-Math.abs(b-c))>guard&&lockedModulo(stops[4],0);
  }
  const cardinals=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
  function validate(l,s) {
    if(!Array.isArray(l)||l.length!==3||!l.every(n=>Number.isFinite(n)&&n>=0&&n<=1000)||Math.min(l[0],l[1])<1e-6)
      throw Error("Enter positive a and b, and nonnegative c (up to 1000).");
    if(!Array.isArray(s)||s.length!==5||!s.every(t=>t===null||Array.isArray(t)&&t.length===2&&
      t.every(v=>Number.isFinite(v)&&Math.abs(v)<=3600)&&t[0]<=t[1]))
      throw Error("Use five closed intervals, lower ≤ upper, within ±3600°. Use 170 to 190 for a seam crossing.");
  }
  function radial(a,b,bounds) {
    if(!bounds)return [Math.abs(a-b),a+b];
    const [lo,hi]=bounds, hits=t=>Math.ceil((lo-t)/360)<=Math.floor((hi-t)/360);
    const radius=t=>{
      const angle=Math.abs(t-360*Math.round(t/360));
      return Math.hypot(a-b,2*Math.sqrt(a*b)*Math.sin((180-angle)*rad/2));
    };
    const l=radius(lo),h=radius(hi);
    return [hits(180)?Math.abs(a-b):Math.min(l,h),hits(0)?a+b:Math.max(l,h)];
  }
  function trig(x) {
    if (x%90===0) return [0,1,0,-1][((x/90)%4+4)%4];
    return Math.sin(x*rad);
  }
  // The union of available wrist meridians includes both poles and is connected.
  // Each projected distance therefore occurs between its closest and farthest ends.
  function fields(lengths,stops) {
    validate(lengths,stops);
    const [a,b,c]=lengths,[L,U]=radial(a,b,stops[2]),[lo,hi]=stops[0]||[-180,180];
    const yawFree=hi-lo>=180,center=(hi+lo)/2,eta=(hi-lo)/2;
    const cs=trig(90-center),sn=trig(center),se=trig(eta),ce=trig(90-eta);
    const spans=t=>!stops[2] || Math.ceil((stops[2][0]-t)/360)<=Math.floor((stops[2][1]-t)/360);
    const allRadial=spans(0)&&spans(180);
    const reachMin=Math.max(0,L-c,c-U),reachMax=U+c;
    const scale=a+b+c,eps=64*Number.EPSILON*scale;
    // A pitch interval must actually reach both poles. With a full pitch
    // turn only half a yaw turn is needed, since both azimuth lifts exist.
    const wristSphereComplete=(unrestricted(stops[3])&&spansAngle(stops[4],90)&&spansAngle(stops[4],-90))||
      (unrestricted(stops[4])&&intervalSpan(stops[3])>=180);
    const pitch=Position.pitchBand(lengths,stops);
    // Exact closed radial bands when the transverse bound is inactive
    // throughout the ideal full-pointing ball. Keep the folded contact.
    let pitchBands=null;
    if(pitch&&c<=a/2&&2*a-c<2*a*Math.sin(pitch.alpha*rad)-eps){
      const T=2*a*Math.cos(pitch.alpha*rad),outer=2*a-c;
      const full=[];
      if(c>=T)full.push([0,c-T]);
      if(2*c>=T)full.push([c,c]);
      if(c+T<=outer)full.push([c+T,outer]);
      pitchBands={reachable:[[pitch.lower,pitch.upper]],full};
    }
    // Reflecting a free elbow and yaw about a vertical meridian gives
    // (q1+pi, pi-q2, -q3) with the same wrist center. This shortcut
    // also requires a complete local wrist sphere.
    const shoulderComplete=unrestricted(stops[1])||(unrestricted(stops[0])&&
      unrestricted(stops[2])&&spansAngle(stops[1],90)&&spansAngle(stops[1],-90));
    const requireIK=!shoulderComplete||!wristSphereComplete;
    const unconstrained=yawFree&&allRadial&&!requireIK;
    const fiveStopExclusion=Position.fiveStopApplicable(lengths,stops);
    const lockedPitchExclusion=reviewedLockedPitchExclusion(lengths,stops);
    const fullExclusion=fiveStopExclusion||lockedPitchExclusion;
    function yawMargin(x,y) {
      return yawFree?Infinity:Math.abs(x*cs+y*sn)*se-Math.abs(-x*sn+y*cs)*ce;
    }
    function reach(x,y,z) {
      const rho=Math.sqrt(x*x+y*y+z*z);
      const lateral=yawMargin(x,y);
      const shell=Math.min(reachMax-rho,reachMin>0?rho-reachMin:Infinity);
      if(yawFree)return shell;
      if(lateral>=0)return Math.min(shell,lateral+c);
      const h=Math.abs(x*cs+y*sn)*ce+Math.abs(-x*sn+y*cs)*se;
      const H=Math.sqrt(z*z+h*h),delta=H-Math.min(U,Math.max(L,H));
      return Math.min(shell,c-Math.sqrt(lateral*lateral+delta*delta),
        Math.sqrt(lateral*lateral+(H+U)*(H+U))-c);
    }
    function full(x,y,z) {
      const rho=Math.sqrt(x*x+y*y+z*z);
      return Math.min(U-c-rho,L>0?Math.abs(rho-c)-L:Infinity,yawMargin(x,y)-c);
    }
    function classify(p,knownPosition) {
      const ideal=PM.directionCoverage(...lengths,p).status.toUpperCase();
      if(ideal==="NONE"||unconstrained)return ideal;
      const r=reach(...p),f=full(...p);
      if(r < -eps)return "NONE";
      if(requireIK) {
        const position=knownPosition||Position.decide(lengths,p,stops);
        if(position.decision==="NO")return "NONE";
        let any=position.decision==="YES",missing=fullExclusion||f< -eps||ideal==="PARTIAL";
        if(any&&missing)return "PARTIAL";
        if(pitch&&ideal==="FULL"){
          // R is the two-link diameter. Either elbow may furnish a solution.
          // The smaller required |sin(q5)| is bounded by the larger of
          // sin(delta)*|d.wHat| and |p cross d|/R. See 02C derivation.
          const rho=Math.hypot(...p),R=2*a,lo=Math.abs(rho-c);
          const upper=R*Math.sin(pitch.alpha*rad),lower=R*Math.cos(pitch.alpha*rad);
          if(lo>lower+eps&&rho<upper-eps&&rho+c<R-eps)return "FULL";
          if(pitchBands&&p.filter(x=>x===0).length===2&&rho===c&&2*c>lower+eps)return "FULL";
          if(lo>eps&&lo<lower-eps)missing=true;
          if(any&&missing)return "PARTIAL";
        }
        // Only a checked inverse YES/NO contributes. A finite all-pass set
        // never establishes full pointing, and an empty sample never NONE.
        for(const d of cardinals){
          const status=IK.solve(lengths,p,d,stops).status;
          if(status==="YES")any=true;
          if(status==="NO")missing=true;
          if(any&&missing)return "PARTIAL";
        }
        return "UNKNOWN";
      }
      if(allRadial && ideal==="FULL" && yawMargin(p[0],p[1])-c>eps)return "FULL";
      if(ideal==="FULL"&&f>eps)return "FULL";
      if(r>eps && (f< -eps||ideal==="PARTIAL"))return "PARTIAL";
      return "UNKNOWN"; // A floating edge is not a proof of equality.
    }
    return {lengths,stops,L,U,reach,full,classify,yawFree,requireIK,unconstrained,
      pitchBands,wristSphereComplete,fiveStopExclusion,lockedPitchExclusion,fullExclusion,scale,eps};
  }
  // Integrate the area left on a disk by both eroded yaw sectors. This
  // independent volume estimate resolves very thin lobes missed by the grid.
  function fullVolume(model) {
    if(model.pitchBands)return model.pitchBands.full.reduce((v,[l,h])=>v+4*Math.PI/3*(h**3-l**3),0);
    if(model.requireIK)return null;
    const {lengths:[,,c],L,U,stops,yawFree}=model;
    const eta=yawFree?Math.PI/2:(stops[0][1]-stops[0][0])*rad/2;
    if(!eta)return 0;
    const d=c/Math.sin(eta);
    function ball(R){
      if(R<=0)return 0;
      if(yawFree)return 4*Math.PI*R**3/3;
      if(R<=d)return 0;
      const h=Math.sqrt((R-d)*(R+d)),k=Math.sqrt(Math.max(0,d*d-c*c));
      let sum=0;
      const N=512;
      for(let i=0;i<N;i++){
        const z=h*i/N,r2=(R-z)*(R+z);
        const area=2*(r2*(eta-Math.asin(Math.min(1,c/Math.sqrt(r2))))-c*(Math.sqrt(Math.max(0,r2-c*c))-k));
        sum+=Math.max(0,area)*(i===0?1:i%2?4:2);
      }
      return 2*sum*h/(3*N);
    }
    const outer=U-c;
    return ball(Math.min(c-L,outer)) + (outer>c+L?ball(outer)-ball(c+L):0);
  }
  function directions(count) {
    const result=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
    // Nested antipodal low-discrepancy sets include all six cardinal requests.
    for(let i=1;result.length<count;i++){
      let z=0,k=i,step=.5;
      while(k){z+=(k&1)*step;step*=.5;k>>=1;}
      const t=i*Math.PI*(3-Math.sqrt(5)),h=Math.sqrt(1-z*z);
      const d=[h*Math.cos(t),h*Math.sin(t),z]; result.push(d,d.map(x=>-x));
    }
    return result;
  }
  function masks(m,count) {
    const dirs=directions(count),probe=m.requireIK?IK.makeProbe(m.lengths,m.stops):null;
    return function(x,y,z) {
      if(m.reach(x,y,z)<0)return 0;
      let all=m.full(x,y,z)>=0;
      if(!probe)return all?3:1;
      let any=false;
      for(const d of dirs){
        if(probe(x,y,z,d[0],d[1],d[2]))any=true;
        else all=false;
        if(any&&!all)return 1;
      }
      return all?3:any?1:0;
    };
  }
  // Merge independent evidence without allowing an incomplete wrist search to
  // erase an analytical two-stop decision.  In particular, a direct position
  // UNKNOWN is absence of a witness, not counter-evidence to an exact NONE.
  function targetEvidence(classification,position,proof,direction) {
    const direct=position?.decision||"UNKNOWN";
    const requested=direction?.status||direction?.decision||"UNKNOWN";
    const conflict=direct==="NO"&&requested==="YES";
    const reachKnown=direct==="YES"||requested==="YES"||
      ["FULL","PARTIAL"].includes(classification);
    const excluded=direct==="NO"||classification==="NONE";
    const notFull=proof?.full_pointing==="NO"||requested==="NO"||
      classification==="PARTIAL";
    let combined="UNKNOWN";
    if(excluded&&!conflict&&direct!=="YES"&&requested!=="YES")combined="NONE";
    else if(classification==="FULL"&&!notFull)combined="FULL";
    else if(reachKnown&&notFull)combined="PARTIAL";
    let effective=direct,basis="direct_position_solver";
    if(requested==="YES"&&direct!=="YES"){
      effective="YES";basis="verified_direction_witness";
    }else if(direct==="UNKNOWN"&&combined==="NONE"){
      effective="NO";basis="analytical_position_exclusion";
    }else if(direct==="UNKNOWN"&&["FULL","PARTIAL"].includes(combined)){
      effective="YES";basis="analytical_position_classification";
    }else if(direct==="UNKNOWN")basis="unresolved_position_search";
    return {classification:combined,position:{decision:effective,basis,
      direct_decision:direct,direct_reason:position?.reason||null},
      direction:{decision:requested,reason:direction?.reason||null},
      conflict:conflict?"verified direction contradicts direct position exclusion":null};
  }
  function combineTargetEvidence(classification,position,proof,direction) {
    return targetEvidence(classification,position,proof,direction).classification;
  }
  // For a proper yaw sector and c>0 the central full-pointing ball cannot
  // survive. Along direction (phi,elevation) the wrist-disk fit is precisely
  // radius*cos(elevation)*sin(eta-|phi|) >= c. Stitch the two radial graphs
  // together where their thickness vanishes, without voxelizing thin lobes.
  function lobes(m,n){
    const {lengths:[,,c],L,U,stops}=m,[lo,hi]=stops[0];
    const center=(lo+hi)*rad/2,eta=(hi-lo)*rad/2,outer=U-c,inner=c+L;
    const vertices=[],faces=[];
    if(outer-inner<=m.eps||outer*Math.sin(eta)-c<=m.eps)
      return {vertices,faces,volume:0,area:0};
    const elevationMax=Math.acos(c/(outer*Math.sin(eta)));
    for(const sign of [1,-1]){
      let last=null;
      for(let i=0;i<=n;i++){
        const tip=i===0||i===n;
        const elevation=elevationMax*(2*i/n-1),ce=Math.cos(elevation);
        const phiMax=tip?0:eta-Math.asin(c/(outer*ce));
        const here=[[],[]];
        for(let j=0;j<=n;j++){
          if(tip&&j){here[0].push(here[0][0]);here[1].push(here[0][0]);continue;}
          const phi=phiMax*(2*j/n-1),alpha=center+phi;
          const point=r=>[sign*r*ce*Math.cos(alpha),sign*r*ce*Math.sin(alpha),
            r*Math.sin(elevation)];
          const idx=vertices.push(point(outer))-1;
          here[0].push(idx);
          const radial=c/(Math.sin(eta-Math.abs(phi))*ce);
          here[1].push(tip||!j||j===n ? idx :
            vertices.push(point(Math.max(inner,radial)))-1);
        }
        if(last)for(let k=0;k<2;k++)for(let j=0;j<n;j++){
          const a=last[k][j],b=here[k][j],d=last[k][j+1],t=here[k][j+1];
          if(b!==t)faces.push(k?[a,b,t]:[a,t,b]);
          if(a!==d)faces.push(k?[a,t,d]:[a,d,t]);
        }
        last=here;
      }
    }
    return measure(vertices,faces);
  }
  function measure(vertices,faces){
    let six=0,twice=0;
    for(const [i,j,k] of faces){
      const a=vertices[i],b=vertices[j],d=vertices[k];
      const x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2],u=d[0]-a[0],v=d[1]-a[1],w=d[2]-a[2];
      const X=y*w-z*v,Y=z*u-x*w,Z=x*v-y*u;
      six+=a[0]*X+a[1]*Y+a[2]*Z;
      twice+=Math.hypot(X,Y,Z);
    }
    return {vertices,faces,volume:six/6,area:twice/2};
  }
  // A rotationally invariant profile retains exact radial bands, including
  // separated shells thinner than a grid step and isolated contact radii.
  function spherical(bands,n){
    const vertices=[],faces=[],contacts=[],boundaries=[];
    function sphere(r,inner){
      const start=faces.length;
      const m=2*n,top=vertices.push([0,0,r])-1;
      const tri=(a,b,c)=>faces.push(inner?[a,c,b]:[a,b,c]);
      for(let i=1;i<n;i++){
        const theta=Math.PI*i/n,t=r*Math.sin(theta),z=r*Math.cos(theta);
        for(let j=0;j<m;j++)vertices.push([t*Math.cos(j*Math.PI/n),t*Math.sin(j*Math.PI/n),z]);
      }
      const bottom=vertices.push([0,0,-r])-1;
      for(let j=0;j<m;j++){
        const next=(j+1)%m;
        tri(top,top+1+j,top+1+next);
        for(let i=0;i<n-2;i++){
          const a=top+1+i*m+j,b=top+1+i*m+next;
          tri(a,a+m,b+m);tri(a,b+m,b);
        }
        tri(bottom,bottom-m+next,bottom-m+j);
      }
      return {start,end:faces.length,radius:r,inner};
    }
    for(const [lo,hi] of bands){
      if(lo===hi){contacts.push(lo);continue;}
      const surfaces=[sphere(hi,false)];
      if(lo>0)surfaces.push(sphere(lo,true));
      boundaries.push(surfaces);
    }
    return {...measure(vertices,faces),contacts,boundaries};
  }
  function auditedPitchSpheres(policy,requested,scale){
    const {bands,contacts,endpointOpen}=policy;
    const solid=bands.full.flatMap(([lower,upper],i)=>bands.full_widths[i]>0?
      [{lower,upper,width:bands.full_widths[i],limit:Math.min(.002*scale,bands.full_widths[i]/4)}]:[]);
    const faceBudget=250000;
    const report={requested_resolution:requested,face_budget:faceBudget,contact_count:contacts.length,
      bands:solid.map(({lower,upper,width,limit})=>({lower,upper,thickness:width,error_limit:limit}))};
    const empty={vertices:[],faces:[],contacts,volume:0,area:0};
    const withheld=reason=>({mesh:empty,report:{...report,status:"WITHHELD",reason}});
    if(endpointOpen)return withheld("A guarded analytical band endpoint is open");
    if(!solid.length)return {mesh:empty,report:{...report,status:contacts.length?"CONTACT_ONLY":"PROVED_EMPTY"}};
    if(solid.some(b=>!(b.upper>b.lower)||b.limit<=128*Number.EPSILON*scale))
      return withheld("Analytical shell separation is below the guarded binary64 mesh resolution");
    const even=value=>2*Math.ceil(value/2);
    const count=solid.reduce((sum,band)=>sum+(band.lower>0?2:1),0);
    const maxN=2*Math.floor((1+Math.sqrt(1+faceBudget/count))/4);
    // Latitude and azimuth step by pi/n. The initial estimate uses the
    // diagonal's sagitta; the continuous triangle audit is decisive.
    const initial=solid.map((band,i)=>{
      const previous=Math.max(solid[i-1]?.upper??-Infinity,...contacts.filter(r=>r<=band.lower));
      const gap=band.lower-previous;
      return Math.PI*Math.max(Math.sqrt(band.upper/(4*band.limit)),Math.sqrt(band.lower/gap));
    });
    let n=even(Math.max(requested,...initial));
    report.minimum_estimated_resolution=n;
    while(n<=maxN){
      const mesh=spherical(solid.map(({lower,upper})=>[lower,upper]),n);
      const specs=solid.map((band,i)=>({...band,boundaries:mesh.boundaries[i]}));
      const audit=Surface.auditSpherical(mesh,specs,scale,contacts);
      report.audit=audit;
      if(!audit.errors.length)return {mesh:{...mesh,contacts},report:{...report,
        status:"BOUNDED_APPROXIMATION",rendered_resolution:n,exported_resolution:n,
        face_count:mesh.faces.length,strictly_contained:false}};
      if(audit.errors.some(reason=>reason!=="Continuous triangle bound exceeded"))
        return withheld(audit.errors.join(". "));
      n=even(Math.max(n+2,n*Math.sqrt(audit.worst_error_ratio)*1.02));
    }
    return withheld("Required shell tessellation exceeds the "+faceBudget+"-triangle export budget");
  }
  // A certified subset obtained by pointing the free wrist exactly along or
  // against the proximal radial direction.  Two yaw wedges are present because
  // a full shoulder-pitch turn reaches both signed radial sheets.  This is a
  // lower bound only; it is never substituted for the complete reach set.
  function wedgeShell(bands,center,halfWidth,n){
    const vertices=[],faces=[];
    const tri=(a,b,c)=>{if(a!==b&&b!==c&&a!==c)faces.push([a,b,c]);};
    for(const [lo,hi] of bands)for(const sector of [center,center+Math.PI]){
      const origin=lo===0?vertices.push([0,0,0])-1:null,rings=[];
      for(let i=0;i<=n;i++){
        const elevation=Math.PI*(i/n-.5),ce=Math.cos(elevation),
          se=Math.sin(elevation),tip=i===0||i===n,here=[[],[]];
        for(let layer=0;layer<2;layer++){
          const radius=layer?hi:lo;
          if(!radius){here[layer]=Array(n+1).fill(origin);continue;}
          if(tip){
            const point=vertices.push([0,0,radius*se])-1;
            here[layer]=Array(n+1).fill(point);
            continue;
          }
          for(let j=0;j<=n;j++){
            const azimuth=sector-halfWidth+2*halfWidth*j/n;
            here[layer].push(vertices.push([radius*ce*Math.cos(azimuth),
              radius*ce*Math.sin(azimuth),radius*se])-1);
          }
        }
        rings.push(here);
      }
      for(let i=0;i<n;i++)for(let j=0;j<n;j++)for(let layer=0;layer<2;layer++){
        const a=rings[i][layer][j],b=rings[i+1][layer][j],
          d=rings[i][layer][j+1],t=rings[i+1][layer][j+1];
        if(layer){tri(a,d,t);tri(a,t,b);}
        else {tri(a,t,d);tri(a,b,t);}
      }
      for(let i=0;i<n;i++){
        let a=rings[i][0][0],b=rings[i][1][0],
          d=rings[i+1][0][0],t=rings[i+1][1][0];
        tri(a,b,t);tri(a,t,d);
        a=rings[i][0][n];b=rings[i][1][n];
        d=rings[i+1][0][n];t=rings[i+1][1][n];
        tri(a,d,t);tri(a,t,b);
      }
    }
    return measure(vertices,faces);
  }
  function radialHeadingLowerBound(m,n){
    const [yaw,pitch,,wristYaw,wristPitch]=m.stops,[,,c]=m.lengths;
    if(!yaw||pitch||wristYaw||wristPitch||!c)return null;
    const width=(yaw[1]-yaw[0])*rad;
    // The inward and outward radial images overlap only under this guard.
    // Wider yaw sectors would make the two signed wedges overlap in volume.
    if(!(width>0&&width<Math.PI&&m.U-m.L>=2*c&&m.L>=c))return null;
    const bands=[[m.L-c,m.U+c]],center=(yaw[0]+yaw[1])*rad/2;
    const mesh=wedgeShell(bands,center,width/2,n);
    const exactVolume=4*width/3*((m.U+c)**3-(m.L-c)**3);
    return {mesh,bands,exact_volume:exactVolume,
      declared_error_budget:.002*Math.max(1,m.scale),
      evidence:"radial-heading subset with free q2, q4 and q5",
      scope:"established lower bound; omitted directions and positions remain unresolved"};
  }
  function radialSets(m){
    if(m.unconstrained)return PM.workspaceIntervals(...m.lengths);
    const {L,U,lengths:[,,c]}=m,outer=U-c,full=[];
    if(!L&&outer>=0)full.push([0,outer]);
    if(L&&Math.min(outer,c-L)>=0)full.push([0,Math.min(outer,c-L)]);
    if(L&&outer>=c+L)full.push([c+L,outer]);
    return {reachable:[[Math.max(0,L-c,c-U),U+c]],full};
  }
  function build(lengths,stops,n=44,count=54,options={}) {
    if(!Number.isInteger(n)||n<8||n>128||n%2||!Number.isInteger(count)||count<6||count>512||count%2)
      throw Error("Expected even resolution 8–128 and even direction count 6–512.");
    const m=fields(lengths,stops),extent=m.scale*1.035,step=2*extent/n,size=(n+1)**3;
    const common={version,lengths,limits_degrees:stops,n,
      scope:"Static, all assemblies. Independent lifted intervals, no collision or path constraints."};
    const policy=options.coveragePolicy;
    if(policy?.restoreIdeal){
      const ideal=build(lengths,free,n,count);
      return {...ideal,meta:{...ideal.meta,...common,full_status:"ANALYTICAL",
        method:"ideal position and pointing restored by half-pitch reflection"}};
    }
    if(policy?.bands){
      const full=policy.bands.full;
      const {mesh,report}=auditedPitchSpheres(policy,n,m.scale);
      return {reachable:spherical(policy.bands.reachable,n),full_pointing:mesh,
        diagnostics:{sample_masks:null},
        meta:{...common,extent,directions:0,position_solver:"equal-link pitch bands",
          position_status:"EXACT",full_status:policy.endpointOpen?"UNKNOWN":full.length?"ANALYTICAL":"PROVED_EMPTY",
          full_exclusion:full.length||policy.endpointOpen?null:
            "The radial and transverse necessary conditions have disjoint ranges",
          full_export:report,
          method:"analytical closed pitch bands, sphere tessellation",bands:policy.bands,
          zero_measure:"Isolated radii are contacts outside the solid mesh."}};
    }
    const lockedReason=lengths[0]===1&&lengths[1]===1&&lengths[2]===.25?
      "Reviewed W q5=0 meridian proof excludes full pointing":
      "The q5=0 meridian condition excludes full pointing for these lengths";
    const exactPosition=Position.radialShell(lengths,stops);
    if(exactPosition.status==="EXACT"&&exactPosition.exact){
      const reachable=spherical(exactPosition.intervals,n);
      return {reachable,full_pointing:{vertices:[],faces:[],volume:0,area:0},
        diagnostics:{sample_masks:null},
        meta:{...common,extent,directions:0,position_solver:"exact locked-wrist radial shell",
          position_status:"EXACT",position_intervals:exactPosition.intervals,
          full_status:m.lockedPitchExclusion?"PROVED_EMPTY":"UNKNOWN",
          full_exclusion:m.lockedPitchExclusion?lockedReason:null,
          method:m.lockedPitchExclusion?
            "position-only radial shell; reviewed locked-pitch full exclusion":
            "position-only radial shell; full pointing unresolved",
          zero_measure:"Closed radial contacts are retained separately."}};
    }
    if(m.pitchBands){
      const bands=m.pitchBands;
      return {reachable:spherical(bands.reachable,n),full_pointing:spherical(bands.full,n),
        meta:{...common,extent,directions:0,position_solver:"equal-link pitch bands",
          position_status:"EXACT",full_status:"ANALYTICAL",method:"closed pitch bands, sphere tessellation",bands,
          zero_measure:"The folded wrist contact at radius c is recorded separately when present."}};
    }
    if(m.yawFree&&!m.requireIK){
      const bands=radialSets(m);
      return {reachable:spherical(bands.reachable,n),full_pointing:spherical(bands.full,n),
        meta:{...common,extent,directions:0,position_solver:"analytical radial bands",
          position_status:"EXACT",method:"radial bands, sphere tessellation",bands,
          zero_measure:"Isolated radii are point or three great circle markers, separate from solid volume."}};
    }
    const A=new Float64Array(size),B=new Float64Array(size);
    const mask=m.requireIK?masks(m,count):null;
    const possible=mask?new Float64Array(size):null;
    const positionLedger={yes:0,no:0,unknown:0};
    let legacySampledFullNodes=0;
    let i=0;
    for(let k=-n/2;k<=n/2;k++)for(let j=-n/2;j<=n/2;j++)for(let h=-n/2;h<=n/2;h++){
      const x=h*step,y=j*step,z=k*step;
      let r=m.reach(x,y,z),f=m.full(x,y,z);
      if(mask && r>0) {
        const bits=mask(x,y,z);
        if(bits&2)legacySampledFullNodes++;
        const position=Position.decide(lengths,[x,y,z],stops);
        positionLedger[position.decision.toLowerCase()]++;
        // Position is solved independently.  Direction samples are retained
        // only as a diagnostic unless a separate proof settles full pointing.
        // UNKNOWN remains distinct: the confirmed envelope excludes it while
        // the possible envelope retains it. Neither is a continuous-cell proof.
        const admitted=Math.min(r,step/2);
        possible[i]=position.decision==="NO"?-step/2:admitted;
        r=position.decision==="YES"?admitted:-step/2;
        f=m.fullExclusion?-step/2:Math.min(f,bits&2?step/2:-step/2);
      }else if(possible)possible[i]=r;
      if(possible)possible[i]=possible[i]>m.eps?possible[i]:Math.min(possible[i],0);
      A[i]=r>m.eps?r:Math.min(r,0);B[i]=f>m.eps?f:Math.min(f,0);i++;
    }
    const traced=!mask&&!m.yawFree&&lengths[2]>0;
    // Offline refinement places boundary vertices using the direct solver.
    // Keep the fast interactive grid distinct from the exported refined mesh.
    const refine=mask&&options.refine===true;
    const decide=(x,y,z)=>m.reach(x,y,z)< -m.eps?"NO":
      Position.decide(lengths,[x,y,z],stops,{maxBoxes:65536}).decision;
    const confirmedReach=Surface.extractGrid(A,extent,n,refine?
      {decide,iterations:7,mode:"confirmed",chordPasses:4}:undefined);
    const identical=positionLedger.unknown===0&&!confirmedReach.refinement?.unknown_probes;
    const possibleReach=!possible?null:identical?confirmedReach:
      Surface.extractGrid(possible,extent,n,refine?
        {decide,iterations:7,mode:"possible",chordPasses:0}:undefined);
    let reachable=confirmedReach;
    const fullPointing=m.fullExclusion||(mask&&policy?.suppressSampleMesh)?
      {vertices:[],faces:[],volume:0,area:0}
      :traced?lobes(m,n):Surface.extractGrid(B,extent,n);
    let positionStatus=m.requireIK?"NUMERICAL_WITNESS_RECONSTRUCTION":"APPROXIMATE_BOUNDARY";
    let unresolvedPosition=m.requireIK&&positionLedger.unknown>0
      ?"continuous wrist boxes without a witness remain UNKNOWN":null;
    let rawReach=null,establishedLowerBound=null;
    // A thin Cartesian grid is not repaired by relabeling the full-pointing
    // mesh as reach.  Preserve the raw candidate and, where possible, replace
    // it with a separately derived radial-heading lower-bound solid.
    if(!m.requireIK&&reachable.volume+1e-12<fullPointing.volume){
      rawReach=reachable;
      establishedLowerBound=radialHeadingLowerBound(m,n);
      if(establishedLowerBound)reachable=establishedLowerBound.mesh;
      positionStatus="ESTABLISHED_LOWER_BOUND";
      unresolvedPosition=establishedLowerBound?
        "complete reach exceeds the established radial-heading subset":
        "partial-only reach boundary was thinner than the Cartesian grid";
    }
    const blockers=mask?["CONTINUOUS_CELL_COVERAGE_NOT_CERTIFIED",
      "SHIFTED_REFINED_CONVERGENCE_NOT_ESTABLISHED"]:
      establishedLowerBound?["COMPLETE_REACH_NOT_ESTABLISHED"]:
      ["SHIFTED_REFINED_CONVERGENCE_NOT_ESTABLISHED"];
    if(mask&&(positionLedger.unknown||confirmedReach.refinement?.unknown_probes))blockers.push("UNKNOWN_ENVELOPE_DIFFERENCE");
    if(confirmedReach.refinement?.centroid_audit?.no)blockers.push("DIRECT_CENTROID_EXCLUSION");
    if(confirmedReach.refinement?.centroid_audit?.unknown)blockers.push("UNRESOLVED_CENTROID");
    const result={reachable,full_pointing:fullPointing,
      diagnostics:{sample_masks:mask?{directions:count,...(policy?.suppressSampleMesh?
        {legacy_full_nodes:legacySampledFullNodes}:null)}:null,raw_reach_mesh:rawReach,
        established_reach_lower_bound:establishedLowerBound,
        position_envelopes:mask?{confirmed:confirmedReach,possible:possibleReach,
          volume_gap:possibleReach.volume-confirmedReach.volume}:null}};
    const meta={...common,extent,step,
      position_solver:m.requireIK?"proximal distance and verified wrist solutions (no direction samples)":
        "analytic two-stop position field",
      position_status:positionStatus,position_unresolved:unresolvedPosition,
      position_ledger:m.requireIK?positionLedger:null,
      boundary_refinement:confirmedReach.refinement||null,
      reach_quantitative_status:mask?"BLOCKED":
        establishedLowerBound?"LOWER_BOUND_ONLY":"ESTIMATE_ONLY",
      reach_quantitative_blockers:blockers,
      full_status:m.fullExclusion?"PROVED_EMPTY":
        mask?"SAMPLED_CANDIDATE":"ANALYTICAL",
      full_exclusion:m.fiveStopExclusion?
        "Every target has a constructed heading requiring a forbidden wrist half-turn":
        m.lockedPitchExclusion?lockedReason:null,
      method:mask?"direct position witnesses; direction samples retained separately":
        "analytic two-stop fields, numerical boundary mesh",
      full_mesher:traced?"angular graphs clipped by radial and yaw constraints":"Cartesian marching tetrahedra",
      directions:mask?count:0,zero_measure:"Solid boundary only. Thin features and contacts may be absent."};
    return {...result,meta};
  }
  function obj(bundle,mode="combined") {
    const lines=["# URU pointing workspace","# "+JSON.stringify(bundle.meta)];
    let offset=1;
    for(const name of ["reachable","full_pointing"]){
      if(mode!=="combined"&&mode!==name)continue;
      if(bundle.meta.evidence_version&&name==="full_pointing"&&bundle.meta.full_status==="UNKNOWN"&&
          !bundle.meta.full_export){
        lines.push("# Full-pointing mesh withheld because coverage is unresolved");
        continue;
      }
      const mesh=bundle[name];
      const id=bundle.meta.evidence_version?(name==="reachable"?"reachable_estimate":name):
        bundle.meta.directions?(name==="reachable"?"any_hit_sample":"all_tested_candidate"):name;
      const withheld=name==="full_pointing"&&bundle.meta.full_export?.status==="WITHHELD";
      if(withheld)lines.push("# Full-pointing solid withheld: "+bundle.meta.full_export.reason);
      lines.push("g "+id);
      if(!withheld){
        for(const v of mesh.vertices)lines.push("v "+v.join(" "));
        for(const f of mesh.faces)lines.push("f "+(f[0]+offset)+" "+(f[1]+offset)+" "+(f[2]+offset));
        offset+=mesh.vertices.length;
      }
      for(const radius of mesh.contacts||[]){
        lines.push("g "+id+"_zero_volume_contact","# contact radius "+radius);
        if(!radius){lines.push("v 0 0 0","p "+offset++);continue;}
        for(let axis=0;axis<3;axis++){
          const loop=[];
          for(let j=0;j<128;j++){
            const v=[0,0,0];v[axis]=radius*Math.cos(j*Math.PI/64);v[(axis+1)%3]=radius*Math.sin(j*Math.PI/64);
            lines.push("v "+v.join(" "));loop.push(offset++);
          }
          lines.push("l "+loop.join(" ")+" "+loop[0]);
        }
      }
    }
    return lines.join("\n")+"\n";
  }
  return {profiles,version,validate,radial,fields,fullVolume,directions,masks,
    targetEvidence,combineTargetEvidence,build,obj};
});
