/* Canonical Work 02C query shared by the standalone explorer, Lab and atlas. */
(function(root,factory){
  "use strict";
  const api=factory();
  if(typeof module==="object"&&module.exports)module.exports=api;
  else root.UruRequest=api;
})(globalThis,function(){
  "use strict";
  const VERSION="uru-02b-query-v1";
  // Preserve the query format and URL key while invalidating legacy solver evidence.
  const SOLVER_VERSION="uru-02c-direct-position-v3";

  function finiteVector(value,length,name){
    if(!Array.isArray(value)||value.length!==length||!value.every(Number.isFinite))
      throw new RangeError(`${name} must contain ${length} finite numbers`);
    return value.map(Number);
  }
  function text(value,name){
    if(typeof value!=="string"||!value.trim())throw new RangeError(`${name} must be nonempty`);
    return value;
  }
  function limits(value){
    if(!Array.isArray(value)||value.length!==5)throw new RangeError("limits must contain five domains");
    return value.map((domain,index)=>{
      if(domain===null)return null;
      if(!Array.isArray(domain)||domain.length!==2||!domain.every(Number.isFinite)||domain[0]>domain[1])
        throw new RangeError(`limits[${index}] must be null or a closed lifted interval`);
      return [Number(domain[0]),Number(domain[1])];
    });
  }
  const stopNames=Object.freeze(["q₁ Yaw","q₂ Pitch","q₃ Elbow","q₄ Wrist Z","q₅ Wrist Y"]);
  const stopIDs=(joint,end)=>end+joint;

  function installStopEditor(container, {ids=stopIDs, controls="", identify=false}={}){
    // Both native editors use the same enable checkbox and closed-interval fields.
    container.innerHTML=stopNames.map((name,i)=>'<div class="stop"'+(identify?' data-f2-joint="'+(i+1)+'"':'')+
      '><label><input type="checkbox" id="'+ids(i,"enable")+'">'+name+'</label>'+
      ["low","high"].map(end=>'<input id="'+ids(i,end)+'" type="number" step="any" required aria-label="'+
        name+' '+end+'">').join("")+(typeof controls==="function"?controls(i):controls)+'</div>').join("");
  }

  function stopControls(lookup,index,ids=stopIDs){
    return {enable:lookup(ids(index,"enable")),low:lookup(ids(index,"low")),high:lookup(ids(index,"high"))};
  }

  function readStopEditor(lookup){
    return stopNames.map((_,i)=>{
      const {enable,low,high}=stopControls(lookup,i);
      return enable.checked?[low.valueAsNumber,high.valueAsNumber]:null;
    });
  }

  function evenInteger(value,low,high,name){
    if(!Number.isInteger(value)||value<low||value>high||value%2)
      throw new RangeError(`${name} must be an even integer from ${low} through ${high}`);
    return value;
  }
  function stable(value){
    if(Array.isArray(value))return `[${value.map(stable).join(",")}]`;
    if(value&&typeof value==="object")return `{${Object.keys(value).sort().map(k=>JSON.stringify(k)+":"+stable(value[k])).join(",")}}`;
    return JSON.stringify(value);
  }
  function fnv(value){
    let hash=0x811c9dc5;
    for(const byte of new TextEncoder().encode(value)){
      hash^=byte;hash=Math.imul(hash,0x01000193)>>>0;
    }
    return hash.toString(16).padStart(8,"0");
  }
  function unitVector(value,name) {
    const v=finiteVector(value,3,name);
    if(Math.abs(Math.hypot(...v)-1)>2e-12)throw new RangeError(name+" must be unit length");
    return v;
  }
  function matchesRational(value,numerator,denominator){
    const [digits,exponent="0"]=String(value).split("e");
    const decimals=(digits.split(".")[1]||"").length-Number(exponent);
    const integer=BigInt(digits.replace(".",""));
    return decimals>=0?integer*BigInt(denominator)===BigInt(numerator)*10n**BigInt(decimals):
      integer*10n**BigInt(-decimals)*BigInt(denominator)===BigInt(numerator);
  }
  function geometryConstruction(value,target){
    if(!value)return null;
    if(value.kind==="rational-xyz"){
      const numerators=finiteVector(value.numerators,3,"construction numerators");
      const {denominator}=value;
      if(!Number.isSafeInteger(denominator)||denominator<1||!numerators.every(Number.isSafeInteger)||
        !target.every((x,i)=>matchesRational(x,numerators[i],denominator)))
        throw new RangeError("Exact construction disagrees with the target");
      return {kind:"rational-xyz",numerators,denominator};
    }
    if(value.kind==="section-grid"){
      const axes=finiteVector(value.axes,3,"construction axes"),{fixed,spacing,samples,column,row}=value;
      if([...axes].sort().join()!=="0,1,2"||!Number.isFinite(fixed)||!Number.isFinite(spacing)||spacing<=0||
        ![samples,column,row].every(Number.isSafeInteger)||samples<1||samples>4096||
        column<0||column>=samples||row<0||row>=samples||
        (column+.5-samples/2)*spacing!==target[axes[0]]||
        (samples/2-row-.5)*spacing!==target[axes[1]]||fixed!==target[axes[2]])
        throw new RangeError("Section construction disagrees with the target");
      return {kind:"section-grid",axes,fixed,spacing,samples,column,row};
    }
    throw new RangeError("Unknown target construction");
  }
  function create(input){
    if(!input||typeof input!=="object")throw new TypeError("request must be an object");
    const lengths=finiteVector(input.lengths,3,"lengths");
    if(lengths[0]<=0||lengths[1]<=0||lengths[2]<0)throw new RangeError("require a,b > 0 and c >= 0");
    const direction=unitVector(input.direction,"direction");
    const domains=limits(input.limits);
    const request={
      schema:VERSION,
      geometry_id:text(input.geometry_id||"custom","geometry_id"),
      lengths,
      target:finiteVector(input.target,3,"target"),
      direction,
      target_provenance:text(input.target_provenance||"authored-decimal","target_provenance"),
      direction_provenance:text(input.direction_provenance||"authored-decimal","direction_provenance"),
      profile:text(input.profile||"custom","profile"),
      limits:domains,
      profile_digest:fnv(stable(domains)),
      frame:text(input.frame||"base_xyz","frame"),
      units:text(input.units||"common_length_and_degrees","units"),
      resolution:evenInteger(input.resolution??52,8,128,"resolution"),
      direction_count:evenInteger(input.direction_count??54,6,512,"direction_count"),
      solver_version:text(input.solver_version||SOLVER_VERSION,"solver_version"),
      evidence_id:text(input.evidence_id||"interactive-unsaved","evidence_id")
    };
    const construction=geometryConstruction(input.target_construction,request.target);
    if(construction)request.target_construction=construction;
    if(input.coverage_mode==="heading-only")request.coverage_mode="heading-only";
    if(input.missing_heading){
      request.missing_heading={direction:unitVector(input.missing_heading.direction,"missing heading"),
        scope:text(input.missing_heading.scope,"missing heading scope")};
    }
    return Object.freeze(request);
  }
  function encode(request){return stable(create(request));}
  function decode(value){
    if(typeof value!=="string")throw new TypeError("encoded request must be a string");
    const input=JSON.parse(value);
    return create({...input,target_provenance:input?.target_provenance||"unspecified",
      direction_provenance:input?.direction_provenance||"unspecified"});
  }
  function geometryKey(request){
    const q=create(request);
    return stable({schema:q.schema,lengths:q.lengths,limits:q.limits,profile_digest:q.profile_digest,
      frame:q.frame,units:q.units,resolution:q.resolution,solver_version:q.solver_version});
  }
  function decisionKey(request){
    const q=create(request);
    return stable({geometry:geometryKey(q),target:q.target,direction:q.direction,
      target_provenance:q.target_provenance,direction_provenance:q.direction_provenance,
      direction_count:q.direction_count,...(q.target_construction?{target_construction:q.target_construction}:{}),
      ...(q.coverage_mode?{coverage_mode:q.coverage_mode}:{}),
      ...(q.missing_heading?{missing_heading:q.missing_heading}:{})});
  }
  function pointKey(request,policy){
    const q=create(request);
    return stable([q.geometry_id,q.lengths,q.limits,q.target,q.target_provenance,q.target_construction||null,
      q.frame,q.units,q.solver_version,q.coverage_mode||"profile",policy]);
  }
  function reconstructionKey(request){
    const q=create(request);
    return stable({geometry:geometryKey(q),direction_count:q.direction_count});
  }
  function toSearch(request){
    return "?uru02b="+encodeURIComponent(encode(request));
  }
  function fromSearch(search){
    const params=new URLSearchParams(String(search).replace(/^.*\?/,"")),value=params.get("uru02b");
    if(!value)throw new RangeError("missing uru02b request");
    return decode(value);
  }
  // Exact authored contacts must reach the inverse solver with their decimal
  // provenance intact.  Keep this policy in the request contract so the
  // standalone explorer and integrated Lab cannot silently diverge.
  function solverOptions(request){
    const q=create(request),authored=new Set(["authored-decimal","authored-cardinal"]);
    const targetExact=authored.has(q.target_provenance)||q.target_construction?.kind==="rational-xyz";
    if(targetExact&&authored.has(q.direction_provenance))
      return Object.freeze({inputProvenance:"authored-decimal"});
    if(q.target_provenance==="derived-cardinal")
      return Object.freeze({inputProvenance:"derived-cardinal"});
    return Object.freeze({});
  }
  // Count positions actually sent to the solver. The ledger excludes grid
  // nodes outside the relaxed screen and is independent of section pixels.
  function meshReadout(meta){
    const a=meta.position_ledger;
    if(!a)return "";
    const total=a.yes+a.no+a.unknown;
    return "3D reach grid · "+a.unknown.toLocaleString("en-US")+" unresolved of "+
      total.toLocaleString("en-US")+" screened positions. ";
  }
  function enclosureReadout(position){
    const e=position?.enclosure;
    if(!e)return "";
    return "Shoulder regions excluded by distance "+e.distance+" and by wrist limits "+e.wrist+". ";
  }
  function unresolvedReadout(evidence){
    if(evidence.conflict)return "Evidence conflict. Check the position and direction witnesses. ";
    if(evidence.classification!=="UNKNOWN")return "";
    if(evidence.position.decision==="YES")
      return "The tip can reach this point. We have not determined whether it can point in every direction. ";
    if(evidence.full_layer==="EXCLUDED")return "Full pointing is excluded. Position reach is unresolved. ";
    return "Reach unresolved. "+(evidence.position.direct_reason||"No verified position decision.")+" ";
  }
  function sampleRecord(directions=[],results=[]){
    if(directions.length!==results.length||results.some(status=>!["YES","NO","UNKNOWN"].includes(status)))
      throw new RangeError("Each declared sample needs one direction decision");
    const passed=results.filter(status=>status==="YES").length,
      open=results.filter(status=>status==="UNKNOWN").length,firstNo=results.indexOf("NO");
    return {status:!directions.length?"UNTESTED":firstNo>=0?"FAIL":open?"INCOMPLETE":"PASS",
      sampled_count:directions.length,passed_count:passed,unresolved_count:open,
      direction_set_digest:directions.length?fnv(stable(directions)):null,
      first_missing_heading:firstNo>=0?directions[firstNo]:null};
  }
  function evidenceRows(evidence){
    const reach={YES:"Reachable",NO:"Unreachable",UNKNOWN:"Reach unresolved",CONFLICT:"Evidence conflict"};
    const heading={YES:"Heading feasible",NO:"Heading forbidden",UNKNOWN:"Heading unresolved"};
    const full={FULL:"Full pointing",PARTIAL:"Partial pointing",NONE:"Inapplicable at unreachable target",
      UNKNOWN:evidence.full_layer==="EXCLUDED"?"Full excluded · reach unresolved":"Full pointing undecided",
      CONFLICT:"Evidence conflict"};
    return {reach:reach[evidence.position.decision],heading:evidence.requested_direction?
      heading[evidence.requested_direction.status]:"Heading untested",coverage:full[evidence.classification]};
  }
  function evidenceSession(engine,capacity=256){
    const cache=new Map();
    const scope=q=>fnv(pointKey(q,engine.version));
    const clean=q=>create({...q,missing_heading:undefined});
    function linkedRequest(q,direction){
      return direction?create({...q,missing_heading:{direction,scope:scope(q)}}):q;
    }
    function entry(q,policy={}){
      const key=pointKey(q,stable([engine.version,policy.budget??null,policy.method||"direct"]));
      const record=cache.get(key)||{samples:new Map()};
      cache.delete(key);
      cache.set(key,record);
      if(cache.size>capacity)cache.delete(cache.keys().next().value);
      return record;
    }
    function missing(q,direction,source="derived-control"){
      const candidate={...q,direction,direction_provenance:source};
      if(engine.checkDirection?.(candidate)?.status!=="NO")return null;
      const checked=engine.independentExclusion?.(candidate);
      return checked?.verified?{direction,check:checked}:null;
    }
    function rememberMissing(q,direction,source){
      const result=missing(q,direction,source);
      if(result)entry(q).missing=result;
      return result;
    }
    function rememberSample(q,sample){
      const record=entry(q);
      record.samples.set(q.direction_count,sample);
      if(sample.first_missing_heading){
        const result=missing(q,sample.first_missing_heading);
        if(result)record.missing=result;
      }
    }
    function assess(input,options={}){
      if(options.section)return engine.assess(input,options);
      const q=clean(input),base=engine.assess(q,{...options,omitRequestIdentity:true});
      const record=entry(q,options);
      if(base.requested_direction?.status==="NO"&&!record.missing){
        record.missing=missing(q,q.direction,q.direction_provenance);
      }
      if(input.missing_heading?.scope===scope(q)&&!record.missing)
        record.missing=missing(q,input.missing_heading.direction);
      if(base.requested_direction?.status==="YES"&&base.requested_direction.q)
        record.legal={direction:q.direction,result:base.requested_direction};
      const sample=record.samples.get(q.direction_count)||sampleRecord();
      const coverage=record.missing&&base.coverage?.decision!=="YES"?
        {...base.coverage,decision:"NO",kind:"checked-missing-heading",
          missing_direction:record.missing.direction,missing_reason:record.missing.check.reason}:
        base.coverage;
      const merged=engine.combine({position:base.rawPosition,requested_direction:base.requested_direction,
        coverage,alternateWitness:record.legal||base.alternate_witness,samplePassed:sample.status==="PASS"});
      if(record.missing&&base.coverage?.decision==="YES"){
        merged.classification="CONFLICT";merged.position.decision="CONFLICT";
        merged.full_layer="QUARANTINED";merged.conflict="Verified missing heading contradicts the coverage proof";
      }
      const linked=linkedRequest(q,record.missing?.direction),key=engine.key(linked,options);
      return {...base,...merged,linked_request:linked,request_key:key,request_digest:fnv(key),
        missing_heading_evidence:record.missing||null,
        legal_replay:record.legal||base.alternate_witness||null,finite_sample:sample};
    }
    function linked(q,evidence){
      const current=clean(q),candidate=evidence?.linked_request;
      return candidate&&decisionKey(current)===decisionKey(clean(candidate))?candidate:current;
    }
    return {assess,rememberMissing,rememberSample,linked};
  }
  return Object.freeze({VERSION,SOLVER_VERSION,meshReadout,enclosureReadout,unresolvedReadout,create,encode,decode,geometryKey,reconstructionKey,
    decisionKey,pointKey,toSearch,fromSearch,solverOptions,digest:fnv,sampleRecord,evidenceRows,evidenceSession,
    stopNames,installStopEditor,stopControls,readStopEditor});
});
