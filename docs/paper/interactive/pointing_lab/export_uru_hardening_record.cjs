/* Deterministic Work 01A v2 evidence export. No worker or research solve runs. */
"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const childProcess = require("node:child_process");
const math = require("./pointing_math.js");

const TAU = 2 * Math.PI;
const repoRoot = path.resolve(__dirname, "../../../..");
const bridgePath = path.join(
  repoRoot,
  "docs/assets/parameter_space_bridge/planar_spatial_bridge.json",
);

function sortedJson(value) {
  if (Array.isArray(value)) return value.map(sortedJson);
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(
      Object.keys(value).sort().map(key => [key, sortedJson(value[key])]),
    );
  }
  return value;
}

function canonicalDigest(value) {
  return crypto
    .createHash("sha256")
    .update(JSON.stringify(sortedJson(value)), "utf8")
    .digest("hex");
}

function bytesDigest(value) {
  return crypto.createHash("sha256").update(value).digest("hex");
}

function fileDigest(filePath) {
  return bytesDigest(fs.readFileSync(filePath));
}

function writeJson(filePath, value) {
  const contents = JSON.stringify(value, null, 2) + "\n";
  fs.writeFileSync(filePath, contents);
  return bytesDigest(contents);
}

function relativeOutput(outputDirectory, filePath) {
  const relative = path.relative(outputDirectory, filePath);
  assert(relative && !relative.startsWith(".."), "Artifacts must stay below the record directory");
  return relative.split(path.sep).join("/");
}

function intervals(values) {
  return values.map(([start, end]) => ({
    start_rad: start,
    end_rad: end,
    start_inclusive: true,
    end_inclusive: true,
  }));
}

function profile(id, linkLengths, target, geometryDigest) {
  const payload = {
    geometry_digest: geometryDigest,
    link_lengths: linkLengths,
    target,
  };
  return {
    id,
    ...payload,
    digest: canonicalDigest(payload),
  };
}

function section(id, profileRecord, planeId, lambdaRad) {
  const payload = {
    profile_digest: profileRecord.digest,
    plane_id: planeId,
    lambda_rad: lambdaRad,
  };
  return {
    id,
    profile_id: profileRecord.id,
    ...payload,
    digest: canonicalDigest(payload),
  };
}

function experiment(id, profileRecord, sectionRecord, requestedDirection) {
  return {
    id,
    profile_id: profileRecord.id,
    profile_digest: profileRecord.digest,
    section_id: sectionRecord.id,
    section_digest: sectionRecord.digest,
    plane_id: sectionRecord.plane_id,
    target: profileRecord.target,
    requested_direction: requestedDirection,
  };
}

function partialDecision(id, queryKind, queryId, bounds, witness, inequality, setIntervals) {
  const decision = {
    id,
    query_kind: queryKind,
    query_id: queryId,
    status: "PARTIAL",
    fraction_bounds: bounds,
    support: {
      kind: "inclusion_and_exclusion",
      inclusion: witness,
      exclusion: {
        query_kind: queryKind,
        query_id: queryId,
        inequality,
      },
    },
  };
  if (queryKind === "section") decision.intervals = setIntervals;
  return decision;
}

function fullDecision(id, queryKind, queryId, inequality, setIntervals) {
  const decision = {
    id,
    query_kind: queryKind,
    query_id: queryId,
    status: "FULL",
    fraction_bounds: [1, 1],
    support: {
      kind: "containment",
      query_kind: queryKind,
      query_id: queryId,
      inequality,
    },
  };
  if (queryKind === "section") decision.intervals = setIntervals;
  return decision;
}

function yesDecision(id, queryId, witness) {
  return {
    id,
    query_kind: "direction",
    query_id: queryId,
    status: "YES",
    fraction_bounds: [1, 1],
    support: {kind: "constructive_lift", witness},
  };
}

function noDecision(id, queryId, inequality) {
  return {
    id,
    query_kind: "direction",
    query_id: queryId,
    status: "NO",
    fraction_bounds: [0, 0],
    support: {
      kind: "global_exclusion",
      exclusion: {
        query_kind: "direction",
        query_id: queryId,
        inequality,
      },
    },
  };
}

