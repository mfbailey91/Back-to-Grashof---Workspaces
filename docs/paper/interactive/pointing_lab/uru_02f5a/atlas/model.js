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
       grid.units!=="model"||!Number.isSafeInteger(grid.denominator)||grid.denominator<1||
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
    const indices={};
    for(let i=0;i<axes.length;i++){
      if(!Number.isFinite(number(p[i])))return null;
      const parts=String(p[i]).split("/");
      const values=grid.axes[axes[i]];
      const where=values.findIndex(v=>parts.every(n=>/^[+-]?\d+$/.test(n))
        ?BigInt(v)*BigInt(parts[1]??1)===BigInt(parts[0])*BigInt(grid.denominator)
        :exact(v,grid.denominator)===String(p[i]));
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
    const value=grid.fields[layer][index];
    return layer==="finite"&&value==="N"&&grid.fields.free[index]==="Y"?"L":value;
  }

  function rows(grid,indices){
    return indices.map(index=>[index,...point(grid,index),...layers.map(layer=>grade(grid.fields[layer][index])),
      code(grid,index,"finite")==="L"?"PROVED_LOSS":grid.fields.free[index]==="Y"&&grid.fields.finite[index]==="O"?"UNRESOLVED":"",
      grid.fields.reason[index],grid.id,...layers.map(layer=>grid.proof+"/"+index+"/"+layer)]);
  }

  function exactStudy(input) {
    if(!input||!Array.isArray(input.abc)||input.abc.length!==3||!Array.isArray(input.p)||input.p.length!==3||
       !Array.isArray(input.stops)||input.stops.length!==5||!input.stops.every(domain)||
       ![...input.abc,...input.p].every(v=>Number.isFinite(number(v))))throw new Error("Cannot open an incomplete physical configuration.");
    return {schema:"uru.02f3.study.v1",input:{...input,units:"model"},
      policy:{assisted:false},view:{plane:{axis:"z",offset:0,n:27},layer:"full_pointing",mode:"section",clip:false}};
  }

  function labUrl(input,returnQuery,path="uru_02f5a/atlas/index.html") {
    const url=new URL("../../index.html",location.href);
    url.search=new URLSearchParams({lab:"v2",family:"A",workspace:"limited",experiment:"02f4",
      research:"02f5a",study:JSON.stringify(exactStudy(input)),atlasReturn:path+"?"+returnQuery}).toString();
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

  const api={axes,layers,reasons,number,exact,grade,domain,validate,total,digits,indexOf,point,ticks,centerOf,samePoint,
            section,code,rows,exactStudy,labUrl,gridPath,csv};
  if(typeof module==="object")module.exports=api;
  else globalThis.Uru5aAtlasModel=Object.freeze(api);
})();
