/* Work 01A red/green probes for exact shell decisions. */
"use strict";

const assert = require("node:assert/strict");
const math = require("./pointing_math.js");

const failures = [];
function check(name, callback) {
  try {
    callback();
    console.log("PASS", name);
  } catch (error) {
    failures.push({name, message:error.message});
    console.error("FAIL", name, "-", error.message);
  }
}

function nextAfter(value, toward) {
  if (Number.isNaN(value) || Number.isNaN(toward)) return NaN;
  if (value === toward) return toward;
  if (value === 0) return toward > 0 ? Number.MIN_VALUE : -Number.MIN_VALUE;
  const buffer = new ArrayBuffer(8);
  const view = new DataView(buffer);
  view.setFloat64(0,value,false);
  let bits = view.getBigUint64(0,false);
  bits += ((toward > value) === (value > 0)) ? 1n : -1n;
  view.setBigUint64(0,bits,false);
  return view.getFloat64(0,false);
}

const near = (actual,expected,tolerance=1e-13) =>
  assert.ok(Math.abs(actual-expected)<=tolerance,`${actual} != ${expected}`);

const epsilon = 1e-14;
const cCases = [
  {id:"C1",target:["0",".75","0"],status:"full"},
  {id:"C2",target:["1e-14",".75","0"],status:"partial"},
  {id:"C3",target:["0",".75000000000001","0"],status:"none"},
];
for (const row of cCases) {
  check(row.id+" selected circle",() => {
    const sphere=math.directionCoverage("1",".25","1",row.target);
    const section=math.circleCoverage("1",".25","1",row.target,math.cardinal(0));
    assert.equal(sphere.status,"partial");
    assert.equal(section.status,row.status);
    if (row.id==="C1") {
      assert.deepEqual(section.intervals,[[0,math.TAU]]);
      assert.equal(section.constantContact,true);
    } else if (row.id==="C2") {
      const edge=Math.asin(epsilon/2);
      assert.equal(section.intervals.length,1);
      near(section.intervals[0][0],edge,2e-15);
      near(section.intervals[0][1],Math.PI-edge,2e-15);
      assert(math.contains(section,edge));
      assert(math.contains(section,Math.PI-edge));
      assert.equal(math.shell("1",".25","1",row.target,["1","0","0"]).decision,"yes");
      assert.equal(math.shell("1",".25","1",row.target,["-1","0","0"]).decision,"no");
    } else {
      assert.deepEqual(section.intervals,[]);
      assert.deepEqual(section.singletons,[]);
      assert.equal(section.boundaryKind,"outside-outer");
      assert.equal(math.shell("1",".25","1",row.target,["1","0","0"]).decision,"no");
    }
  });
}

const outerRadii=[
  ["below",nextAfter(2,-Infinity),"partial","yes","3fffffffffffffff"],
  ["at",2,"partial","yes","4000000000000000"],
  ["above",nextAfter(2,Infinity),"none","no","4000000000000001"],
];
for (const [label,rho,status,direction,bits] of outerRadii) {
  check("outer contact "+label,() => {
    const fixture=math.binary64(rho),target=[fixture,"0","0"];
    assert.equal(fixture.bits,bits);
    const sphere=math.directionCoverage("1",".5",".5",target);
    const section=math.circleCoverage("1",".5",".5",target,math.cardinal(0));
    assert.equal(sphere.status,status);
    assert.equal(section.status,status);
    assert.equal(math.shell("1",".5",".5",target,["1","0","0"]).decision,direction);
    if (label==="below") assert(section.measure>0);
    if (label==="at") {
      assert.equal(section.measure,0);
      assert.deepEqual(section.singletons,[Math.PI/2]);
    }
    if (label==="above") {
      assert.deepEqual(section.intervals,[]);
      assert.deepEqual(section.singletons,[]);
    }
  });
}

