/* Opt-in, receipt-linked full-pointing voxel sections. */
"use strict";
globalThis.Uru02F4UI=(()=>{
  const query=new URLSearchParams(location.search);
  const active=()=>query.get("lab")==="v2"&&query.get("family")==="A"&&
    query.get("workspace")==="limited"&&query.get("experiment")==="02f4";
  const schema="uru.02f4.study-view.v1";
  const axes=["x","y","z"];
  const full=["UNCOMPUTED","OPEN","NO","FULL","CONFLICT"];
  const layers=["pointing","difference","position"];
  const palette={
    FULL:"#1385769c",NO:"#ae563a75",OPEN:"#b6923978",UNCOMPUTED:"#dce8e7",
    CONFLICT:"#8d3b879c",YES:"#55758d9c","NUMERIC YES":"#55758d65",OUTSIDE:"#f4f8f8"
  };
  const sources=()=>globalThis.uru02f4Atlas;
  const catalog=()=>sources()?.registry?.datasets??{};
  const dataset=id=>catalog()[id];
  const packed=id=>sources()?.datasets?.[id];
  const stack=new Map();
  const $=id=>document.getElementById(id);
  const number=value=>globalThis.Uru02F2State?.numeric(value)??Number(value);
  const degrees=value=>Number(value.toPrecision(8)).toString();
  const isVolume=grid=>grid.axis_order.length===3;
  const defaultAxis=grid=>isVolume(grid)?"z":axes.find(axis=>!grid.axis_order.includes(axis));
  const stored=(id,name)=>packed(id)?.[name];
  const vector=p=>Array.isArray(p)&&p.length===3;
  const describeAxis=grid=>grid.axis_order.map(axis=>axis.toUpperCase()).join("");
  const inventory=()=>Object.entries(catalog()).filter(([id,grid])=>
    packed(id)&&grid?.total>0&&grid.axis_order?.every(key=>grid.axes?.[key]?.length));
  const targetFromStudy=study=>study?.input?.p;

  const profileInput=input=>({abc:input.abc,stops:input.stops,angles:input.angles??{}});

  function sameProfile(a,b){
    const M=globalThis.Uru02F2State;
    if(!a||!b||!M.exactVector(a.abc,b.abc)||!Array.isArray(a.stops)||!Array.isArray(b.stops)||
        a.stops.length!==5||b.stops.length!==5)return false;
    const aa=a.angles??{},bb=b.angles??{},units=aa.units??"degrees";
    if(units!==(bb.units??"degrees"))return false;
    const zeros=[0,0,0,0,0],ones=[1,1,1,1,1];
    // Authored degrees use decimal-to-rational conversion. Literal radian
    // numbers retain their encoded binary64 value in the physical request.
    const scalar=value=>units==="degrees"?String(value):value;
    const equal=(x,y)=>M.exactVector([scalar(x),0,0],[scalar(y),0,0]);
    const spans=domain=>{
      const parts=M.simple(domain)?[domain]:domain;
      const merged=[];
      for(const [low,high] of parts){
        const prior=merged.at(-1);
        if(prior&&equal(prior[1],low))prior[1]=high;
        else merged.push([low,high]);
      }
      return merged;
    };
    return (aa.signs??ones).every((x,i)=>x===(bb.signs??ones)[i])&&
      (aa.offsets??zeros).every((x,i)=>equal(x,(bb.offsets??zeros)[i]))&&
      a.stops.every((x,i)=>{
        const y=b.stops[i];
        if(x===null||y===null)return x===y;
        try{
          const left=spans(x),right=spans(y);
          return left.length===right.length&&left.every((p,j)=>p.every((v,k)=>equal(v,right[j][k])));
        }catch{return false;}
      });
  }

  function conflictingVerdicts(row,native,nativeRequestId=row?.request_id){
    const value=native?.strict_status??native?.status;
    const grade=value==="YES"?"FULL":value;
    const decisive=["FULL","NO"];
    return Boolean(row&&native?.physical_id===nativeRequestId&&decisive.includes(grade)&&
      decisive.includes(row.full?.status)&&grade!==row.full.status);
  }

  function selectedStudy(id){
    const studies=sources()?.studies??[];
    return studies.find(entry=>entry.grid===id)?.study;
  }

  function meta(value){
    const grid=dataset(value?.grid);
    const required=["schema","grid","dataset_id","axis","slice","layer","index"];
    if(!grid||!required.every(key=>Object.hasOwn(value,key))||
        Object.keys(value).some(key=>!required.includes(key)&&key!=="proof_id")||
        Object.hasOwn(value,"proof_id")&&value.proof_id!==null&&typeof value.proof_id!=="string"||
        value.schema!==schema||value.dataset_id!==grid.id||
        !layers.includes(value.layer)||!Number.isInteger(value.slice)||
        !axes.includes(value.axis)||value.slice<0||
        (isVolume(grid)?value.slice>=grid.axes[value.axis].length:
          value.slice!==0||value.axis!==defaultAxis(grid))||
        (value.index!=null&&(!Number.isInteger(value.index)||value.index<0||value.index>=grid.total)))
      throw new Error("The saved atlas view does not match the available grid.");
    const result={schema,grid:value.grid,dataset_id:grid.id,axis:value.axis,
      slice:value.slice,layer:value.layer,index:value.index??null};
    if(typeof value.proof_id==="string")result.proof_id=value.proof_id;
    return result;
  }

  function defaultView(id){
    const grid=dataset(id),axis=defaultAxis(grid);
    return meta({schema,grid:id,dataset_id:grid.id,axis,
      slice:isVolume(grid)?Math.floor(grid.axes[axis].length/2):0,layer:"pointing",index:null});
  }

  function cellBytes(id){
    if(!stack.has(id)){
      const row=atob(stored(id,"packed"));
      if(row.length!==dataset(id).total)throw Error("The atlas grid inventory is incomplete.");
      stack.set(id,row);
    }
    return stack.get(id);
  }

  function grade(code,layer,ideal){
    const limited=full[code&7]??"CONFLICT", idealFull=Boolean(code&8);
    const pose=["UNCOMPUTED","OPEN","NO","YES","NUMERIC YES","CONFLICT"][(code>>4)&7]??"CONFLICT";
    if(layer==="position")return ideal?(code&128?"YES":"OUTSIDE"):pose;
    if(ideal)return idealFull?"FULL":"OUTSIDE";
    if(layer==="pointing")return limited;
    if(limited==="CONFLICT"||(!idealFull&&limited==="FULL"))return "CONFLICT";
    if(!idealFull)return "OUTSIDE";
    return limited;
  }

  function globalLabel(item){
    const status=typeof item==="string"?item:item?.status;
    if(["EMPTY","PROVED_EMPTY","NO"].includes(status)&&typeof item==="object"&&
        (item.certificate||item.proof_id||item.evidence_id||item.proof||item.proof_ref))
      return "Full-pointing set proved empty";
    if(["NONEMPTY","PROVED_NONEMPTY","YES"].includes(status)&&typeof item==="object"&&
        (item.certificate||item.proof_id||item.evidence_id||item.proof||item.proof_ref))
      return "Full-pointing set proved nonempty";
    return item?.reason??"Global full-pointing status open";
  }

  function makeSlice(view){
    const grid=dataset(view.grid),fixed={...grid.fixed};
    const horizontal=grid.axis_order.filter(axis=>axis!==view.axis);
    if(isVolume(grid))fixed[view.axis]=grid.axes[view.axis][view.slice];
    const sized=horizontal.map(axis=>grid.axes[axis].length);
    const index=(i,j)=>{
      const positions=Object.fromEntries(horizontal.map((axis,k)=>[axis,k===0?i:j]));
      if(isVolume(grid))positions[view.axis]=view.slice;
      let id=0,stride=1;
      for(const axis of grid.axis_order){
        id+=positions[axis]*stride;
        stride*=grid.axes[axis].length;
      }
      return id;
    };
    return {grid,horizontal,fixed,size:[sized[0]??1,sized[1]??1],index};
  }

  function registeredCoordinates(grid,index){
    let remaining=index;
    const result={...grid.fixed};
    for(const axis of grid.axis_order){
      const values=grid.axes[axis];
      result[axis]=values[remaining%values.length];
      remaining=Math.floor(remaining/values.length);
    }
    return axes.map(axis=>result[axis]);
  }

  function drawAxial(context,w,h,view,target,ideal){
    const grid=dataset(view.grid),axis=grid.axis_order[0];
    const values=grid.axes[axis].map(number),bytes=cellBytes(view.grid);
    const low=values[0],high=values.at(-1),width=Math.max(1,w-76),left=(w-width)/2;
    const middle=h/2,px=value=>left+(value-low)/(high-low||1)*width;
    const pixels=values.map(px),marked=[];
    context.clearRect(0,0,w,h);
    context.font="12px system-ui,sans-serif";
    context.fillStyle="#506971";
    context.fillText(axis.toUpperCase()+" axis · "+Object.entries(grid.fixed)
      .map(([key,value])=>key+" = "+degrees(number(value))).join("   "),12,20);
    context.fillText("Pick a center in the strip, or inspect a FULL mark in the lane above.",12,39,w-24);
    context.strokeStyle="#6b87956c";
    context.strokeRect(left,middle-13,width,26);
    values.forEach((value,k)=>{
      const state=grade(bytes.charCodeAt(k),view.layer,ideal);
      context.fillStyle=palette[state];
      const x=pixels[k];
      context.fillRect(x-.5,middle-4,1,8);
      if(state==="FULL"&&!ideal)marked.push({x,k});
    });
    for(const {x,k} of marked){
      // The larger glyph gives an isolated classified sample visible area.
      // Its width is a display mark and carries no extent in model units.
      context.fillStyle=palette.FULL;
      context.fillRect(x-3,middle-27,6,13);
      if(k===view.index){
        context.strokeStyle="#2e4c5c";
        context.strokeRect(x-4,middle-28,8,15);
      }
    }
    context.fillStyle="#506971";
    const minimum=degrees(low),maximum=degrees(high);
    context.fillText(minimum,left,middle+33);
    context.textAlign="right";
    context.fillText(maximum,left+width,middle+33);
    context.textAlign="left";
    if(vector(target)&&Object.entries(grid.fixed).every(([key,v])=>number(target[axes.indexOf(key)])===number(v))){
      const coordinate=number(target[axes.indexOf(axis)]);
      if(low<=coordinate&&coordinate<=high){
        const x=px(coordinate);
        context.strokeStyle="#6e4f39";
        context.beginPath();context.moveTo(x,middle+10);context.lineTo(x,middle+20);context.stroke();
      }
    }
    const inStrip=(x,y)=>x>=left-4&&x<=left+width+4&&Math.abs(y-middle)<=13;
    const nearest=x=>{
      // Invert the same projected coordinate used to draw. Split the
      // projected intervals at their midpoint, with ties toward low index.
      let lo=0,hi=pixels.length-1;
      while(hi-lo>1){
        const mid=Math.floor((hi+lo)/2);
        if(pixels[mid]<=x)lo=mid;else hi=mid;
      }
      return x<=(pixels[lo]+pixels[hi])/2?lo:hi;
    };
    const hit=(x,y)=>inStrip(x,y)?nearest(x):null;
    hit.choices=(x,y)=>{
      if(y>=middle-29&&y<middle-13){
        return marked.filter(mark=>Math.abs(mark.x-x)<=4).map(mark=>mark.k);
      }
      if(!inStrip(x,y))return [];
      const index=nearest(x);
      let low=index,high=index;
      // A native pointer can quantize nearby samples to one CSS pixel.
      // Preserve all those choices without favoring any verdict.
      while(low>0&&Math.abs(pixels[low-1]-x)<=1.02)low--;
      while(high+1<pixels.length&&Math.abs(pixels[high+1]-x)<=1.02)high++;
      return Array.from({length:high-low+1},(_,i)=>low+i);
    };
    return hit;
  }

  function draw(context,w,h,view,target,ideal){
    if(dataset(view.grid).axis_order.length===1)return drawAxial(context,w,h,view,target,ideal);

    const slice=makeSlice(view),{grid,horizontal,fixed,size,index}=slice;
    const [columns,rows]=size, bytes=cellBytes(view.grid),padding=38;
    const step=Math.min((w-2*padding)/columns,(h-2*padding)/rows);
    const left=(w-step*columns)/2,top=(h-step*rows)/2;
    context.clearRect(0,0,w,h);
    context.fillStyle="#506971";
    context.font="12px system-ui,sans-serif";
    context.fillText(horizontal.map(axis=>axis.toUpperCase()).join("")+
      "  "+Object.entries(fixed).map(([axis,value])=>axis+" = "+degrees(number(value))).join("   "),12,20);
    context.strokeStyle="#6b87956c";
    context.strokeRect(left,top,columns*step,rows*step);
    for(let j=0;j<rows;j++){
      for(let i=0;i<columns;i++){
        const k=index(i,j);
        const state=grade(bytes.charCodeAt(k),view.layer,ideal);
        const x=left+i*step,y=top+(rows-1-j)*step;
        context.fillStyle=palette[state];
        context.fillRect(Math.round(x),Math.round(y),
          Math.round(x+step)-Math.round(x),Math.round(y+step)-Math.round(y));
        if(["OPEN","UNCOMPUTED","CONFLICT"].includes(state)&&step>=2){
          context.strokeStyle=state==="UNCOMPUTED"?"#77909577":"#594c4159";
          context.lineWidth=.55;
          context.beginPath();
          context.moveTo(x,y+step);
          context.lineTo(x+step,y);
          context.stroke();
        }
        if(k===view.index){
          context.strokeStyle="#2e4c5c";
          context.lineWidth=step>4?1.2:.8;
          context.strokeRect(x,y,step,step);
        }
      }
    }
    if(vector(target)&&Object.entries(fixed).every(([axis,v])=>number(target[axes.indexOf(axis)])===number(v))){
      const position=horizontal.map((axis,i)=>{
        const axisValues=grid.axes[axis].map(number),x=number(target[axes.indexOf(axis)]);
        const outside=x<axisValues[0]||x>axisValues[axisValues.length-1];
        if(outside&&axisValues.length>1)return NaN;
        const t=axisValues.length<2?.5:.5+(x-axisValues[0])/
          (axisValues[axisValues.length-1]-axisValues[0])*(size[i]-1);
        return t;
      });
      const x=left+(position[0]??.5)*step,y=top+(rows-(position[1]??.5))*step;
      if(Number.isFinite(x)&&Number.isFinite(y)){
        context.strokeStyle="#6e4f39";
        context.lineWidth=1;
        context.beginPath();context.moveTo(x-4,y);context.lineTo(x+4,y);
        context.moveTo(x,y-4);context.lineTo(x,y+4);context.stroke();
      }
    }
    return (x,y)=>{
      const i=Math.floor((x-left)/step),j=rows-1-Math.floor((y-top)/step);
      return i<0||j<0||i>=columns||j>=rows?null:index(i,j);
    };
  }

  function mountParameterAtlas(panel,loadCorner){
    const boxes=(sources()?.parameter_atlas??[]).filter(box=>box.schema==="uru.02f4.w5-parameter-tile.v2");
    if(!boxes.length)return;
    const section=document.createElement("details");
    section.id="f4Parameters";
    section.style.flexBasis="100%";
    section.innerHTML='<summary>W5 mechanism parameters</summary>'
      +'<div class="workspace-controls"><label>Elbows <select id="f4ParameterElbows">'
      +'<option value="both">Both signs</option><option value="single">One sign</option></select></label>'
      +'<label>Parameter box <select id="f4ParameterBox"></select></label></div>'
      +'<canvas id="f4ParameterPlot" width="520" height="246" style="max-width:100%" '
      +'aria-label="Analytical W5 boundary by yaw and finger ratio"></canvas>'
      +'<div id="f4ParameterStatus" class="readout" role="status"></div>'
      +'<div id="f4ParameterCorners"></div>';
    panel.append(section);
    let shown=[],selected=0,plotBounds=[];
    const chart=$("f4ParameterPlot"), x=v=>54+(v-13)*213,y=v=>185-(v-.2)*1500;
    const shades={EMPTY:palette.NO,NONEMPTY:palette.FULL,MIXED:palette.OPEN,OPEN:palette.UNCOMPUTED};
    function paint(){
      const g=chart.getContext("2d");
      g.clearRect(0,0,chart.width,chart.height);
      plotBounds=shown.map((box,i)=>{
        const [a,b]=box.yaw.map(number),[u,v]=box.finger_ratio.map(number);
        const rect=[x(a),y(v),x(b)-x(a),y(u)-y(v)];
        g.fillStyle=shades[box.status];
        g.fillRect(...rect);
        g.lineWidth=i===selected?2:1;
        g.strokeStyle="#6b8795";
        g.strokeRect(...rect);
        g.fillStyle="#294957";
        g.font="11px system-ui,sans-serif";
        if(rect[3]>=18){
          g.textBaseline="middle";
          g.fillText(box.status,rect[0]+7,rect[1]+rect[3]/2);
          g.textBaseline="alphabetic";
        }
        return rect;
      });
      if($("f4ParameterElbows").value==="both"){
        // Display the analytic curve. Tile verdicts come from the separate
        // directed certificates embedded with the parameter inventory.
        const co=a=>Math.cos(a*Math.PI/180);
        g.beginPath();g.lineWidth=2;g.strokeStyle="#2e4c5c";
        for(let i=0;i<=100;i++){
          const alpha=13+i/50,sine=Math.sin(alpha*Math.PI/180);
          const boundary=Math.min(co(50)-co(70),2*co(50)*sine/(1+sine));
          if(i===0)g.moveTo(x(alpha),y(boundary));else g.lineTo(x(alpha),y(boundary));
        }
        g.stroke();
      }
      g.fillStyle="#506971";g.font="12px system-ui,sans-serif";
      for(const alpha of [13,14,15])g.fillText(alpha+"°",x(alpha)-8,207);
      for(const ratio of [.2,.25,.3])g.fillText(ratio.toFixed(2),14,y(ratio)+4);
      g.fillText("Finger / first link",14,15);
      g.fillText("Yaw half-angle",222,218);
      Object.entries(shades).forEach(([grade,shade],i)=>{
        const left=56+i*104;
        g.fillStyle=shade;
        g.fillRect(left,228,10,10);
        g.fillStyle="#506971";
        g.fillText(grade,left+14,237);
      });
    }
    function pick(){
      selected=Number($("f4ParameterBox").value);
      const box=shown[selected];
      paint();
      $("f4ParameterStatus").textContent=box.status+" · yaw "+box.yaw.join(" to ")+"° · finger ratio "+
        box.finger_ratio.join(" to ")+(box.status==="MIXED"?" · opposite outcomes proved at the indicated corners":"");
      const details=$("f4ParameterCorners");
      details.replaceChildren();
      for(const [outcome,corner] of Object.entries(box.corners)){
        const line=document.createElement("p");
        const button=document.createElement("button");
        button.type="button";
        button.textContent="Inspect "+outcome+" corner";
        button.onclick=()=>loadCorner({...corner,outcome});
        line.append(button,document.createTextNode(" · yaw "+corner.yaw+"° · finger ratio "+corner.finger_ratio+
          (outcome==="nonempty"?" · tip ("+corner.request.p.join(", ")+")":"")+" · Proof "+corner.proof_id));
        details.append(line);
      }
    }
    function refresh(){
      shown=boxes.filter(box=>box.second_elbow===($("f4ParameterElbows").value==="both"));
      const control=$("f4ParameterBox");
      control.replaceChildren(...shown.map((box,i)=>new Option(box.yaw.join("–")+"° / "+box.finger_ratio.join("–"),String(i))));
      control.selectedIndex=Math.max(0,shown.findIndex(box=>box.status==="MIXED"));
      pick();
    }
    $("f4ParameterElbows").onchange=refresh;
    $("f4ParameterBox").onchange=pick;
    chart.onclick=event=>{
      const rect=chart.getBoundingClientRect();
      const px=(event.clientX-rect.left)*chart.width/rect.width,py=(event.clientY-rect.top)*chart.height/rect.height;
      const index=plotBounds.findIndex(([a,b,w,h])=>a<=px&&px<=a+w&&b<=py&&py<=b+h);
      if(index>=0){$("f4ParameterBox").value=String(index);pick();}
    };
    refresh();
  }

  function mount(api){
    const panel=document.createElement("section");
    panel.id="f4Controls";
    panel.className="workspace-controls";
    panel.innerHTML='<label>Full-pointing grid <select id="f4Grid"></select></label>'
      +'<label>Section <select id="f4Axis"><option value="z">XY</option>'
      +'<option value="y">XZ</option><option value="x">YZ</option></select></label>'
      +'<label>Slice <select id="f4Slice"></select></label>'
      +'<label>Limited pane <select id="f4Layer"><option value="pointing">Full pointing</option>'
      +'<option value="difference">Loss from ideal</option><option value="position">Position context</option></select></label>'
      +'<label>Named point <select id="f4Pins"></select></label><button id="f4UsePin" type="button">Inspect exact point</button>'
      +'<label>Center index <input id="f4Index" type="number" min="0" step="1"></label>'
      +'<button id="f4UseIndex" type="button">Inspect center</button>'
      +'<div id="f4AxialChoices" hidden><label>Plotted center <select id="f4AxialChoice"></select></label> '
      +'<button id="f4ConfirmAxial" type="button">Inspect plotted center</button></div>'
      +'<button id="f4Undo" type="button" disabled>Undo atlas selection</button>'
      +'<button id="f4Missing" type="button" hidden>Check missing direction</button>'
      +'<button id="f4Feasible" type="button" hidden>Check feasible direction</button>'
      +'<a id="f4Csv" class="gallery-link" download>Export centers CSV</a>'
      +'<div id="f4Summary" class="readout" role="status"></div>'
      +'<div id="f4Global" class="readout" role="status"></div>'
      +'<div id="f4Regions" class="readout"></div>'
      +'<div id="f4Row" class="readout" role="status"></div>';
    api.anchor.after(panel);
    let view=null,row=null,rowState="",load=0,profileMatches=false,previous=null,choiceKey=null;
    const defaultId=inventory().find(([id])=>id==="w5-15-27")?.[0]??inventory()[0]?.[0];
    const getPin=()=>sources()?.studies?.find(entry=>entry.id===$("f4Pins").value);
    for(const [id] of inventory())$("f4Grid").add(new Option(stored(id,"label")??id,id));
    for(const entry of sources()?.studies??[])$("f4Pins").add(new Option(entry.label,entry.id));
    for(const key of ["f4UsePin","f4UseIndex"])$(key).disabled=!defaultId;
    if(defaultId)view=defaultView(defaultId);

    function clearChoices(){
      choiceKey=null;
      $("f4AxialChoices").hidden=true;
      $("f4AxialChoice").replaceChildren();
    }
    const currentChoiceKey=()=>view&&[view.grid,view.axis,view.slice,view.layer].join(":");
    function controls(){
      clearChoices();
      if(!view)return;
      const grid=dataset(view.grid);
      $("f4Grid").value=view.grid;
      $("f4Axis").value=view.axis;
      $("f4Axis").disabled=!isVolume(grid);
      $("f4Slice").disabled=!isVolume(grid);
      $("f4Layer").value=view.layer;
      $("f4Index").max=String(grid.total-1);
      $("f4Index").value=view.index??"";
      const key=view.grid+":"+view.axis;
      if($("f4Slice").dataset.key!==key){
        $("f4Slice").replaceChildren();
        const values=isVolume(grid)?grid.axes[view.axis]:[grid.fixed[view.axis]??"0"];
        values.forEach((p,i)=>$("f4Slice").add(new Option(degrees(number(p)),String(i))));
        $("f4Slice").dataset.key=key;
      }
      $("f4Slice").value=String(view.slice);
      const csv=stored(view.grid,"csv");
      $("f4Csv").hidden=!csv;
      if(csv)$("f4Csv").href=api.link(csv);
    }

    function remember(){
      const study=api.study();
      if(study){previous=study;$("f4Undo").disabled=false;}
    }

    async function inspect(index,move=true){
      if(!view||!Number.isInteger(index)||index<0||index>=dataset(view.grid).total)return;
      if(move)remember();
      const grid=dataset(view.grid);
      if(move&&isVolume(grid)){
        const stride=grid.axis_order.slice(0,grid.axis_order.indexOf(view.axis))
          .reduce((a,key)=>a*grid.axes[key].length,1);
        view.slice=Math.floor(index/stride)%grid.axes[view.axis].length;
      }
      const ticket=++load,id=view.grid;
      const proofId=view.index===index?view.proof_id:undefined;
      view.index=index;
      delete view.proof_id;
      row=null;rowState="Loading the registered center.";
      controls();api.render();
      try{
        const exact=await globalThis.uru02f4Replay?.row(id,index);
        if(ticket!==load)return;
        if(!exact||exact.index!==index||!vector(exact.p)||
            !Uru02F2State.exactVector(exact.p,registeredCoordinates(grid,index))||
            exact.full?.status!==grade(cellBytes(id).charCodeAt(index),"pointing",false)||
            (proofId&&proofId!==exact.full.evidence_id))
          throw Error("The center proof is unavailable or changed. Calculate the exact point separately.");
        row=exact;
        if(exact.full.evidence_id)view.proof_id=exact.full.evidence_id;
        rowState="";
        if(move)api.pick(exact.p);
      }catch(error){
        if(ticket!==load)return;
        rowState=error.message;
      }
      api.render();
    }

    function open(id,revised){
      remember();
      view=defaultView(id);
      row=null;rowState="";load++;
      const grid=dataset(id),before=api.study(),saved=revised??selectedStudy(id);
      if(saved){
        api.load({...saved,atlas:view});
      }else if(before){
        const p=Uru02F2State.vector(before.input.abc,grid.input.abc)?before.input.p:[0,0,0];
        api.load({...before,input:{...profileInput(grid.input),p,heading:before.input.heading},
          selection:undefined,identities:undefined,atlas:view});
      }
      controls();api.render();
    }

    $("f4Grid").onchange=()=>{
      const grid=dataset($("f4Grid").value),before=api.study();
      if(before&&Uru02F2State.vector(before.input.abc,grid.input.abc)){
        const revised={...before,input:{...profileInput(grid.input),p:before.input.p,heading:before.input.heading}};
        delete revised.selection;
        delete revised.identities;
        open($("f4Grid").value,revised);
      }else open($("f4Grid").value);
    };
    function detach(){
      row=null;rowState="";load++;
      view.index=null;delete view.proof_id;
    }

    $("f4Axis").onchange=()=>{
      if(!view)return;
      view.axis=$("f4Axis").value;view.slice=Math.floor(dataset(view.grid).axes[view.axis].length/2);
      detach();controls();api.render();
    };
    $("f4Slice").onchange=()=>{
      view.slice=Number($("f4Slice").value);detach();controls();api.render();
    };
    $("f4Layer").onchange=()=>{
      view.layer=$("f4Layer").value;clearChoices();api.render();
    };
    $("f4UsePin").onclick=()=>{
      const pin=getPin();
      if(pin&&dataset(pin.grid)&&targetFromStudy(pin.study))open(pin.grid,pin.study);
    };
    $("f4UseIndex").onclick=()=>{
      if($("f4Index").value!=="")void inspect(Number($("f4Index").value));
    };
    $("f4Undo").onclick=()=>{
      if(!previous)return;
      const saved=previous;
      previous=null;$("f4Undo").disabled=true;
      api.load(saved);
    };
    $("f4ConfirmAxial").onclick=()=>{
      if(choiceKey!==currentChoiceKey()||!profileMatches||$("f4AxialChoice").value==="")return;
      void inspect(Number($("f4AxialChoice").value));
    };
    $("f4Missing").onclick=()=>api.heading(row.full.blocked_ray);
    function feasibleRay(){
      if(!row)return null;
      const known=(sources()?.studies??[]).find(entry=>entry.grid===view.grid&&
        Uru02F2State.exactVector(entry.study?.input?.p??[],row.p)&&entry.study.input.heading);
      return known?.study.input.heading??api.feasible?.()??null;
    }
    $("f4Feasible").onclick=()=>{
      const ray=feasibleRay();
      if(ray)api.heading(ray);
    };

    function update(s){
      if(!view){$("f4Summary").textContent="The atlas requires its registered dataset. Point calculations remain separate.";return;}
      let grid=dataset(view.grid);
      profileMatches=Boolean(s&&sameProfile(s,grid.input));
      if(!profileMatches&&choiceKey!==null)clearChoices();
      if(s&&!profileMatches){
        const other=inventory().find(([,g])=>g.kind===grid.kind&&g.n===grid.n&&
          defaultAxis(g)===defaultAxis(grid)&&sameProfile(s,g.input));
        if(other){
          const prior=view;
          view={...defaultView(other[0]),axis:prior.axis,slice:prior.slice,layer:prior.layer};
          view=meta(view);
          row=null;rowState="";load++;grid=dataset(view.grid);profileMatches=true;controls();
        }else if(row||view.index!=null){
          detach();controls();
        }
      }
      panel.dataset.grid=view.grid;
      panel.dataset.profileMatches=String(profileMatches);
      $("f4UseIndex").disabled=!profileMatches;
      const totals=stored(view.grid,"status_counts"),ideal=stored(view.grid,"counts")?.by_ideal_full?.FULL;
      const idealCount=ideal?Object.values(ideal).reduce((a,b)=>a+b,0):null;
      $("f4Summary").textContent=profileMatches&&totals?
        full.map(key=>key+" "+totals[key]).join(" · ")+" of "+grid.total+" registered centers"+
        (idealCount==null?"":" · "+idealCount+" ideal FULL")+
        " · Hatching marks open, uncomputed or conflicting evidence.":profileMatches?
        "Center totals unavailable.":"The selected grid uses a different physical profile. Calculate the point to inspect the current stops.";
      const global=stored(view.grid,"global");
      $("f4Global").textContent=profileMatches?globalLabel(global):"";
      $("f4Global").dataset.status=profileMatches?(global?.status??"OPEN"):"UNCOMPUTED";
      const regions=(sources()?.regions??[]).filter(entry=>profileMatches&&entry.cube?.schema==="uru.02f4.spatial-cube.v1"&&
        sameProfile(s,entry.request));
      $("f4Regions").hidden=!regions.length;
      $("f4Regions").replaceChildren(...regions.flatMap(({request,cube,axial,profile})=>{
        const notes=[];
        if(axial&&profile?.sha256){
          const interval=document.createElement("div");
          const approximate=pair=>((number(pair[0])+number(pair[1]))/2).toPrecision(10);
          interval.textContent="Analytical axial intervals · Both signs of approximately ["+
            approximate(axial.positive_left)+", "+approximate(axial.positive_right)+
            "] model lengths · Profile proof "+profile.sha256;
          notes.push(interval);
        }
        const certificate=document.createElement("div");
        certificate.textContent="Certified full-pointing cube · Center ("+request.p.join(", ")+") · Half-width "+
          cube.half_width+" model lengths · Proof "+cube.sha256;
        notes.push(certificate);
        return notes;
      }));
      const bound=row&&s&&Uru02F2State.exactVector(s.p,row.p)&&profileMatches;
      const activeRecord=s?.heading&&s.headingState==="ready"?s.headingRecord:s?.record;
      const native=activeRecord?.effective_full;
      // A settled native request has already checked its own receipt identity.
      // Atlas rows independently bind exact coordinates and the physical profile
      // above. Their authored arithmetic representation can have a different ID.
      const nativeReady=bound&&s.pinState==="ready"&&native&&native.physical_id===activeRecord?.request_id;
      const conflict=nativeReady&&conflictingVerdicts(row,native,activeRecord.request_id);
      $("f4Row").dataset.status=conflict?"CONFLICT":bound?row.full.status:"UNCOMPUTED";
      const pending=bound&&(s.pinState==="pending"||s.headingState==="pending");
      const unavailable=pending?" · Native calculation pending.":
        bound&&(!nativeReady||s.heading&&s.headingState==="unavailable")?
          " · Native direction and pose UNCOMPUTED. Run the exact point calculation.":"";
      $("f4Row").textContent=rowState||(!bound?"Select a center to open its evidence.":
        "Center "+view.index+" · ("+row.p.join(", ")+") · Ideal "+row.ideal.full+
        " · Limited "+row.full.status+" · Position "+row.limited_position.status+
        " ("+row.limited_position.strict_status+" strict) · "+row.full.reason+
        (row.full.evidence_id?" · Proof "+row.full.evidence_id:"")+unavailable+
        (conflict?" · CONFLICT with independently checked native sphere "+native.calculation_id:""));
      $("f4Missing").hidden=!(bound&&row.full.blocked_ray);
      $("f4Feasible").hidden=!(bound&&feasibleRay());
      const idealTitle=$("workspaceIdealState");
      if(idealTitle)idealTitle.textContent=view.layer==="position"?"Ideal position":"Ideal full pointing";
      const limitedTitle=$("workread");
      if(limitedTitle)limitedTitle.textContent=view.layer==="difference"?
        "Full-pointing loss from ideal · red marks a proved loss":view.layer==="position"?
          "Joint-limited position · paler blue marks a numerical pose":"Joint-limited full pointing";
    }

    let displayedHit=null,idealHit=null;
    function render(ideal,limited,s){
      update(s);
      displayedHit=idealHit=null;
      if(!view||!profileMatches){
        for(const canvas of [ideal,limited]){
          canvas.context.clearRect(0,0,canvas.width,canvas.height);
          WorkspaceMeshView.label(canvas.context,canvas.width,canvas.height,"Registered atlas data unavailable for these stops");
        }
        return;
      }
      idealHit={pick:draw(ideal.context,ideal.width,ideal.height,view,s.p,true),width:ideal.width,height:ideal.height};
      displayedHit={pick:draw(limited.context,limited.width,limited.height,view,s.p,false),width:limited.width,height:limited.height};
    }
    function click(event,isIdeal){
      const canvas=event.currentTarget,rect=canvas.getBoundingClientRect();
      const plotted=isIdeal?idealHit:displayedHit;
      if(!plotted)return;
      const style=getComputedStyle(canvas),length=name=>parseFloat(style[name])||0;
      const left=length("borderLeftWidth")+length("paddingLeft"),right=length("borderRightWidth")+length("paddingRight");
      const top=length("borderTopWidth")+length("paddingTop"),bottom=length("borderBottomWidth")+length("paddingBottom");
      const x=(event.clientX-rect.left-left)*plotted.width/(rect.width-left-right);
      const y=(event.clientY-rect.top-top)*plotted.height/(rect.height-top-bottom);
      const hit=plotted.pick;
      if(hit?.choices){
        clearChoices();
        const candidates=hit.choices(x,y);
        if(!candidates.length||!view||!profileMatches)return;
        const grid=dataset(view.grid),bytes=cellBytes(view.grid),select=$("f4AxialChoice");
        for(const index of candidates){
          const coords=registeredCoordinates(grid,index);
          select.add(new Option("Center "+index+" · ("+coords.join(", ")+") · "+
            grade(bytes.charCodeAt(index),view.layer,isIdeal),String(index)));
        }
        const nearest=hit(x,y);
        if(candidates.includes(nearest))select.value=String(nearest);
        choiceKey=currentChoiceKey();
        $("f4AxialChoices").hidden=false;
        return;
      }
      const index=hit?.(x,y);
      if(index!=null)void inspect(index);
    }
    mountParameterAtlas(panel,corner=>{
      const before=api.study();
      if(!before)return;
      remember();
      if(view)detach();
      profileMatches=false;
      const study={schema:before.schema,input:{...corner.request,heading:corner.outcome==="nonempty"?[1,0,0]:null},
        view:before.view,policy:{assisted:false}};
      api.load(study);
    });
    $("workspace").addEventListener("click",event=>click(event,false));
    $("workspaceIdeal").addEventListener("click",event=>click(event,true));
    if(view)controls();
    return {render,update,show:visible=>{panel.hidden=!visible;},view:()=>view&&meta(view),
      save:current=>{
        if(!current||!view||!sameProfile(current,dataset(view.grid).input))return null;
        if(view.index!=null&&(!row||row.index!==view.index||!Uru02F2State.exactVector(current.p,row.p))){
          const unbound={...view,index:null};
          delete unbound.proof_id;
          return meta(unbound);
        }
        return meta(view);
      },
      restore:input=>{
        if(!input)return;
        view=meta(input);row=null;rowState="";load++;controls();
        if(view.index!=null)void inspect(view.index,false);
      },
      gallery:()=>{
        const link=new URL("workspace_atlas/index.html",location.href);
        link.searchParams.set("experiment","02f4");return link;
      }};
  }

  return {active,meta,mount,inventory,defaultView,draw,globalLabel,dataset,packed,sources,sameProfile,conflictingVerdicts};
})();
