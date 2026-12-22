(function(root,factory){
  "use strict";
  const model=factory();
  if(typeof module==="object"&&module.exports)module.exports=model;
  else root.Uru02F1Model=model;
})(globalThis,()=>{
  "use strict";

  const arms=["09","10","W"], resolutions=[27,41], rad=Math.PI/180;
  const states=["OUTSIDE_IDEAL","YES","NO","OPEN","CONFLICT","MISSING"];
  const names=["Outside ideal","Reachable","Excluded by stops","Open","Conflict","Sample unavailable"];
  const colors=["#dce5e2","#138576","#ae563a","#b69239","#8d3b87","#83909d"];
  const joints=["Shoulder yaw","Shoulder pitch","Elbow","Wrist yaw","Wrist pitch"];
  const fields=["strict_status","pose_status","coverage","source_stage","reason","request_id","proof_digest","previous","contact"];
  const finite=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(Number.isFinite);
  const length=a=>a.abc.reduce((n,x)=>n+x,0);
  const coordinate=(i,n,L)=>L*(2*i+1-n)/n;
  const state=r=>r===null?5:r[0];
  const issue=message=>{throw new RangeError(message);};
  const string=x=>typeof x==="string"&&x.length>0;
  const end=r=>(r?.at(-1)&&!Array.isArray(r.at(-1))&&typeof r.at(-1)==="object")?r.at(-1):{};
  const editedMeta=r=>Object.fromEntries(fields.map(k=>[k,r?.[k]??null]));
  function same(a,b){
    if(a===b)return true;
    if(a===null||b===null||typeof a!=="object"||typeof b!=="object"||Array.isArray(a)!==Array.isArray(b))return false;
    const keys=Object.keys(a);
    return keys.length===Object.keys(b).length&&keys.every(k=>Object.hasOwn(b,k)&&same(a[k],b[k]));
  }
  function stops(profile){
    if(!Array.isArray(profile)||profile.length!==5||profile.some(s=>s!==null&&(!finite(s,2)||s[0]>s[1])))
      issue("Invalid five-stop profile");
    return profile;
  }
  function meta(r,named=false){
    const v=end(r);
    for(const k of ["strict_status","pose_status","coverage","source_stage","reason","request_id"]){
      if(!string(v[k]))issue("Missing decision field "+k);
    }
    if(!["YES","NO","OPEN","CONFLICT","INVALID"].includes(v.strict_status))issue("Unsupported proof grade");
    if(([0,2].includes(r[0])&&v.strict_status!=="NO")||(r[0]===3&&v.strict_status!=="OPEN")||
       (r[0]===1&&!(["OPEN","YES"].includes(v.strict_status)))||
       (r[0]===4&&!["CONFLICT","INVALID"].includes(v.strict_status)))issue("Display and strict decision disagree");
    if([0,2].includes(r[0])&&!string(v.proof_digest))issue("Excluded sample is missing evidence identity");
    if(r[0]===1&&r[1]===null&&v.strict_status==="YES"&&v.pose_status==="NONE")return v;
    if(r[0]===1){
      if(!finite(r[1],5)||![-1,0,1].includes(r[2])||![-1,0,1].includes(r[3])||
         !finite(r.slice(4,6),2)||r.slice(4,6).some(e=>e<0||e>1e-10)||!string(r[6]))
        issue("Invalid numerical pose");
      if(named&&(!string(v.witness_id)||!finite(v.physical,5)||!finite(v.turns,5)||!v.turns.every(Number.isInteger)))
        issue("Literal pose metadata missing");
    }
    return v;
  }
  function rows(values,n,complete,named=false){
    if(!Array.isArray(values)||values.length!==n)issue("Invalid sample inventory");
    for(const v of values){
      if(v===null&&!complete)continue;
      if(!Array.isArray(v)||![0,1,2,3,4].includes(v[0]))issue("Invalid sample status");
      if(complete&&v[0]===4)issue("Quarantined decision in published data");
      meta(v,named);
    }
  }
  function setup(data){
    if(data?.schema!=="uru.02f1.viewer.v1"||!string(data.release))issue("Unsupported or unsealed viewer data");
    const complete=data.publication==="verified";
    for(const name of arms){
      const a=data.arms?.[name];
      if(!a||!finite(a.abc,3)||a.abc[0]<=0||a.abc[1]<=0||a.abc[2]<0||!finite(a.bearing,2)||
         Math.abs(Math.hypot(...a.bearing)-1)>1e-9)issue("Invalid arm geometry");
      stops(a.stops);
      rows(a.pilot,729,complete);
      for(const n of resolutions)if(complete||a.grids?.[n])rows(a.grids?.[n],n**3,complete);
      for(const part of ["meridian","detail"]){
        const plane=a.planes?.[part];
        if(!plane&&!complete)continue;
        if(!plane||!Number.isInteger(plane.n)||plane.n<1||complete&&plane.n!==121||
           typeof plane.width!=="number"||!(plane.width>0)||!finite(plane.center,2))issue("Invalid plane inventory");
        rows(plane.records,plane.n**2,complete);
      }
      if(!Array.isArray(a.probes)||new Set(a.probes.map(x=>x.id)).size!==a.probes.length)issue("Invalid pin inventory");
      for(const p of a.probes){
        if(!string(p.id)||!finite(p.p,3))issue("Invalid exact pin");
        stops(p.stops??a.stops);
        rows([p.record],1,complete,true);
        for(const alt of p.alternatives??[]){
          rows([alt.record],1,complete,true);
          const m=end(alt.record);
          const admitted=alt.receipt?.evidence?.find(vote=>vote.id===alt.proof?.id);
          if(alt.record[0]!==1||m.request_id!==end(p.record).request_id||
             m.witness_id!==alt.witness_id||m.proof_digest!==alt.proof?.id||
             alt.receipt?.calculation?.request_id!==m.request_id||alt.receipt.calculation.id!==alt.proof?.calculation_id||
             !same(admitted,alt.proof)||admitted?.witness?.witness_id!==m.witness_id||
             !same(admitted?.witness?.source,alt.record[1]))
            issue("Alternate belongs to different evidence");
        }
        if(p.receipt?.schema==="uru.02f1.receipt.v1"&&p.receipt.sha256!==end(p.record).proof_digest)
          issue("Pin receipt and point proof differ");
        if(p.chart&&p.chart.parent_request_id!==end(p.record).request_id)issue("Chart belongs to another request");
        if(p.auxiliary_chart&&(p.auxiliary_chart.parent_request_id!==end(p.record).request_id||
           !["inner","outer"].includes(p.auxiliary_chart.relation)||!string(p.auxiliary_chart.ledger_id)))
          issue("Auxiliary chart is not bound to the point request");
      }
      const seen=new Set();
      for(const miss of a.misses??[]){
        if(!string(miss.id)||!Number.isInteger(miss.i)||miss.i<0||miss.i>=729||seen.has(miss.i))
          issue("Invalid pilot residual locator");
        seen.add(miss.i);
      }
    }
    return data;
  }
  function inRange(i,n){
    if(!Number.isInteger(i)||i<0||i>=n)issue("Invalid sample location");
  }
  function lookup(data,arm,loc){
    const a=data.arms[arm],L=length(a);
    const bind=(target,record,label,info={})=>({target,record,label,info,stops:info.stops??a.stops});
    const i=loc?.i;
    if(loc?.kind==="probe"){
      const p=a.probes.find(x=>x.id===loc.id);
      if(!p)issue("Unknown pin");
      return bind(p.p,p.record,p.title??p.id,p);
    }
    if(loc?.kind==="pilot"){
      inRange(i,729);
      const miss=a.misses?.find(x=>x.i===i);
      return bind([0,coordinate(i%27,27,L),coordinate(Math.floor(i/27),27,L)],a.pilot[i],miss?.id??"Pilot sample "+i);
    }
    if(loc?.kind==="grid"){
      const n=loc.n;
      if(!resolutions.includes(n)||!a.grids?.[n])issue("Grid unavailable");
      inRange(i,n**3);
      const idx=[i%n,Math.floor(i/n)%n,Math.floor(i/n**2)];
      return bind(idx.map(j=>coordinate(j,n,L)),a.grids[n][i],"Cartesian sample ["+idx.join(", ")+"]");
    }
    if(loc?.kind==="plane"){
      if(!["meridian","detail"].includes(loc.part)||!a.planes?.[loc.part])issue("Plane unavailable");
      const {n,width,center,records}=a.planes[loc.part];
      inRange(i,n**2);
      const r=center[0]+coordinate(i%n,n,width/2),z=center[1]+coordinate(Math.floor(i/n),n,width/2);
      return bind([r*a.bearing[0],r*a.bearing[1],z],records[i],loc.part+" ["+[i%n,Math.floor(i/n)].join(", ")+"]");
    }
    issue("Unknown sample locator");
  }
  function pose(a,p,r,profile,forward,independent){
    if(r?.[0]!==1)return null;
    const m=end(r),q=r[1],physical=m.physical??q;
    if(!finite(q,5)||!finite(physical,5)||!same(q,physical))return null;
    const clearance=physical.map((x,i)=>profile[i]===null?null:Math.min(x-profile[i][0]*rad,profile[i][1]*rad-x));
    if(clearance.some(x=>x!==null&&x<0))return null;
    const frame=forward(...a.abc,q),p2=independent(a.abc,q);
    const error=value=>Math.hypot(...p.map((x,i)=>x-value[i]))/length(a);
    const errors=[error(frame.P),error(p2)];
    if(errors.some(e=>!Number.isFinite(e)||e>1e-10))return null;
    if(a.abc[2]>0&&Math.abs(Math.sin(q[4]))>1e-12&&Math.sign(Math.sin(q[4]))!==r[2])return null;
    if(a.abc[2]>0&&Math.abs(Math.cos(q[4]))>1e-12&&Math.sign(Math.cos(q[4]))!==r[3])return null;
    return {source:q,physical,errors,clearance,heading:frame.d,tip:frame.P,
      witness_id:m.witness_id??null,assembly:r[2],wrist:r[3],turns:m.turns??null,components:m.components??null,
      active_stops:m.active_stops??null,free:m.free??null,incident_assemblies:m.incident_assemblies??null,
      method:r[6],source_stage:m.source_stage,proof_digest:m.proof_digest??null};
  }
  function select(data,arm,loc,editedWidth,forward,independent){
    if(!arms.includes(arm))issue("Unknown arm");
    const selected=lookup(data,arm,loc);
    if(editedWidth!==null&&(!Number.isFinite(editedWidth)||editedWidth<=0||editedWidth>=180))issue("Invalid edited wrist limit");
    const profile=editedWidth===null?selected.stops:selected.stops.map((x,i)=>i===3?[-editedWidth,editedWidth]:x);
    const edited=!same(profile,selected.stops);
    const record=selected.record;
    const code=edited?3:state(record),stored=edited?{}:end(record);
    const options=[];
    let verdict=code;
    if(!edited&&code===1&&record[1]!==null){
      const primary=pose(data.arms[arm],selected.target,record,profile,forward,independent);
      if(primary)options.push(primary);
      else verdict=4;
      if(primary)for(const alt of selected.info.alternatives??[]){
        const w=pose(data.arms[arm],selected.target,alt.record,profile,forward,independent);
        if(w?.witness_id&&!options.some(v=>v.witness_id===w.witness_id))options.push(w);
      }
    }
    const strict_status=edited?"OPEN":verdict===4&&code===1?"CONFLICT":stored.strict_status??"OPEN";
    const reason=edited?"Edited physical stops need a new checked receipt."
      :verdict===4&&code===1?"Stored pose failed literal stops or independent FK."
      :stored.reason??"No released sample at this location.";
    return {arm,loc,profile,edited,editedWidth,verdict,strict_status,reason,options,label:selected.label,
      target:selected.target,meta:editedMeta(stored),receipt:edited||verdict===4?null:selected.info.receipt??null,
      alternatives:edited||verdict===4?[]:selected.info.alternatives??[],
      chart:edited||verdict===4?null:selected.info.chart??null,
      auxiliary_chart:edited||verdict===4?null:selected.info.auxiliary_chart??null};
  }
  function nearest(marks,x,y,limit,currentProfile,scale=[1,1]){
    let bestDistance=limit,nearest=[];
    for(const p of marks){
      const d=Math.hypot((x-p.x)*scale[0],(y-p.y)*scale[1]);
      if(d>bestDistance+1e-7)continue;
      if(d<bestDistance-1e-7){bestDistance=d;nearest=[];}
      nearest.push(p);
    }
    const preferred=nearest.filter(p=>same(p.stops,currentProfile));
    return preferred.length===1?preferred:preferred.length?preferred:nearest;
  }
  function exportState(data,selection,index){
    const a=data.arms[selection.arm],w=selection.options[index]??null;
    const evidence=w&&selection.options[0]!==w
      ?selection.alternatives.find(v=>v.witness_id===w.witness_id)?.receipt??null
      :selection.receipt;
    return {schema:"uru.02f1.inspection.v1",release:data.release,arm:selection.arm,locator:selection.loc,
      edited_wrist_yaw_deg:selection.editedWidth,lengths:a.abc,target:selection.target,stops_deg:selection.profile,
      position_status:states[selection.verdict],strict_status:selection.strict_status,reason:selection.reason,
      meta:selection.meta,selected:w,evidence,chart:selection.chart,auxiliary_chart:selection.auxiliary_chart};
  }
  function reopen(data,record,forward,independent){
    if(record?.schema!=="uru.02f1.inspection.v1"||record.release!==data.release)issue("File belongs to a different release");
    const selection=select(data,record.arm,record.locator,record.edited_wrist_yaw_deg,forward,independent);
    const index=record.selected?selection.options.findIndex(value=>same(value,record.selected)):0;
    if(index<0||!same(record,exportState(data,selection,index)))issue("Inspection does not match the released evidence");
    return {selection,index};
  }
  return {arms,resolutions,rad,states,names,colors,joints,length,coordinate,state,same,meta,end,setup,lookup,select,nearest,exportState,reopen};
});
