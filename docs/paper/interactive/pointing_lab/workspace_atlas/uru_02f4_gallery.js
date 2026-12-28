/* Workspace gallery for registered 02F.4 sections and exact Lab transfers. */
"use strict";
globalThis.Uru02F4Gallery=(()=>{
  const $=id=>document.getElementById(id);
  function open(){
    const query=new URLSearchParams(location.search);
    if(query.get("experiment")!=="02f4")return false;
    const main=document.querySelector("main"),header=main.querySelector(".page-header");
    const M=globalThis.Uru02F2State,A=globalThis.Uru02F4UI;
    main.querySelectorAll(":scope > .controls,:scope > #plates,:scope > #section-plate").forEach(item=>item.hidden=true);
    header.querySelector("p").textContent="Compare checked ideal and joint-limited full pointing at the same Cartesian centers.";
    const tools=document.createElement("section");
    tools.className="control-group";
    tools.innerHTML='<a id="f4OpenLab" class="action">Open exact point in the Lab</a>'
      +'<label>Open study <input id="f4ImportStudy" type="file" accept=".json,application/json"></label>'
      +'<button type="button" id="f4DownloadStudy">Download study</button>'
      +'<p id="f4GalleryReadout" role="status"></p>';
    header.after(tools);
    const canvases=document.createElement("section");
    canvases.className="sections";
    canvases.style.gridTemplateColumns="repeat(auto-fit, minmax(240px, 1fr))";
    canvases.innerHTML='<figure><figcaption id="workspaceIdealState">Ideal full pointing</figcaption>'
      +'<canvas id="workspaceIdeal" width="540" height="540" aria-label="Ideal full pointing section"></canvas></figure>'
      +'<figure><figcaption id="workread">Joint-limited full pointing</figcaption>'
      +'<canvas id="workspace" width="540" height="540" aria-label="Joint-limited full pointing section"></canvas></figure>';
    tools.after(canvases);
    let installed=null,contents=null;

    function parse(raw){
      if(![M.pointwiseStudy,M.atlasStudy,M.compactStudy].filter(Boolean).includes(raw?.schema)||!raw.input||!raw.view||
          !M.finite(raw.input.abc,3)||!M.finite(raw.input.p,3)||raw.policy?.assisted!==false)
        throw Error("A checked 02F.4 study input is required.");
      M.checkProfile(raw.input.stops,raw.input.angles??{});
      if(raw.input.heading!=null&&!Uru02F3UI.vector(raw.input.heading))throw Error("The selected ray is invalid.");
      return {...raw,...(raw.atlas?{atlas:A.meta(raw.atlas)}:{})};
    }
    function write(){
      const item=shown();
      const target=new URL("../index.html?lab=v2&family=A&workspace=limited&experiment=02f4",location.href);
      if(item)target.searchParams.set("study",JSON.stringify(item));
      $("f4OpenLab").href=$("back-lab").href=target.href;
      $("f4DownloadStudy").disabled=!item;
    }
    function shown(){
      if(!installed)return null;
      const atlas=mounted.save(installed.input);
      const {evidence,...input}=installed;
      return {...input,...(atlas?{atlas}:{})};
    }
    function draw(){
      if(!mounted)return;
      const canvas=id=>{
        const item=$(id);
        const width=Math.max(240,Math.min(720,item.clientWidth||540));
        item.width=item.height=width;
        return {context:item.getContext("2d"),width,height:width};
      };
      mounted.render(canvas("workspaceIdeal"),canvas("workspace"),installed?.input??null);
      write();
    }
    function load(study,raw=null){
      installed=parse(study);contents=raw;
      mounted.restore(installed.atlas);
      draw();
    }
    const mounted=A.mount({
      anchor:tools,render:draw,study:shown,load,link:relative=>new URL("../"+relative,location.href).href,
      pick:p=>{
        if(!installed)return;
        const {selection,identities,evidence,...safe}=installed;
        installed={...safe,input:{...installed.input,p}};
        contents=null;draw();
      },
      heading:heading=>{
        if(!installed)return;
        const {selection,identities,evidence,...safe}=installed;
        installed={...safe,input:{...installed.input,heading}};contents=null;draw();
      }
    });
    async function loadFile(file){
      if(file.size>16*1024*1024)throw Error("Study size exceeds the replay limit.");
      const raw=await file.text();
      load(JSON.parse(raw),raw);
      $("f4GalleryReadout").textContent="Study loaded. The Lab can recheck the exact point and selected direction.";
    }
    $("f4ImportStudy").onchange=async event=>{
      try{const file=event.target.files[0];if(file)await loadFile(file);}
      catch(error){$("f4GalleryReadout").textContent=error.message;}
      event.target.value="";
    };
    $("f4DownloadStudy").onclick=()=>{
      const study=shown();
      if(!study)return;
      const wanted=contents?{...JSON.parse(contents),atlas:study.atlas}:study;
      const url=URL.createObjectURL(new Blob([JSON.stringify(wanted,null,2)+"\n"],{type:"application/json"}));
      const link=document.createElement("a");
      link.href=url;link.download="URU-02F4-gallery-study.json";link.click();
      setTimeout(()=>URL.revokeObjectURL(url),2000);
    };
    try{
      if(query.has("study"))load(JSON.parse(query.get("study")));
      else{
        const first=A.sources()?.studies?.[0];
        if(first)load({...first.study,atlas:A.defaultView(first.grid)});
        else draw();
      }
    }catch(error){$("f4GalleryReadout").textContent=error.message;draw();}
    window.addEventListener("resize",draw);
    document.body.dataset.ready="true";
    return true;
  }
  return {open};
})();
