"use strict";
const fs = require("node:fs");
const path = require("node:path");
const [lab, casesPath] = process.argv.slice(2);
const cases = JSON.parse(fs.readFileSync(casesPath, "utf8"));
const R = require(path.resolve(lab, "uru_request.js"));
const E = require(path.resolve(lab, "uru_evidence.js"));
const P = require(path.resolve(lab, "uru_position.js"));
const I = require(path.resolve(lab, "uru_inverse.js"));
const PM = require(path.resolve(lab, "pointing_math.js"));
const [X, Y, Z] = [[1,0,0], [0,1,0], [0,0,1]];
const reg = cases.regressions;
const deg = 180/Math.PI;
const radians = Math.PI/180;
const hypot = (a,b) => Math.hypot(...a.map((v,i)=>v-b[i]));
function checkPose(lengths, limits, target, q) {
  if (!q?.every(Number.isFinite) || q.length !== 5) return null;
  const fk = I.forward(lengths,q);
  const independent = P.independentPosition(lengths,q);
  const independentError = hypot(target,independent);
  const productionError = hypot(target,fk.points.at(-1));
  const angles = q.map(value=>value*deg);
  const margins = q.map((value,i)=>limits[i]
    ? Math.min(value-limits[i][0]*radians,limits[i][1]*radians-value)*deg : null);
  const scale = lengths.reduce((sum,length)=>sum+length,0);
  if (margins.some(value=>value!==null && value<0) ||
      Math.max(independentError,productionError)>2e-10*scale) return null;
  return {angles_deg:angles, margins_deg:margins, independent_error:independentError,
    production_error:productionError, tip:fk.points.at(-1), direction:fk.direction};
}
function point(id,label,arm,target,limits=cases.five,extra={}) {
  const lengths = cases.arms[arm];
  const base = R.create({geometry_id:arm, lengths, target, limits, direction:extra.direction||Z,
    profile:limits===cases.five?"five":"custom", target_provenance:"derived-fixture",
    direction_provenance:"authored-cardinal", evidence_id:id, resolution:32, ...extra});
  const position = P.decide(lengths,target,limits,R.solverOptions(base));
  let pose = checkPose(lengths,limits,target,position.q);
  if (!pose && id==="10-pocket") {
    pose=checkPose(lengths,limits,target,reg["10-pocket"].q.map(value=>value*radians));
  }
  const selected = pose&&!extra.direction? R.create({...base,direction:pose.direction,
    direction_provenance:"derived-fk"}) : base;
  const session = R.evidenceSession(E);
  const evidence = session.assess(selected);
  const request = session.linked(selected,evidence);
  const chosen = evidence.requested_direction;
  const replay = chosen.status === "YES" ? checkPose(lengths,limits,target,chosen.q) : null;
  const ideal = PM.workspaceIntervals(...lengths);
  const idealHeading = I.solve(lengths,target,selected.direction,[null,null,null,null,null]);
  const reference = evidence.position.decision;
  return {id,label,request,request_digest:evidence.request_digest||null,
    decision:{position:reference==="YES"&&!pose&&!replay?"UNKNOWN":reference,
      heading:chosen.status,classification:evidence.classification, full_layer:evidence.full_layer,
      reason:evidence.rawPosition?.reason||position.reason,proof_status:evidence.rawPosition?.proof_status||position.proof_status},
    ideal:idealHeading.status === "YES" ? "YES" : "UNKNOWN",pose:replay||pose,
    selected_pose:replay,missing_heading:evidence.missing_heading_evidence||request.missing_heading||evidence.coverage?.missing_direction||null,
    reference_bands:{reach:ideal.reachable,full:ideal.full}};
}
function cut(id,arm,kind,title,description,plane,rows,extra={}) {
  const [first] = rows;
  return {id,arm,kind,title,description,plane,points:rows,limits:first.request.limits,
    lengths:first.request.lengths,reference_bands:first.reference_bands,...extra};
}
const gap=reg["09-gap"], pocket=reg["10-pocket"], ray=reg["W-reentry"];
const az=ray.azDeg*radians;
function pitchBands(stop){
  const rule=E.theorem(cases.arms.W,[null,null,null,null,stop]);
  if(rule?.restoreIdeal){
    const bands=PM.workspaceIntervals(...cases.arms.W);
    return {full:bands.full,reach:bands.reachable,id:rule.id};
  }
  if(!rule?.full)return null;
  return {full:rule.full,reach:rule.reach?[[rule.reach.lower,rule.reach.upper]]:[],
    id:rule.id,endpoint_open:rule.endpointOpen};
}
const cuts=[cut("09-gap","09","candidate","Arm 09 · vertical gap",
  "The cut holds base x and y fixed. The reference checks both endpoints and the intervening exclusion independently.",
  {origin:[gap.points[0][0],0,0],u:Y,v:Z,axes:["y","z"],cursorLine:gap.points},
  gap.points.map((p,i)=>point(`09-${i}`,["Lower endpoint","Intervening gap","Upper endpoint"][i],"09",p))),
cut("10-pocket","10","candidate","Arm 10 · fixed-height pocket",
  "The horizontal section crosses the isolated target at the archived full-precision height.",
  {origin:[0,0,pocket.p[2]],u:X,v:Y,axes:["x","y"]},[point("10-pocket","Pocket","10",pocket.p)]),
cut("W-reentry","W","candidate","W · reentry ray",
  "The ray has base azimuth 110° and elevation 65°. Four reference crossing brackets are retained individually.",
  {origin:[0,0,0],u:[Math.cos(az),Math.sin(az),0],v:Z,axes:["horizontal along 110°","z"],
    cursorLine:[[0,0,0],ray.unit.map(t=>t*2.25)]},ray.radii.map((r,i)=>point(`W-ray-${i}`,`ρ = ${r}`,"W",ray.unit.map(t=>t*r))),
  {brackets:ray.brackets}),
cut("W-59","W","pointing","W · ±59° heading diagnostic",
  "The two requests share one position. Finite all-pass samples cannot establish full pointing.",
  {origin:[0,0,0],u:X,v:Z,axes:["x","z"]},[point("W-59-plus","Legal +Z","W",[1.74,0,0],[null,null,null,null,[-59,59]],
    {direction:Z,coverage_mode:"heading-only"}),point("W-59-missing","Forbidden meridian","W",[1.74,0,0],
      [null,null,null,null,[-59,59]],{direction:[.25/1.74,0,Math.sqrt(1-(.25/1.74)**2)],
        direction_provenance:"derived-control",coverage_mode:"heading-only"})]),
...[["W60",[-60,60]], ["W-widened",[-60,60.1]], ["W-asymmetric",[-60,59]],
  ["W-half",[0,60]], ["W-lifted-half",[300,360]], ["W-canonical",[0,90]],
  ["W-thin",[-49.66,49.66]]].map(([id,stop])=>cut(id,"W","pointing",`W · [${stop.join(", ")}]°`,
    "The limited FULL overlay uses the analytical pitch result. Export status is checked separately in the editor.",
    {origin:[0,0,0],u:X,v:Z,axes:["x","z"]},[point(id,"Selected pitch point","W",[id==="W-thin"?1.54472:1.5,0,0],
      [null,null,null,null,stop],{direction:Z})],
    {analytical_bands:pitchBands(stop)})),
cut("W-contact","W","pointing","W · exact and computed contacts",
  "The authored and computed one-ULP coordinates have distinct source semantics. The exact quarter retains its rational construction.",
  {origin:[0,0,0],u:X,v:Z,axes:["x","z"]},[
    point("contact-exact","Exact ¼","W",[.25,0,0],reg["W-contact"].stops_deg,{direction:Z,target_provenance:"constructed-exact",
      target_construction:{kind:"rational-xyz",numerators:[1,0,0],denominator:4}}),
    point("contact-authored","Authored one-ULP inside","W",reg["W-contact"].p,reg["W-contact"].stops_deg,
      {direction:Z,target_provenance:"authored-decimal"}),
    point("contact-computed","Computed one-ULP inside","W",reg["W-contact"].p,reg["W-contact"].stops_deg,
      {direction:Z,target_provenance:"derived-section"})],{contacts:[.25]})];
console.log(JSON.stringify({cuts,frame:"base_xyz",units:"common_length_and_degrees",
  source_version:E.version,solver_version:R.SOLVER_VERSION}));