const innerRadii=[
  ["below",nextAfter(.25,-Infinity),"none","no","3fcfffffffffffff"],
  ["at",.25,"partial","yes","3fd0000000000000"],
  ["above",nextAfter(.25,Infinity),"partial","yes","3fd0000000000001"],
];
for (const [label,rho,status,direction,bits] of innerRadii) {
  check("inner contact "+label,() => {
    const fixture=math.binary64(rho),target=[fixture,"0","0"];
    assert.equal(fixture.bits,bits);
    const sphere=math.directionCoverage("1",".5",".25",target);
    const section=math.circleCoverage("1",".5",".25",target,math.cardinal(0));
    assert.equal(sphere.status,status);
    assert.equal(section.status,status);
    assert.equal(math.shell("1",".5",".25",target,["-1","0","0"]).decision,direction);
    if (label==="below") {
      assert.deepEqual(section.intervals,[]);
      assert.deepEqual(section.singletons,[]);
    }
    if (label==="at") {
      assert.equal(section.measure,0);
      assert.deepEqual(section.singletons,[3*Math.PI/2]);
    }
    if (label==="above") assert(section.measure>0);
  });
}

check("false full selected circle",() => {
  const terminal=math.binary64(2**-23);
  const target=["0","1","0"];
  assert.equal(math.directionCoverage(".5",".5",terminal,target).status,"partial");
  const section=math.circleCoverage(".5",".5",terminal,target,math.cardinal(0));
  assert.equal(section.status,"none");
  assert.equal(section.support.lower,"1/70368744177664");
  assert.deepEqual(section.intervals,[]);
  assert.deepEqual(section.singletons,[]);
});

check("decimal opening and physical branches",() => {
  const lengths=["1",".8",".3"],target=[".3","0","0"];
  const sphere=math.directionCoverage(...lengths,target);
  const along=math.circleCoverage(...lengths,target,math.cardinal(0));
  const across=math.circleCoverage(...lengths,target,math.cardinal(1));
  assert.equal(sphere.status,"partial");
  near(sphere.fraction,8/9,2e-15);
  assert.equal(along.status,"partial");
  near(along.measure,2*Math.PI-2*Math.acos(7/9),2e-15);
  assert.equal(across.status,"full");
  assert(math.contains(along,0)&&math.contains(along,math.TAU));
  assert(!math.contains(along,Math.PI/2));
  assert.equal(math.pose(...lengths,target,["1","0","0"]).valid,false);
  const branches=[1,-1].map(sign=>math.pose(...lengths,target,["0","1","0"],sign));
  for (const pose of branches) {
    assert.equal(pose.decision,"yes");
    assert(pose.valid);
    assert(pose.positionError<1e-12&&pose.pointingError<1e-12);
  }
  assert(branches[0].jointAngles[2]>0&&branches[1].jointAngles[2]<0);
});

check("exact scales and cardinal rotations",() => {
  const scaled=[
    {lengths:[".01",".0025",".01"],target:["1e-16",".0075","0"]},
    {lengths:["1",".25","1"],target:["1e-14",".75","0"]},
    {lengths:["100","25","100"],target:["1e-12","75","0"]},
  ];
  const edge=Math.asin(epsilon/2);
  for (const row of scaled) {
    const section=math.circleCoverage(...row.lengths,row.target,math.cardinal(0));
    assert.equal(section.status,"partial");
    near(section.intervals[0][0],edge,2e-15);
    near(section.intervals[0][1],Math.PI-edge,2e-15);
  }
  const rotations=[
    {q:0,p:["1e-14",".75","0"],plus:["1","0","0"]},
    {q:1,p:["-.75","1e-14","0"],plus:["0","1","0"]},
    {q:2,p:["-1e-14","-.75","0"],plus:["-1","0","0"]},
    {q:3,p:[".75","-1e-14","0"],plus:["0","-1","0"]},
  ];
  for (const row of rotations) {
    const section=math.circleCoverage("1",".25","1",row.p,math.cardinal(row.q));
    assert.equal(section.status,"partial");
    assert.equal(math.shell("1",".25","1",row.p,row.plus).decision,"yes");
    assert.equal(math.shell("1",".25","1",row.p,row.plus.map(value=>String(-Number(value)))).decision,"no");
  }
});

check("closed seam and lambda plus pi phase reversal",() => {
  const seam=math.circleCoverage("1",".5",".5",["0","0","2"],math.cardinal(0));
  assert.equal(seam.status,"partial");
  assert.deepEqual(seam.singletons,[0]);
  assert(math.contains(seam,0)&&math.contains(seam,math.TAU));
  assert(!math.contains(seam,Number.MIN_VALUE));

  const direct=math.circleCoverage("1",".25","1",["1e-14",".75","0"],math.cardinal(0));
  const reversed=math.circleCoverage("1",".25","1",["1e-14",".75","0"],math.cardinal(2));
  assert.equal(reversed.status,direct.status);
  near(reversed.measure,direct.measure,2e-15);
  for (const beta of [0,epsilon/2,Math.PI/2,Math.PI,3*Math.PI/2]) {
    assert.equal(math.contains(direct,beta),math.contains(reversed,math.TAU-beta));
  }
});

