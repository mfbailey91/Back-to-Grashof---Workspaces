"use strict";

(() => {
  const axes=["x","y","z"];
  const layers=["ideal","free","finite","position"];
  const grades=Object.freeze({Y:"YES",N:"NO",O:"OPEN",U:"UNCOMPUTED",C:"CONFLICT",X:"CONFLICT"});
  const reasons=Object.freeze({
    R:"A short first link forces an anti-radial wrist exclusion.",
    I:"The nearest wrist-center radius violates the inner shell.",
    E:"The farthest wrist-center radius violates the outer shell.",
    W:"A wrist center can leave the admitted yaw wedges.",
    F:"The finite shoulder and wrist construction covers the whole sphere.",
    C:"A physical contact gap supplied an independently checked excluded direction.",
    G:"The sufficient finite-stop guard leaves some directions undecided.",
    D:"A directed contact comparison remains undecided.",
    S:"The registered sphere fallback resolved this center."
  });

  function number(scalar) {
    if(typeof scalar==="number")return Number.isFinite(scalar)?scalar:NaN;
    if(typeof scalar!=="string"||!scalar.trim())return NaN;
    const fields=scalar.split("/");
    if(fields.length===1)return Number(fields[0]);
    if(fields.length!==2||!fields.every(part=>part.trim()))return NaN;
    return Number(fields[0])/Number(fields[1]);
  }

  function rational(value) {
    const text=String(value);
    if(/^[-+]?\d+\/[-+]?\d+$/.test(text)){
      const [n,d]=text.split("/").map(BigInt);
      if(d!==0n)return [n,d];
    }else{
      const match=/^([-+]?)(\d+)(?:\.(\d+))?(?:e([-+]?\d+))?$/i.exec(text);
      if(match){
        const precision=(match[3]?.length??0)-Number(match[4]??0);
        if(Math.abs(precision)>1000)return null;
        const n=BigInt((match[1]==="-"?"-":"")+match[2]+(match[3]??""));
        return precision<0?[n*10n**BigInt(-precision),1n]:[n,10n**BigInt(precision)];
      }
    }
    return null;
  }

  function sameScalar(a,b) {
    const left=rational(a),right=rational(b);
    return !!(left&&right&&left[0]*right[1]===right[0]*left[1]);
  }

  function sameVector(a,b,length) {
    return Array.isArray(a)&&Array.isArray(b)&&a.length===length&&b.length===length&&a.every((v,i)=>sameScalar(v,b[i]));
  }

  function sameMechanism(left,right) {
    if(!left||!right||(left.units??"model")!==(right.units??"model")||
       !sameVector(left.abc,right.abc,3)||!Array.isArray(left.stops)||!Array.isArray(right.stops)||
       left.stops.length!==5||right.stops.length!==5)return false;
    const normalize=span=>span===null?null:Array.isArray(span?.[0])?span:[span];
    const angle=value=>({units:"degrees",signs:[1,1,1,1,1],offsets:[0,0,0,0,0],...value});
    const a=angle(left.angles),b=angle(right.angles);
    return a.units===b.units&&sameVector(a.signs,b.signs,5)&&sameVector(a.offsets,b.offsets,5)&&left.stops.every((span,i)=>{
      const x=normalize(span),y=normalize(right.stops[i]);
      return x===null||y===null?x===y:x.length===y.length&&x.every((pair,j)=>sameVector(pair,y[j],2));
    });
  }

  function exact(integer,denominator) {
    const n=BigInt(integer),d=BigInt(denominator);
    let a=n<0n?-n:n,b=d;
    while(b) [a,b]=[b,a%b];
    return d/a===1n?String(n/a):String(n/a)+"/"+String(d/a);
  }

  function grade(value) {
    if(typeof value==="object"&&value!==null)return grade(value.strict_status??value.status??value.grade);
    return grades[value]??({FULL:"YES",YES:"YES",NO:"NO",OPEN:"OPEN",UNCOMPUTED:"UNCOMPUTED",CONFLICT:"CONFLICT"}[value]??"UNCOMPUTED");
  }

  function domain(input) {
    if(input===null)return true;
    if(!Array.isArray(input)||!input.length)return false;
    const pairs=Array.isArray(input[0])?input:[input];
    return pairs.every(row=>Array.isArray(row)&&row.length===2&&row.every(v=>Number.isFinite(number(v)))&&number(row[0])<=number(row[1]));
  }

  function validate(grid,profile,entry,kind) {
    if(!grid||!entry||grid.id!==entry.id||grid.profile!==profile.id||grid.window!==kind||
       grid.units!=="model"||!sameMechanism(grid,profile)||entry.grid_id&&grid.grid_id!==entry.grid_id||!Number.isSafeInteger(grid.denominator)||grid.denominator<1||
       !Array.isArray(grid.order)||grid.order.join(",")!=="x,y,z"||typeof grid.proof!=="string"||!grid.proof||entry.proof&&grid.proof!==entry.proof) {
      throw new Error("Atlas grid identity, window, units or proof changed.");
    }
    let total=1;
    for(const axis of axes){
      const ticks=grid.axes?.[axis];
      if(!Array.isArray(ticks)||!ticks.length||ticks.some((v,i)=>!Number.isSafeInteger(v)||i>0&&v<=ticks[i-1])){
        throw new Error("Atlas coordinates are missing or unordered.");
      }
      total*=ticks.length;
    }
    if(!Number.isSafeInteger(total)||layers.some(key=>typeof grid.fields?.[key]!=="string"||
       grid.fields[key].length!==total||/[^YNOUCX]/.test(grid.fields[key]))||
       typeof grid.fields?.reason!=="string"||grid.fields.reason.length!==total)throw new Error("Incomplete atlas field or unknown grade.");
    if(["finite_5a","finite_b4"].some(key=>typeof grid.fields[key]!=="string"||
       grid.fields[key].length!==total||/[^YNOUCX]/.test(grid.fields[key])))throw new Error("Incomplete atlas comparison fields.");
    for(let i=0;i<total;i++){
      const {ideal,free,finite,position}=grid.fields;
      if(finite[i]==="Y"&&(free[i]==="N"||position[i]==="N"||ideal[i]==="N")||free[i]==="Y"&&ideal[i]==="N"){
        throw new Error("Contradictory shared-center grades at index "+i+".");
      }
    }
    return grid;
  }

  function total(grid){return grid.axes.x.length*grid.axes.y.length*grid.axes.z.length;}

  function digits(grid,index) {
    if(!Number.isSafeInteger(index)||index<0||index>=total(grid))throw new Error("Index is outside this grid.");
    const nx=grid.axes.x.length,ny=grid.axes.y.length;
    return {x:index%nx,y:Math.floor(index/nx)%ny,z:Math.floor(index/(nx*ny))};
  }

  function indexOf(grid,coordinates) {
    const {x,y,z}=coordinates;
    if(!axes.every(a=>Number.isSafeInteger(coordinates[a])&&coordinates[a]>=0&&coordinates[a]<grid.axes[a].length))throw new Error("Coordinates are outside this grid.");
    return x+grid.axes.x.length*(y+grid.axes.y.length*z);
  }

  function ticks(grid,indices){return axes.map(axis=>grid.axes[axis][indices[axis]]);}
  function point(grid,index){
    return ticks(grid,digits(grid,index)).map(v=>exact(v,grid.denominator));
  }

  function centerOf(grid) {
    return indexOf(grid,Object.fromEntries(axes.map(axis=>{
      const values=grid.axes[axis];
      let selected=0;
      for(let i=1;i<values.length;i++)if(Math.abs(values[i])<Math.abs(values[selected]))selected=i;
      return [axis,selected];
    })));
  }

  function samePoint(grid,p) {
    if(!Array.isArray(p)||p.length!==3)return null;
    const indices={};
    for(let i=0;i<axes.length;i++){
      const target=rational(p[i]);
      if(!target)return null;
      const values=grid.axes[axes[i]];
      const where=values.findIndex(v=>BigInt(v)*target[1]===target[0]*BigInt(grid.denominator));
      if(where<0)return null;
      indices[axes[i]]=where;
    }
    return indexOf(grid,indices);
  }

  function section(grid,index,plane){
    const at=digits(grid,index), [u,v]=plane, fixed=axes.find(axis=>!plane.includes(axis));
    const rows=[];
    for(let j=0;j<grid.axes[v].length;j++)
      for(let i=0;i<grid.axes[u].length;i++)rows.push(indexOf(grid,{...at,[u]:i,[v]:j}));
    return {fixed,coordinate:exact(grid.axes[fixed][at[fixed]],grid.denominator),i:at[fixed],rows};
  }

  function code(grid,index,layer){
    if(layer==="change4"||layer==="change5"){
      const before=grid.fields[layer==="change4"?"finite_5a":"finite_b4"][index];
      const after=grid.fields[layer==="change4"?"finite_b4":"finite"][index];
      if(before==="O"&&after==="Y")return "A";
      if(before==="O"&&after==="N")return "B";
      if((before==="Y"||before==="N")&&after!==before)return "X";
      return after==="O"?"O":after==="U"?"U":after==="C"||after==="X"?"X":"D";
    }
    const value=grid.fields[layer][index];
    return layer==="finite"&&value==="N"&&grid.fields.free[index]==="Y"?"L":value;
  }

  function rows(grid,section,plane){
    return section.rows.map(index=>[index,...point(grid,index),...layers.map(layer=>grade(grid.fields[layer][index])),
      code(grid,index,"finite")==="L"?"PROVED_LOSS":grid.fields.free[index]==="Y"&&grid.fields.finite[index]==="O"?"UNRESOLVED":"",
      grid.fields.reason[index],grid.id,...layers.map(layer=>grid.proof+"/"+index+"/"+layer),
      grade(grid.fields.finite_5a[index]),grade(grid.fields.finite_b4[index]),
      changeLabel(code(grid,index,"change4")),changeLabel(code(grid,index,"change5")),
      grid.grid_id,grid.policy,plane,section.coordinate]);
  }

  function changeLabel(code){
    return ({A:"OPEN → YES",B:"OPEN → NO",O:"OPEN",D:"UNCHANGED",U:"UNCOMPUTED",X:"CONFLICT"})[code];
  }

  function eligibleOverlay(record,owner) {
    return record?.scope==="whole-profile-full-pointing"&&record.status==="PROVED"&&
      typeof record.proof==="string"&&/^[a-f0-9]{64}$/i.test(record.proof)&&sameMechanism(record,owner)&&
      ["outer_radius","yaw_degrees","finger"].every(key=>number(record[key])>0)&&number(record.yaw_degrees)<90;
  }

  function exactStudy(input) {
    if(!input||!Array.isArray(input.abc)||input.abc.length!==3||!Array.isArray(input.p)||input.p.length!==3||
       !Array.isArray(input.stops)||input.stops.length!==5||!input.stops.every(domain)||(input.units??"model")!=="model"||
       ![...input.abc,...input.p].every(v=>Number.isFinite(number(v))))throw new Error("Cannot open an incomplete physical configuration.");
    return {schema:"uru.02f3.study.v1",input:{...input,units:"model"},
      policy:{assisted:false},view:{plane:{axis:"z",offset:0,n:27},layer:"full_pointing",mode:"section",clip:false}};
  }

  function labUrl(input,returnQuery,path="uru_02f5b/atlas/index.html") {
    const url=new URL("../../index.html",location.href);
    url.search=new URLSearchParams({lab:"v2",family:"A",workspace:"limited",experiment:"02f4",
      research:"02f5b",study:JSON.stringify(exactStudy(input)),atlasReturn:path+"?"+returnQuery}).toString();
    return url.href;
  }

  function gridPath(path) {
    if(typeof path!=="string"||!/^data\/[a-zA-Z0-9_.-]+$/.test(path))throw new Error("Unsafe atlas shard path.");
    return path;
  }

  function csv(table) {
    return table.map(row=>row.map(v=>{
      const s=String(v??"");
      return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s;
    }).join(",")).join("\r\n")+"\r\n";
  }

  async function labeledPng(blob,metadata) {
    const source=new Uint8Array(await blob.arrayBuffer());
    const tail=source.length-12;
    if(tail<8||String.fromCharCode(...source.slice(tail+4,tail+8))!=="IEND")throw new Error("Cannot label an incomplete section image.");
    const encoder=new TextEncoder();
    const body=encoder.encode("Pointing Lab section\0\0\0\0\0"+JSON.stringify(metadata));
    const label=new Uint8Array(body.length+12),view=new DataView(label.buffer);
    view.setUint32(0,body.length);
    label.set(encoder.encode("iTXt"),4);
    label.set(body,8);
    let crc=0xffffffff;
    for(const value of label.slice(4,body.length+8)){
      crc^=value;
      for(let i=0;i<8;i++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);
    }
    view.setUint32(body.length+8,(crc^0xffffffff)>>>0);
    const headerEnd=20+new DataView(source.buffer).getUint32(8);
    return new Blob([source.slice(0,headerEnd),label,source.slice(headerEnd)],{type:"image/png"});
  }

  const api={axes,layers,reasons,number,exact,grade,domain,validate,total,digits,indexOf,point,ticks,centerOf,samePoint,
            section,code,rows,exactStudy,labUrl,gridPath,csv,rational,sameScalar,sameVector,sameMechanism,changeLabel,eligibleOverlay,labeledPng};
  if(typeof module==="object")module.exports=api;
  else globalThis.Uru5bAtlasModel=Object.freeze(api);
})();
