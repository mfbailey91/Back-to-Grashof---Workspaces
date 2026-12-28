/* Read compact atlas chunks and replay only the checked physical requests packaged here. */
"use strict";
(() => {
  const corpus = globalThis.uru02f4Atlas;
  if (!corpus) return;
  const pending = new Map(), loaded = new Map();
  const root = new URL("../", document.currentScript.src);
  const stable = value => {
    if (Array.isArray(value)) return "[" + value.map(stable).join(",") + "]";
    if (value && typeof value === "object")
      return "{" + Object.keys(value).sort().map(k => JSON.stringify(k) + ":" + stable(value[k])).join(",") + "}";
    return JSON.stringify(value);
  };
  const physical = request => {
    const {angles, heading, ...point} = request;
    return {...point, ...(angles && Object.keys(angles).length ? {angles} : {}),
      ...(heading == null ? {} : {heading})};
  };
  const experiment = new URLSearchParams(location.search).get("research");
  const research = experiment==="02f5b"?globalThis.uru02f5bReplay:
    experiment==="02f5a"?globalThis.uru02f5aReplay:
    experiment==="02f5"?globalThis.uru02f5Replay:null;
  const fragments=research?.fragments??[];
  function canonical(fields) {
    return "{"+Object.keys(fields).sort().map(k=>JSON.stringify(k)+":"+fragments[fields[k]]).join(",")+"}\n";
  }
  function wire(value) {
    if(!Array.isArray(value))return value;
    const [point,capsule]=value;
    const text=canonical(point);
    return {...JSON.parse(text),point_record_json:text,
      effective_full_json:fragments[point.effective_full]+"\n",study_point_json:canonical(capsule)};
  }
  function section(value) {
    if(typeof value!=="number")return value;
    const text=fragments[value]+"\n";
    return {...JSON.parse(text),record_json:text};
  }
  function attached(point,compact,effective,attachment) {
    if(Array.isArray(point)){
      return compact?canonical(point[1])===attachment:
        fragments[point[0].effective_full]+"\n"===effective&&(attachment===undefined||canonical(point[0])===attachment);
    }
    return compact?point.study_point_json===attachment:
      point.effective_full_json===effective&&(attachment===undefined||point.point_record_json===attachment);
  }
  const points = [...corpus.points,...(research?.points??[])];
  const index = new Map(points.map(item => [stable(physical(item.request)), item]));
  const retained = new Map();
  const key = request => stable(physical(request));
  const bareRequest = ({heading,...request}) => request;
  const groups=new Map((research?.histories??[]).map(group=>[key(group.request),group]));
  const admitted=new Map();
  const member=(group,ray)=>group.rays.findIndex(candidate=>stable(candidate)===stable(ray));
  function historyPoint(request,admit=false) {
    const identity=key(bareRequest(request)),group=groups.get(identity);
    if(!group)return null;
    const before=admitted.get(identity)??0;
    const next=request.heading==null?-1:member(group,request.heading);
    if(next<0&&request.heading!=null){
      if(before)throw new Error("This exact direction is not packaged with the current checked history. Open the live Lab.");
      return null;
    }
    const mask=before|(next<0?0:1<<next),state=group.states[mask];
    const point=next<0?state?.record:group.selected[mask]?.[next];
    if(!point)throw new Error("No sealed point matches this exact checked history.");
    if(admit)admitted.set(identity,mask);
    return {state,point};
  }
  function matching(request) {
    return request.heading==null ? retained.get(key(request))??index.get(key(request)) : index.get(key(request));
  }
  function pointFor(item,request) {
    return wire(request.heading==null&&item?.bare ? item.bare : item?.record??null);
  }
  function witnesses(point) {
    return point.heading ? [point.heading.witness,...point.heading.alternatives] : [point.witness];
  }
  async function atlasAssociation(view,request,point) {
    if(!view)return;
    const grid=corpus.registry.datasets[view.grid];
    if(!grid||grid.id!==view.dataset_id)throw new Error("The study atlas registration changed.");
    const same=globalThis.Uru02F4UI?.sameProfile;
    if(!same||!same(request,grid.input))throw new Error("The study atlas belongs to a different physical profile.");
    if(view.index!=null){
      if(grid.axis_order.length===3){
        const axis=grid.axis_order.indexOf(view.axis);
        const stride=grid.axis_order.slice(0,axis).reduce((prod,k)=>prod*grid.axes[k].length,1);
        const count=grid.axes[view.axis]?.length;
        if(axis<0||!count||Math.floor(view.index/stride)%count!==view.slice)
          throw new Error("The saved atlas center belongs to a different slice.");
      }
      const row=await globalThis.uru02f4Replay.row(view.grid,view.index);
      if(!row||view.proof_id!==row.full.evidence_id||
          !globalThis.Uru02F2State.exactVector(request.p,row.p))
        throw new Error("The saved atlas center or proof reference changed.");
    }else if(view.proof_id)throw new Error("A proof reference requires an exact atlas center.");
  }
  globalThis.uru02f4Replay = {
    keepsHistory(request) {
      const group=groups.get(key(bareRequest(request)));
      return Boolean(group&&(request.heading==null||member(group,request.heading)>=0));
    },
    openPoint(request) {
      const selected=historyPoint(request,true);
      if(selected)return wire(selected.point);
      const item=matching(request),point=pointFor(item,request);
      if(item?.bare&&request.heading!=null)retained.set(key(bareRequest(request)),item);
      return point;
    },
    openDirection(kind,packet) {
      const checked=kind==="circle"?historyPoint(packet.request):null;
      const item=checked?.state??(kind==="map"?index.get(key(bareRequest(packet.request))):matching(packet.request));
      const point=checked?wire(checked.point):pointFor(item,packet.request);
      const check=kind==="circle" ? section(item?.circles?.[packet.azimuth]) : item?.maps?.[packet.branch];
      const identity=point?.effective_full?.calculation_id;
      if(!check||packet.effective_id!=null&&identity!==packet.effective_id)
        throw new Error("Calculation required for this exact direction request.");
      return {record:check,revision:packet.revision,effective_id:identity};
    },
    async openEvidence(request,proof,study=null,stillCurrent=()=>true) {
      const M=globalThis.Uru02F2State;
      const compact=study?.schema===M?.compactStudy;
      const v2=study?.schema===M?.atlasStudy;
      if(study){
        const {units,...authored}=M.readStudy(study).input;
        if(key(authored)!==key(request))throw new Error("The study and replay request differ.");
      }
      const attachment=study?.evidence?.point_json;
      if((compact||v2)&&(typeof attachment!=="string"||!attachment.trim()))
        throw new Error("Missing canonical point evidence.");
      if(compact&&(study.evidence.sphere_json!==undefined||study.evidence.receipt_json!==undefined))
        throw new Error("Compact studies must carry one authoritative point attachment.");
      const wanted=key(request),physicalKey=key(bareRequest(request)),group=groups.get(physicalKey),pinned=[];
      if(group){
        const assigned=request.heading==null?-1:member(group,request.heading);
        for(const [mask,state] of Object.entries(group.states)){
          const variant=assigned<0?request.heading==null?state.record:null:group.selected[mask]?.[assigned];
          if(variant)pinned.push([state,variant,Number(mask)]);
        }
      }
      for(const item of points){
        if(key(item.request)===wanted)pinned.push([item,item.record]);
        if(request.heading==null&&item.bare&&key(bareRequest(item.request))===wanted)pinned.push([item,item.bare]);
      }
      const entry=pinned.find(([,point])=>attached(point,compact,proof,attachment));
      if(!entry)throw new Error("Open the live Lab to verify the exact selected point and its sphere evidence.");
      const [item,encodedPoint,mask]=entry;
      const point=wire(encodedPoint);
      if(study){
        const ev=study.evidence;
        for(const field of ["request_id","profile_id","calculation_id","evidence_hash","direction_evidence_hash","engine","receipt_json"])
          if((!compact||field!=="receipt_json")&&ev[field]!==point[field])
            throw new Error("Study evidence or position receipt changed.");
        if(stable(study.identities)!==stable(point.identities))throw new Error("Study calculation identities changed.");
        if(ev.witness_id&&!witnesses(point).some(pose=>pose?.witness_id===ev.witness_id))
          throw new Error("The saved assembly did not reopen.");
        const selected=study.selection;
        if(selected&&(selected.witness_id!==ev.witness_id||selected.request_id!==point.request_id||
            selected.calculation_id!==point.calculation_id||
            selected.direction_evidence_hash&&selected.direction_evidence_hash!==point.direction_evidence_hash))
          throw new Error("The saved assembly belongs to a different request.");
        await atlasAssociation(study.atlas,request,point);
      }
      if(!stillCurrent())throw new Error("The physical study changed while the import was being checked.");
      if(mask!==undefined){
        admitted.set(physicalKey,(admitted.get(physicalKey)??0)|mask);
        return;
      }
      if(item.bare)retained.set(key(bareRequest(item.request)),item);
      else if(request.heading==null)retained.delete(wanted);
    },
    row(dataset, index) {
      const meta = corpus.datasets[dataset]?.shards.find(chunk => index >= chunk.start && index < chunk.start + chunk.count);
      if (!meta) return Promise.resolve(null);
      const key = dataset + ":" + meta.start;
      if (loaded.has(key)) return Promise.resolve(loaded.get(key)[index - meta.start]);
      if (!pending.has(key)) {
        const promise = new Promise((resolve, reject) => {
          const script = document.createElement("script");
          script.src = new URL(meta.file, root).href;
          script.addEventListener("load", () => {
            script.remove();
            if (loaded.has(key)) resolve(loaded.get(key));
            else reject(new Error("Atlas shard inventory did not match."));
          });
          script.addEventListener("error", () => {
            script.remove();
            reject(new Error("Atlas shard is unavailable."));
          });
          document.head.append(script);
        });
        pending.set(key, promise);
        promise.then(() => pending.delete(key), () => pending.delete(key));
      }
      return pending.get(key).then(rows => rows[index - meta.start]);
    }
  };
  globalThis.uru02f4AcceptChunk = (dataset, start, rows) => {
    const meta = corpus.datasets[dataset]?.shards.find(chunk => chunk.start === start);
    if (!meta || meta.count !== rows.length || rows.some((row, offset) => row.index !== start + offset)) return;
    loaded.set(dataset + ":" + start, rows);
  };
})();
