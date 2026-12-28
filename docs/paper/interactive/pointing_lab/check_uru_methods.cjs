/* Work 01 source-side regression: exact URU direction set and physical lifts. */
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const math = require("./pointing_math.js");
const {resolve} = require("./v2_pose.js");

const near = (actual,expected,tolerance=1e-12) =>
  assert.ok(Math.abs(actual-expected)<=tolerance,actual+" != "+expected);
const nearVector = (actual,expected,tolerance=1e-12) =>
  actual.forEach((value,index) => near(value,expected[index],tolerance));

const lengths = [1,.8,.3];
const target = [.3,0,0];
const requested = [1,0,0];
const feasibleDirection = [0,1,0];
const sphere = math.directionCoverage(...lengths,target);
assert.equal(sphere.status,"partial");
near(sphere.fraction,8/9);
nearVector(sphere.cosineInterval,[-1,7/9]);

const along = math.circleCoverage(...lengths,target,0);
const across = math.circleCoverage(...lengths,target,Math.PI/2);
assert.equal(along.status,"partial");
assert.equal(across.status,"full");
near(along.measure,2*Math.PI-2*Math.acos(7/9));
near(across.measure,2*Math.PI);
assert(math.contains(along,0) && math.contains(along,2*Math.PI));
assert(!math.contains(along,Math.PI/2));

const request = math.pose(...lengths,target,requested);
assert.equal(request.valid,false);
const fallback = resolve(...lengths,target,requested,request);
assert.equal(fallback.kind,"heading");
assert.deepEqual(fallback.target,target);
assert.notDeepEqual(fallback.direction,requested);
assert(fallback.pose.valid);
assert(fallback.pose.contact);
assert.equal(fallback.pose.decision,"yes");
const fallbackOtherBranch = math.pose(...lengths,target,fallback.direction,-1);
assert(fallbackOtherBranch.valid && fallbackOtherBranch.contact);
assert(fallback.pose.jointAngles[2]>0 && fallbackOtherBranch.jointAngles[2]<0);

const branches = [1,-1].map(elbowSign =>
  math.pose(...lengths,target,feasibleDirection,elbowSign));
for (const branch of branches) {
  assert(branch.valid);
  nearVector(branch.P,target);
  nearVector(branch.d,feasibleDirection);
}
assert(branches[0].jointAngles[2]>0 && branches[1].jointAngles[2]<0);

for (const scale of [.01,100]) {
  const scaledLengths = lengths.map(value => scale*value);
  const scaledTarget = target.map(value => scale*value);
  const scaledSphere = math.directionCoverage(...scaledLengths,scaledTarget);
  assert.equal(scaledSphere.status,sphere.status);
  near(scaledSphere.fraction,sphere.fraction);
  nearVector(scaledSphere.cosineInterval,sphere.cosineInterval);
  near(math.circleCoverage(...scaledLengths,scaledTarget,0).measure,along.measure);
}

const contactSphere = math.directionCoverage(...lengths,[2.1,0,0]);
assert.equal(contactSphere.status,"partial");
near(contactSphere.fraction,0);
nearVector(contactSphere.cosineInterval,[1,1]);
const contactCircle = math.circleCoverage(...lengths,[2.1,0,0],0);
assert.equal(contactCircle.status,"partial");
assert.equal(contactCircle.singletons.length,1);
near(contactCircle.singletons[0],Math.PI/2);
const boundaryBandTarget=[2.100000000000001,0,0];
const boundaryBandSphere=math.directionCoverage(...lengths,boundaryBandTarget);
const boundaryBandRequest=math.shell(...lengths,boundaryBandTarget,[1,0,0]);
assert.equal(boundaryBandSphere.status,"none");
assert.equal(boundaryBandSphere.referenceStatus,"none");
assert.equal(boundaryBandRequest.referenceFeasible,false);
assert.equal(boundaryBandRequest.decision,"no");

for (const [zeroLengths,zeroTarget,expected] of [
  [[1,.8,0],[1,0,0],"full"],
  [[1,.8,0],[.1,0,0],"none"],
  [lengths,[0,0,0],"full"],
]) {
  const result = math.directionCoverage(...zeroLengths,zeroTarget);
  assert.equal(result.status,expected);
  near(result.fraction,expected==="full"?1:0);
}
const zeroOffsetContact = math.directionCoverage(1,.8,0,[.2,0,0]);
assert.equal(zeroOffsetContact.status,"full");
assert.equal(zeroOffsetContact.constant,true);
assert.equal(zeroOffsetContact.constantContact,true);

