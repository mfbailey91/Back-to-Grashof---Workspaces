"use strict";
/* Corpus and digest ledger are installed by the offline builder. */
((data)=>{
  const base=new URL(".",document.currentScript.src), scripts=new Map(), waiting=new Map();
  const pointKey=q=>key([q.abc,q.stops,q.angles??{},q.p,q.heading??null]);
  const shape=q=>key([q.abc,q.stops,q.angles??{},q.n,q.span??null]);
  const knownPoints=new Map(data.points.map(p=>[pointKey(p.request),p]));
  const knownPlanes=new Map(data.planes.map(p=>[key([shape(p.request),p.request.axis,p.request.offset]),p]));
  const knownVolumes=new Map(data.volumes.map(v=>[shape(v.grid),v]));
  function key(x){
    if(Array.isArray(x))return "["+x.map(key).join(",")+"]";
    if(x&&typeof x==="object")return "{"+Object.keys(x).sort().map(k=>JSON.stringify(k)+":"+key(x[k])).join(",")+"}";
    return JSON.stringify(x);
  }
  function hash(bytes){
    return crypto.subtle.digest("SHA-256",new TextEncoder().encode(bytes)).then(buffer=>
      Array.from(new Uint8Array(buffer),b=>b.toString(16).padStart(2,"0")).join(""));
  }
  function load(descriptor){
    if(scripts.has(descriptor.file))return scripts.get(descriptor.file);
    const promise=new Promise((resolve,reject)=>{
      const tag=document.createElement("script");
      const fail=()=>{
        waiting.delete(descriptor.file);scripts.delete(descriptor.file);tag.remove();
        reject(new Error("Offline evidence chunk is missing or changed."));
      };
      waiting.set(descriptor.file,{resolve,reject,descriptor,tag,fail});
      tag.async=true;
      tag.src=new URL(descriptor.file,base).href;
      tag.onerror=fail;
      tag.onload=()=>{
        if(!waiting.get(descriptor.file)?.found || waiting.get(descriptor.file)?.descriptor!==descriptor){
          if(waiting.has(descriptor.file))fail();
        }
      };
      document.head.append(tag);
    });
    scripts.set(descriptor.file,promise);
    if(scripts.size>52)scripts.delete(scripts.keys().next().value);
    return promise;
  }
  globalThis.uru02f2AcceptChunk=async function(file,bytes){
    const entry=waiting.get(file);
    if(!entry||entry.found)return;
    entry.found=true;
    try{
      if(typeof bytes!=="string"||await hash(bytes)!==entry.descriptor.sha256)throw new Error("changed");
      const shard=JSON.parse(bytes);
      if(shard.grid_id!==entry.descriptor.grid_id||shard.start!==entry.descriptor.start||
         shard.rows.length!==entry.descriptor.count||
         shard.rows.some((r,i)=>r.index!==shard.start+i))throw new Error("identity");
      waiting.delete(file);entry.tag.remove();entry.resolve(shard.rows);
    }catch{entry.fail();}
  };
  async function checked(item){
    if(await hash(item.bytes)!==item.sha256)throw new Error("Offline evidence is missing or changed.");
    return JSON.parse(item.bytes);
  }
  async function openGrid(query){
    const direct=knownPlanes.get(key([shape(query),query.axis,query.offset]));
    if(direct){
      const response=await checked(direct);
      const start=query.start??0,end=Math.min(response.grid.total,start+(query.count??response.grid.total));
      return {grid:response.grid,start,rows:response.rows.slice(start,end),complete:end===response.grid.total};
    }
    const v=knownVolumes.get(shape(query));
    if(!v)return null;
    const axis=query.axis;
    const fixed=axis==="volume"?-1:"xyz".indexOf(axis);
    if(axis!=="volume"&&(fixed<0||typeof query.offset!=="number"))return null;
    const n=v.grid.n;
    const frame=fixed<0?v.grid:v.planes[axis][v.grid.values.indexOf(query.offset)];
    if(!frame)return null;
    const planeIndex=fixed<0?-1:v.grid.values.indexOf(query.offset);
    const start=query.start??0,end=Math.min(frame.total,start+(query.count??frame.total));
    if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<=start)return null;
    const indices=Array.from({length:end-start},(_,i)=>{
      if(fixed<0)return start+i;
      const digits=[(start+i)%n,Math.floor((start+i)/n)];
      digits.splice(fixed,0,planeIndex);
      return digits[0]+n*(digits[1]+n*digits[2]);
    });
    const chunks=new Map();
    await Promise.allSettled([...new Set(indices.map(index=>Math.floor(index/n**2)))].map(async slice=>{
      chunks.set(slice,await load(v.shards[slice]));
    }));
    const rows=[],missing=[];
    indices.forEach((index,i)=>{
      const item=chunks.get(Math.floor(index/n**2))?.[index%n**2];
      if(item)rows.push(fixed<0?item:{...item,index:start+i});
      else missing.push(start+i);
    });
    return {grid:frame,start,rows,missing,complete:end===frame.total&&!missing.length};
  }
  async function openPoint(query){
    const item=knownPoints.get(pointKey(query));
    return item?checked(item):null;
  }
  globalThis.uru02f2Replay={schema:"uru.02f2.replay.v1",points:[],grids:[],openGrid,openPoint,
    studies:data.studies,volumes:data.volumes.map(v=>v.grid)};
})(/* CORPUS */);
