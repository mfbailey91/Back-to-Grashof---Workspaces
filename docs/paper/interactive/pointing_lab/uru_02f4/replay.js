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
  const research = new URLSearchParams(location.search).get("research")==="02f5";
  const points = research ? [...corpus.points,...(globalThis.uru02f5Replay?.points??[])] : corpus.points;
  const index = new Map(points.map(item => [stable(physical(item.request)), item]));
  const retained = new Map();
  const key = request => stable(physical(request));
  const bareRequest = ({heading,...request}) => request;
  function matching(request) {
    return request.heading==null ? retained.get(key(request))??index.get(key(request)) : index.get(key(request));
  }
  function pointFor(item,request) {
    return request.heading==null&&item?.bare ? item.bare : item?.record??null;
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
    openPoint(request) {
      const item=matching(request),point=pointFor(item,request);
      if(item?.bare&&request.heading!=null)retained.set(key(bareRequest(request)),item);
      return point;
    },
    openDirection(kind,packet) {
      const item=kind==="map"?index.get(key(bareRequest(packet.request))):matching(packet.request);
      const point=pointFor(item,packet.request);
      const check=kind==="circle" ? item?.circles?.[packet.azimuth] : item?.maps?.[packet.branch];
      const identity=point?.effective_full?.calculation_id;
      if(!check||packet.effective_id!=null&&identity!==packet.effective_id)
        throw new Error("Calculation required for this exact direction request.");
      return {record:check,revision:packet.revision,effective_id:identity};
    },
    async openEvidence(request,proof,study=null,stillCurrent=()=>true) {
      const M=globalThis.Uru02F2State;
      const compact=study?.schema===M?.compactStudy;
      const v2=study?.schema===M?.atlasStudy;
      const attachment=study?.evidence?.point_json;
      if((compact||v2)&&(typeof attachment!=="string"||!attachment.trim()))
        throw new Error("Missing canonical point evidence.");
      if(compact&&(study.evidence.sphere_json!==undefined||study.evidence.receipt_json!==undefined))
        throw new Error("Compact studies must carry one authoritative point attachment.");
      if(study){
        const {units,...authored}=M.readStudy(study).input;
        if(key(authored)!==key(request))throw new Error("The study and replay request differ.");
      }
      const wanted=key(request),pinned=[];
      for(const item of points){
        if(key(item.request)===wanted)pinned.push([item,item.record]);
        if(request.heading==null&&item.bare&&key(bareRequest(item.request))===wanted)pinned.push([item,item.bare]);
      }
      const entry=pinned.find(([,point])=>compact?point.study_point_json===attachment:
        point.effective_full_json===proof&&(attachment===undefined||point.point_record_json===attachment));
      if(!entry)throw new Error("Open the live Lab to verify the exact selected point and its sphere evidence.");
      const [item,point]=entry;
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