// Zero offset is singular at a shell boundary: c=0 admits every direction,
// while every positive c admits asymptotically half the sphere at rho=a+b.
const smallOffset = 1e-14;
const boundaryLimit = math.directionCoverage(1,.8,smallOffset,[1.8,0,0]);
assert.equal(boundaryLimit.status,"partial");
assert.equal(boundaryLimit.referenceStatus,"partial");
assert.equal(boundaryLimit.numericalStatus,"full");
assert(boundaryLimit.rawCosineBounds[0]>0);
near(boundaryLimit.rawCosineBounds[0],smallOffset/(2*1.8),1e-16);
assert(boundaryLimit.fractionInterval[0]<.5&&boundaryLimit.fractionInterval[1]>.499999999999);
assert.equal(boundaryLimit.rawCosineUncertaintyBound,0);
const boundaryCircle = math.circleCoverage(1,.8,smallOffset,[1.8,0,0],0);
assert.equal(boundaryCircle.status,"partial");
assert.equal(boundaryCircle.referenceStatus,"partial");
assert.equal(boundaryCircle.numericalStatus,"partial");
assert(boundaryCircle.fractionInterval[0]<.5&&boundaryCircle.fractionInterval[1]>.499999999999);
for (const [scale,azimuth] of [[1,0],[1,Math.PI/4],[.001,Math.PI/4],[100,Math.PI/3]]) {
  const radius=1.8*scale,terminal=smallOffset*scale;
  const rounded=[radius*Math.cos(azimuth),radius*Math.sin(azimuth),0];
  const rotated=rounded.map((value,index)=>index===2?value:
    math.derived(value,value-4*Number.EPSILON*scale,value+4*Number.EPSILON*scale,
      "rounded z rotation"));
  const limit=math.directionCoverage(scale,.8*scale,terminal,rotated);
  assert.equal(limit.status,"unknown");
  assert(limit.fractionInterval[0]<=.5 && limit.fractionInterval[1]>=.5);
}
const interiorLimit = math.directionCoverage(1,.8,smallOffset,[1,0,0]);
assert.equal(interiorLimit.status,"full");
near(interiorLimit.fraction,1);
const subnormalLimit = math.directionCoverage(1,.8,math.binary64(Number.MIN_VALUE),[1.8,0,0]);
assert.equal(subnormalLimit.status,"partial");
assert.equal(subnormalLimit.referenceStatus,"partial");
assert.equal(subnormalLimit.numericalStatus,"full");
near(subnormalLimit.fraction,.5,Number.EPSILON);
assert(subnormalLimit.fractionInterval[0]<=.5&&subnormalLimit.fractionInterval[1]>=.5);
assert.doesNotThrow(()=>JSON.stringify(subnormalLimit));
assert(!JSON.stringify(subnormalLimit).includes("NaN"));
const nearOutside = math.directionCoverage(1,.8,1e-15,[1.8+8e-15,0,0]);
assert.equal(nearOutside.status,"none");
assert.equal(nearOutside.referenceStatus,"none");
assert.equal(nearOutside.numericalStatus,"full");
near(nearOutside.fraction,0);
assert.deepEqual(nearOutside.fractionInterval,[0,0]);
const nearOutsidePose = math.pose(1,.8,1e-15,[1.8+8e-15,0,0],[1,0,0]);
assert.equal(nearOutsidePose.valid,false);
assert.equal(nearOutsidePose.decision,"no");
const nearOutsideCircle = math.circleCoverage(1,.8,1e-15,[1.8+8e-15,0,0],0);
assert.equal(nearOutsideCircle.status,"none");
assert.equal(nearOutsideCircle.numericalStatus,"none");

// Rounded inputs retain uncertainty instead of acquiring the exact semantics
// of their printed nominal values.
const derivedBoundary=math.directionCoverage(1,.8,smallOffset,
  [math.derived(1.8,1.8-1e-15,1.8+1e-15,"rounded target rotation"),0,0]);
assert.equal(derivedBoundary.status,"unknown");
assert.deepEqual(derivedBoundary.fractionInterval,[0,1]);
const derivedPlane=math.circleCoverage(1,.5,.5,[2,0,0],
  math.derived(0,-1e-16,1e-16,"rounded plane angle"));
assert.equal(derivedPlane.status,"unknown");
assert.equal(derivedPlane.numericalStatus,"partial");
assert.deepEqual(derivedPlane.fractionInterval,[0,1]);

const bridgePath = path.resolve(__dirname,
  "../../../assets/parameter_space_bridge/planar_spatial_bridge.json");
