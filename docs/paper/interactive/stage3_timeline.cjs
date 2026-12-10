"use strict";

const Atlas = require("./planar_adapter.js");
const FPS = 30;
const first = [1.2, 1.0, 0.6];
const second = [1.0, 1.0, 0.4];
const smooth = (x) => x * x * (3 - 2 * x);
const mix = (a, b, s) => a + (b - a) * s;
const cuts = [0, 6, 8, 14, 17, 19, 25, 27, 33, 36];
const labels = [
  "Arm 1 · Restricted heading sweep", "Arm 1 · Move the target inward",
  "Arm 1 · Full heading sweep", "Design change · Hold the target fixed",
  "Arm 2 · Move the target outward", "Arm 2 · Restricted heading sweep",
  "Arm 2 · Move the target inward", "Arm 2 · Full heading sweep",
  "Arm 2 · Full-heading state",
];
const named = {
  45: "arm1-restricted", 315: "arm1-complete", 465: "design-change",
  615: "arm2-restricted", 1040: "arm2-complete",
};

function restricted(lengths, r, phase) {
  const { domain } = Atlas.view(lengths, r, 0);
  const [lo, hi] = domain.tracks[0];
  if (!(lo < 0 && hi > 0 && domain.tracks.length === 1 && !domain.cycle)) {
    throw new Error("Restricted preset no longer admits the storyboard sweep");
  }
  if (phase < .25) return mix(0, hi, smooth(phase * 4));
  if (phase < .75) return mix(hi, lo, smooth((phase - .25) * 2));
  return mix(lo, 0, smooth((phase - .75) * 4));
}

function frames() {
  return Array.from({ length: cuts.at(-1) * FPS }, (_, index) => {
    const time = index / FPS;
    const phase = cuts.findIndex((cut) => cut > time) - 1;
    const p = (time - cuts[phase]) / (cuts[phase + 1] - cuts[phase]);
    const s = smooth(p);
    const lengths = phase < 3 ? first : phase > 3 ? second
      : first.map((length, i) => mix(length, second[i], s));
    const radius = [1.9, mix(1.9, 1.2, s), 1.2, 1.2, mix(1.2, 1.9, s),
      1.9, mix(1.9, 1.2, s), 1.2, 1.2][phase];
    let heading = 0;
    if (phase === 0 || phase === 5) heading = restricted(lengths, radius, p);
    if (phase === 2 || phase === 7) heading = Atlas.TAU * s;
    return { index, time, phase, label: labels[phase], lengths, radius, heading, still: named[index] || null };
  });
}

function verify(rows) {
  let last = null;
  let maxStep = 0;
  let maxResidual = 0;
  return { rows: rows.map((frame) => {
    const state = Atlas.view(frame.lengths, frame.radius, Atlas.signed(frame.heading));
    const angleError = Math.atan2(Math.sin(state.heading - frame.heading), Math.cos(state.heading - frame.heading));
    const pose = Atlas.currentPose(state);
    if (!pose || Math.abs(angleError) > Atlas.TOL) throw new Error("Invalid planned frame " + frame.index);
    if ([0, 5].includes(frame.phase) && state.point.coverage !== "incomplete") {
      throw new Error("Restricted sweep has wrong coverage");
    }
    if ([2, 7, 8].includes(frame.phase) && state.point.coverage !== "full-strict") {
      throw new Error("Full sweep has wrong coverage");
    }
    if (last) {
      for (let j = 0; j < pose.joints.length; j++) {
        const step = Math.hypot(...pose.joints[j].map((v, k) => v - last.pose.joints[j][k]));
        maxStep = Math.max(maxStep, step);
        if (step > .1) throw new Error("Pose discontinuity at frame " + frame.index);
      }
      if ([0, 2, 5, 7, 8].includes(frame.phase) && frame.phase === last.phase
          && state.point.x.some((v, i) => v !== last.point.x[i])) {
        throw new Error("Mechanism drift in heading-only phase");
      }
    }
    maxResidual = Math.max(maxResidual, pose.residual);
    last = { phase: frame.phase, point: state.point, pose };
    return { ...frame, point: state.point, pose };
  }), maxStep, maxResidual };
}

module.exports = { FPS, cuts, frames, verify };
