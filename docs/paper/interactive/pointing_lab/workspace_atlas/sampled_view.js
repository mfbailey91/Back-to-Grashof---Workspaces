/* Read-only display of the actual 81³ Cartesian marching-cubes meshes. */
"use strict";

const SampledWorkspaceView = (() => {
  const meshes = new Map();
  const buffers = new WeakMap();

  async function bytes(gzip) {
    const raw = Uint8Array.from(atob(gzip), value => value.charCodeAt(0));
    const decoded = new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(decoded).arrayBuffer();
  }

  function mesh(id, layer) {
    const key = id + layer;
    if (!meshes.has(key)) meshes.set(key, loadMesh(id, layer));
    return meshes.get(key);
  }

  async function loadMesh(id, layer) {
    const packed = WorkspaceGalleryData.sampled[id][layer];
    if (!packed) return {position: new Float32Array(), indices: new Uint16Array()};
    const view = new DataView(await bytes(packed));
    const count = view.getUint32(0, true);
    const position = new Float32Array(3*count);
    for (let i = 0; i < position.length; i++) position[i] = .04*(view.getUint8(8+i)-80);
    const indices = new (count > 65536 ? Uint32Array : Uint16Array)(3*view.getUint32(4, true));
    let cursor = 8 + position.length, previous = 0;
    for (let i = 0; i < indices.length; i++) {
      let value = 0, shift = 0, part;
      do {
        part = view.getUint8(cursor++);
        value |= (part & 0x7f) << shift;
        shift += 7;
      } while (part & 0x80);
      previous += value & 1 ? -(value + 1)/2 : value/2;
      indices[i] = previous;
    }
    return {position, indices};
  }

  function compile(gl, type, source) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
    return shader;
  }

  function renderer() {
    const scratch = document.createElement("canvas");
    const gl = scratch.getContext("webgl2", {antialias:true, preserveDrawingBuffer:true, alpha:false});
    if (!gl) return null;
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl, gl.VERTEX_SHADER, `#version 300 es
      in vec3 p;
      uniform vec3 right, up, toward;
      uniform vec2 zoom;
      uniform float depthScale;
      out vec3 pWorld;
      void main(){
        pWorld = p;
        gl_Position = vec4(zoom.x*dot(right,p),zoom.y*dot(up,p),-dot(toward,p)*depthScale,1);
      }`));
    gl.attachShader(program, compile(gl, gl.FRAGMENT_SHADER, `#version 300 es
      precision highp float;
      uniform vec4 color;
      uniform vec2 cut;
      uniform bool clipping, lines;
      in vec3 pWorld;
      out vec4 pixel;
      void main(){
        if (clipping && dot(cut,pWorld.xy) > 0.70710678*length(pWorld.xy)) discard;
        vec3 normal = normalize(cross(dFdx(pWorld), dFdy(pWorld)));
        float shade = lines ? 1.0 : .68 + .32*abs(dot(normal,vec3(.23,-.39,.89)));
        pixel = vec4(color.rgb*shade, color.a);
      }`));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    const loc = name => gl.getUniformLocation(program, name);
    const attr = gl.getAttribLocation(program, "p");
    gl.enableVertexAttribArray(attr);
    gl.enable(gl.DEPTH_TEST);
    gl.depthFunc(gl.LEQUAL);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);

    function load(source) {
      if (buffers.has(source)) return buffers.get(source);
      const positions = gl.createBuffer(), triangles = gl.createBuffer(), edges = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, positions);
      gl.bufferData(gl.ARRAY_BUFFER, source.position, gl.STATIC_DRAW);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triangles);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, source.indices, gl.STATIC_DRAW);
      const segments = new source.indices.constructor(source.indices.length*2);
      for (let i=0; i<source.indices.length; i+=3) {
        const a = source.indices[i], b = source.indices[i+1], c = source.indices[i+2];
        segments.set([a,b,b,c,c,a],2*i);
      }
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, edges);
      gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, segments, gl.STATIC_DRAW);
      const elementType = source.indices instanceof Uint32Array ? gl.UNSIGNED_INT : gl.UNSIGNED_SHORT;
      const out = {positions, triangles, edges, elementType, count:source.indices.length};
      buffers.set(source,out);
      return out;
    }

    function drawLayer(source, color, wire) {
      const {positions, triangles, edges, elementType, count} = load(source);
      gl.bindBuffer(gl.ARRAY_BUFFER, positions);
      gl.vertexAttribPointer(attr, 3, gl.FLOAT, false, 0, 0);
      gl.uniform1i(loc("lines"), 0);
      gl.uniform4fv(loc("color"), color);
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, triangles);
      gl.drawElements(gl.TRIANGLES, count, elementType, 0);
      if (wire) {
        gl.uniform1i(loc("lines"), 1);
        gl.uniform4fv(loc("color"), [.13,.26,.33,.3]);
        gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, edges);
        gl.drawElements(gl.LINES, count*2, elementType, 0);
      }
    }

    return (g,w,h,camera,mode,layers,options) => {
      const {cutaway,wire,target,extent = 3.35} = options;
      const {project,right,up,toward} = WorkspaceMeshView.projection(w,h,camera,extent);
      const px = g.canvas.width, py = g.canvas.height;
      if (scratch.width !== px) scratch.width = px;
      if (scratch.height !== py) scratch.height = py;
      gl.viewport(0,0,px,py);
      gl.clearColor(1,1,1,1);
      gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
      gl.uniform3fv(loc("right"),right);
      gl.uniform3fv(loc("up"),up);
      gl.uniform3fv(loc("toward"),toward);
      const zoom = Math.min(w,h)*camera.zoom/extent;
      gl.uniform2fv(loc("zoom"),[zoom/w,zoom/h]);
      gl.uniform1f(loc("depthScale"),1/(1.2*extent));
      gl.uniform1i(loc("clipping"),cutaway ? 1 : 0);
      gl.uniform2fv(loc("cut"),[Math.cos(camera.azimuth),Math.sin(camera.azimuth)]);
      if (mode !== "reachable") drawLayer(layers.full_pointing,[.05,.65,.59,1],wire);
      if (mode !== "reachable" && layers.unresolved) drawLayer(layers.unresolved,[.56,.43,.74,.28],wire);
      if (mode !== "full_pointing") drawLayer(layers.reachable,[.58,.68,.78,mode === "combined" ? .22 : 1],wire);
      g.clearRect(0,0,w,h);
      g.drawImage(scratch,0,0,w,h);
      WorkspaceMeshView.mark(g,project([0,0,0]),"#263c50",2.7);
      if (target) {
        if (options.targetMarker) options.targetMarker(g,project(target));
        else WorkspaceMeshView.mark(g,project(target),"#c57524",4);
      }
      if (mode === "full_pointing" && !layers.full_pointing.indices.length &&
          !layers.unresolved?.indices.length) {
        WorkspaceMeshView.label(g,w,h,"∅  Sampled solid");
      }
    };
  }

  let drawSample;
  function draw(g,w,h,camera,mode,layers,options) {
    if (drawSample === undefined) drawSample = renderer();
    if (!drawSample) {
      g.clearRect(0,0,w,h);
      WorkspaceMeshView.label(g,w,h,"Sampled view needs WebGL 2");
      return false;
    }
    drawSample(g,w,h,camera,mode,layers,options);
    return true;
  }

  return {mesh,bytes,draw};
})();
