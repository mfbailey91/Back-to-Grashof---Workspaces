/* 02D.1 evidence policy. The 02C point solvers and legacy mesh path remain callable. */
(function(root,factory){
  "use strict";
  if(typeof module==="object"&&module.exports)
    module.exports=factory(require("./uru_model"),require("./uru_request"),
      require("./uru_position"),require("./uru_inverse"),require("./pointing_math"));
  else root.UruEvidence=factory(root.UruModel,root.UruRequest,root.UruPosition,
    root.UruInverse,typeof PointingMath==="object"?PointingMath:root.PointingMath);
})(globalThis,function(M,R,P,I,PM){
  "use strict";
  const version="uru-02d2-evidence-v1", rad=Math.PI/180;
  const authored=source=>source==="authored-decimal"||source==="authored-cardinal";
  const empty=()=>({vertices:[],faces:[],area:0,volume:0});
  const cardinals=[[1,0,0],[-1,0,0],[0,1,0],[0,-1,0],[0,0,1],[0,0,-1]];
  const stable=value=>JSON.stringify(value);
  const fixed=10n**36n, fixed2=fixed*fixed;
  const ceilDiv=(x,y)=>(x+y-1n)/y;

  const {anyTurn,decimalIntegers,lift}=P;

  function roundedTurn(limits){
    return limits.some(pair=>pair&&pair[1]-pair[0]>=360&&!anyTurn(pair));
  }

  function decimalRadiusSquared(point,radius){
    const {integers:[x,y,z,r]}=decimalIntegers([...point,radius]);
    return [x*x+y*y+z*z,r*r];
  }

  function compareRadius(point,radius,multiplier,divisor=1n){
    const [p2,r2]=decimalRadiusSquared(point,radius);
    const difference=p2*divisor**2n-r2*BigInt(multiplier)**2n;
    return difference<0n?-1:difference>0n?1:0;
  }

  function comparePointRadius(point,radius,source,multiplier=1){
    if(authored(source))return compareRadius(point,radius,multiplier);
    radius*=multiplier;
    const delta=Math.hypot(...point)-radius;
    const guard=64*Number.EPSILON*Math.max(radius,Math.hypot(...point));
    return Math.abs(delta)<=guard?null:Math.sign(delta);
  }

  // Machin's identity provides a directed enclosure of pi for the degree
  // conversion. Each term is enclosed before accumulation. The alternating
  // partial sums bound the infinite remainder at the last odd/even terms.
  function atanInterval(reciprocal){
    let lower=0n,upper=0n;
    for(let i=0n;i<=59n;i++){
      const power=2n*i+1n, divisor=power*reciprocal**power;
      const floor=fixed/divisor,ceil=ceilDiv(fixed,divisor);
      if(i%2n===0n){lower+=floor;upper+=ceil;}
      else{lower-=ceil;upper-=floor;}
      if(i===59n)return [lower,upper+ceil];
    }
    throw Error("arctangent enclosure did not terminate");
  }
  const atan5=atanInterval(5n),atan239=atanInterval(239n);
  const piInterval=[16n*atan5[0]-4n*atan239[1],16n*atan5[1]-4n*atan239[0]];

  function cosTaylor(x){
    let lower=fixed,upper=fixed,termLower=fixed,termUpper=fixed,evenUpper=fixed;
    for(let i=1n;i<=19n;i++){
      const divisor=fixed2*(2n*i-1n)*2n*i;
      termLower=termLower*x*x/divisor;
      termUpper=ceilDiv(termUpper*x*x,divisor);
      if(i%2n===0n){
        lower+=termLower;
        upper+=termUpper;
        evenUpper=upper;
      }else{
        lower-=termUpper;
        upper-=termLower;
      }
    }
    return [lower,evenUpper];
  }

  function cosineDegrees(numerator,denominator){
    if(numerator===60n*denominator)return [fixed/2n,fixed/2n];
    const divisor=180n*denominator;
    const lo=numerator*piInterval[0]/divisor,hi=ceilDiv(numerator*piInterval[1],divisor);
    return [cosTaylor(hi)[0],cosTaylor(lo)[1]].map(value=>value<0n?0n:value>fixed?fixed:value);
  }

  function wBands(c,cosine){
    const [lo,hi]=cosine.map(value=>8n*value);
    const innerLow=fixed-hi,innerHigh=fixed-lo;
    const outerLow=fixed+lo,outerHigh=fixed+hi;
    const transverseLow=65n*fixed2-hi*hi,transverseHigh=65n*fixed2-lo*lo;
    const upperLow=transverseLow<49n*fixed2?transverseLow:49n*fixed2;
    const upperHigh=transverseHigh<49n*fixed2?transverseHigh:49n*fixed2;
    const full=[],widths=[],contacts=[];
    const toRadius=x=>c*(Number(x)/Number(fixed));
    const toUpper=x=>c*Math.sqrt(Number(x)/Number(fixed2));
    function retain(lower,upper,width,contact){
      full.push([lower,upper]);widths.push(width);
      if(contact)contacts.push(lower);
    }
    if(innerLow>=0n)retain(0,toRadius(innerLow),toRadius(innerLow),innerLow===0n);
    if(hi<=2n*fixed)retain(c,c,0,true);
    const outerDifference=upperLow-outerHigh*outerHigh;
    if(outerDifference>=0n){
      const lower=toRadius(outerHigh),upper=toUpper(upperLow);
      const width=c*(Number(outerDifference)/Number(fixed2))/
        (Number(outerHigh)/Number(fixed)+Math.sqrt(Number(upperLow)/Number(fixed2)));
      retain(lower,upper,width,outerDifference===0n);
    }
    const endpointOpen=(innerLow<0n&&innerHigh>=0n)||
      (lo<=2n*fixed&&hi>2n*fixed)||
      (outerLow*outerLow<=upperHigh&&outerHigh*outerHigh>upperLow);
    return {full,widths,contacts,endpointOpen};
  }

  function pitchBirthEvent(lengths){
    if(P.pitchDescriptor(lengths,[null,null,null,null,[0,60]])?.kind!=="w-interior")return null;
    // At the birth, (1+8 cos A)^2 = 65-64 cos² A. The positive root
    // has 1+8 cos A < 7, so the transverse cap selects this equality.
    const root=Math.sqrt(129);
    return {kind:"SYMBOLIC_CONTACT",angle_expression:"acos((sqrt(129)-1)/16)",
      angle_degrees:Math.acos((root-1)/16)/rad,radius_expression:"c*(1+sqrt(129))/2",
      radius:lengths[2]*(1+root)/2,width:0,volume:0};
  }

  function theorem(lengths,limits){
    const descriptor=P.pitchDescriptor(lengths,limits);
    if(!descriptor||descriptor.kind==="locked-zero")return null;
    const {kind,sign,zero,alpha,angle}=descriptor;
    const pitch={kind,sign,zero,alpha,exact_angle:angle.map(String)};
    if(kind==="canonical-half")return {id:"half-pitch-reflection",restoreIdeal:true,
      reflectionSign:sign,pitch};
    const reach=P.pitchBand(lengths,limits,descriptor);
    if(!reach)return null;
    const [lo,hi]=cosineDegrees(...angle),c=lengths[2];
    return {id:"W-symmetric-pitch-"+alpha,angle:alpha,reach,pitch,
      birth_event:pitchBirthEvent(lengths),cosine:[String(lo),String(hi)],...wBands(c,[lo,hi])};
  }

  function pitchCoverage(rule,target,source,c){
    if(!rule.endpointOpen&&!rule.full.length)return "NO";
    const [tLow,tHigh]=rule.cosine.map(value=>8n*BigInt(value));
    const innerLow=fixed-tHigh,innerHigh=fixed-tLow;
    const outerLow=fixed+tLow,outerHigh=fixed+tHigh;
    const transverseLow=65n*fixed2-tHigh*tHigh,transverseHigh=65n*fixed2-tLow*tLow;
    const upperLow=transverseLow<49n*fixed2?transverseLow:49n*fixed2;
    const upperHigh=transverseHigh<49n*fixed2?transverseHigh:49n*fixed2;
    if(!authored(source)){
      const radius=Math.hypot(...target),guard=128*Number.EPSILON*Math.max(2*c,radius);
      if(rule.full.some(([lower,upper])=>(lower===0||radius>lower+guard)&&
          radius<upper-guard))return "YES";
      return rule.endpointOpen||rule.full.some(([lower,upper])=>
        radius>=lower-guard&&radius<=upper+guard)?"UNKNOWN":"NO";
    }
    const [p2,c2]=decimalRadiusSquared(target,c),scaled=p2*fixed2;
    const innerYes=innerLow>=0n&&scaled<=c2*innerLow**2n;
    const innerPossible=innerHigh>=0n&&scaled<=c2*innerHigh**2n;
    const foldedYes=p2===c2&&tHigh<=2n*fixed;
    const foldedPossible=p2===c2&&tLow<=2n*fixed;
    const outerYes=scaled>=c2*outerHigh**2n&&scaled<=c2*upperLow;
    const outerPossible=scaled>=c2*outerLow**2n&&scaled<=c2*upperHigh;
    return innerYes||foldedYes||outerYes?"YES":
      innerPossible||foldedPossible||outerPossible?"UNKNOWN":"NO";
  }

  function reflectedDirection(request,rule,authoredCoverage=false){
    const {lengths,target,direction,limits}=request, options=R.solverOptions(request);
    const {alpha,sign}=rule.pitch;
    const reduced=rule.restoreIdeal?M.profiles.free:[null,null,null,null,[-alpha,alpha]];
    let ideal=I.solve(lengths,target,direction,reduced,options);
    // The closed analytical condition establishes the authored contact.
    // The interval inverse may leave its stop contact open. In that case
    // try the ideal pose and require a legal lifted endpoint plus dual FK.
    if(authoredCoverage&&ideal.status!=="YES")ideal=I.solve(lengths,target,direction,M.profiles.free,options);
    if(ideal.status!=="YES")return ideal;
    const [q1,q2,q3,q4,q5]=ideal.q;
    const canonical=q5-2*Math.PI*Math.round(q5/(2*Math.PI));
    if(Math.abs(canonical)>Math.PI/2)
      return {status:"UNKNOWN",reason:"Canonical half-pitch witness unresolved",q:null};
    const reflected=sign*canonical<0?[q1+Math.PI,Math.PI-q2,-q3,-q4,-canonical]:
      [q1,q2,q3,q4,canonical];
    const q=reflected.map((angle,index)=>lift(angle,limits[index]));
    if(q.some(angle=>!Number.isFinite(angle)))
      return {status:"UNKNOWN",reason:"Reflected source lift unresolved",q:null};
    return verifyDirection(request,{...ideal,q,...I.forward(lengths,q),
      reason:"Reflected pitch source lift checked by forward kinematics"});
  }

  function verifyDirection(request,result){
    if(result.status!=="YES")return result;
    const {lengths,target,direction,limits}=request,{q}=result;
    const independent=P.independentPosition(lengths,q);
    const independentDirection=P.independentPosition([0,0,1],q);
    const delta=(left,right)=>Math.hypot(...left.map((value,index)=>value-right[index]));
    const independentError=delta(independent,target);
    const independentDirectionError=delta(independentDirection,direction);
    const positionError=delta(result.points[3],target),directionError=delta(result.direction,direction);
    const scale=lengths.reduce((sum,value)=>sum+value,0);
    const legal=q.every((value,index)=>!limits[index]||
      value>=limits[index][0]*rad&&value<=limits[index][1]*rad);
    if(!legal||Math.max(positionError,independentError)>2e-10*scale||
        Math.max(directionError,independentDirectionError)>2e-10)
      return {status:"UNKNOWN",reason:"Direction witness failed independent geometric replay",q:null};
    return {...result,positionError,directionError,independentError,independentDirectionError,
      residual:Math.max(positionError,independentError,directionError),
    };
  }

  function targetSource(request){
    return request.target_construction?.kind==="rational-xyz"?"authored-decimal":
      request.target_provenance;
  }

  function unresolvedShellContact(request,shell){
    const source=targetSource(request);
    return shell.exact&&!authored(source)&&shell.intervals[0].some(radius=>
      comparePointRadius(request.target,radius,source)===null);
  }

  function resolvedDirection(request,rule,contactOpen){
    const {lengths,target,direction,limits}=request;
    let checked=rule?.restoreIdeal?reflectedDirection(request,rule):
      verifyDirection(request,I.solve(lengths,target,direction,limits,R.solverOptions(request)));
    if(rule?.pitch?.kind==="w-interior"&&checked.status!=="YES"){
      const source=targetSource(request);
      const authoredCoverage=authored(source)&&authored(request.direction_provenance)&&
        pitchCoverage(rule,target,source,lengths[2])==="YES";
      const reflected=reflectedDirection(request,rule,authoredCoverage);
      if(reflected.status==="YES")checked=reflected;
    }
    // A replay residual cannot decide which side of a computed contact
    // was intended when no exact generating expression was supplied.
    return contactOpen&&checked.status==="YES"?
      {status:"UNKNOWN",reason:"Computed position contact unresolved",q:null}:checked;
  }

  function checkDirection(input){
    const request=R.create(input),{lengths,limits}=request;
    return resolvedDirection(request,theorem(lengths,limits),
      unresolvedShellContact(request,P.radialShell(lengths,limits)));
  }

  function pitchDirections(target,c){
    const r=Math.hypot(...target);
    if(!r)return cardinals;
    const u=target.map(x=>x/r),azimuth=Math.atan2(target[1],target[0]);
    const transverse=[-u[2]*Math.cos(azimuth),-u[2]*Math.sin(azimuth),Math.hypot(u[0],u[1])];
    if(r<=c)return [u,u.map(x=>-x),...cardinals];
    const axial=c/r,height=Math.sqrt((1-axial)*(1+axial));
    return [u,u.map(x=>-x),...[1,-1].map(sign=>
      u.map((x,i)=>x*axial+sign*transverse[i]*height)),...cardinals];
  }

  function independentExclusion(input){
    const request=R.create(input),{lengths,target,direction,limits}=request;
    if(limits.some(pair=>pair?.some(angle=>Math.abs(angle)>3600)))return null;
    // Normalize length before reconstructing the wrist center and triangles.
    // Decline near every singular stratum and near a stop. The production
    // inverse must independently return NO before the search accepts this.
    const scale=lengths.reduce((sum,x)=>sum+x,0);
    if(!Number.isFinite(scale)||scale<=0)return null;
    const [a,b,c]=lengths.map(value=>value/scale);
    const d=direction.map(x=>x/Math.hypot(...direction));
    const [x,y,z]=target.map((p,i)=>p/scale-c*d[i]);
    const horizontal=Math.hypot(x,y),radius=Math.hypot(x,y,z);
    const gap=Math.max(radius-a-b,Math.abs(a-b)-radius);
    if(gap>1e-9)return {kind:"RADIAL_GAP",verified:true,
      reason:"Wrist center lies outside the proximal radial range",gap_over_scale:gap};
    if(gap>=-1e-9||horizontal<1e-9)return null;
    const elbowCos=(radius*radius-a*a-b*b)/(2*a*b);
    if(Math.abs(elbowCos)>=1-1e-10)return null;
    const branches=[];
    let minimum=Infinity;
    for(const sign of [1,-1])for(const elbowSign of [1,-1]){
      const q1=Math.atan2(y,x)+(sign===1?0:Math.PI);
      const q3=elbowSign*Math.acos(elbowCos);
      const q2=Math.atan2(-z,sign*horizontal)-Math.atan2(b*Math.sin(q3),a+b*Math.cos(q3));
      const e=q2+q3,c1=Math.cos(q1),s1=Math.sin(q1),ce=Math.cos(e),se=Math.sin(e);
      const radial=d[0]*c1+d[1]*s1,tangent=-d[0]*s1+d[1]*c1;
      const u=radial*ce-d[2]*se,w=radial*se+d[2]*ce;
      const h=Math.hypot(u,tangent);
      if(h<1e-9)return null;
      const az=Math.atan2(tangent,u),el=Math.atan2(-w,h);
      for(const [sheet,q4,q5] of [[0,az,el],[1,az+Math.PI,Math.PI-el]]){
        const angles=[q1,q2,q3,q4,q5].map(q=>q/rad);
        const lifts=angles.map((angle,i)=>{
          if(anyTurn(limits[i]))return angle;
          const [lo,hi]=limits[i];
          return angle+360*Math.round(((lo+hi)/2-angle)/360);
        });
        const violations=lifts.map((angle,i)=>anyTurn(limits[i])?0:
          Math.max(0,limits[i][0]-angle,angle-limits[i][1]));
        minimum=Math.min(minimum,Math.max(...violations));
        branches.push({shoulder_sheet:sign,elbow_sign:elbowSign,wrist_sheet:sheet,
          angles_deg:angles,lifted_deg:lifts,violations_deg:violations});
      }
    }
    return minimum>1e-6?{kind:"REGULAR_BRANCHES",verified:true,
      reason:"Every one of eight independently reconstructed regular branches violates a stop",
      minimum_violation_deg:minimum,branches}:null;
  }

  function* challengeHeadings(target,c,count){
    const radial=Math.hypot(...target)>0;
    const controls=pitchDirections(target,c);
    if(radial){
      yield ["outward",controls[0]];
      yield ["inward",controls[1]];
      if(Math.hypot(...target)>c){
        yield ["transverse",controls[2]];
        yield ["transverse",controls[3]];
      }
    }else for(const d of cardinals)yield ["cardinal",d];
    for(let i=0;i<count;i++){
      const z=2*(i+.5)/count-1,r=Math.sqrt((1-z)*(1+z)),angle=i*2.399963229728653;
      yield ["spiral",[r*Math.cos(angle),r*Math.sin(angle),z]];
    }
  }

  function searchMissing(input,{spiralCount=128}={}){
    if(!Number.isInteger(spiralCount)||spiralCount<0||spiralCount>512)
      throw RangeError("Expected a spiral budget of 0 to 512 headings");
    const request=R.create(input);
    let attempted=0;
    for(const [method,direction] of challengeHeadings(request.target,request.lengths[2],spiralCount)){
      attempted++;
      const control={...request,direction,direction_provenance:"derived-control"};
      const result=I.solve(control.lengths,control.target,direction,control.limits,R.solverOptions(control));
      if(result.status!=="NO")continue;
      const check=independentExclusion(control);
      if(check)return {decision:"NO",reason:check.reason,direction,method,check,attempted};
    }
    return {decision:"UNKNOWN",reason:"No independently checked exclusion within the heading budget",
      direction:null,method:null,check:null,attempted};
  }

  function directionCheck(request,directions,wanted){
    for(const direction of directions){
      const control={...request,direction,direction_provenance:"derived-control"};
      const result=verifyDirection(control,I.solve(request.lengths,request.target,direction,request.limits,
        R.solverOptions(control)));
      if(result.status===wanted)return {direction,result};
    }
    return null;
  }

  function combine({position,requested_direction,coverage,alternateWitness,samplePassed=false}){
    const raw=position?.decision||"UNKNOWN";
    const requested=requested_direction?.status||"UNKNOWN";
    const covered=coverage?.decision==="YES";
    const excludesFull=coverage?.decision==="NO"||requested==="NO"||raw==="NO";
    const established=raw==="YES"||requested==="YES"||covered||alternateWitness?.result.status==="YES";
    const conflict=(raw==="NO"&&established)||(covered&&excludesFull);
    const result=conflict?"CONFLICT":raw==="NO"?"NO":established?"YES":"UNKNOWN";
    const classification=conflict?"CONFLICT":raw==="NO"?"NONE":covered?"FULL":
      established&&excludesFull?"PARTIAL":"UNKNOWN";
    const basis=conflict?"contradictory_evidence":raw!=="UNKNOWN"?"direct_position_solver":
      requested==="YES"?"verified_direction_witness":covered?"coverage_theorem":
      alternateWitness?"verified_alternate_direction_witness":
      "unresolved_position_search";
    return {classification,position:{decision:result,basis,direct_decision:raw,
      direct_reason:position?.reason||null},
      direction:{decision:requested,reason:requested_direction?.reason||null},
      requested_direction,coverage,alternate_witness:alternateWitness||null,sample_passed:samplePassed,
      full_layer:conflict?"QUARANTINED":covered?"CONFIRMED":excludesFull?"EXCLUDED":
        established&&samplePassed?"POSSIBLE":"OPEN",
      conflict:conflict?"Position, direction, or coverage proof contradicts verified evidence":null};
  }

  function key(request,options={}){
    const q=R.create(request),canonical=q.limits.map(domain=>{
      if(anyTurn(domain))return null;
      const turns=Math.floor(domain[0]/360);
      return domain.map(angle=>angle-360*turns);
    });
    return stable([version,R.decisionKey(q),q.geometry_id,canonical,
      options.method||"direct_position",options.budget??null,
      options.effectiveResolution??q.resolution,options.effectiveDirections??q.direction_count,
      options.coverageMode||q.coverage_mode||"theorem"]);
  }

  function assess(input,options={}){
    const request=options.section?input:R.create({...input,
      target_provenance:input.target_provenance||"unspecified"}),{lengths,target,limits}=request;
    const headingOnly=(options.coverageMode||request.coverage_mode)==="heading-only";
    const m=options.model||M.fields(lengths,limits),rule=headingOnly?null:
      options.rule===undefined?theorem(lengths,limits):options.rule;
    const source=targetSource(request);
    const shell=options.shell||P.radialShell(lengths,limits);
    const contactOpen=unresolvedShellContact(request,shell);
    const uncertainTurn=roundedTurn(limits);
    const analyticalSection=options.section&&!m.requireIK&&!rule&&!uncertainTurn?m.classify(target):null;
    let position=contactOpen?
      {decision:"UNKNOWN",reason:"Computed target near a locked-pitch shell contact requires exact provenance"}:
      m.reach(...target)<-m.eps?{decision:"NO",reason:"Outside the relaxed position envelope"}:
      analyticalSection==="NONE"?{decision:"NO",reason:"Analytical position exclusion"}:
      ["FULL","PARTIAL"].includes(analyticalSection)?{decision:"YES",reason:"Analytical position classification"}:
      P.decide(lengths,target,limits,{maxBoxes:options.budget});
    const directionEvidence=options.section?null:resolvedDirection(request,rule,contactOpen);
    let coverage=null,proof=null;
    if(m.fiveStopExclusion){
      proof=options.section?{reason:"Reviewed five-stop full exclusion"}:
        P.fiveStopFullExclusion(lengths,limits,target);
      coverage={decision:"NO",kind:"theorem",id:"reviewed-five-stops",
        reason:proof.reason,missing_direction:proof.missing_direction};
    }else if(m.lockedPitchExclusion){
      coverage={decision:"NO",kind:"theorem",id:"reviewed-locked-pitch",
        reason:"The reviewed meridian condition excludes full pointing"};
    }else if(rule?.restoreIdeal){
      const classification=PM.directionCoverage(...lengths,target).status.toUpperCase();
      if(classification==="FULL")coverage={decision:"YES",kind:"theorem",id:rule.id};
      else if(classification==="PARTIAL")coverage={decision:"NO",kind:"theorem",id:rule.id};
    }else if(rule){
      const decision=pitchCoverage(rule,target,source,lengths[2]);
      if(decision!=="UNKNOWN")coverage={decision,kind:"theorem",id:rule.id,
        reason:decision==="NO"?"Radial and transverse pitch conditions exclude full pointing":
          "The two-elbow test establishes a legal elbow for every heading at this radius"};
    }else if(!headingOnly&&position.decision!=="NO"){
      const classification=analyticalSection||m.classify(target,position);
      if(classification==="FULL"&&!uncertainTurn)
        coverage={decision:"YES",kind:"theorem",id:"reviewed-02c-coverage"};
      else if(classification==="PARTIAL")coverage={decision:"NO",kind:"point_classification",
        id:"reviewed-02c-point"};
      else if(classification==="NONE"&&position.decision==="UNKNOWN")
        position={decision:"NO",reason:"Outside the ideal or relaxed position envelope"};
    }
    const alternateWitness=!contactOpen&&position.decision==="UNKNOWN"&&coverage?.decision==="NO"&&
      directionEvidence?.status!=="YES"&&coverage.id==="reviewed-02c-point"?
      directionCheck(request,cardinals,"YES"):null;
    if(!options.section&&coverage?.decision==="NO"&&!coverage.missing_direction&&position.decision==="YES"){
      const missing=searchMissing(request,{spiralCount:0});
      if(missing.decision==="NO")coverage={...coverage,missing_direction:missing.direction,
        missing_reason:missing.reason,missing_check:missing.check};
    }
    const requestKey=options.section||options.omitRequestIdentity?null:key(request,options);
    return {...combine({position,requested_direction:directionEvidence,coverage,
      alternateWitness,samplePassed:options.samplePassed}),rawPosition:position,proof,
      request_key:requestKey,request_digest:requestKey===null?null:R.digest(requestKey),
      evidence_version:version};
  }

  function fullVolume(bundle,model){
    if(bundle.meta.full_status==="UNKNOWN")return null;
    if(bundle.meta.full_status==="PROVED_EMPTY")return 0;
    if(bundle.meta.bands)return bundle.meta.bands.full.reduce((sum,[lo,hi],i)=>
      sum+4*Math.PI*(bundle.meta.bands.full_widths?.[i]??hi-lo)*(hi*hi+hi*lo+lo*lo)/3,0);
    return M.fullVolume(model);
  }

  function legacySampleCensus(lengths,limits,n,count){
    const m=M.fields(lengths,limits),probe=M.masks(m,count);
    const step=2*(m.scale*1.035)/n;
    let legacyFullNodes=0;
    for(let k=-n/2;k<=n/2;k++)for(let j=-n/2;j<=n/2;j++)for(let i=-n/2;i<=n/2;i++){
      const point=[i*step,j*step,k*step];
      if(m.reach(...point)>0&&m.full(...point)>m.eps&&(probe(...point)&2))legacyFullNodes++;
    }
    return {directions:count,legacy_full_nodes:legacyFullNodes,display_status:"DIAGNOSTIC_ONLY"};
  }

  function build(lengths,limits,resolution=52,count=54,options={}){
    const rule=theorem(lengths,limits);
    const base=M.build(lengths,limits,resolution,count,{
      refine:options.refine,
      coveragePolicy:rule?.restoreIdeal?{restoreIdeal:true}:rule?
        {bands:{reachable:[[rule.reach.lower,rule.reach.upper]],full:rule.full,full_widths:rule.widths},
          contacts:rule.contacts,endpointOpen:rule.endpointOpen,proof:rule.id}:
        {suppressSampleMesh:true},
    });
    const unresolvedFull=base.meta.full_status==="SAMPLED_CANDIDATE"||
      (!rule&&roundedTurn(limits)&&base.meta.full_status!=="PROVED_EMPTY");
    const full=unresolvedFull?empty():base.full_pointing;
    const sampleMasks=rule?.angle===45||rule?.angle===60?
      legacySampleCensus(lengths,limits,resolution,count):base.diagnostics?.sample_masks;
    return {...base,full_pointing:full,diagnostics:{...base.diagnostics,sample_masks:sampleMasks},
      meta:{...base.meta,
      full_status:unresolvedFull?"UNKNOWN":base.meta.full_status,
      evidence_version:version,requested_directions:count,
      requested_resolution:options.requestedResolution??resolution,effective_resolution:resolution,
      coverage_theorem:rule?.id||null,pitch_descriptor:rule?.pitch||null,
      pitch_birth_event:rule?.birth_event||null,legacy_sample_mask:sampleMasks||null}};
  }

  return Object.freeze({version,key,theorem,pitchBirthEvent,assess,combine,build,fullVolume,independentExclusion,
    searchMissing,checkDirection});
});
