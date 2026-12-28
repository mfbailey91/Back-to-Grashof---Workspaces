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
  function create(input){
    if(!input||typeof input!=="object")throw new TypeError("request must be an object");
    const lengths=finiteVector(input.lengths,3,"lengths");
    if(lengths[0]<=0||lengths[1]<=0||lengths[2]<0)throw new RangeError("require a,b > 0 and c >= 0");
    const direction=finiteVector(input.direction,3,"direction"),norm=Math.hypot(...direction);
    if(Math.abs(norm-1)>2e-12)throw new RangeError("direction must be unit length");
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
      profile_digest:typeof input.profile_digest==="string"&&input.profile_digest
        ?input.profile_digest:fnv(stable(domains)),
      frame:text(input.frame||"base_xyz","frame"),
      units:text(input.units||"common_length_and_degrees","units"),
      resolution:evenInteger(input.resolution??52,8,128,"resolution"),
      direction_count:evenInteger(input.direction_count??54,6,512,"direction_count"),
      solver_version:text(input.solver_version||SOLVER_VERSION,"solver_version"),
      evidence_id:text(input.evidence_id||"interactive-unsaved","evidence_id")
    };
    return Object.freeze(request);
  }
  function encode(request){return stable(create(request));}
  function decode(value){
    if(typeof value!=="string")throw new TypeError("encoded request must be a string");
    return create(JSON.parse(value));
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
      direction_count:q.direction_count});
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
    if(authored.has(q.target_provenance)&&authored.has(q.direction_provenance))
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
      return "Reach confirmed. Full-sphere coverage is unresolved. ";
    return "Reach unresolved. "+(evidence.position.direct_reason||"No verified position decision.")+" ";
  }
  return Object.freeze({VERSION,SOLVER_VERSION,meshReadout,enclosureReadout,unresolvedReadout,create,encode,decode,geometryKey,reconstructionKey,
    decisionKey,toSearch,fromSearch,solverOptions});
});