function main() {
  const recordPath = path.resolve(process.argv[2] || "");
  const posePath = path.resolve(process.argv[3] || "");
  const measuredPath = path.resolve(process.argv[4] || "");
  if (!process.argv[2] || !process.argv[3] || !process.argv[4]) {
    throw new Error(
      "usage: node export_uru_hardening_record.cjs RECORD_JSON POSE_JSON MEASURED_JSON",
    );
  }
  const outputDirectory = path.dirname(recordPath);
  assert.equal(path.dirname(posePath), outputDirectory, "Pose artifact must accompany the record");
  assert.equal(
    path.dirname(measuredPath),
    outputDirectory,
    "Measured-source artifact must accompany the record",
  );

  const bridgeRaw = fs.readFileSync(bridgePath);
  const bridge = JSON.parse(bridgeRaw);
  const measuredRows = bridge.transect_overlay.cases.filter(row =>
    ["T2", "T5"].includes(row.label),
  );
  assert.deepEqual(measuredRows.map(row => row.label), ["T2", "T5"]);

  const physicalModel = {
    family: "A",
    architecture: "URU",
    centers: [
      {id: "shoulder", role: "universal center"},
      {id: "elbow", role: "revolute center"},
      {id: "wrist", role: "universal center"},
      {id: "tool", role: "tool point"},
    ],
    axes: [
      {id: "q1", center_role: "shoulder", axis_home: [0, 0, 1]},
      {id: "q2", center_role: "shoulder", axis_home: [0, 1, 0]},
      {id: "q3", center_role: "elbow", axis_home: [0, 1, 0]},
      {id: "q4", center_role: "wrist", axis_home: [0, 0, 1]},
      {id: "q5", center_role: "wrist", axis_home: [0, 1, 0]},
    ],
    frame: {
      id: "world",
      handedness: "right",
      basis: [[1, 0, 0], [0, 1, 0], [0, 0, 1]],
    },
    units: {length: "common", angle: "rad"},
    ordered_links: [
      {id: "a", from_center: "shoulder", to_center: "elbow"},
      {id: "b", from_center: "elbow", to_center: "wrist"},
      {id: "c", from_center: "wrist", to_center: "tool"},
    ],
    ideal_joint_domain: {kind: "unlimited_revolute", period_rad: TAU},
    collision_assumptions: "Rigid links; collisions are not modeled.",
  };
  const geometryDigest = canonicalDigest(physicalModel);

  const c1 = profile("c1-profile", [1, 0.25, 1], [0, 0.75, 0], geometryDigest);
  const opening = profile("opening-profile", [1, 0.8, 0.3], [0.3, 0, 0], geometryDigest);
  const t2row = measuredRows[0];
  const t5row = measuredRows[1];
  const t2 = profile("t2-profile", [1, t2row.r, t2row.t], t2row.target_m, geometryDigest);
  const t5 = profile("t5-profile", [1, t5row.r, t5row.t], t5row.target_m, geometryDigest);
  const profiles = [c1, opening, t2, t5];

  const c1Section = section("c1-section-0", c1, "lambda-0", 0);
  const openingSection0 = section("opening-section-0", opening, "lambda-0", 0);
  const openingSection90 = section(
    "opening-section-pi-over-2",
    opening,
    "lambda-pi-over-2",
    Math.PI / 2,
  );
  const t2Section = section("t2-saved-section", t2, "lambda-saved-t2", t2row.lambda_rad);
  const t5Section = section("t5-saved-section", t5, "lambda-saved-t5", t5row.lambda_rad);
  const sections = [c1Section, openingSection0, openingSection90, t2Section, t5Section];

  const c1Request = experiment("c1-request-plus-x", c1, c1Section, [1, 0, 0]);
  const openingRequestX = experiment(
    "opening-request-plus-x",
    opening,
    openingSection0,
    [1, 0, 0],
  );
  const openingRequestY = experiment(
    "opening-request-plus-y",
    opening,
    openingSection90,
    [0, 1, 0],
  );
  const experiments = [c1Request, openingRequestX, openingRequestY];

  const profileById = new Map(profiles.map(item => [item.id, item]));
  const poseRecords = [];
  function artifactWitness(id, queryKind, queryId, profileId, direction) {
    const profileRecord = profileById.get(profileId);
    assert(profileRecord, `Unknown profile ${profileId}`);
    const pose = math.pose(
      ...profileRecord.link_lengths,
      profileRecord.target,
      direction,
    );
    assert.equal(pose.decision, "yes", `${id} must be an affirmative direction`);
    assert.equal(pose.valid, true, `${id} must have a verified physical lift`);
    const pointer = `/poses/${poseRecords.length}`;
    poseRecords.push({
      id,
      profile_id: profileId,
      lengths: profileRecord.link_lengths,
      p: profileRecord.target,
      d: direction,
      q: pose.jointAngles,
      W: pose.W,
      q_rad: pose.jointAngles,
      position: pose.P,
      direction: pose.d,
      position_error: pose.positionError,
      direction_error: pose.pointingError,
    });
    return {
      id,
      query_kind: queryKind,
      query_id: queryId,
      artifact_ref: {artifact_id: "poses", pointer},
    };
  }

  const witnesses = {
    c1Sphere: artifactWitness(
      "c1-sphere-inclusion",
      "sphere",
      c1.id,
      c1.id,
      [1, 0, 0],
    ),
    openingSphere: artifactWitness(
      "opening-sphere-inclusion",
      "sphere",
      opening.id,
      opening.id,
      [0, 1, 0],
    ),
    t2Sphere: artifactWitness(
      "t2-sphere-inclusion",
      "sphere",
      t2.id,
      t2.id,
      [0, 0, 1],
    ),
    t5Sphere: artifactWitness(
      "t5-sphere-inclusion",
      "sphere",
      t5.id,
      t5.id,
      [0, 0, 1],
    ),
    openingSection: artifactWitness(
      "opening-section-inclusion",
      "section",
      openingSection0.id,
      opening.id,
      [0, 0, 1],
    ),
    c1Direction: artifactWitness(
      "c1-direction-plus-x",
      "direction",
      c1Request.id,
      c1.id,
      [1, 0, 0],
    ),
    openingDirection: artifactWitness(
      "opening-direction-plus-y",
      "direction",
      openingRequestY.id,
      opening.id,
      [0, 1, 0],
    ),
  };

  const results = {
    c1Sphere: math.directionCoverage(...c1.link_lengths, c1.target),
    c1Section: math.circleCoverage(...c1.link_lengths, c1.target, 0),
    openingSphere: math.directionCoverage(...opening.link_lengths, opening.target),
    openingSection0: math.circleCoverage(...opening.link_lengths, opening.target, 0),
    openingSection90: math.circleCoverage(
      ...opening.link_lengths,
      opening.target,
      Math.PI / 2,
    ),
    t2Sphere: math.directionCoverage(...t2.link_lengths, t2.target),
    t2Section: math.circleCoverage(...t2.link_lengths, t2.target, t2row.lambda_rad),
    t5Sphere: math.directionCoverage(...t5.link_lengths, t5.target),
    t5Section: math.circleCoverage(...t5.link_lengths, t5.target, t5row.lambda_rad),
  };
  assert.equal(results.c1Sphere.status, "partial");
  assert.equal(results.c1Sphere.fraction, 1 / 3);
  assert.equal(results.c1Section.status, "full");
  assert.equal(results.openingSphere.status, "partial");
  assert.equal(results.openingSphere.fraction, 8 / 9);
  assert.equal(results.openingSection0.status, "partial");
  assert.equal(results.openingSection90.status, "full");
  assert.equal(results.t2Sphere.status, "partial");
  assert.equal(results.t2Section.status, "full");
  assert.equal(results.t5Sphere.status, "partial");
  assert.equal(results.t5Section.status, "full");
  assert.equal(
    math.shell(...opening.link_lengths, opening.target, [1, 0, 0]).decision,
    "no",
  );

  function decisions(prefix, numerical) {
    const c1SphereBounds = numerical ? results.c1Sphere.fractionInterval : [1 / 3, 1 / 3];
    const openingSphereBounds = numerical
      ? results.openingSphere.fractionInterval
      : [8 / 9, 8 / 9];
    const t2SphereBounds = numerical ? results.t2Sphere.fractionInterval : [0, 1];
    const t5SphereBounds = numerical ? results.t5Sphere.fractionInterval : [0, 1];
    const openingArcFraction = results.openingSection0.measure / TAU;
    return [
      partialDecision(
        `${prefix}-c1-sphere`,
        "sphere",
        c1.id,
        c1SphereBounds,
        witnesses.c1Sphere,
        "The exact closed condition is 0 <= d_y <= 2/3; +x is included and -y excluded.",
      ),
      partialDecision(
        `${prefix}-opening-sphere`,
        "sphere",
        opening.id,
        openingSphereBounds,
        witnesses.openingSphere,
        "The exact closed condition is d_x <= 7/9; +y is included and +x excluded.",
      ),
      partialDecision(
        `${prefix}-t2-sphere`,
        "sphere",
        t2.id,
        t2SphereBounds,
        witnesses.t2Sphere,
        "The tracked outer-shell sphere margin changes sign; the saved section witness is included.",
      ),
      partialDecision(
        `${prefix}-t5-sphere`,
        "sphere",
        t5.id,
        t5SphereBounds,
        witnesses.t5Sphere,
        "The tracked outer-shell sphere margin changes sign; the saved section witness is included.",
      ),
      fullDecision(
        `${prefix}-c1-section`,
        "section",
        c1Section.id,
        "Every selected phase has wrist radius exactly a+b=1.25.",
        intervals(results.c1Section.intervals),
      ),
      partialDecision(
        `${prefix}-opening-section-0`,
        "section",
        openingSection0.id,
        [openingArcFraction, openingArcFraction],
        witnesses.openingSection,
        "The exact selected set is sin(beta) <= 7/9; +z is included and +x excluded.",
        intervals(results.openingSection0.intervals),
      ),
      fullDecision(
        `${prefix}-opening-section-90`,
        "section",
        openingSection90.id,
        "The selected plane has d_x=0 throughout and lies inside the wrist shell.",
        intervals(results.openingSection90.intervals),
      ),
      fullDecision(
        `${prefix}-t2-section`,
        "section",
        t2Section.id,
        "The tracked analytical section margins contain the full attainable scalar interval.",
        intervals(results.t2Section.intervals),
      ),
      fullDecision(
        `${prefix}-t5-section`,
        "section",
        t5Section.id,
        "The tracked analytical section margins contain the full attainable scalar interval.",
        intervals(results.t5Section.intervals),
      ),
      yesDecision(`${prefix}-c1-direction-plus-x`, c1Request.id, witnesses.c1Direction),
      noDecision(
        `${prefix}-opening-direction-plus-x`,
        openingRequestX.id,
        "For +x the wrist lies inside the exact inner shell radius.",
      ),
      yesDecision(
        `${prefix}-opening-direction-plus-y`,
        openingRequestY.id,
        witnesses.openingDirection,
      ),
    ];
  }

  const poseArtifact = {
    schema: "pointing_pose_set_v1",
    model: "Family A URU",
    poses: poseRecords,
  };
  const poseHash = writeJson(posePath, poseArtifact);
  const measuredSource = {
    schema: "pointing_measured_returns_v1",
    source: path.relative(repoRoot, bridgePath).split(path.sep).join("/"),
    source_sha256: bytesDigest(bridgeRaw),
    cases: measuredRows,
    claim_boundary: "Saved returned rays are branch measurements, not global certificates.",
  };
  const measuredHash = writeJson(measuredPath, measuredSource);

  const producerCommit = childProcess
    .execFileSync("git", ["rev-parse", "HEAD"], {cwd: repoRoot, encoding: "utf8"})
    .trim();
  const exporterPath = path.resolve(__filename);
  const record = {
    schema: "pointing_program_01a_uru_hardening_v2",
    metadata: {
      physical_model: physicalModel,
      geometry_digest: geometryDigest,
      profiles,
      sections,
      experiments,
      question: "Which ideal URU directions and selected phases are feasible?",
      scope:
        "Unrestricted Family A shell decisions, preserved T2/T5 rays, and finite physical lifts.",
      provenance: {
        producer_commit: producerCommit,
        producer_files: [
          {
            path: path.relative(repoRoot, exporterPath).split(path.sep).join("/"),
            sha256: fileDigest(exporterPath),
          },
          {
            path: "docs/paper/interactive/pointing_lab/pointing_math.js",
            sha256: fileDigest(path.join(__dirname, "pointing_math.js")),
          },
          {
            path: path.relative(repoRoot, bridgePath).split(path.sep).join("/"),
            sha256: bytesDigest(bridgeRaw),
          },
        ],
      },
    },
    reference_calculations: {
      category: "reference_calculations",
      decisions: decisions("reference", false),
      derivation:
        "Closed shell inequalities with exact C1 and opening fractions; T2/T5 statuses use their tracked analytical margins.",
    },
    measured_returns: {
      category: "measured_returns",
      source: {
        path: relativeOutput(outputDirectory, measuredPath),
        sha256: measuredHash,
      },
      receipts: measuredRows.map(row => ({
        id: `receipt-${row.label.toLowerCase()}`,
        sha256: row.receipt_sha256,
      })),
      rays: measuredRows.map((row, index) => ({
        id: `ray-${row.label.toLowerCase()}-positive-h4`,
        section_id: index === 0 ? t2Section.id : t5Section.id,
        receipt_id: `receipt-${row.label.toLowerCase()}`,
        receipt_sha256: row.receipt_sha256,
        sample_count: row.sample_count,
        scope: "One saved positive returned h/4 ray; no component-coverage inference.",
      })),
      measured_scope: "The original T2/T5 saved positive h/4 returned rays only.",
      claim_boundary: "A sampled trace or returned ray is not a global certificate.",
    },
    new_numerical_estimates: {
      category: "new_numerical_estimates",
      decisions: decisions("numerical", true),
      artifacts: [
        {
          id: "poses",
          path: relativeOutput(outputDirectory, posePath),
          sha256: poseHash,
          schema: poseArtifact.schema,
        },
      ],
      claim_boundary: "Floating-point fractions and FK residuals verify only these finite queries.",
    },
  };
  writeJson(recordPath, record);
  console.log(
    `Wrote Work 01A v2 record: ${profiles.length} profiles, ${poseRecords.length} poses, ${measuredRows.length} measured rays.`,
  );
}

main();
