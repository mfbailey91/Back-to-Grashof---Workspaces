/* Revision-bound 02F.2 presentation state. All position grades arrive from verified records. */
(function(root,factory){
  "use strict";
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.Uru02F2State=api;
})(globalThis,()=>{
  "use strict";
  const defaults=[[-60,60],[-135,120],[15,145],[-165,165],[-165,165]];
  const statuses=new Set(["YES","NO","OPEN","CONFLICT"]);
  const clone=value=>JSON.parse(JSON.stringify(value));
  const expect=(test,message)=>{if(!test)throw new RangeError(message);};
  const plain=value=>value!==null&&typeof value==="object"&&!Array.isArray(value);
  function stable(value){
    if(Array.isArray(value))return "["+value.map(stable).join(",")+"]";
    if(plain(value))return "{"+Object.keys(value).sort().map(key=>JSON.stringify(key)+":"+stable(value[key])).join(",")+"}";
    return JSON.stringify(value);
  }
  function numeric(value){
    if(typeof value==="number")return value;
    if(typeof value!=="string"||!value.trim())return NaN;
    if(value.includes("/")){
      const split=value.split("/");
      return split.length===2&&split.every(x=>/^[+-]?\d+$/.test(x))?Number(split[0])/Number(split[1]):NaN;
    }
    return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(value)?Number(value):NaN;
  }
  const finite=(value,count)=>Array.isArray(value)&&value.length===count&&value.every(x=>Number.isFinite(numeric(x)));
  const vector=(a,b)=>finite(a,3)&&finite(b,3)&&a.every((v,i)=>numeric(v)===numeric(b[i]));
  const center=(i,n,L)=>L*(2*i+1-n)/n;
  const axisIndex=axis=>["x","y","z"].indexOf(axis);
  const span=grid=>grid.span==null?grid.abc.reduce((sum,x)=>sum+numeric(x),0):numeric(grid.span);
  const sameLattice=(a,b)=>a.axis===b.axis&&exactScalar(a.offset??0,b.offset??0)&&
    a.n===b.n&&(a.values&&b.values?stable(a.values)===stable(b.values):span(a)===span(b));
  function planeSpec(plane){
    const permitted=plain(plane)&&Object.keys(plane).every(k=>["axis","offset","n","span"].includes(k));
    expect(permitted&&["x","y","z","volume"].includes(plane.axis)&&[27,41].includes(plane.n)&&
      (plane.axis==="volume"?plane.offset===null:Number.isFinite(numeric(plane.offset)))&&
      (plane.span===undefined||(Number.isFinite(numeric(plane.span))&&numeric(plane.span)>0)),
      "Unsupported plane, resolution or sampling span.");
    return plane;
  }
  function position(grid,index,authored=false){
    const L=span(grid), n=grid.n;
    const at=i=>grid.values?.[i]??center(i,n,L);
    if(grid.axis==="volume")return [at(index%n),at(Math.floor(index/n)%n),at(Math.floor(index/n**2))];
    const fixed=axisIndex(grid.axis), result=[];
    let i=0;
    for(let axis=0;axis<3;axis++){
      if(axis===fixed)result.push(authored?grid.offset:numeric(grid.offset));
      else result.push(at(i++===0?index%n:Math.floor(index/n)));
    }
    return result;
  }
  function scalar(text){
    const value=String(text).trim();
    expect(Number.isFinite(numeric(value)),"Enter a finite physical limit.");
    const integer=Number(value);
    return Number.isSafeInteger(integer)&&String(integer)===value?integer:value;
  }
  function fractions(value){
    const text=String(value);
    if(text.includes("/")){
      const [left,right]=text.split("/").map(x=>BigInt(x));
      expect(right!==0n,"Physical scalar has a zero denominator.");
      return right<0n?[-left,-right]:[left,right];
    }
    const match=text.match(/^([+-]?)(\d*)(?:\.(\d*))?(?:e([+-]?\d+))?$/i);
    expect(match&&Math.abs(Number(match[4]||0))<=400&&text.length<240,"Unsupported decimal precision.");
    const places=(match[3]||"").length-Number(match[4]||0);
    const base=BigInt((match[1]==="-"?"-":"")+((match[2]||"")+(match[3]||"")||"0"));
    return places<0?[base*10n**BigInt(-places),1n]:[base,10n**BigInt(places)];
  }
  const binary=new DataView(new ArrayBuffer(8));
    function exactNumber(value){
      binary.setFloat64(0,value,false);
      const bits=binary.getBigUint64(0,false);
      const mantissa=bits&0xfffffffffffffn;
      const exponent=Number((bits>>52n)&0x7ffn);
      const sign=bits>>63n?-1n:1n;
      const fraction=sign*(mantissa+(exponent?0x10000000000000n:0n));
      const shift=BigInt(exponent?exponent-1075:-1074);
      return shift>=0n?[fraction<<shift,1n]:[fraction,1n<<-shift];
    }
    function exactScalar(a,b){
      if(!Number.isFinite(numeric(a))||!Number.isFinite(numeric(b)))return false;
      if(a===b)return true;
      if(typeof a==="number"&&typeof b==="number")return false;
      const [p,q]=typeof a==="number"?exactNumber(a):fractions(a);
      const [x,y]=typeof b==="number"?exactNumber(b):fractions(b);
      return p*y===q*x;
    }
    const exactVector=(a,b)=>finite(a,3)&&finite(b,3)&&a.every((v,i)=>exactScalar(v,b[i]));
    function ordered(a,b){
    const [p,q]=fractions(a),[x,y]=fractions(b);
    return p*y<=q*x;
  }
  function simple(domain){return finite(domain,2);}
  function checkProfile(stops,angles={}){
    expect(Array.isArray(stops)&&stops.length===5,"Exactly five physical domains are required.");
    expect(plain(angles)&&Object.keys(angles).every(k=>["units","signs","offsets"].includes(k)),"Unsupported calibration.");
    if(angles.units!==undefined)expect(["degrees","radians"].includes(angles.units),"Unknown angle units.");
    if(angles.signs!==undefined)expect(Array.isArray(angles.signs)&&angles.signs.length===5&&
      angles.signs.every(x=>x===1||x===-1),"Expected five axis signs of ±1.");
    if(angles.offsets!==undefined)expect(finite(angles.offsets,5),"Expected five finite calibration offsets.");
    for(const item of stops){
      if(item===null)continue;
      const parts=simple(item)?[item]:item;
      expect(Array.isArray(parts)&&parts.length&&parts.every(simple),"Invalid lifted physical domain.");
      parts.forEach(p=>expect(ordered(p[0],p[1]),"Lower stop must be no greater than its upper stop."));
      for(let i=1;i<parts.length;i++)expect(ordered(parts[i-1][1],parts[i][0]),"Order disjoint components without overlaps.");
    }
  }
  const PI_LO=fractions("3.14159265358979323846264338327950288");
  const PI_HI=fractions("3.14159265358979323846264338327950289");
  const compareFraction=([a,b],[c,d])=>a*d-c*b;
  const subtractFraction=([a,b],[c,d])=>[a*d-c*b,b*d];
  const addFraction=([a,b],[c,d])=>[a*d+c*b,b*d];
  const floorRatio=(a,b)=>(a-(a<0n?b-1n:0n))/b;
  function phase([value,denominator],radians){
    if(!radians)return {
      half:floorRatio(value,denominator*180n),seam:value%(denominator*180n)===0n
    };
    const limits=[PI_LO,PI_HI].map(([n,d])=>floorRatio(value*d,denominator*n));
    expect(limits[0]===limits[1],"Q3 touches an unresolved radian boundary. Use the signed inspector.");
    return {half:limits[0],seam:value===0n};
  }
  function literalFraction([n,d]){
    let a=n<0n?-n:n,b=d;
    while(b!==0n)[a,b]=[b,a%b];
    const numerator=n/a,denominator=d/a;
    if(denominator===1n){
      const value=Number(numerator);
      return Number.isSafeInteger(value)?value:String(numerator);
    }
    return String(numerator)+"/"+String(denominator);
  }
  function restrictElbow(domain,angles,elbow){
    if(elbow==="restore")return clone(domain);
    expect(elbow==="positive"||elbow==="negative","Unknown elbow restriction.");
    expect(domain!==null,"Unrestricted Q3 needs infinitely many lifted intervals. Use the signed inspector.");
    const radians=angles.units==="radians",sign=BigInt(angles.signs?.[2]??1);
    const scalarRatio=value=>radians&&typeof value==="number"?exactNumber(value):fractions(value);
    const offset=angles.offsets?.[2]??0, zero=scalarRatio(offset);
    const source=value=>{
      const [n,d]=subtractFraction(scalarRatio(value),zero);
      return {value,angle:[n*sign,d]};
    };
    const boundary=half=>{
      expect(!radians||half===0n,"Exact radian Q3 boundary cannot be written as a rational stop. Use the signed inspector.");
      return half===0n?offset:literalFraction(addFraction(zero,[sign*180n*half,1n]));
    };
    const admitted=[];
    for(const part of simple(domain)?[domain]:domain){
      const [lo,hi]=(sign===1n?part:part.slice().reverse()).map(source);
      const first=phase(lo.angle,radians),last=phase(hi.angle,radians);
      expect(last.half-first.half<=512n,"Q3 has too many half-turns for a checked filter. Use the signed inspector.");
      for(let half=first.half-1n;half<=last.half;half++){
        const accepted=(half%2n===0n)===(elbow==="positive");
        if(!accepted||(half<first.half&&!first.seam))continue;
        const low=half<=first.half?lo.value:
          half===last.half&&last.seam?hi.value:boundary(half);
        const high=half>=last.half||half+1n===last.half&&last.seam?hi.value:
          half+1n===first.half&&first.seam?lo.value:boundary(half+1n);
        admitted.push(sign===1n?[low,high]:[high,low]);
      }
    }
    expect(admitted.length,"No legal "+elbow+" elbow in the authored Q3 domain.");
    const order=(a,b)=>compareFraction(scalarRatio(a),scalarRatio(b));
    admitted.sort((a,b)=>order(a[0],b[0])<0n?-1:order(a[0],b[0])>0n?1:0);
    const merged=[];
    for(const part of admitted){
      const tail=merged.at(-1);
      if(!tail||order(tail[1],part[0])<0n)merged.push(part);
      else if(order(tail[1],part[1])<0n)tail[1]=part[1];
    }
    expect(merged.length===1||merged.every(part=>order(part[0],part[1])<0n),
      "The physical Q3 profile cannot mix isolated contacts and other intervals. Use the signed inspector.");
    const old=simple(domain)?[domain]:domain;
    if(stable(old)===stable(merged))return clone(domain);
    return merged.length===1?merged[0]:merged;
  }
  const pointwise=()=>globalThis.Uru02F3UI?.active()===true;
  const pointwiseStudy="uru.02f3a.study.v1",atlasStudy="uru.02f4a.study.v2",compactStudy="uru.02f4b.study.v3";
  const studyVersion="uru.02f2a.study.v1";
  const pointEvidenceFields=["request_id","profile_id","calculation_id","evidence_hash","direction_evidence_hash","engine"];
  function checkStudyEvidence(schema,evidence){
    if(evidence===undefined||![pointwiseStudy,atlasStudy,compactStudy].includes(schema))return;
    const extras=schema===compactStudy?["point_json","witness_id"]:["sphere_json","receipt_json","point_json","witness_id"];
    expect(plain(evidence)&&Object.keys(evidence).every(k=>[...pointEvidenceFields,...extras].includes(k)),
      "Unexpected study evidence attachment.");
    expect(pointEvidenceFields.every(k=>typeof evidence[k]==="string"&&evidence[k].trim()),
      "Missing checked study evidence identity.");
    if(schema!==compactStudy)
      expect(["sphere_json","receipt_json"].every(k=>typeof evidence[k]==="string"&&evidence[k].trim()&&evidence[k].length<=16*1024*1024),
        "Missing or invalid checked position and sphere evidence.");
    if(schema!==pointwiseStudy||Object.hasOwn(evidence,"point_json"))
      expect(typeof evidence.point_json==="string"&&evidence.point_json.trim(),"Missing canonical point evidence.");
    if(Object.hasOwn(evidence,"witness_id"))
      expect(evidence.witness_id===null||studyDigest(evidence.witness_id),"Invalid saved witness identity.");
  }
  const headingValid=value=>finite(value,3)&&Math.hypot(...value.map(numeric))>0 ||
    pointwise()&&Boolean(globalThis.Uru02F3UI.vector(value));
  const studyDigest=value=>typeof value==="string"&&/^[0-9a-f]{64}$/.test(value);
  function studySelection(value){
    if(value===undefined)return undefined;
    expect(plain(value)&&studyDigest(value.request_id)&&studyDigest(value.calculation_id)&&
      studyDigest(value.witness_id)&&(value.direction_evidence_hash===undefined||studyDigest(value.direction_evidence_hash)),
      "Invalid saved assembly identity.");
    const {request_id,calculation_id,witness_id,direction_evidence_hash}=value;
    return {request_id,calculation_id,witness_id,...(direction_evidence_hash?{direction_evidence_hash}:{})};
  }
  function studyGrid(value,plane,mode){
    if(value===undefined)return undefined;
    const total=plane.n**(mode==="volume"?3:2);
    const gridId=id=>studyDigest(id)||typeof id==="string"&&/^slice:[0-9a-f]{64}:[xyz]:[0-9]+$/.test(id);
    expect(plain(value)&&gridId(value.id)&&studyDigest(value.ideal_id)&&value.total===total&&
      value.order==="xyz-increasing-first-axis-fast"&&Array.isArray(value.completed_ranges)&&
      (value.grid_calculation_id===undefined||studyDigest(value.grid_calculation_id))&&
      (value.reference_calculation_id===undefined||studyDigest(value.reference_calculation_id))&&
      (value.reference_id===undefined||gridId(value.reference_id)), "Invalid saved grid identity.");
    const ranges=value.completed_ranges;
    expect(ranges.every((r,i)=>Array.isArray(r)&&r.length===2&&r.every(Number.isInteger)&&
      r[0]>=0&&r[0]<r[1]&&r[1]<=total&&(i===0||ranges[i-1][1]<r[0])), "Invalid saved grid completion ranges.");
    const {id,ideal_id,order,completed_ranges,reference_id,grid_calculation_id,reference_calculation_id}=value;
    return {id,ideal_id,order,total,completed_ranges,...(reference_id?{reference_id}:{}),
      ...(grid_calculation_id?{grid_calculation_id}:{}),...(reference_calculation_id?{reference_calculation_id}:{})};
  }
  function studyIdentities(value){
    if(value===undefined)return undefined;
    expect(plain(value)&&(value.schema==="uru.02f2a.identities.v1"||pointwise()&&["uru.02f3.identities.v1","uru.02f3a.identities.v1"].includes(value.schema))&&
      [value.solver,value.proof_suite].every(item=>typeof item==="string"&&item.length>0&&item.length<=150)&&
      ["physical_request_id","authored_request_id","position_calculation_id","full_pointing_id"]
        .every(key=>studyDigest(value[key])),"Invalid saved point calculation identities.");
    const {schema,solver,proof_suite,physical_request_id,authored_request_id,
      position_calculation_id,full_pointing_id,selected_heading_id,selected_ray}=value;
    if(["uru.02f3.identities.v1","uru.02f3a.identities.v1"].includes(schema)){
      expect(value.direction_solver===(schema==="uru.02f3a.identities.v1"?"02F3A.1":"02F3.1")&&(selected_heading_id===null?selected_ray===null:
        studyDigest(selected_heading_id)&&Boolean(globalThis.Uru02F3UI.vector(selected_ray))),"Invalid versioned exact ray.");
      return clone({schema,solver,proof_suite,physical_request_id,authored_request_id,position_calculation_id,
        full_pointing_id,selected_heading_id,selected_ray,direction_solver:value.direction_solver});
    }
    const ratio=part=>typeof part==="string"&&part.length<=1500&&/^-?[0-9]+(?:\/[1-9][0-9]*)?$/.test(part);
    expect(selected_heading_id===null?selected_ray===null:studyDigest(selected_heading_id)&&plain(selected_ray)&&
      selected_ray.schema==="uru.02f2a.normalized-ray.v1"&&Array.isArray(selected_ray.ratios)&&selected_ray.ratios.length===3&&
      selected_ray.ratios.every(ratio)&&ratio(selected_ray.norm_squared),"Invalid saved exact ray identity.");
    const ray=selected_ray&&{schema:selected_ray.schema,ratios:selected_ray.ratios,norm_squared:selected_ray.norm_squared};
    return {schema,solver,proof_suite,physical_request_id,authored_request_id,position_calculation_id,
      full_pointing_id,selected_heading_id,selected_ray:ray};
  }
  function readStudy(raw){
    expect(plain(raw)&&(["uru.02f2.study.v1",studyVersion].includes(raw.schema)||pointwise()&&[pointwiseStudy,atlasStudy,compactStudy,"uru.02f3.study.v1"].includes(raw.schema))&&plain(raw.input)&&plain(raw.view)&&
      plain(raw.policy)&&raw.policy.assisted===false,"Unsupported study schema or calculation policy.");
    if([pointwiseStudy,atlasStudy,compactStudy].includes(raw.schema)){
      expect(Object.keys(raw.policy).length===1,"Unexpected study policy.");
      expect(Object.keys(raw.input).every(k=>["abc","p","stops","heading","angles","units"].includes(k)),
        "Unexpected physical study input.");
    }
    checkStudyEvidence(raw.schema,raw.evidence);
    const atlas=raw.atlas!=null&&globalThis.Uru02F4UI?.active()?globalThis.Uru02F4UI.meta(raw.atlas):undefined;
    const {abc,p,stops,heading,angles={},units="model"}=raw.input;
    expect(finite(abc,3)&&numeric(abc[0])>0&&numeric(abc[1])>0&&numeric(abc[2])>=0&&finite(p,3),
      "Expected positive link lengths and a finite target.");
    expect(units==="model","Unknown physical length units.");
    checkProfile(stops,angles);
    if(heading!=null)expect(headingValid(heading),"Expected a nonzero heading.");
    const {plane,layer,mode,camera,clip}=raw.view;
    expect(clip===undefined||typeof clip==="boolean","Invalid saved section clip.");
    planeSpec(plane);
    const selection=studySelection(raw.selection),grid=studyGrid(raw.grid,plane,mode);
    const identities=studyIdentities(raw.identities);
    expect(["combined","reachable","full_pointing","removed","open"].includes(layer)&&
      ["section","volume"].includes(mode),"Unsupported display layer or sample view.");
    if(camera!==undefined)expect(plain(camera)&&[camera.azimuth,camera.elevation,camera.zoom].every(Number.isFinite)&&camera.zoom>0,
      "Unsupported workspace camera.");
    let reference;
    if(raw.reference!=null){
      expect(plain(raw.reference),"Invalid reference profile.");
      const ref=raw.reference;
      checkProfile(ref.stops,ref.angles??{});
      expect(ref.abc===undefined||(finite(ref.abc,3)&&numeric(ref.abc[0])>0&&numeric(ref.abc[1])>0&&numeric(ref.abc[2])>=0),
        "Invalid reference geometry.");
      reference={...(ref.abc?{abc:ref.abc}:{}),stops:ref.stops,...(ref.angles?{angles:ref.angles}:{})};
    }
    return clone({schema:raw.schema,input:{abc,p,stops,...(heading===undefined?{}:{heading}),
      ...(Object.keys(angles).length?{angles}:{}),...(raw.input.units===undefined?{}:{units})},
      view:{plane,layer,mode,...(clip===undefined?{}:{clip}),...(camera===undefined?{}:{camera:{azimuth:camera.azimuth,elevation:camera.elevation,zoom:camera.zoom,
        ...(Array.isArray(camera.nativeAngles)&&camera.nativeAngles.length===2&&camera.nativeAngles.every(Number.isFinite)&&
          camera.nativeAngles.every((v,i)=>v*Math.PI/180===[camera.azimuth,camera.elevation][i])?
          {nativeAngles:camera.nativeAngles}:{})}})},
      ...(reference?{reference}:{}),...(selection?{selection}:{}),...(grid?{grid}:{}),
      ...(identities?{identities}:{}),...(atlas?{atlas}:{}),policy:{assisted:false}});
  }
  function getDisplay(row){
    if(!row)return "MISSING";
    if(typeof row.ideal==="boolean"&&!row.ideal)return "OUTSIDE_IDEAL";
    return row.status;
  }
  function pairs(current,reference){
    const gains=[],lost=[],retained=[],stillExcluded=[],unresolved=[];
    const matches=reference&&sameLattice(current.grid,reference.grid);
    if(!matches)return {gains,lost,retained,stillExcluded,unresolved,comparable:false};
    current.rows.forEach((row,i)=>{
      const old=reference.rows[i];
      if(!row||!old||!exactVector(row.p,old.p)){unresolved.push(i);return;}
      if(!row.ideal||!old.ideal)return;
      if(row.status==="YES"&&old.status==="NO")gains.push(i);
      else if(row.status==="NO"&&old.status==="YES")lost.push(i);
      else if(row.status==="YES"&&old.status==="YES")retained.push(i);
      else if(row.status==="NO"&&old.status==="NO")stillExcluded.push(i);
      else unresolved.push(i);
    });
    return {gains,lost,retained,stillExcluded,unresolved,comparable:true};
  }
  function counts(section){
    const summary={YES:0,NO:0,OUTSIDE_IDEAL:0,OPEN:0,CONFLICT:0,MISSING:0};
    const occupied=section.rows.filter(Boolean).length;
    summary.MISSING=section.grid.total-occupied;
    section.rows.forEach(row=>{if(row)summary[getDisplay(row)]++;});
    return summary;
  }
  const identity=key=>typeof key==="string"&&key.length>=20;
  function rowSpec(row,query){
    expect(plain(row)&&exactVector(row.p,query.p)&&statuses.has(row.status),"Response belongs to a different position.");
    for(const key of ["request_id","profile_id","calculation_id","evidence_hash"])
      expect(identity(row[key]),"Unbound position response.");
    expect(statuses.has(row.strict_status)&&typeof row.method==="string","Missing strict grade or method.");
  }
  function sectionSpec(response,query){
    const {grid, rows}=response??{};
    expect(plain(grid)&&Number.isInteger(grid.total)&&grid.total===(query.axis==="volume"?query.n**3:query.n**2)
      &&grid.axis===query.axis&&grid.n===query.n&&exactScalar(grid.offset??0,query.offset??0)
      &&stable(grid.span)===stable(query.span)&&exactVector(grid.abc,query.abc)&&Array.isArray(rows)&&typeof response.complete==="boolean"
      && identity(grid.profile_id),"Grid response has a different geometry or inventory.");
    expect(stable(grid.stops)===stable(query.stops)&&stable(grid.angles??{})===stable(query.angles??{}),
      "Grid response belongs to a different authored profile.");
    if(response.offlineReplay===false)expect(grid.calculation_suite==="02F2A.1"&&
      identity(grid.grid_calculation_id)&&identity(grid.reference_calculation_id)&&
      grid.grid_calculation_id!==grid.reference_calculation_id,"Grid calculation version is missing or stale.");
    if(grid.values!==undefined)expect(finite(grid.values,grid.n)&&grid.values.every((v,i)=>
      i===0||numeric(grid.values[i-1])<numeric(v)),"Unexpected grid center coordinates.");
    const assigned=new Set();
    rows.forEach(row=>{
      expect(Number.isInteger(row.index)&&row.index>=0&&row.index<grid.total&&!assigned.has(row.index)&&
        row.profile_id===grid.profile_id&&typeof row.ideal==="boolean","Invalid grid row identity.");
      assigned.add(row.index);
      rowSpec(row,{p:position(grid,row.index,true)});
    });
    return response;
  }
  function csv(section,reference){
    const changes=pairs(section,reference);
    const gained=new Set(changes.gains),lost=new Set(changes.lost);
    const header=["index","x","y","z","position_status","strict_status","pose_status","coverage","method","source_stage",
      "physical_id","profile_id","calculation_id","evidence_hash","reference_status","reference_profile_id","difference",
      "current_stops","reference_stops","current_abc","reference_abc","current_calibration","reference_calibration"];
    const encode=value=>{
      const text=value==null?"":plain(value)||Array.isArray(value)?JSON.stringify(value):String(value);
      return /[",\r\n]/.test(text)?'"'+text.replaceAll('"','""')+'"':text;
    };
    function line(index){
      const row=section.rows[index],old=changes.comparable?reference.rows[index]:null;
      const difference=gained.has(index)?"gained":lost.has(index)?"lost":
        !row||!old||!exactVector(row.p,old.p)||["OPEN","CONFLICT"].includes(row.status)||
          ["OPEN","CONFLICT"].includes(old.status)?"unresolved":
          row.ideal!==old.ideal?"outside_shared_ideal":"unchanged";
      return [index,...(row?.p??position(section.grid,index,true)),getDisplay(row),row?.strict_status,row?.pose_status,row?.coverage,
        row?.method,row?.source_stage,row?.request_id,section.grid.profile_id,row?.calculation_id,row?.evidence_hash,
        old?getDisplay(old):null,changes.comparable?reference.grid.profile_id:null,difference,section.grid.stops,
        changes.comparable?reference.grid.stops:null,section.grid.abc,changes.comparable?reference.grid.abc:null,
        section.grid.angles??{},changes.comparable?reference.grid.angles??{}:null].map(encode).join(",");
    }
    return header.join(",")+"\r\n"+Array.from({length:section.grid.total},(_,i)=>line(i)).join("\r\n")+"\r\n";
  }
  function canonicalQuery(value){
    const x={...value};
    delete x.revision; delete x.selection; delete x.job; delete x.start; delete x.count;
    if(!x.angles||!Object.keys(x.angles).length)delete x.angles;
    return stable(x);
  }
  function transport(readReplay,protocol=globalThis.location?.protocol,api="02f2"){
    const replay=readReplay?.();
    const replayPoints=new Map((replay?.points??[]).map(row=>[canonicalQuery(row.request),row.record]));
    const replayGrids=new Map((replay?.grids??[]).map(row=>[canonicalQuery(row.request),row.response]));
    return async function send(name,body,signal){
      if(protocol==="file:"){
        if(name==="cancel")return {canceled:true};
        const key=canonicalQuery(name==="point"?body.request:body);
        const selected=name==="point"?replayPoints.get(key):replayGrids.get(key);

        if(!selected){
          if(name==="point"&&typeof replay?.openPoint==="function"){
            const record=await replay.openPoint(body.request);
            if(record)return {record,revision:body.revision,selection:body.selection};
          }
          if(name==="grid"&&typeof replay?.openGrid==="function"){
            const chunk=await replay.openGrid(body);
            if(chunk)return {...chunk,revision:body.revision,job:body.job,offlineReplay:true};
          }
          throw new Error("Calculation required. Launch the local service or export the exact request.");
        }
        if(name==="point")return {record:clone(selected),revision:body.revision,selection:body.selection};
        const start=body.start??0, length=body.count??selected.grid.total;
        const rows=selected.rows.filter(row=>row.index>=start&&row.index<start+length);
        return {...selected,rows:clone(rows),start,revision:body.revision,job:body.job,
          complete:start+rows.length===selected.grid.total};
      }
      const response=await fetch("/api/"+api+"/"+name,{
        method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...body,numeric:"binary64"}),
        signal,keepalive:name==="cancel"
      });
      if(!response.ok){
        let reason="";
        try{reason=(await response.json()).error??"";}catch{}
        throw new Error(reason||"Calculation required. The local service is unavailable.");
      }
      return {...await response.json(),offlineReplay:false};
    };
  }
  function create({abc,p,stops=defaults,angles={},heading=null,plane={axis:"x",offset:0,n:27},reference,pointOnly=false},send,change){
    checkProfile(stops,angles);
    planeSpec(plane);
    let revision=0,selection=0,gridRevision=0,jobSerial=0;
    const session=globalThis.crypto.getRandomValues(new Uint32Array(3)).join("-");
    let pinFlight=null,gridFlight=null,referenceFlight=null;
    let priority=null;
    const memory=new Map();
    let subscribers=change;
    const data={abc:clone(abc),p:clone(p),stops:clone(stops),angles:clone(angles),plane:clone(plane),heading:clone(heading),
      record:null,headingRecord:null,coverageRecord:null,section:null,reference:null,
      referenceInput:clone(reference?{abc,...reference}:{abc,stops,...(Object.keys(angles).length?{angles}:{})}),
      referenceState:"idle",prior:null,elbowEnvelope:null,pinState:"idle",headingState:"idle",gridState:"idle",pinError:"",headingError:"",gridError:""};
    const view=()=>({...data,revision,selection,gridRevision});
    const emit=()=>subscribers?.(view());
    const profile=()=>({abc:clone(data.abc),stops:clone(data.stops),...(Object.keys(data.angles).length?{angles:clone(data.angles)}:{})});
    const pointRequest=()=>({...profile(),p:clone(data.p),...(data.heading===null?{}:{heading:clone(data.heading)})});

    const gridKey=(source,spec)=>stable([source.abc,source.stops,source.angles??{},spec.axis,spec.offset,spec.n,spec.span??null]);
    function retain(map,key,value,max){
      map.delete(key);
      map.set(key,value);
      while(map.size>max)map.delete(map.keys().next().value);
    }
    function remember(){
      if(data.section)retain(memory,gridKey(profile(),data.plane),data.section,8);
    }
    const stored=(source,spec)=>memory.get(gridKey(source,spec));
    const stop=flight=>flight?.controller.abort();
    function stopGrid(){
      const flight=gridFlight;
      if(!flight)return;
      gridFlight=null;
      stop(flight);
      if(flight.job)void send("cancel",{job:flight.job}).catch(()=>{});
    }
    function stopReference(){
      const flight=referenceFlight;
      referenceFlight=null;
      if(flight){
        stop(flight);
        void send("cancel",{job:flight.job}).catch(()=>{});
      }
    }
    function useReference(){
      stopReference();
      data.referenceInput=profile();
      data.referenceState="idle";
      if(data.section?.complete)remember();
      return compare();
    }
    async function compare(){
      stopReference();
      const source=data.referenceInput, plane=data.plane;
      data.reference=null;
      if(!sameLattice({...data, ...plane},{...source,...plane})){
        data.referenceState="unmatched";emit();return;
      }
      const available=stored(source,plane);
      if(available?.complete){data.reference=available;data.referenceState="ready";emit();return;}
      const job="reference:"+session+":"+revision+":"+gridRevision+":"+(++jobSerial);
      const task=referenceFlight={job,controller:new AbortController()};
      const request={...source,...plane,revision,job};
      data.referenceState="pending";emit();
      const total=plane.n**(plane.axis==="volume"?3:2), limit=plane.axis==="volume"?plane.n**2:192;
      const rows=[];
      let grid;
      try{
        for(let start=0;start<total;start+=limit){
          const count=Math.min(total-start,limit);
          const response=await send("grid",{...request,start,count},task.controller.signal);
          if(task!==referenceFlight)return;
          expect(response.revision===revision&&response.job===job&&response.start===start&&
            response.rows?.length===count&&!response.canceled,"Stale reference response.");
          const out=sectionSpec(response,request);
          if(grid)expect(grid.grid_id===out.grid.grid_id&&grid.ideal_id===out.grid.ideal_id&&
            grid.reference_calculation_id===out.grid.reference_calculation_id,"Mismatched reference grid.");
          grid=out.grid;
          expect(out.rows.every((row,i)=>row.index===start+i),"Invalid reference center sequence.");
          rows.push(...out.rows);
        }
        const reference={grid,rows,start:0,complete:true};
        retain(memory,gridKey(source,plane),reference,8);
        data.reference=reference;
        data.referenceState="ready";
      }catch(error){
        if(task!==referenceFlight||isAbort(error))return;
        data.referenceState="unavailable";
      }finally{
        if(task===referenceFlight){referenceFlight=null;emit();}
      }
    }
    const isAbort=error=>error?.name==="AbortError";
    async function pin(keepPosition=false){
      stop(pinFlight);
      const task=pinFlight={revision,selection,controller:new AbortController()};
      const request=pointRequest();
      const active=()=>task===pinFlight&&revision===task.revision&&selection===task.selection;
      if(!keepPosition){data.pinState="pending";data.pinError="";}
      data.headingRecord=null;
      data.headingState=request.heading?"pending":"idle";data.headingError="";emit();
      function verifyRecord(record,query,live){
        rowSpec(record,query);
        if(data.section)expect(record.profile_id===data.section.grid.profile_id,"Point and grid have different physical profiles.");
        expect(plain(record.receipt)&&typeof record.receipt_json==="string"&&
          stable(JSON.parse(record.receipt_json))===stable(record.receipt),"No canonical checked point receipt.");
        if(live||record.identities){
          const original=record.receipt.parent_receipt??record.receipt;
          const authored=original.request?.authored, ids=record.identities;
          expect(authored&&exactVector(authored.abc,query.abc)&&exactVector(authored.p,query.p)&&
            stable(authored.stops)===stable(query.stops)&&stable(authored.angles??{})===stable(query.angles??{}),
            "Point response belongs to a different authored physical request.");
          expect(ids?.schema===(pointOnly?"uru.02f3a.identities.v1":"uru.02f2a.identities.v1")&&ids.physical_request_id===record.request_id&&
            ids.position_calculation_id===record.calculation_id&&identity(ids.authored_request_id)&&
            identity(ids.full_pointing_id)&&(query.heading?identity(ids.selected_heading_id)&&plain(ids.selected_ray):
              ids.selected_heading_id===null&&ids.selected_ray===null),
            "Point response is missing the current calculation identities.");
        }
      }
      function samePosition(a,b){
        return a.request_id===b.request_id&&a.calculation_id===b.calculation_id&&a.evidence_hash===b.evidence_hash&&
          a.identities?.full_pointing_id===b.identities?.full_pointing_id;
      }
      function keepCoverage(record){
        const verdict=record.full_pointing;
        if(!verdict)return;
        if(pointOnly){data.coverageRecord=verdict;return;}
        const prior=data.coverageRecord,id=record.identities?.full_pointing_id??record.request_id;
        if(prior?.identity===id&&prior.strict_status!=="OPEN"){
          if(verdict.strict_status==="OPEN")return;
          if(prior.strict_status!==verdict.strict_status){
            data.coverageRecord={identity:id,status:"CONFLICT",strict_status:"CONFLICT",
              reason:"Full-pointing proofs disagree for this physical request."};
            return;
          }
          if(prior.missing_direction&&verdict.missing_direction)return;
        }
        data.coverageRecord={...verdict,identity:id};
      }
      async function checked(query){
        const out=await send("point",{request:query,revision:task.revision,selection:task.selection},task.controller.signal);
        if(!active())return null;
        expect(out.revision===revision&&out.selection===selection,"Stale point response.");
        const live=out.offlineReplay===false;
        verifyRecord(out.record,query,live);
        if(out.position_record){
          const {heading,...position}=query;
          verifyRecord(out.position_record,position,live);
          expect(samePosition(out.record,out.position_record),"Heading and position responses answer different requests.");
        }else if(query.heading&&live)throw new Error("No separately checked position record.");
        return out;
      }
      try{
        const result=await checked(request);
        if(!result)return;
        const record=result.record;
        if(request.heading){
          expect(stable(record.heading?.requested)===stable(request.heading)&&
            statuses.has(record.heading?.status)&&statuses.has(record.full_pointing?.status),
            "Response belongs to a different requested heading.");
          if(keepPosition)expect(samePosition(record,data.record),
            "Position grade changed while only the requested heading changed.");
          data.headingRecord=record;
          data.headingState="ready";
        }
        if(result.position_record&&!pointOnly)keepCoverage(result.position_record);
        keepCoverage(record);
        data.record=result.position_record??(keepPosition&&!pointOnly?data.record:record);
        data.pinState="ready";
      }catch(error){
        if(!active()||isAbort(error))return;
        if(!keepPosition){data.pinError=error.message;data.pinState="unavailable";}
        if(request.heading){
          data.headingError=error.message;data.headingState="unavailable";
          if(!keepPosition){
            try{
              const {heading,...withoutHeading}=request;
              const position=await checked(withoutHeading);
              if(position){
                data.record=position.record;keepCoverage(position.record);data.pinState="ready";data.pinError="";
              }
            }catch(positionError){
              if(active())data.pinError=positionError.message;
            }
          }
        }
      }
      if(active())emit();
    }
    async function section(){
      stopGrid();
      const job="lab:"+session+":"+revision+":"+gridRevision+":"+(++jobSerial);
      const task=gridFlight={revision,gridRevision,job,controller:new AbortController()};
      const request={...profile(),...data.plane,revision,job};
      const active=()=>task===gridFlight&&revision===task.revision&&gridRevision===task.gridRevision;
      const total=request.axis==="volume"?request.n**3:request.n**2;
      const limit=request.axis==="volume"?request.n**2:192;
      const starts=Array.from({length:Math.ceil(total/limit)},(_,i)=>i*limit);
      if(request.axis==="volume"&&priority){
        const L=span({...data,...data.plane});
        const z=Math.min(request.n-1,Math.max(0,Math.floor((priority[2]+L)*request.n/(2*L))));
        starts.sort((a,b)=>Math.abs(a/limit-z)-Math.abs(b/limit-z));
      }
      let rows=data.section?.rows?.slice()??Array(total).fill(null);
      let grid=data.section?.grid;
      let complete=rows.filter(Boolean).length;
      data.gridState="pending";data.gridError="";emit();
      try{
        for(const block of starts){
          const end=Math.min(total,block+limit);
          let start=block;
          while(start<end){
            while(start<end&&rows[start])start++;
            if(start===end)break;
            let count=1;
            while(start+count<end&&!rows[start+count])count++;
            const out=await send("grid",{...request,start,count},task.controller.signal);
            if(!active())return;
            expect(out.revision===task.revision&&out.job===job&&out.start===start,"Stale section response.");
            const result=sectionSpec(out,request);
            if(data.record)expect(data.record.profile_id===result.grid.profile_id,"Point and grid have different physical profiles.");
            if(grid)expect(result.grid.grid_id===grid.grid_id&&result.grid.ideal_id===grid.ideal_id&&
              result.grid.grid_calculation_id===grid.grid_calculation_id,"Resumed response belongs to a different grid.");
            else grid=result.grid;
            const missing=new Set(out.offlineReplay?out.missing??[]:[]);
            expect(missing.size+result.rows.length===count&&!out.canceled,"Incomplete section chunk.");
            expect(Array.from(missing).every(i=>Number.isInteger(i)&&i>=start&&i<start+count),
              "Missing-center declaration outside this replay chunk.");
            let next=0;
            for(let index=start;index<start+count;index++){
              if(missing.has(index))continue;
              const row=result.rows[next++];
              expect(row.index===index&&!rows[index],"Unexpected row or duplicate section center.");
              rows[index]=row;
            }
            complete+=result.rows.length;
            start+=count;
            const done=complete===total;
            data.section={grid,start:0,complete:done,rows:rows.slice()};
            if(done)remember();
            data.gridState=done?"ready":"pending";
            if(done)void compare();
            else emit();
            if(!done)await new Promise(resolve=>setTimeout(resolve,0));
            if(!active())return;
          }
        }
        if(complete<total){
          remember();
          data.gridState="unavailable";
          data.gridError=(total-complete)+" sample centers need verified offline evidence.";
        }
      }catch(error){
        if(!active()||isAbort(error))return;
        data.gridError=error.message;data.gridState="unavailable";
      }finally{
        if(active()){gridFlight=null;emit();}
      }
    }
    function cancel(){
      if(!gridFlight)return;
      gridRevision++;
      stopGrid();
      remember();
      data.gridState=data.section?"partial":"canceled";
      data.gridError="";
      emit();
    }
    function invalidate(profileChange){
      if(profileChange)revision++;
      selection++;
      gridRevision++;
      stop(pinFlight);stopGrid();stopReference();
      data.record=null;data.headingRecord=null;data.coverageRecord=null;data.section=null;
      data.headingState="idle";data.headingError="";
      data.reference=null;data.referenceState="idle";
      data.pinState="idle";data.gridState="idle";data.pinError="";data.gridError="";
      emit();
    }
    async function refresh(){
      const rev=revision,gr=gridRevision;
      await pin();
      if(!pointOnly&&revision===rev&&gridRevision===gr)await section();
    }
    function setProfile(stops,angles=data.angles,elbowEnvelope=null){
      checkProfile(stops,angles);
      if(stable([stops,angles])===stable([data.stops,data.angles])){
        data.elbowEnvelope=clone(elbowEnvelope);
        return Promise.resolve();
      }
      remember();
      data.prior=clone({stops:data.stops,angles:data.angles,elbowEnvelope:data.elbowEnvelope});
      data.elbowEnvelope=clone(elbowEnvelope);
      data.stops=clone(stops);data.angles=clone(angles);
      invalidate(true);
      return refresh();
    }
    function filterElbow(which){
      const envelope=data.elbowEnvelope??data.stops[2];
      const stops=data.stops.slice();
      stops[2]=restrictElbow(envelope,data.angles,which);
      return setProfile(stops,data.angles,which==="restore"?null:envelope);
    }
    function select(p,{defer=false}={}){
      expect(finite(p,3),"Expected finite Cartesian coordinates.");
      if(stable(p)===stable(data.p))return Promise.resolve();
      data.p=clone(p);data.record=null;data.headingRecord=null;data.coverageRecord=null;data.pinError="";
      data.headingState="idle";data.headingError="";selection++;
      if(defer){stop(pinFlight);data.pinState="idle";emit();return Promise.resolve();}
      return pin();
    }
    function setHeading(heading,{defer=false}={}){
      expect(heading===null||headingValid(heading),"Expected a nonzero heading.");
      if(stable(heading)===stable(data.heading))return Promise.resolve();
      data.heading=clone(heading);data.headingRecord=null;
      data.headingState="idle";data.headingError="";selection++;
      if(defer||!pointOnly&&heading===null&&data.record&&!data.record.heading?.requested){
        stop(pinFlight);emit();return Promise.resolve();
      }
      return pin(Boolean(data.record));
    }
    function setGeometry(abc,p=data.p,{defer=false}={}){
      expect(finite(abc,3)&&numeric(abc[0])>0&&numeric(abc[1])>0&&numeric(abc[2])>=0,"Unsupported link lengths.");
      if(vector(abc,data.abc))return select(p,{defer});
      remember();
      data.abc=clone(abc);data.p=clone(p);
      invalidate(true);
      return defer?Promise.resolve():refresh();
    }
    function setPlane(plane,preferred){
      planeSpec(plane);
      if(stable(plane)===stable(data.plane))return Promise.resolve();
      remember();stopGrid();stopReference();
      priority=preferred??null;
      data.plane=clone(plane);data.section=stored(profile(),plane)??null;
      data.reference=null;
      data.referenceState="idle";gridRevision++;
      if(data.section?.complete){
        remember();
        data.gridState="ready";data.gridError="";return compare();
      }
      return section();
    }
    function suspend(){
      const interrupted=Boolean(gridFlight||referenceFlight);
      stopReference();
      if(gridFlight)cancel();
      return interrupted;
    }
    function reopen(){return pointOnly?pin():data.section?.complete?compare():section();}
    function dispose(){stop(pinFlight);stopGrid();stopReference();subscribers=null;revision++;gridRevision++;selection++;}
    return {view,refresh,inspect:()=>pin(),select,setHeading,setProfile,setGeometry,setPlane,useReference,cancel,resume:section,dispose,
      request:pointRequest,suspend,reopen,filterElbow,
      undo:()=>data.prior&&setProfile(data.prior.stops,data.prior.angles,data.prior.elbowEnvelope)};
  }
  return {defaults,clone,stable,numeric,finite,vector,exactVector,center,position,span,scalar,simple,checkProfile,readStudy,restrictElbow,
    getDisplay,pairs,counts,csv,create,transport,rowSpec,sectionSpec,ordered,studyVersion,pointwiseStudy,atlasStudy,compactStudy};
});
