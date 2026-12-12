/* Keep workspace meshes keyed by arm geometry, with the query as an overlay. */
"use strict";
const LabWorkspaceView = (() => {
  const display = {reachable:"Reachable",full_pointing:"Full pointing",combined:"Combined"};
  const fmt = value => Number(value.toFixed(6)).toString();
  const set = bands => bands.map(([lo,hi]) => lo===hi
    ? "{"+fmt(lo)+"}" : "["+fmt(lo)+", "+fmt(hi)+"]").join(" ∪ ") || "∅";
  const modeLayers = (layers,mode) => mode==="combined" ? layers : {[mode]:layers[mode]};

  function section(g,w,h,reachable,full,{extent,target,targetMarker},mode) {
    const center = [w/2,h/2], scale = Math.min(w,h)*.46/extent;
    const drawBands = (bands,fill,stroke) => {
      for (const [lo,hi] of bands) {
        if (!hi) {
          WorkspaceMeshView.mark(g,center,stroke,4.5);
          continue;
        }
        g.beginPath();
        g.arc(...center,hi*scale,0,2*Math.PI);
        if (lo===hi) g.setLineDash([4,4]);
        else {
          if (lo) {
            g.moveTo(center[0]+lo*scale,center[1]);
            g.arc(...center,lo*scale,0,2*Math.PI,true);
          }
          g.fillStyle = fill;
          g.fill("evenodd");
        }
        g.strokeStyle = stroke;
        g.lineWidth = 1.25;
        g.stroke();
        g.setLineDash([]);
      }
    };
    g.save();
    if (mode!=="full_pointing") drawBands(reachable,"#e0e6ed","#8699a9");
    if (mode!=="reachable") drawBands(full,"#83c5b8","#12766b");
    g.beginPath();
    g.moveTo(10,center[1]); g.lineTo(w-10,center[1]);
    g.moveTo(center[0],10); g.lineTo(center[0],h-10);
    g.strokeStyle = "#6e8794";
    g.lineWidth = .8;
    g.setLineDash([3,4]);
    g.stroke();
    g.setLineDash([]);
    WorkspaceMeshView.mark(g,center,"#263c50",2.2);
    const projected = [center[0]+target[0]*scale,center[1]-target[1]*scale];
    if (targetMarker) targetMarker(g,projected);
    else WorkspaceMeshView.mark(g,projected,"#c57524",4);
    if (mode==="full_pointing" && !full.length) WorkspaceMeshView.label(g,w,h,"∅ Full-pointing set");
    g.restore();
  }

  function init(readState,renderLab,targetMarker) {
    const lookup = id => document.getElementById(id);
    const cache = new Map();
    const route = lookup("workspaceRoute"), group = lookup("workspaceGroup");
    const cutaway = lookup("workspaceCutaway"), wire = lookup("workspaceWire");
    const generate = lookup("generateWorkspaceMesh"), download = lookup("downloadWorkspaceMesh");
    const readout = lookup("workread"), canvas = lookup("workspace");
    const geometryKey = lengths => lengths.join(",");
    const preset = lengths => PointingCases.find(item => item.lengths_decimal.every(
      (value,i) => Number(value)===lengths[i]));
    const recordFor = lengths => cache.get(geometryKey(lengths));
    const visibleLayer = () => group.value;

    function ensureMesh() {
      if (route.value!=="sampled") return;
      const {lengths} = readState();
      const key = geometryKey(lengths);
      if (cache.has(key)) return;
      const caseData = preset(lengths);
      const record = {pending:true};
      cache.set(key,record);
      while (cache.size>3) cache.delete(cache.keys().next().value);
      // Give the loading state a turn to paint before a custom grid is built.
      setTimeout(async () => {
        try {
          if (caseData) {
            const [reachable,full_pointing] = await Promise.all(
              ["reachable","full_pointing"].map(layer => SampledWorkspaceView.mesh(caseData.id,layer)));
            record.mesh = {reachable,full_pointing,n:81,spacing:.08};
          } else {
            record.mesh = LiveWorkspaceMesh.build(lengths);
          }
        } catch (error) {
          record.error = error.message;
        } finally {
          record.pending = false;
          renderLab();
        }
      },0);
    }

    function update() {
      const {lengths} = readState();
      const isSection = route.value==="section", isSampled = route.value==="sampled";
      const record = recordFor(lengths);
      canvas.dataset.threeD = String(!isSection);
      cutaway.disabled = isSection;
      wire.disabled = isSection;
      generate.hidden = !isSampled || Boolean(record?.mesh);
      generate.disabled = Boolean(record?.pending);
      generate.textContent = record?.pending ? "Building…" : "Build sampled mesh";
      download.disabled = isSampled && !record?.mesh;
      download.textContent = isSampled ? "Export sampled OBJ" : "Export analytical OBJ";
    }

    function updateReadout() {
      const {lengths,target} = readState();
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const record = recordFor(lengths);
      const topology = full.some(([lo,hi]) => lo===hi)
        ? " Isolated radii represent surfaces or the origin. They contribute zero volume." : "";
      let method = route.value==="section" ? " Central xy section"
        +(Math.abs(target[2])>1e-12 ? " · target projected onto z=0." : ".")
        : " Analytical-radius tessellation. Display cuts leave the exported mesh closed.";
      if (route.value==="sampled") {
        method = record?.mesh
          ? " Approximate "+record.mesh.n+"³ solid boundary, physical spacing "
            +fmt(record.mesh.spacing)+". Isolated radii appear in the analytical view."
          : record?.error ? " Sampled mesh unavailable: "+record.error
            : record?.pending ? " Building the sampled mesh." : " Build the sampled mesh for these lengths.";
      }
      readout.textContent = "Reachable ρ "+set(reachable)+" · Full pointing ρ "+set(full)+"."+topology+method;
    }

    function draw(g,w,h,camera) {
      const {lengths,target} = readState();
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const mode = visibleLayer(), extent = 1.12*Math.max(lengths.reduce((a,b) => a+b),Math.hypot(...target));
      const options = {extent,target,targetMarker,cutaway:cutaway.checked,wire:wire.checked};
      if (route.value==="section") {
        section(g,w,h,reachable,full,options,mode);
      } else if (route.value==="sampled") {
        const record = recordFor(lengths);
        if (record?.mesh) SampledWorkspaceView.draw(g,w,h,camera,mode,record.mesh,options);
        else WorkspaceMeshView.label(g,w,h,record?.pending ? "Building Cartesian mesh…" : "Build a sampled mesh for these lengths");
      } else {
        WorkspaceMeshView.draw(g,w,h,camera,{reachable,full_pointing:full},mode,options);
      }
    }

    route.onchange = () => { ensureMesh(); renderLab(); };
    group.onchange = cutaway.onchange = wire.onchange = renderLab;
    generate.onclick = () => {
      const key = geometryKey(readState().lengths);
      if (cache.get(key)?.error) cache.delete(key);
      ensureMesh();
      renderLab();
    };
    download.onclick = () => {
      const {lengths} = readState(), mode = visibleLayer();
      const isSampled = route.value==="sampled";
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      const layers = isSampled ? recordFor(lengths)?.mesh
        : {reachable:LiveWorkspaceMesh.exact(reachable),full_pointing:LiveWorkspaceMesh.exact(full)};
      if (!layers) return;
      const text = LiveWorkspaceMesh.obj(modeLayers({reachable:layers.reachable,full_pointing:layers.full_pointing},mode),
        display[mode]+"; "+(isSampled ? "sampled solid" : "analytical-radius tessellation")+"; a,b,c="+lengths.join(",")
        +"; reachable rho="+set(reachable)+"; full pointing rho="+set(full));
      const url = URL.createObjectURL(new Blob([text],{type:"text/plain"}));
      const link = document.createElement("a");
      link.download = "pointing-"+mode+"-"+(isSampled ? "sampled" : "analytical")+".obj";
      link.href = url;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url),1000);
    };

    return {update,updateReadout,draw,is3d:() => route.value!=="section"};
  }
  return {init};
})();
