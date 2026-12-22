/* Translucent analytical workspace boundaries in the physical arm's camera. */
"use strict";

const PointingV2Overlay = (() => {
  const colors = Object.freeze({reachable:"#586b80",full:"#087e73"});
  const palette = {
    reachable:{rgb:"88,107,128",alpha:.09},
    full:{rgb:"8,126,115",alpha:.14},
  };
  const latitude = 12, longitude = 18;
  const unitCutaway = Array.from({length:latitude+1},(_,i) => {
    const theta = Math.PI*i/latitude;
    return Array.from({length:longitude+1},(_,j) => {
      const phi = Math.PI/4 + 1.5*Math.PI*j/longitude;
      return [Math.sin(theta)*Math.cos(phi),Math.sin(theta)*Math.sin(phi),Math.cos(theta)];
    });
  });
  const cache = new Map();
  const atRadius = radius => unitCutaway.map(ring => ring.map(vertex => vertex.map(x => x*radius)));

  function layer(intervals) {
    return intervals.map(([lo,hi]) => ({
      lo,hi,
      outer:hi ? atRadius(hi) : null,
      inner:lo && lo!==hi ? atRadius(lo) : null,
    }));
  }

  function layers(lengths) {
    const key = lengths.join(",");
    if (!cache.has(key)) {
      const {reachable,full} = PointingMath.workspaceIntervals(...lengths);
      // Keep geometry work separate from the pose or camera. Bound the cache
      // when an animation sweeps continuously changing link parameters.
      if (cache.size>=8) cache.delete(cache.keys().next().value);
      cache.set(key,{reachable:layer(reachable),full:layer(full)});
    }
    return cache.get(key);
  }

  function outerRadius(lengths,{reachable,full}) {
    if (!reachable && !full) return 0;
    const geometry = layers(lengths);
    return Math.max(0,...(reachable ? geometry.reachable.map(band => band.hi) : []),
      ...(full ? geometry.full.map(band => band.hi) : []));
  }

  function path(g,points,closed=false) {
    const [first,...rest] = points;
    g.beginPath();
    g.moveTo(...first);
    for (const point of rest) g.lineTo(...point);
    if (closed) g.closePath();
  }

  function shade(g,grid,{rgb,alpha},inner) {
    for (let i=0;i<latitude;i++) for (let j=0;j<longitude;j++) {
      const band = .65+.35*Math.sin(Math.PI*(i+.5)/latitude);
      const facing = Math.abs(Math.cos(Math.PI/4+1.5*Math.PI*(j+.5)/longitude));
      const tint = alpha*band*(inner ? .73 : .67+.33*facing);
      g.fillStyle = `rgba(${rgb},${tint})`;
      path(g,[grid[i][j],grid[i+1][j],grid[i+1][j+1],grid[i][j+1]],true);
      g.fill();
    }
  }

  function wire(g,grid,{rgb},kind) {
    g.setLineDash(kind==="outer" ? [] : kind==="inner" ? [3,3] : [4,3]);
    g.lineWidth = kind==="singleton" ? 1 : .7;
    g.strokeStyle = `rgba(${rgb},${kind==="singleton" ? .54 : kind==="inner" ? .38 : .24})`;
    for (let i=3;i<latitude;i+=3) {
      path(g,grid[i]);
      g.stroke();
    }
    for (let j=0;j<=longitude;j+=6) {
      g.strokeStyle = `rgba(${rgb},${j===0 || j===longitude ? .56 : .32})`;
      path(g,grid.map(ring => ring[j]));
      g.stroke();
    }
    g.setLineDash([]);
  }

  function caps(g,outer,inner,center,{rgb,alpha}) {
    for (const edge of [0,longitude]) {
      const back = inner ? inner.map(ring => ring[edge]).reverse() : [center];
      path(g,[...outer.map(ring => ring[edge]),...back],true);
      g.fillStyle = `rgba(${rgb},${alpha*1.24})`;
      g.fill();
    }
  }

  function draw(g,project,toward,lengths,{reachable,full}) {
    if (!reachable && !full) return;
    const geometry = layers(lengths);
    const azimuth = Math.atan2(toward[1],toward[0]);
    const c = Math.cos(azimuth), s = Math.sin(azimuth);
    const center = project([0,0,0]);
    const inCamera = grid => grid.map(ring => ring.map(([x,y,z]) =>
      project([c*x-s*y,s*x+c*y,z])));
    g.save();
    for (const name of ["reachable","full"]) {
      if (!(name==="reachable" ? reachable : full)) continue;
      const tone = palette[name];
      for (const {lo,hi,outer,inner} of geometry[name]) {
        if (!outer) {
          g.fillStyle = colors[name];
          g.beginPath();
          g.arc(...center,3.2,0,2*Math.PI);
          g.fill();
          continue;
        }
        const skin = inCamera(outer);
        if (lo===hi) {
          // Equality can contribute a sphere with no volume. Leave it unfilled.
          wire(g,skin,tone,"singleton");
          continue;
        }
        const cavity = inner ? inCamera(inner) : null;
        shade(g,skin,tone,false);
        if (cavity) shade(g,cavity,tone,true);
        caps(g,skin,cavity,center,tone);
        wire(g,skin,tone,"outer");
        if (cavity) wire(g,cavity,tone,"inner");
      }
    }
    g.restore();
  }
  return {colors,draw,outerRadius};
})();
