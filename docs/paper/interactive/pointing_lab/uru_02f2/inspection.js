/* Receipt-backed physical assembly inspection inside the native Pointing Lab. */
"use strict";
const Uru02F2Inspection=(()=>{
  const M=globalThis.Uru02F2State;
  const $=id=>document.getElementById(id);
  const colors={YES:"#138576",NO:"#ae563a",OPEN:"#b69239",CONFLICT:"#8d3b87"};
  const unit=head=>{
    if(globalThis.Uru02F3UI?.active())return Uru02F3UI.vector(head);
    if(!M.finite(head,3))return null;
    const values=head.map(M.numeric),length=Math.hypot(...values);
    return Number.isFinite(length)&&length>0?values.map(v=>v/length):null;
  };
  const text=value=>{
    if(!Number.isFinite(value))return "—";
    if(value!==0&&Math.abs(value)<1e-4)return value.toExponential(2);
    return String(Number(value.toFixed(6)));
  };
  function possibilities(state){
    const base=state?.record, point=state?.headingRecord;
    const heading=point?.heading;
    const pointwise=globalThis.Uru02F3UI?.active();
    if(pointwise&&!state?.heading)return [];
    const view=pointwise?globalThis.uru02f3Lab?.snapshot().branch:null;
    if(!base||heading?.status==="CONFLICT"||base.status!=="YES"&&!(pointwise&&heading?.status==="YES"))return [];
    const candidates=heading?.status==="YES"?
      [heading.witness,...(heading.alternatives??[])]:[];
    const votes=base.receipt?.evidence??base.receipt?.parent_receipt?.evidence??[];
    const list=new Map();
    for(const w of [...candidates,...(pointwise?[]:[base.witness,...votes.filter(v=>v.status==="YES").map(v=>v.witness)])]){
      const admitted=view!=="positive"&&view!=="negative"||w?.elbow_sign===(view==="positive"?1:-1)||w?.elbow_sign===0;
      if(w&&admitted&&w.witness_id&&M.finite(w.source,5)&&M.finite(w.physical,5)&&!list.has(w.witness_id))
        list.set(w.witness_id,w);
    }
    return Array.from(list.values());
  }
  function label(w){
    const assembly=w.elbow_sign===0?"Shared elbow contact":
      "Elbow "+(w.elbow_sign??Math.sign(Math.sin(w.source[2])));
    return assembly+" · "+(w.branch??"branch open")+
      " · turns "+(w.turns??[]).join(", ")+" · "+w.witness_id.slice(0,12);
  }
  function records(state,w){
    const tbody=$("f2PoseIntervals");
    tbody.replaceChildren();
    if(!state||!w)return;
    const units=state.angles.units??"degrees";
    const factor=units==="degrees"?180/Math.PI:1;
    for(let i=0;i<5;i++){
      const q=w.physical[i]*factor,raw=state.stops[i];
      const parts=raw===null?[]:M.simple(raw)?[raw]:raw;
      const component=parts[w.components?.[i]??0];
      const degrees=w.active_stops?.[i]??[];
      const interval=parts.length?parts.map(r=>"["+r.join(", ")+"]").join(" ∪ "):"Free";
      const distances=component?
        text(q-M.numeric(component[0]))+" / "+text(M.numeric(component[1])-q):"—";
      const tr=document.createElement("tr");
      for(const cell of ["Q"+(i+1),text(q),interval,distances,
        [degrees[0]?"Lower":null,degrees[1]?"Upper":null].filter(Boolean).join(" and ")||"—",
        String(w.turns?.[i]??"—")]){
        const td=document.createElement("td");
        td.textContent=cell;
        tr.append(td);
      }
      tbody.append(tr);
    }
    $("f2PoseUnits").textContent="Physical angles and stop distances in "+units+". Calibration signs "+
      (state.angles.signs??[1,1,1,1,1]).join(", ")+" and offsets "+(state.angles.offsets??[0,0,0,0,0]).join(", ")+".";
  }
  function drawChart(g,width,height,state,w,options){
    const signed=$("f2ChartMode").value==="signed";
    const wspan=Math.max(1,width-64),hspan=Math.max(1,height-54),pad=40;
    const C=M.numeric(state?.abc?.[2]??1),extent=Math.max(C,1e-8)*1.06;
    const theta=q=>Math.atan2(Math.sin(q),Math.cos(q))*180/Math.PI;
    const to=(x,y)=>signed?[pad+(x/extent+1)*wspan/2,18+(1-y/(extent*extent))*hspan]:
      [pad+(x/180+1)*wspan/2,18+(1-(y/180+1)/2)*hspan];
    g.clearRect(0,0,width,height);
    g.strokeStyle="#d1dfdd";
    g.strokeRect(pad,18,wspan,hspan);
    if(signed&&state){
      const [A,B]=state.abc.map(M.numeric),[x,y,z]=state.p.map(M.numeric);
      const rxy=x*x+y*y,r2=rxy+z*z,k=(r2+A*A-B*B-C*C)/2;
      g.fillStyle="#bba8d250";
      for(let i=0;i<180;i++){
        const X=(2*i+1-180)*extent/180;
        const S=Math.min(rxy,r2-((k-B*X)/A)**2,C*C-X*X);
        if(S<0)continue;
        const [px,py]=to(X,S);
        g.fillRect(px-wspan/360,py,wspan/180+1,to(X,0)[1]-py);
      }
    }else{
      g.beginPath();g.moveTo(...to(-180,0));g.lineTo(...to(180,0));
      g.moveTo(...to(0,-180));g.lineTo(...to(0,180));g.stroke();
    }
    g.font="11px system-ui, sans-serif";g.fillStyle="#566d75";
    g.fillText(signed?"S = J²":"Wrist pitch Q5 (°)",pad,13);
    g.fillText(signed?"X · signed chart coordinate":"Wrist yaw Q4 (°)",pad,height-13);
    const points=options.map(item=>{
      const q=item.source,d=C*Math.cos(q[4]);
      const p=signed?to(d*Math.cos(q[3]),(d*Math.sin(q[3]))**2):to(theta(q[3]),theta(q[4]));
      return {p,id:item.witness_id};
    });
    for(const {p,id} of points)WorkspaceMeshView.mark(g,p,id===w?.witness_id?"#ae563a":"#138576",
      id===w?.witness_id?5:3);
    return points;
  }
  function create({contextFor,readState,onHeading,onWitness}){
    const pane=document.createElement("section");
    pane.className="workspace-point-evidence";
    pane.id="f2AssemblyInspection";
    pane.innerHTML='<div><strong>Physical assemblies</strong>'
      +'<label>Example <select id="f2WitnessChoice"></select></label>'
      +'<div id="f2WitnessDetail" class="readout"></div><div id="f2PoseUnits" class="readout"></div>'
      +'<table aria-label="Witness physical angles and stop distances"><thead><tr><th>Joint</th><th>Angle</th>'
      +'<th>Authored interval</th><th>To lower / upper</th><th>Contact</th><th>Turn</th></tr></thead>'
      +'<tbody id="f2PoseIntervals"></tbody></table></div>'
      +'<div><label>Configuration chart <select id="f2ChartMode"><option value="wrist">Wrist yaw–pitch</option>'
      +'<option value="signed">Signed X–J² chart</option></select></label>'
      +'<canvas class="viz" id="f2SignedChart" aria-label="Verified configuration sites"></canvas>'
      +'<div class="readout" id="f2ChartDetail"></div></div>';
    $("armread").after(pane);
    const heading=document.createElement("form");
    heading.id="f2HeadingForm";
    heading.className="workspace-controls";
    heading.setAttribute("aria-label","Requested heading evidence");
    heading.innerHTML=['X','Y','Z'].map((axis,i)=>'<label>Heading '+axis+' <input id="f2Heading'+axis+
      '" type="text" size="8" value="'+(i===0?"1":"0")+'"></label>').join("")
      +'<button id="f2CheckHeading" type="submit">Check heading</button>'
      +'<button id="f2UseDisplayedHeading" type="button">Check sphere direction</button>'
      +'<button id="f2ClearHeading" type="button">Clear heading</button>'
      +'<button id="f2UseMissingDirection" type="button" hidden>Check displayed missing direction</button>'
      +'<div id="f2HeadingError" class="readout" role="status"></div>';
    $("workspacePointEvidence").after(heading);
    const chart=$("f2SignedChart"),picker=$("f2WitnessChoice");
    let data=null, selected=null, points=[], signature="", lastHeading="";
    function render(state,w,visible){
      pane.hidden=heading.hidden=!visible;
      pane.style.display=heading.style.display=visible?"":"none";
      if(!visible)return;
      data=state;
      selected=w;
      const options=possibilities(state),sign=options.map(v=>v.witness_id).join(",");
      if(sign!==signature||!picker.options.length){
        signature=sign;
        picker.replaceChildren();
        if(!options.length)picker.add(new Option("No verified physical example",""));
        else for(const example of options)picker.add(new Option(label(example),example.witness_id));
      }
      picker.disabled=options.length<2;
      picker.value=w?.witness_id??"";
      $("f2WitnessDetail").textContent=w?label(w)+" · dual position FK "+w.fk_error.toExponential(2)+
        " / "+w.independent_error.toExponential(2)+(w.direction_residuals?" · dual heading FK "+
          w.direction_residuals.map(r=>r.toExponential(2)).join(" / "):"")+
        (w.free?.length?" · free joints "+w.free.join(", "):"")+
        (w.incident_assemblies?.length?" · incident assemblies "+w.incident_assemblies.join(", "):""):
        (state?.record?.reason??"No checked exact assembly.");
      $("f2PoseUnits").textContent="";
      records(state,w);
      const {context,width,height}=contextFor(chart);
      points=drawChart(context,width,height,state,w,options);
      $("f2ChartDetail").textContent=options.length+" verified example"+(options.length===1?"":"s")+
        " at the exact target. Other limited chart regions remain open."+($("f2ChartMode").value==="signed"?
        " Purple marks the sampled ideal footprint.":"");
      const key=M.stable(state?.heading??null);
      if(key!==lastHeading&&state?.heading){
        (Array.isArray(state.heading)?state.heading:unit(state.heading))?.forEach((v,i)=>{$("f2Heading"+"XYZ"[i]).value=String(v);});
      }
      lastHeading=key;
      $("f2UseMissingDirection").hidden=!(state?.coverageRecord??state?.record?.full_pointing)?.missing_direction;
      $("f2HeadingError").textContent=state?.headingError??"";
    }
    picker.onchange=()=>onWitness(picker.value);
    $("f2ChartMode").onchange=()=>render(data,selected,true);
    chart.addEventListener("click",event=>{
      const box=chart.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top;
      let found=null, best=10;
      for(const item of points){
        const distance=Math.hypot(item.p[0]-x,item.p[1]-y);
        if(distance<best){found=item;best=distance;}
      }
      if(found)onWitness(found.id);
    });
    heading.onsubmit=event=>{
      event.preventDefault();
      try{
        const d=["X","Y","Z"].map(axis=>M.scalar($("f2Heading"+axis).value));
        if(!unit(d))throw new Error("Enter a nonzero physical direction.");
        onHeading(d);
      }catch(error){$("f2HeadingError").textContent=error.message;}
    };
    $("f2UseDisplayedHeading").onclick=()=>onHeading(readState().direction);
    $("f2ClearHeading").onclick=()=>onHeading(null);
    $("f2UseMissingDirection").onclick=()=>{
      const full=data?.coverageRecord??data?.record?.full_pointing;
      const missing=globalThis.Uru02F3UI?.active()&&unit(full?.missing_ray)?full.missing_ray:full?.missing_direction;
      if(unit(missing))onHeading(missing);
    };
    return {render};
  }
  return {create,possibilities,unit,colors};
})();

