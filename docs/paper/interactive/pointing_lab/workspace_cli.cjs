/* Offline data bridge for the lab and Python mesh generator. */
"use strict";
const fs = require("node:fs");
const math = require("./pointing_math.js");
const [mode, ...args] = process.argv.slice(2);

if (mode === "cases") {
  const {cases} = JSON.parse(fs.readFileSync(args[0], "utf8"));
  process.stdout.write("/* Generated from frozen workspace_cases.json. */\nconst PointingCases = "
    + JSON.stringify(cases, null, 2) + ";\n");
} else {
  const [a,b,c] = args.slice(0,3).map(Number);
  const intervals = math.workspaceIntervals(...args.slice(0,3));
  if (mode === "intervals") {
    process.stdout.write(JSON.stringify(intervals));
  } else if (mode === "pose") {
    const joint_angles = [132,-36,64,-22,-18].map(degrees => Math.PI*degrees/180);
    process.stdout.write(JSON.stringify({...math.sourceFK(a,b,c,joint_angles),joint_angles}));
  } else if (mode === "grid") {
    const [n,extent] = args.slice(3).map(Number);
    if (!Number.isInteger(n) || n<3 || n>161 || !Number.isFinite(extent) || extent<=a+b+c) {
      throw new RangeError("Grid requires 3–161 samples per axis and extent beyond the arm");
    }
    const h = 2*extent/(n-1);
    // Symmetric origin is exact for odd n, and ordering is C-order x/y/z.
    const x = Array.from({length:n},(_,i) => ((i-(n-1)/2)*h)**2);
    const result = Buffer.alloc(n**3);
    let i = 0;
    for (const xx of x) for (const yy of x) for (const zz of x) {
      result[i++] = math.atlasMembership(a,b,c,Math.sqrt(xx+yy+zz));
    }
    process.stdout.write(result);
  } else {
    throw new Error("Choose cases, intervals, pose, or grid");
  }
}
