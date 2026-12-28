/* Scoped joint-limited records in the existing workspace gallery. */
"use strict";
globalThis.Uru02F2Gallery = (() => {
  const M = globalThis.Uru02F2State;
  const known = {
    "09": [-0.35826923076923073, -0.47769230769230764, 0.17913461538461536],
    "10": [1.3764856629687632, -2.399637607348719, 1.0875148128250753],
    W: [0, .5, 1],
  };
  const research = {id:"W", name:"Research control", lengths:[1, 1, .25]};
  const exact = (a,b) => M.finite(a,3) && M.finite(b,3) &&
    a.every((x,i) => M.ordered(x,b[i]) && M.ordered(b[i],x));
  const $ = id => document.getElementById(id);

  function query(study, base) {
    const url = new URL(base, location.href);
    if (study) url.searchParams.set("study",JSON.stringify(study));
    url.searchParams.set("experiment","02f2");
    return url;
  }
  function labURL(study) {
    return query(study,"../index.html?lab=v2&family=A&workspace=limited");
  }
  function atlasURL(study) {
    return query(study,"index.html");
  }

  function install({cases, params, createCanvas, element, schedule}) {
    if (params.get("experiment") !== "02f2" || params.has("print")) return null;
    const choices = [...cases,research];
    const choice = id => choices.find(item => item.id === id);
    const fromGeometry = lengths => choices.find(item => exact(item.lengths,lengths));
    const panel = element("section","",null,"section-plate");
    panel.id = "f2AtlasStudy";
    panel.setAttribute("aria-labelledby","f2AtlasTitle");
    const title = element("h2","Joint-limited study",panel);
    title.id = "f2AtlasTitle";
    const summary = element("p","",panel);
    summary.id = "f2AtlasInputs";
    const status = element("p","",panel);
    status.id = "f2AtlasStatus";
    status.setAttribute("aria-live","polite");
    const views = element("div","",panel,"view-grid");
    const figure = element("figure","",views);
    const armCanvas = createCanvas(figure,"Checked joint-limited assembly",256,false);
    armCanvas.id = "f2AtlasArm";
    element("figcaption","Physical assembly at the requested position",figure);
    const idealFigure = element("figure","",views);
    const idealCanvas = createCanvas(idealFigure,"Ideal workspace section",256,false);
    const idealLabel = element("figcaption","Ideal workspace section",idealFigure);
    const limitedFigure = element("figure","",views);
    const limitedCanvas = createCanvas(limitedFigure,"Joint-limited workspace section",256,false);
    const sampleLabel = element("figcaption","Joint-limited workspace section",limitedFigure);
    const toolbar = element("div","",panel,"control-group");
    const open = element("a","Open this study in the Lab",toolbar,"action");
    open.id = "f2AtlasOpen";
    const try09 = element("a","Arm 09 · gap",toolbar,"action");
    const try10 = element("a","Arm 10 · pocket",toolbar,"action");
    const tryW = element("a","W · research control",toolbar,"action");
    $("route-status").after(panel);

    const send = M.transport(() => globalThis.uru02f2Replay);
    let study = null, issue = "", record = null, samples = null, referenceSamples = null, sampleIssue = "";
    let number = 0, pending = null, supported = false;
    const jobs = new Set();
    function cancelQueries(){
      pending?.abort();
      pending=null;
      for(const job of jobs)void send("cancel",{job}).catch(()=>{});
      jobs.clear();
    }
    window.addEventListener("pagehide",()=>{++number;cancelQueries();});
    window.addEventListener("pageshow",event=>{if(event.persisted&&study)void update(study);});
    const selected = () => study && fromGeometry(study.input.abc)?.id;
    const start = id => {
      const item = choice(id);
      return {
        schema: "uru.02f2.study.v1",
        input: {abc:item.lengths, p:known[id] ?? item.pose.P, stops:M.defaults},
        view: {plane:{axis:"x",offset:0,n:27}, layer:"combined", mode:"section"},
        policy: {assisted:false},
      };
    };
    function revise(id) {
      const defaults = start(id);
      if (!study) return defaults;
      const {selection,grid,identities,reference,...previous} = study;
      return {...previous,input:{...study.input,abc:defaults.input.abc,p:defaults.input.p},
        ...(reference?{reference:{abc:study.input.abc,...reference}}:{})};
    }

    function validate(candidate) {
      // URLs carry only inputs and display choices, never a checked result.
      return M.readStudy(candidate);
    }

    function statusText(text, value = "MISSING") {
      status.textContent = text;
      status.dataset.f2Status = value;
      status.dataset.f2Strict = record?.strict_status ?? "OPEN";
      status.dataset.f2RequestId = record?.request_id ?? "";
    }
    function link(id) {
      return labURL(id && id !== selected() ? validate(revise(id)) : study);
    }
    function syncLinks() {
      $("open-lab").href = $("back-lab").href = open.href = link();
      [try09,try10,tryW].forEach((anchor,i) => {
        const id = ["09","10","W"][i];
        anchor.href = atlasURL(validate(revise(id)));
      });
    }

    async function update(candidate) {
      ++number;
      cancelQueries();
      study = validate(candidate);
      issue = "";
      record = null;
      armCanvas.dataset.f2Assembly = "false";
      armCanvas.dataset.f2WitnessId = "";
      delete limitedCanvas.dataset.f2GridId;
      samples = null;
      referenceSamples = null;
      sampleIssue = "";
      supported = Object.hasOwn(known,selected());
      const {abc,p,stops,angles,heading} = study.input;
      const unit = angles?.units ?? "degrees";
      const name = selected() === "W" ? "W · research control" : selected() ? "Arm "+selected() : "Custom arm";
      const position = "P = ("+p.join(", ")+")";
      const profile = stops.map((value,i) => "Q"+(i+1)+" "+(value===null?"free":JSON.stringify(value))).join(" · ");
      summary.textContent = name+" · "+position+" · "+profile+" ("+unit+")";
      panel.dataset.f2Arm = selected() ?? "custom";
      syncLinks();
      schedule();
      if (!supported) {
        statusText("Joint-limited gallery evidence is unavailable for this exact geometry.");
        return;
      }
      statusText("Checking joint-limited position…","PENDING");
      const revision = number;
      pending = new AbortController();
      const signal = pending.signal;
      const point = send("point",{request:{abc,p,stops,...(angles?{angles}:{}),...(heading?{heading}:{})},
        revision,selection:revision},signal);
      const spec = {...study.view.plane,abc,stops,...(angles?{angles}:{})};
      if (["x","y","z"].includes(spec.axis)) {
        const checkedSection = async (query,key) => {
          const total=query.n**2, rows=[];
          const token=globalThis.crypto.randomUUID()+":"+revision;
          let grid;
          for(let start=0;start<total;start+=192){
            const count=Math.min(192,total-start), job=key+":"+token+":"+start;
            jobs.add(job);
            try{
              const reply=await send("grid",{...query,revision,job,start,count},signal);
              const section=M.sectionSpec(reply,query);
              if(reply.revision!==revision||reply.job!==job||reply.start!==start||
                reply.complete!==(start+count===total)||section.rows.length!==count||
                section.rows.some((row,i)=>row.index!==start+i)||
                (grid&&grid.grid_id!==section.grid.grid_id)){
                throw Error("The section could not be completely reopened.");
              }
              grid=section.grid;rows.push(...section.rows);
            }finally{jobs.delete(job);}
          }
          return {grid,rows,complete:true};
        };
        const baseline=study.reference?{...study.view.plane,abc,...study.reference}:null;
        void checkedSection(spec,"atlas").then(async section=>{
          if(revision!==number)return;
          samples=section;
          if(baseline){
            try{
              const comparison=M.stable(baseline)===M.stable(spec)?section:
                await checkedSection(baseline,"atlas-reference");
              if(revision===number)referenceSamples=comparison;
            }catch{}
          }
        }).catch(()=>{
          if(revision===number)sampleIssue="Section evidence unavailable.";
        }).finally(()=>{
          if(revision===number)schedule();
        });
      }
      try {
        const reply = await point;
        if (number !== revision) return;
        if (reply.revision !== revision || reply.selection !== revision) throw Error("Superseded result.");
        M.rowSpec(reply.record,{p});
        if (typeof reply.record.receipt_json !== "string" ||
            M.stable(JSON.parse(reply.record.receipt_json)) !== M.stable(reply.record.receipt)) {
          throw Error("The point receipt could not be reopened.");
        }
        const receipt=reply.record.receipt.parent_receipt??reply.record.receipt;
        const authored=receipt.request?.authored;
        if(!M.exactVector(authored?.abc,abc)||!M.exactVector(authored?.p,p)||
          M.stable(authored?.stops)!==M.stable(stops)||
          M.stable(authored?.angles??{})!==M.stable(angles??{})){
          throw Error("The point receipt answers another authored physical request.");
        }
        record = reply.record;
        const staleIdentity=study.identities&&M.stable(study.identities)!==M.stable(record.identities);
        const evidence = record.status==="YES" ? (record.strict_status==="YES" ?
          "Reachable · proved" : "Reachable · verified numerical pose") : record.status==="NO" ?
          "Excluded · proved" : record.status==="CONFLICT" ? "Conflict · proof review required" : "Open · unresolved";
        statusText(evidence+" · "+record.method+(staleIdentity?
          ". The saved point identity changed. Showing only reopened evidence.":""),record.status);
      } catch (error) {
        if (number === revision) statusText("Calculation required. "+error.message);
      } finally {
        if (number === revision) schedule();
      }
    }

    function setTarget(id, target) {
      if (!study || selected() !== id || exact(study.input.p,target)) return;
      const {selection,identities,...previous}=study;
      void update({...previous,input:{...study.input,p:target}});
    }

    function render(camera, drawArm, startDrawing) {
      if (!study) return;
      const {input} = study;
      const heading = input.heading && record?.heading?.status==="YES" ? record.heading : null;
      const candidates = [heading?.witness,...(heading?.alternatives??[]),record?.witness];
      const votes = record?.receipt?.evidence??record?.receipt?.parent_receipt?.evidence??[];
      for(const vote of votes)if(vote.status==="YES")candidates.push(vote.witness);
      const chosen = study.selection;
      const preferred = chosen&&chosen.request_id===record?.request_id&&chosen.calculation_id===record.calculation_id&&
        (!chosen.direction_evidence_hash||chosen.direction_evidence_hash===record.direction_evidence_hash)
        ? candidates.find(witness=>witness?.witness_id===chosen.witness_id) : null;
      const witness = preferred??candidates.find(Boolean);
      const checked = record?.status === "YES" && M.finite(witness?.source,5);
      armCanvas.dataset.f2Assembly = String(checked);
      armCanvas.dataset.f2WitnessId = checked ? witness.witness_id : "";
      drawArm(armCanvas, {
        data:{lengths:input.abc.map(M.numeric)},
        target:input.p.map(M.numeric),
        direction:input.heading?.map(M.numeric) ?? null,
        checked:true,
        record:checked ? {witness} : null,
      },camera);
      const {axis,offset,n} = study.view.plane;
      const fixed = "xyz".indexOf(axis);
      if (fixed < 0 || !LabWorkspaceView.drawSampleSection) {
        idealFigure.style.display = limitedFigure.style.display = "none";
        return;
      }
      idealFigure.style.display = limitedFigure.style.display = "";
      const abc = input.abc.map(M.numeric), p = input.p.map(M.numeric);
      const dimensions = [0,1,2].filter(i=>i!==fixed), height = M.numeric(offset);
      const label = dimensions.map(i=>"XYZ"[i]).join("")+" · "+axis.toUpperCase()+" = "+offset;
      const limit = abc.reduce((a,b)=>a+b,0);
      const draw = LabWorkspaceView.drawSampleSection;
      const settings = {extent:1.12*Math.max(limit,Math.hypot(...p)),target:dimensions.map(i=>p[i]),
        projected:p[fixed]!==height};
      const sliced = bands => bands.filter(([,hi])=>hi>=Math.abs(height)).map(([lo,hi])=>
        [Math.sqrt(Math.max(0,(lo-height)*(lo+height))),Math.sqrt(Math.max(0,(hi-height)*(hi+height)))]);
      const {reachable,full} = PointingMath.workspaceIntervals(...abc);
      const a = startDrawing(idealCanvas), b = startDrawing(limitedCanvas);
      a.clearRect(0,0,256,256);
      b.clearRect(0,0,256,256);
      draw(a,256,256,sliced(reachable),sliced(full),settings,"combined");
      draw(b,256,256,[],[],{...settings,samples},"reachable");
      idealLabel.textContent = "Ideal · "+label;
      if (samples) {
        const totals = M.counts(samples);
        sampleLabel.textContent = label+" · "+n+" × "+n+" centers · "+totals.YES+" reachable · "+
          totals.NO+" excluded inside ideal · "+(totals.OPEN+totals.CONFLICT+totals.MISSING)+" open or missing";
        limitedCanvas.dataset.f2GridId = samples.grid.grid_id;
        if(study.grid&&study.view.mode==="section"&&(study.grid.id!==samples.grid.grid_id||
          study.grid.grid_calculation_id&&study.grid.grid_calculation_id!==samples.grid.grid_calculation_id)){
          sampleLabel.textContent+=". The saved grid identity changed. Showing only reopened evidence.";
        }
        if(study.reference){
          const diff=M.pairs(samples,referenceSamples);
          if(diff.comparable){
            sampleLabel.textContent+=" · "+diff.lost.length+" lost · "+diff.gains.length+" gained versus checked reference";
          }else sampleLabel.textContent+=". Reference section unavailable on this lattice.";
          if(study.grid?.reference_id&&referenceSamples?.grid.grid_id!==study.grid.reference_id||
            study.grid?.reference_calculation_id&&referenceSamples?.grid.reference_calculation_id!==study.grid.reference_calculation_id){
            sampleLabel.textContent+=" The saved reference identity could not be reopened.";
          }
        }
      } else {
        delete limitedCanvas.dataset.f2GridId;
        sampleLabel.textContent = !supported ? "Section evidence unavailable for this geometry" :
          sampleIssue || "Checking joint-limited section…";
      }
    }

    let initial;
    try {
      initial = params.has("study") ? validate(JSON.parse(params.get("study"))) : validate(start("09"));
    } catch (error) {
      issue = "This study could not be opened. "+error.message;
    }
    if (initial) void update(initial);
    else {
      statusText(issue);
      syncLinks();
    }
    return {
      selected, link, setTarget, render,
      activate(id) {
        if (id === selected()) return;
        void update(revise(id));
      },
      addChoice(select) {
        const option = element("option","W · Research control",select);
        option.value = "W";
        if (study && !selected()) element("option","Linked custom arm",select).value = "custom";
      },
      openPanel() { panel.scrollIntoView({block:"start"}); },
    };
  }
  return {install};
})();

