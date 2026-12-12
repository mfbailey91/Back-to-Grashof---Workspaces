/* Display-only reference poses for infeasible requests in the V2 mock-up. */
"use strict";

const PointingV2Pose = (math => {
  const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const cross = (a,b) => [
    a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0],
  ];
  const unit = (v,r) => v.map(value => value/r);
  const vector = v => Array.isArray(v) && v.length===3 && v.every(Number.isFinite);

  function perpendicular(axis) {
    // On the pole all meridians tie. Pick the least aligned world axis.
    let index = 0;
    for (let i=1; i<3; i++) if (Math.abs(axis[i])<Math.abs(axis[index])) index=i;
    const basis = [0,0,0];
    basis[index] = 1;
    const projected = cross(cross(axis,basis),axis);
    return unit(projected,Math.hypot(...projected));
  }

  function closestHeading(a,b,c,target,heading) {
    const unchanged = math.pose(a,b,c,target,heading);
    if (unchanged.valid) return {pose:unchanged,direction:heading};

    const rho = Math.hypot(...target);
    if (!rho) return null;
    const axis = unit(target,rho);
    const normal = cross(axis,heading);
    const sine = Math.hypot(...normal);
    const requested = Math.atan2(sine,dot(axis,heading));
    const projected = cross(normal,axis);
    const projectionLength = Math.hypot(...projected);
    const tangent = projectionLength ? unit(projected,projectionLength) : perpendicular(axis);

    // The shell is symmetric about the target ray. For each angle from that
    // ray, the closest heading lies on the requested meridian.
    const coverage = math.circleCoverage(a,b,c,[0,0,rho],0);
    const candidates = coverage.singletons.filter(angle => angle<=Math.PI);
    for (const [lo,hi] of coverage.intervals) {
      const upper = Math.min(hi,Math.PI);
      if (lo>upper) continue;
      const angle = Math.max(lo,Math.min(upper,requested));
      candidates.push(angle);
      // The exact endpoint wins if it verifies. Also try a roundoff-sized
      // step into the interval if the world-frame transform perturbs it.
      const midpoint = (lo+upper)/2;
      const offset = Math.min(Math.abs(midpoint-angle),2*math.EPS);
      if (offset) candidates.push(angle+Math.sign(midpoint-angle)*offset);
    }
    candidates.sort((left,right) => Math.abs(left-requested)-Math.abs(right-requested));
    for (const angle of candidates) {
      const cosine = Math.cos(angle);
      const sine = angle===Math.PI ? 0 : Math.sin(angle);
      const raw = axis.map((value,i) => value*cosine+tangent[i]*sine);
      const direction = unit(raw,Math.hypot(...raw));
      const pose = math.pose(a,b,c,target,direction);
      if (pose.valid) return {pose,direction};
    }
    return null;
  }

  function resolve(a,b,c,target,direction,currentPose) {
    if (currentPose?.valid) return {pose:currentPose,target,direction,kind:"requested"};
    const unavailable = {pose:currentPose,target,direction,kind:"unavailable"};
    if (!(a>0 && b>0 && c>=0) || ![a,b,c].every(Number.isFinite)
      || !Number.isFinite(a+b+c) || !vector(target) || !vector(direction)) return unavailable;
    const rho = Math.hypot(...target);
    const directionLength = Math.hypot(...direction);
    if (!Number.isFinite(rho) || !Number.isFinite(directionLength) || !directionLength) {
      return unavailable;
    }

    const [[lo,hi]] = math.workspaceIntervals(a,b,c).reachable;
    const radius = Math.min(hi,Math.max(lo,rho));
    const sameTarget = radius===rho;
    const reference = sameTarget ? target
      : rho ? unit(target,rho).map(value => value*radius) : [radius,0,0];
    const result = closestHeading(a,b,c,reference,unit(direction,directionLength));
    return result ? {...result,target:reference,kind:sameTarget?"heading":"target"} : unavailable;
  }

  return {resolve};
})(typeof module==="undefined" ? PointingMath : require("./pointing_math.js"));

if (typeof module!=="undefined") module.exports = PointingV2Pose;
