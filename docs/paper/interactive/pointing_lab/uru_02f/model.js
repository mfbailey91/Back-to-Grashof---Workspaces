/* Shared, pure inspection logic for a sealed array of independent point decisions. */
(function (root,factory){
  "use strict";
  const model=factory();
  if(typeof module==="object"&&module.exports)module.exports=model;
  else root.Uru02FViewerModel=model;
})(globalThis,()=>{
  "use strict";
  const rad=Math.PI/180;
  const states=["OUTSIDE_IDEAL","YES","NO","OPEN","CONFLICT","MISSING"];
  const names=["Outside ideal","Reachable","Excluded by stops","Open","Conflict","Sample unavailable"];
  const color=["#edf1f3","#159584","#c66748","#c39527","#953c91","#9aa8b2"];
  const fields=["Shoulder yaw","Shoulder pitch","Elbow","Wrist yaw","Wrist pitch"];
  const finiteTuple=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(Number.isFinite);
  const same=(a,b)=>a?.length===b?.length&&a.every((x,i)=>x===b[i]);
  const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const state=r=>r===null?5:r[0];
  const length=a=>a.abc.reduce((p,x)=>p+x,0);
  const coordinate=(i,n,L)=>L*(2*i+1-n)/n;
  const stopScale=(t,i,s)=>s[i]===null?null:Math.min(t-s[i][0]*rad,s[i][1]*rad-t);
  const issue=(p)=>{throw new RangeError(p);};

  function stops(value){
    if(!Array.isArray(value)||value.length!==5||value.some(s=>s!==null&&(!finiteTuple(s,2)||s[0]>s[1])))issue("Invalid five-stop profile");
    return value.map(s=>s&&s.slice());
  }
  function row(value){
    if(value===null)return null;
    if(!Array.isArray(value)||![0,1,2,3,4].includes(value[0]))issue("Unknown sample status");
    if(value[0]===1&&(!finiteTuple(value[1],5)||![-1,0,1].includes(value[2])||![-1,0,1].includes(value[3])||
       !Number.isFinite(value[4])||!Number.isFinite(value[5])||value[4]<0||value[5]<0||Math.max(value[4],value[5])>1e-10))
      issue("Malformed pose evidence");
    return value;
  }
  function setup(data){
    if(data?.schema!=="uru.02f.viewer.v1")issue("Unsupported data schema");
    for(const name of ["09","10","W"]){
      const a=data.arms[name];
      if(!a||!finiteTuple(a.abc,3)||a.abc[0]<=0||a.abc[1]<=0||a.abc[2]<0||!finiteTuple(a.bearing,2)
         ||Math.abs(Math.hypot(...a.bearing)-1)>1e-9)issue("Invalid arm geometry");
      stops(a.stops);
      for(const n of [27,41]){
        if(!Array.isArray(a.grids[n])||a.grids[n].length!==n**3)issue("Invalid grid inventory");
      }
      for(const part of ["meridian","detail"]){
        const b=a.planes[part];
        if(!Number.isInteger(b?.n)||b.n<1||b.records?.length!==b.n**2||!finiteTuple(b.center,2)
           ||!Number.isFinite(b.width)||b.width<=0)issue("Invalid section inventory");
      }
      if(!Array.isArray(a.probes)||!a.probes.length||new Set(a.probes.map(x=>x.id)).size!==a.probes.length)issue("Invalid pin inventory");
      for(const pin of a.probes){
        if(typeof pin.id!=="string"||!finiteTuple(pin.p,3))issue("Invalid exact pin");
        if(pin.stops)stops(pin.stops);
        row(pin.record);
        for(const alternative of pin.alternatives||[]){
          if(row(alternative)?.[0]!==1)issue("Invalid alternate pose");
        }
      }
    }
    return data;
  }
  function lookup(data,arm,loc){
    const a=data.arms[arm],L=length(a);
    const result=(target,record,profile,label,meta)=>({target,record:row(record),stops:stops(profile),label,meta});
    if(loc?.kind==="probe"){
      const q=a.probes.find(x=>x.id===loc.id);
      if(!q)issue("Unknown exact pin");
      return result(q.p,q.record,q.stops??a.stops,q.title??q.id,q);
    }
    if(loc?.kind==="grid"){
      const {n,i}=loc;
      if(![27,41].includes(n)||!Number.isInteger(i)||i<0||i>=n**3)issue("Invalid grid location");
      const idx=[i%n,Math.floor(i/n)%n,Math.floor(i/n**2)];
      return result(idx.map(x=>coordinate(x,n,L)),a.grids[n][i],a.stops,"Voxel ["+idx.join(", ")+"]",{idx});
    }
    if(loc?.kind==="plane"){
      const {part,i}=loc;
      if(!["meridian","detail"].includes(part))issue("Invalid section name");
      const {n,center,width,records}=a.planes[part];
      if(!Number.isInteger(i)||i<0||i>=n**2)issue("Invalid section location");
      const signed=center[0]+coordinate(i%n,n,width/2);
      const z=center[1]+coordinate(Math.floor(i/n),n,width/2);
      return result([signed*a.bearing[0],signed*a.bearing[1],z],records[i],a.stops,
                    (part==="meridian"?"Meridian":"Detail")+" ["+[i%n,Math.floor(i/n)].join(", ")+"]",{});
    }
    issue("Unknown sample locator");
  }

  function verify(a,p,r,profile,forward,independent){
    if(r?.[0]!==1)return null;
    const q=r[1],extra=r[7]&&typeof r[7]==="object"?r[7]:{};
    const physical=extra.physical||q,turns=extra.turns||[0,0,0,0,0];
    if(!finiteTuple(physical,5)||!finiteTuple(turns,5)||!turns.every(Number.isInteger))return null;
    // This worker uses the identity calibration profile displayed by the Lab.
    if(!same(q,physical))return null;
    const clearance=q.map((t,i)=>stopScale(t,i,profile));
    if(clearance.some(x=>x!==null&&x<0))return null;
    const fk=forward(...a.abc,q), p2=independent(a.abc,q);
    const d=x=>Math.hypot(...p.map((v,i)=>v-x[i]))/length(a);
    const errors=[d(fk.P),d(p2)];
    if(!errors.every(e=>Number.isFinite(e)&&e<=1e-10))return null;
    const actualAssembly=Math.sign(Math.sin(q[4])),actualWrist=Math.sign(Math.cos(q[4]));
    if(a.abc[2]>0&&Math.abs(Math.sin(q[4]))>1e-12&&r[2]!==actualAssembly)return null;
    if(a.abc[2]>0&&Math.abs(Math.cos(q[4]))>1e-12&&r[3]!==actualWrist)return null;
    return {source:q,physical,turns,assembly:r[2],wrist:r[3],clearance,errors,heading:fk.d,
            method:r[6]||"Verified pose",id:extra.id||JSON.stringify([q,r[2],r[3],turns]),
            incident:extra.incident??null,free:extra.free??null,component:extra.component??null,proof:extra.proof??null};
  }

  function profileCompatible(current,released){
    return current.every((s,i)=>i===3&&s!==null&&s[0]===-s[1]&&s[1]>0&&s[1]<180||equal(s,released[i]));
  }
  function selection(data,arm,loc,profile,forward,independent){
    if(!Object.hasOwn(data.arms,arm))issue("Unknown arm");
    const a=data.arms[arm], selected=lookup(data,arm,loc);
    const actual=profile===null?selected.stops:stops(profile);
    if(!profileCompatible(actual,selected.stops))issue("Unsupported profile");
    const options=[];
    for(const r of [selected.record,...selected.meta.alternatives||[]]){
      const w=verify(a,selected.target,r,actual,forward,independent);
      if(w&&!options.some(x=>x.id===w.id))options.push(w);
    }
    const edited=!equal(actual,selected.stops),kind=state(selected.record);
    const verdict=options.length?1:kind===1?edited?3:4:edited&&kind!==0?3:kind;
    let reason;
    if(edited)reason=options.length?"Retained pose verified against the edited profile":
      "New profile request. This offline record leaves the decision open.";
    else if(verdict===4&&kind===1)reason="The stored pose failed a local stop or forward check.";
    else if(verdict===0)reason="The ideal reach shell excludes this pin.";
    else if(verdict===5)reason="This point has no released sample.";
    else if(verdict===1)reason=options[0].method;
    else reason=selected.record?.[1]||"The evidence leaves this point open.";
    return {...selected,arm,loc,profile:actual,edited,options,verdict,reason};
  }

  function requestId(selection,abc){
    return JSON.stringify(["uru.02f.position",selection.arm,abc,selection.target,selection.profile,
                           "base_xyz","model_length","degree_stops","binary64_display"]);
  }
  function exportState(data,selection,index,requestedHeading){
    const a=data.arms[selection.arm],w=selection.options[index]||null;
    return {schema:"uru.02f.inspection.v1", release:data.release||data.schema,
      arm:selection.arm, lengths:a.abc, locator:selection.loc, target:selection.target, stops_deg:selection.profile,
      request_id:requestId(selection,a.abc),status:states[selection.verdict],reason:selection.reason,
      selected:w,evidence:selection.meta.receipt||null,arrangement:selection.edited?null:selection.meta.arrangement||null,
      requested_heading:requestedHeading};
  }
  function reopen(data,record,forward,independent){
    if(record?.schema!=="uru.02f.inspection.v1"||record.release!==(data.release||data.schema))
      issue("File belongs to a different release");
    if(record.requested_heading!==null&&!finiteTuple(record.requested_heading,3))issue("Malformed requested heading");
    const selection_=selection(data,record.arm,record.locator,record.stops_deg,forward,independent);
    let index=record.selected?selection_.options.findIndex(x=>x.id===record.selected.id):0;
    const expected=exportState(data,selection_,index,record.requested_heading);
    if(index<0||!same(expected.lengths,record.lengths)||!same(expected.target,record.target)||
       expected.request_id!==record.request_id||expected.status!==record.status||
       expected.reason!==record.reason||!equal(expected.evidence,record.evidence)||
       !equal(expected.arrangement,record.arrangement)||
       !equal(expected.selected,record.selected))issue("Saved point or pose does not match the released evidence");
    return {selection:selection_,index,heading:record.requested_heading};
  }
  return {rad,states,names,color,fields,finiteTuple,same,equal,state,length,coordinate,stops,row,
          setup,lookup,verify,selection,requestId,exportState,reopen};
});
