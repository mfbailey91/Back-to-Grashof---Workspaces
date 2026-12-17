/* Evidence panels and controls shared by the offline B/C/D family routes. */
(function (root) {
  "use strict";
  root.PointingFamiliesPanels=function ({family,names,spec,groupInfo,traces,examples,gallery,docs,extended,axial,galleryAssets,companionAssets}) {
    function slider(id,name,min,max,step=.1) {
      return `<label class="pa-slider">${name}<output id="pa-${id}-out"></output>
        <input id="pa-${id}" type="range" min="${min}" max="${max}" step="${step}"></label>`;
    }

    function canvas(id,name,orbit=false,small=false) {
      return `<canvas id="pa-${id}" class="viz pa-canvas${orbit?" pa-orbit":""}${small?" pa-strip":""}" width="620"
        height="${small?70:384}" role="img" aria-label="${name}"></canvas>`;
    }

    const controls=`
      <h2>Arm and query</h2>
      <fieldset>
        <legend>Physical lengths</legend>
        <div class="pa-three">
          <label>a<input data-length="0" type="number" min="${extended?0:.001}" step="any"></label>
          <label>b<input data-length="1" type="number" min="0.001" step="any"></label>
          <label>c<input data-length="2" type="number" min="0" step="any"></label>
        </div>
        ${slider("length-a","Link 1 · a",extended?0:.001,3,.001)}
        ${slider("length-b","Link 2 · b",.001,3,.001)}
        ${slider("length-c","Terminal link · c",0,3,.001)}
      </fieldset>
      <fieldset>
        <legend>Fixed tool point P</legend>
        <div class="pa-three">
          <label>x<input data-target="0" type="number" step="any"></label>
          <label>y<input data-target="1" type="number" step="any"></label>
          <label>z<input data-target="2" type="number" step="any"></label>
        </div>
        ${slider("rho","Target radius · ρ",0,3.5,.001)}
        ${slider("target-az","Target azimuth",-180,180)}
        ${slider("target-el","Target elevation",-90,90)}
        <p class="sub">Editing lengths holds the Cartesian target fixed.</p>
      </fieldset>
      <div class="pa-toggles"><label>Change arm only
        <select id="pa-example"><option value="">Custom lengths</option>
        ${examples.map(e=>`<option value="${e.id}">${e.name}</option>`).join("")}</select>
      </label></div>
      <a class="gallery-link" id="pa-gallery" href="${gallery}">Workspace atlas / Examples</a>
      <div class="pa-seeds">
        ${axial?`<button type="button" data-family-preset="regular">Regular roll control</button>
          <button type="button" data-family-preset="empty">Unreachable target</button>
          <button type="button" data-family-preset="singleton">Full-pointing singleton</button>
          <button type="button" data-family-preset="surface">Full-pointing wrist surface</button>
          <button type="button" data-family-preset="section">Full circle · partial sphere</button>`:`
        <button type="button" data-family-preset="full">Full control</button>
        <button type="button" data-family-preset="equal">Equal proximal links</button>
        <button type="button" data-family-preset="partial">Partial control</button>
        <button type="button" data-family-preset="empty">No full-pointing region</button>
        ${family==="D"?'<button type="button" data-family-preset="comparison">C comparison</button><button type="button" data-family-preset="matchA">A matched lengths and target</button>':""}`}
      </div>
      <fieldset>
        <legend>Requested direction</legend>
        <label class="pa-select">Pointing input <select id="pa-direction-mode">
          <option value="direction">Polar / azimuth</option><option value="sweep">Directed circle</option>
          <option value="replay">Saved trace</option></select></label>
        ${slider("theta","Pointing polar angle",0,180)}
        ${slider("az","Pointing azimuth",-180,180)}
        ${slider("lambda","Plane azimuth λ",0,360)}
        <button id="pa-align-plane" type="button">Plane through target</button>
        ${slider("beta","Requested β",0,360)}
        <p class="sub" id="pa-sweep-note"></p>
        <button id="pa-missing" type="button">Show a missing heading</button>
      </fieldset>
      <fieldset>
        <legend>Animation</legend>
        <label class="pa-select">Demonstration <select id="pa-animation">
          <option value="great">Pointing great-circle</option>
          <option value="target">Move the virtual ground</option>
          <option value="targetOrbit">Move target in 3D</option>
          <option value="morph">Morph physical link lengths</option>
          <option value="story">Guided sequence</option>
          <option value="joint">Isolated joint FK demo</option>
        </select></label>
        <div class="pa-toggles">
          <button type="button" id="pa-anim-play">Play</button>
          <button type="button" id="pa-anim-reset">Reset</button>
          <button type="button" id="pa-anim-step">Frame +</button>
        </div>
        <label class="pa-select">Speed <select id="pa-speed">
          <option value=".5">0.5×</option><option value="1" selected>1×</option>
          <option value="1.5">1.5×</option><option value="2">2×</option>
        </select></label>
        ${slider("progress","Scrub animation",0,1000,1)}
        <p class="sub" id="pa-animation-note"></p>
      </fieldset>
      <div class="status pa-class" id="pa-status" aria-live="polite"></div>
      <a class="pa-doclink" href="FAMILY_IMPLEMENTATION_INDEX.md">Implementation and review index</a>
      <a class="pa-doclink" id="pa-compare">Compare this query in Family ${family==="B"?"C":"B"}</a>
      ${family==="B"?'<a class="pa-doclink" id="pa-matched-f">Compare this same query in Family F</a>':""}`;

    return `
      <aside class="controls pa-controls">${controls}</aside>
      <main class="main pa-main">
        <div class="pa-toolbar" role="group" aria-label="Presentation and camera">
          <div><button id="pa-dashboard" type="button" aria-pressed="true">Dashboard</button>
            <button id="pa-slides" type="button" aria-pressed="false">Slide view</button></div>
          <div><span>Camera</span><button data-pa-camera="iso" aria-pressed="true" type="button">3D</button>
            <button data-pa-camera="front" aria-pressed="false" type="button">Front</button>
            <button data-pa-camera="side" aria-pressed="false" type="button">Side</button>
            <button data-pa-camera="top" aria-pressed="false" type="button">Top</button></div>
          <button id="pa-capture" type="button">Save view</button>
        </div>
        <div class="pa-toolbar" id="pa-slide-nav" hidden>
          <button id="pa-slide-prev" type="button">Previous</button>
          <strong id="pa-slide-title"></strong><output id="pa-slide-number"></output>
          <button id="pa-slide-next" type="button">Next</button>
          <button id="pa-slide-print" type="button">Print slide</button>
        </div>
        <section class="panel" data-pa-slide="0">
          <h2>1 · Physical five-joint arm</h2>
          <p class="sub">Shared pose and scale. Drag to orbit the shared camera or scroll to zoom.</p>
          <div class="pa-toggles pa-arm-settings">
            <label>Inspect joints <select id="pa-focus">
              <option value="all">All R1–R5</option>
              ${groupInfo.map((g,i)=>`<option value="${i}">${g.indices.map(j=>"R"+(j+1)).join(" + ")} · ${g.label} ${g.kind}</option>`).join("")}
              <option value="closure">Virtual spherical closure</option>
              <option value="slice">Frozen-λ child</option>
            </select></label>
            <label><input id="pa-axes" type="checkbox"> Show axes through housings</label>
            <label>Housing style <select id="pa-housing"><option value="1">Standard</option>
              <option value=".8">Compact</option></select></label>
          </div>
          <div class="preview-controls" role="group" aria-label="Workspace overlay and feasible reference">
            <strong>Workspace overlay</strong>
            <label><input type="checkbox" id="pa-reach"> Reachable</label>
            <label><input type="checkbox" id="pa-full"> Full pointing</label>
            <label><input type="checkbox" id="pa-reference" checked> Show feasible reference pose</label>
          </div>
          <div class="pa-grid pa-robot-pair">
            <div><h3>Articulated 5R facsimile</h3>${canvas("arm","Articulated five-joint robot with joint housings and optional workspace overlays",true)}</div>
            <div><h3>Original links and five revolute joint axes</h3>${canvas("arm-skeleton","Physical links and all five instantaneous revolute axes",true)}</div>
          </div>
          <dl class="pa-readout" id="pa-arm-read"></dl>
          <a class="pa-doclink" href="${companionAssets}/${family}-articulated-joint-demo.gif">Isolated joint animation · GIF</a>
          <div class="pa-key"><span class="pa-ink-gold">Dashed virtual ground O → P</span>
            <span class="pa-ink-orange">Requested direction</span><span class="pa-ink-teal">Verified heading</span></div>
        </section>
        <section class="panel" data-pa-slide="1">
          <h2>Decomposing the five-joint manipulator</h2>
          <p class="sub">The four stages use the actual source axes, physical groups, and fixed-position closure.</p>
          <div class="pa-decompositions">
            <div><h3>1 · Five revolute axes</h3>${canvas("decomp-axes","The five physical revolutes",true)}</div>
            <div><h3>2 · ${names[family]} grouping</h3>${canvas("decomp-groups","Physical joint grouping without loss of motion",true)}</div>
            <div><h3>3 · ${spec.parent} parent</h3>${canvas("decomp-closure","Virtual spherical fixed-position closure",true)}</div>
            <div><h3>4 · ${spec.child} frozen leaf</h3>${canvas("decomp-slice","Frozen virtual azimuth and verified child orientation",true)}</div>
          </div>
          <div class="pa-grid pa-trace-grid">
            <div><h3>Virtual parent and frozen-child playback</h3><p class="sub" id="pa-child-note"></p>
              ${canvas("child","Saved child motion with its physical source and fixed virtual ground",true)}</div>
            <div>
              <div class="pa-toggles">
                <label>${axial?"Motion evidence":"Measured trace"} <select id="pa-trace"><option value="">Current query</option>
                  ${traces.map((t,i)=>`<option value="${i}">${t.id}</option>`).join("")}</select></label>
                <button id="pa-play" type="button" disabled>Play</button>
                ${axial?'<button id="pa-analytic-roll" type="button">Analytical wrist roll</button>':""}
              </div>
              ${slider("phase",axial?"Selected motion phase":"Measured phase",0,1,1)}
              <dl class="pa-readout" id="pa-child-read"></dl>
            </div>
          </div>
        </section>
        <section class="panel" data-pa-slide="2">
          <h2>2 · Four normalized radii</h2>
          <p class="sub">Right a · left b · up c · down virtual ground ρ.</p>
          ${canvas("radii","Four normalized length radii in ordered roles")}
          <dl class="pa-readout" id="pa-radii-read"></dl>
        </section>
        <section class="panel" data-pa-slide="3">
          <h2>3 · Assemblable ratios: square bipyramid</h2>
          <p class="sub" id="pa-atlas-note"></p>
          <div class="pa-grid pa-atlas-pair">
            <div>${canvas("atlas","Square bipyramid with fixed-arm query path and cutting plane",true)}
              <div class="pa-key" id="pa-atlas-legend"></div>
              <label class="check"><input id="pa-atlas-planes" type="checkbox"> Show change-point planes in atlas</label>
                  <div class="preview-target-key pa-target-key">
        <span><b class="full">●</b> Full pointing</span><span><b class="partial">◆</b> Limited pointing</span>
        <span><b class="unreachable">×</b> Unreachable target</span><span><b class="pa-unknown-mark">■</b> Unresolved</span>
      </div>
              <dl class="pa-readout" id="pa-param-read"></dl>
            </div>
            <div class="slice-panel">
              <h3>Plane through mechanism-parameter space</h3>
              <div class="pa-toggles">
                <label>Orientation <select id="pa-slice-mode">
                  <option value="horizontal">Horizontal: C = constant</option>
                  <option value="armline">Along fixed-arm line</option>
                </select></label>
                <label id="pa-follow-field"><input type="checkbox" id="pa-slice-follow" checked> Follow active C</label>
              </div>
              ${slider("slice-height","Plane height C",-1,1,.005)}
              ${canvas("atlas-section","Face-on mechanism-parameter plane section")}
              <div id="pa-slice-read" class="readout"></div>
            </div>
          </div>
        </section>
        <section class="panel" data-pa-slide="4">
          <h2>4 · Recovered pointing workspace</h2>
          <p class="sub" id="pa-work-note"></p>
          <div class="workspace-controls pa-work-controls">
            <label>View <select id="pa-work-view"><option value="section">Central workspace section</option>
              <option value="3d">Analytical / bounded mesh</option><option value="sampled">Sampled mesh</option></select></label>
            <label>Regions <select id="pa-work-region"><option value="combined">Combined overlay</option>
              <option value="reachable">Reachable</option><option value="full_pointing">Full pointing</option></select></label>
            <label><input type="checkbox" id="pa-cutaway" checked> Cutaway</label>
            <label><input type="checkbox" id="pa-wire"> Mesh lines</label>
            <button id="pa-generate-mesh" type="button">Build sampled mesh</button>
            <button id="pa-download-mesh" type="button">Export mesh OBJ</button>
            <button id="pa-download-materials" type="button">Export MTL</button>
            <button id="pa-download-metadata" type="button">Mesh provenance</button>
          </div>
          ${canvas("world","Workspace section or rotatable boundary mesh")}
          <div class="pa-key" id="pa-work-legend">
            <span data-key="FULL">Full</span><span data-key="PARTIAL" id="pa-reach-key">Partial</span>
            <span data-key="UNKNOWN">Unresolved</span><span data-key="NONE">Unreachable</span>
          </div>
              <div class="preview-target-key pa-target-key">
        <span><b class="full">●</b> Full pointing</span><span><b class="partial">◆</b> Limited pointing</span>
        <span><b class="unreachable">×</b> Unreachable target</span><span><b class="pa-unknown-mark">■</b> Unresolved</span>
      </div>
            <div class="readout" id="pa-work-read"></div>
          <output class="pa-note" id="pa-mesh-status" aria-live="polite"></output>
        </section>
        <section class="panel" data-pa-slide="5" id="pa-heading-panel">
          <h2>5 · Requested pointing direction</h2>
          <p class="sub">Unit-sphere feasibility at the selected fixed target, across assemblies. The directed section uses the frozen virtual azimuth λ.</p>
          <p class="query-summary" id="pa-heading-query"></p>
          <div class="pa-grid pa-sphere-pair">
            <div><h3>3D direction sphere</h3>${canvas("sphere","Rotatable unit sphere with the current direction and exact or bounded section",true)}
              <div class="v2-sphere-key"><span class="sphere-feasible">Feasible direction</span>
                <span class="sphere-blocked">Infeasible direction</span><span class="sphere-request">Requested heading</span></div>
            </div>
            <div><h3>Face-on section <small>β increases clockwise</small></h3>${canvas("circle","Directed great circle with exact or bounded feasible arcs")}
              <div class="circle-key"><span class="feasible-key">Feasible arc</span><span class="infeasible-key">Infeasible arc</span>
                <span class="contact-key">Equality contact</span><span class="request-key">Current direction</span><span>◦ Unresolved / sampled</span></div>
            </div>
          </div>
          <div class="pa-toggles">
            <label><input type="checkbox" id="pa-exact" checked> Proven whole-sphere class</label>
            <label><input type="checkbox" id="pa-sampled" checked> ${axial?"Display feasible directions as curves / points":"Sampled direct directions"}</label>
            <label><input type="checkbox" id="pa-measured" checked> Measured child samples</label>
          </div>
          <div class="pointing-coverage">
            <div><span>Selected circle</span><strong id="pa-circle-class"></strong><small id="pa-circle-measure"></small></div>
            <div><span>Full sphere</span><strong id="pa-sphere-class"></strong><small id="pa-request-class"></small></div>
          </div>
          ${canvas("interval-strip","Directed angle strip from zero through 360 degrees",false,true)}
          <div class="readout" id="pa-circle-intervals"></div>
          <div class="pa-note" id="pa-heading-read"></div>
          <div class="pa-links"><a href="${companionAssets}/${family}-plane-comparison.gif">Plane comparison · GIF</a>
            <a href="${companionAssets}/${family}-pointing-slide.pdf">Printable pointing slide · PDF</a></div>
        </section>
        <section class="panel" data-pa-slide="6">
          <h2>Workspace atlas · Family ${family}</h2>
          <p class="sub">Predefined arms at a common scale, with reachable, full-pointing and combined views.</p>
          <a class="gallery-link" href="${gallery}">Open the interactive atlas</a>
          <div class="pa-gallery-assets" id="pa-plate-assets">
            <a href="workspace_atlas/${galleryAssets}/${family}-comparison.pdf">Comparison plates · PDF</a>
            <a href="workspace_atlas/${galleryAssets}/${family}-cross-sections.png">Physical workspace sections · PNG</a>
            <img loading="lazy" src="workspace_atlas/${galleryAssets}/${family}-plate-1.png" alt="Family ${family} comparison plate, cases 01–05">
            <img loading="lazy" src="workspace_atlas/${galleryAssets}/${family}-plate-2.png" alt="Family ${family} comparison plate, cases 06–10">
          </div>
        </section>
        <section class="panel" id="pa-evidence-panel">
          <h2>Evidence and proof scope</h2>
          <p class="sub">${docs.meaning}</p>
          <dl class="pa-readout" id="pa-evidence-read"></dl>
          <div class="pa-links">
            <a href="${docs.url}">Direction and workspace derivation</a>
            <a href="../../../theory/${extended?"POINTING_FAMILIES_EXTENDED_LEAVES":"POINTING_FAMILIES_LEAVES"}.md">Parent ↔ child maps</a>
            <a href="../../../../results/${extended?"pointing_families_six/leaves/section_comparisons":"pointing_families/leaves/section_comparisons"}.json">Measured section audit</a>

            <a href="../../../../results/${extended?"pointing_families_six":"pointing_families"}/PLAN_STATUS.md">Phase status</a>
            <a href="FAMILY_IMPLEMENTATION_INDEX.md">Implementation and review index</a>
          </div>
        </section>
      </main>`;

  };
})(globalThis);
