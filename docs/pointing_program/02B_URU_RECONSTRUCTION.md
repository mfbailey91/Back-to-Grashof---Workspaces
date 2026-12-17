# 02B · URU joint-limited workspace reconstruction

Work 02B keeps the ideal URU atlas unchanged and reconstructs the limited
position and full-pointing layers as separate questions. Position reach uses a
direct wrist-pair reduction and never depends on the number of sampled tool
directions. The shipped five-stop profile has an exact missing-direction proof
for an empty **full-pointing** workspace; that proof does not make its reachable
workspace empty.

The locked-wrist control has the exact shell \([0.25,2.25]\) and volume
\(47.647488579445195\). Accepted position witnesses pass both the production
source FK and an independent product-of-exponentials calculation. Continuous
wrist boxes without a witness remain `UNKNOWN`. Measured physical motion is
`NOT_RUN` and stays separate from analytical references, constructive witnesses
and new numerical mesh estimates.

## Corrective review outcome

The [corrective deliverable](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final/manifest.json)
supersedes the earlier V2 package as the implementation reference. The
[V2 package](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_v2_lab_release/manifest.json)
remains unchanged as historical review evidence.

The checksummed `2026-12-16_work02b_review_corrections` candidate is preserved
too. Direct visual inspection found that its custom locked-$q_5$ view described
the correct empty full-pointing layer with the wrong five-stop label. The final
release instead names the profile-scoped locked-pitch meridian proof and its
offline browser test rejects that scope conflation.

On the review's 158,385 previously unresolved, screened-in grid nodes, the
corrected production solver returns 22,349 constructive `YES` decisions and
135,938 distance-bound `NO` decisions. It conservatively retains the remaining
98 guarded wrist-refinement nodes as `UNKNOWN`. These are comparisons at the
reviewed nodes, not whole-cell decisions or volume fractions. The review's
floating-point refinement classified those 98 samples, but production does not
promote that result without outward-rounded bounds over every remaining wrist
box.

The correction also selects the legal signed yaw sheet, evaluates literal
five-joint locks before analytical reconstruction, retains tangent endpoints,
handles a terminal link longer than the proximal links, and preserves authored
decimal provenance through Lab, atlas and saved-query routes. Nested physical
domains inherit the reviewed five-stop full-pointing exclusion. Live requests
use the `uru-02b-direct-position-v2` solver identity; preserved V1 requests and
artifacts remain historical rather than silently acquiring V2 evidence.

The corrective exporter writes 59 meshes while keeping analytical references,
constructive evidence and new numerical estimates separate. At angular
resolution 128, the thin full layer has zero physical-predicate vertex or
centroid violations and a 0.807186% volume error. Its independent
radial-heading reach lower bound is 0.187007812253 exactly and
0.186974957527 after tessellation, a 0.01757% tessellation error. These controls
repair the earlier thin-shell geometry; they do not certify the joint-limited
mesh globally.

Quantitative use of every limited mesh remains `BLOCKED`. The smallest mesh
residue is arm 02: four `UNKNOWN` nodes, a 0.0068127862 confirmed/possible
volume gap, two centroids outside the declared reach-error budget and 62 of 512
diagnostic centroids classified direct `NO`. Resumption requires
outward-rounded resolution of the four wrist boxes and a shifted/refined
whole-cell reconstruction whose all-vertex and all-centroid audits remove those
violations. A sampled node ledger, triangle audit or local trace is not a global
reach, volume or topology certificate.

## Release build

The deterministic builder refuses an existing destination. This is the exact
runtime and source invocation used on the reviewed machine; the completed
release also contains a two-build, checksum-verifying command file with fresh
reproduction destinations:

```sh
PA_POINTING_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
NODE_PATH="/Users/mikebailey/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules" \
PYTHONPATH=src MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1 \
"/Users/mikebailey/Documents/Back to Grashof - Workspaces/.venv/bin/python" -B \
  scripts/run_pointing_work02b.py \
  "/private/tmp/URU 02B corrective final reproducibility rehearsal 2026-12-17" \
  --kit "/Users/mikebailey/Documents/Back to Grashof - Workspaces/outputs/Cursor_Work_02B" \
  --review-kit "/private/tmp/URU_02B_Review_Kit.EdjBMI/URU_02B_Review" \
  --baseline-json "/Users/mikebailey/Documents/Back-to-Grashof-URU-02B/results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_v2_lab_release/baseline/old-behavior.json"
```

Build once outside the worktree in a path containing spaces, then build the final fresh release with
`--compare-deterministic "/private/tmp/URU 02B corrective final reproducibility rehearsal 2026-12-17"`
at `results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final`.
Timing and the current build's own output path live only in `run-metadata.json`;
the fixed future reproduction paths are deliberately recorded in the command
file. `DETERMINISTIC_SHA256SUMS` covers the portable numerical,
structural and semantic-browser payload. Chrome PNG bytes and their run-specific
hash record remain preserved by the full `SHA256SUMS` ledger, while the
deterministic ledger uses `browser-semantic-record.json`; this prevents a few
antialiasing pixels from being mistaken for a physical or numerical change. The
package contains all eleven geometries, OBJ integrity evidence, the verified
review kit, a single-file explorer and a deterministic full offline Lab ZIP.
Use its manifest for final test, browser-capture and checksum totals rather than
copying run-dependent counts into this chapter.

The primary review entry uses the V2 laboratory shell: the articulated robot,
arm/query sliders, animation controls and shared camera remain in place, while
the recovered-workspace panel shows paired Ideal and Joint-limited meshes. Both
panes use translucent surfaces so the arm and nested workspace layers remain
legible. The standalone joint-limit editor is preserved alongside it for the
detailed limits, atlas and query-evidence workflow.

## Evidence boundary

The exact five-stop exclusion, locked shell and named boundary decisions may be
promoted within their stated hypotheses. Mesh convergence, a finite direction
set and local witnesses are not a general five-joint certificate. The builder
runs the real standalone and integrated pages in offline Chrome; the manifest
records the resulting captures and checks. That browser gate is independent of
the still-blocked historical 01A–05 replay. No local trace, sampled grid or
reconstructed surface is promoted to a global certificate.

An earlier overlapping test/export attempt produced a concurrency artifact.
That observation remains part of the verification narrative, but the release
gates use isolated commands and do not reinterpret the artifact as a scientific
or implementation failure.