check("derived Cartesian rotation preserves radius",() => {
  const radius=2,azimuth=Math.PI/2;
  const rotated=[radius*Math.cos(azimuth),radius*Math.sin(azimuth),0];
  assert.deepEqual([
    math.directionCoverage("1","1","0",[radius,0,0]).status,
    math.directionCoverage("1","1","0",rotated).status,
  ],["full","full"]);
});

check("copied direction retains decision provenance",() => {
  const requested=math.direction(Math.PI/2,Math.PI/4);
  const args=["1",".25","1",["-.75","0","0"]];
  assert.equal(math.shell(...args,requested).decision,"yes");
  assert.equal(math.shell(...args,requested.slice()).decision,"yes");
});

check("periodic closed arc admits both seam spellings",() => {
  const section=math.circleCoverage(".5",".25",".25",["-.75","0",".25"],
    math.cardinal(0));
  assert.equal(section.status,"partial");
  assert(math.contains(section,0));
  assert(math.contains(section,math.TAU));
});

check("exact area enclosure and zero-measure singleton",() => {
  const sphere=math.directionCoverage("1",".5",".5",["1.99","0","0"]);
  const exact=299/39800;
  assert(sphere.fractionInterval[0]<=exact&&exact<=sphere.fractionInterval[1]);
  const singleton=math.directionCoverage("1",".5",".5",["2","0","0"]);
  assert.equal(singleton.status,"partial");
  assert.deepEqual(singleton.fractionInterval,[0,0]);
});

check("zero, positive-limit, subnormal, and unresolved branches",() => {
  const zero=math.directionCoverage("1",".8","0",["1.8","0","0"]);
  assert.equal(zero.status,"full");
  assert.equal(zero.constantContact,true);
  assert.equal(math.directionCoverage("1",".8","0",["0","0","0"]).status,"none");
  assert.equal(math.directionCoverage("1",".8",".3",["0","0","0"]).status,"full");

  const limit=math.directionCoverage("1",".8","1e-14",["1.8","0","0"]);
  assert.equal(limit.status,"partial");
  near(limit.fraction,.5,2e-14);
  assert.equal(math.directionCoverage("1",".8","1e-15",
    ["1.800000000000008","0","0"]).status,"none");

  const subnormal=math.directionCoverage("1",".8",math.binary64(Number.MIN_VALUE),
    ["1.8","0","0"]);
  assert.equal(subnormal.status,"partial");
  assert(subnormal.fractionInterval[0]<=.5&&subnormal.fractionInterval[1]>=.5);
  assert(!JSON.stringify(subnormal).includes("NaN"));

  const unresolved=math.circleCoverage("1",".5",".5",["2","0","0"],
    math.derived(0,-1e-16,1e-16,"rounded plane angle"));
  assert.equal(unresolved.status,"unknown");
  assert.equal(unresolved.numericalStatus,"partial");
  assert.deepEqual(unresolved.fractionInterval,[0,1]);
  assert.match(unresolved.undecidedInequality,/plane projection/);
});

check("bounded generic trig does not become exact or full",() => {
  const lambda=Math.PI/3,beta=3*Math.PI/2;
  const section=math.circleCoverage("1",".8","3e-14",["1.8","0","0"],lambda);
  assert.equal(section.status,"partial");
  assert.equal(section.referenceStatus,null);
  assert.equal(section.inputUncertainty,"rounded trigonometric projection");
  assert(section.support.projectionBounds[0]<.9&&section.support.projectionBounds[1]>.9);
  assert(section.fractionInterval[0]<=.5&&section.fractionInterval[1]>=.5);
  const requested=math.shell("1",".8","3e-14",["1.8","0","0"],
    math.direction(lambda,beta));
  assert.equal(requested.decision,"no");
  assert.equal(requested.circleCertificate.status,"partial");
});

if (failures.length) {
  console.error(JSON.stringify({schema:"pointing_work01a_baseline_failures_v1",failures},null,2));
  process.exitCode=1;
} else {
  console.log("Work 01A exact shell probes passed.");
}