const bridge = JSON.parse(fs.readFileSync(bridgePath,"utf8"));
const measured = bridge.transect_overlay.cases.filter(row => ["T2","T5"].includes(row.label));
assert.deepEqual(measured.map(row => row.label),["T2","T5"]);
for (const row of measured) {
  const result = math.directionCoverage(1,row.r,row.t,row.target_m);
  const section = math.circleCoverage(1,row.r,row.t,row.target_m,row.lambda_rad);
  assert.equal(result.status,row.analytical.sphere.toLowerCase());
  assert.equal(section.status,row.analytical.circle.toLowerCase());
  near(section.measure,row.analytical.arc_rad,2e-14);
  assert.equal(row.comparison.status,"agrees");
}

const poses = branches.map((pose,index) => ({
  id:"uru-opening-elbow-"+(index===0?"positive":"negative"),
  lengths,p:target,d:feasibleDirection,q:pose.jointAngles,W:pose.W,
}));
poses.push({id:"uru-opening-fallback",lengths,p:target,d:fallback.direction,
  q:fallback.pose.jointAngles,W:fallback.pose.W});
poses.push({id:"uru-opening-fallback-other-elbow",lengths,p:target,d:fallback.direction,
  q:fallbackOtherBranch.jointAngles,W:fallbackOtherBranch.W});

const record = {
  schema:"pointing_program_01_uru_methods_v1",
  reference_calculations:{
    opening:{lengths,target,requested_direction:requested,
      sphere:{cosine_interval_exact:["-1","7/9"],area_fraction_exact:"8/9",
        area_steradians_exact:"32*pi/9",area_fraction:8/9},
      planes:[
        {lambda_exact:"0",status:"partial",arc_exact:"2*pi-2*acos(7/9)"},
        {lambda_exact:"pi/2",status:"full",arc_exact:"2*pi"},
      ],
      requested_feasible:false,fallback_shell_contact:true,
    },
    outer_boundary_controls:measured.map(row => ({label:row.label,
      lengths:[1,row.r,row.t],target:row.target_m,lambda_rad:row.lambda_rad,
      sphere:row.analytical.sphere,circle:row.analytical.circle,
      circle_arc_rad:row.analytical.arc_rad})),
  },
  measured_returns:{
    source:path.relative(path.resolve(__dirname,"../../../.."),bridgePath),
    cases:measured.map(row => ({label:row.label,receipt_sha256:row.receipt_sha256,
      sample_count:row.sample_count,signed_a_winding:row.signed_a_winding,
      saved_h4_span_proxy_rad:row.saved_h4_span_proxy_rad,
      reported_comparison:row.comparison})),
    claim_boundary:"Stored returned rays are branch measurements, not global component certificates.",
  },
  new_numerical_estimates:{
    opening_evaluation:{sphere:{decision_status:sphere.status,
      reference_status:sphere.referenceStatus,numerical_status:sphere.numericalStatus,
      cosine_interval:sphere.cosineInterval,raw_cosine_bounds:sphere.rawCosineBounds,
      nominal_area_fraction:sphere.fraction,fraction_guard_interval:sphere.fractionInterval,
      raw_cosine_uncertainty_bound:sphere.rawCosineUncertaintyBound},
    planes:[{lambda_rad:0,status:along.status,arc_rad:along.measure,
      intervals_rad:along.intervals},{lambda_rad:Math.PI/2,status:across.status,
      arc_rad:across.measure,intervals_rad:across.intervals}],
    fallback_kind:fallback.kind,fallback_numerical_contact:fallback.pose.contact},
    boundary_conditioning:{small_positive_offset:{status:boundaryLimit.status,
      nominal_fraction:boundaryLimit.fraction,
      fraction_guard_interval:boundaryLimit.fractionInterval},
    near_outside:{status:nearOutside.status,nominal_fraction:nearOutside.fraction,
      fraction_guard_interval:nearOutside.fractionInterval}},
    physical_lifts:poses.map((row,index) => {
      const solution=[...branches,fallback.pose,fallbackOtherBranch][index];
      return {id:row.id,position_error:solution.positionError,
        direction_error:solution.pointingError};
    }),
    claim_boundary:"Residuals verify these finite witnesses only.",
  },
};

if (process.argv[2]) fs.writeFileSync(path.resolve(process.argv[2]),JSON.stringify(record,null,2)+"\n");
if (process.argv[3]) fs.writeFileSync(path.resolve(process.argv[3]),JSON.stringify(poses,null,2)+"\n");
console.log("URU methods regression passed: 8/9 sphere, both planes, contacts, branches, scale, zero limits, T2/T5.");
