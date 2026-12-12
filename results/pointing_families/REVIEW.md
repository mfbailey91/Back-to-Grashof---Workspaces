# Pointing Lab A–D implementation review

Task 7 is complete for the four nominated 5R controls. Families B, C, and D
open from the same [V2 lab](../../docs/paper/interactive/pointing_lab/index.html?lab=v2)
as Family A. Each new architecture has an independent direction rule, valid
physical poses, a fixed-position parent, and measured playback from admitted
frozen four-bar children. The [family guide](../../docs/paper/interactive/pointing_lab/FAMILIES.md)
describes the views and reproduction.

## Scientific and implementation status

| Gate | A · U–R–U | B · R–U–U | C · U–U–R | D · S–R–R |
| --- | --- | --- | --- | --- |
| Source and inverse checks | Existing chain and offline regressions pass | Validated 5R and offset shoulder construction | Validated 5R and parallel distal hinge construction | Validated 5R and spherical shoulder construction |
| Direction and ideal workspace | Existing shell plus exact radial atlas | Exact meridional extrema, including axis cases and contacts | Exact implicit direction/workspace relation, constructive root solver, certified map with UNKNOWN cells | Independent constructive shell proof, equal radial set to A |
| Full control | Existing A controls | $P=(.8,0,0)$, lengths $(.5,1,.2)$ | $P=(.05,0,0)$, lengths $(1,1,.5)$ | $P=(1.2,0,0)$, lengths $(1,1,.5)$ |
| Partial control | Existing A controls | $P=(1.4,0,0)$ misses $-x$ | Specified discriminating point and missing direction below | $P=(1.7,0,0)$ misses $-x$ |
| Frozen child playback | Existing UURU evidence | URUU, both full-control rays returned, partial-control rays open | UUUR, both full-control rays returned, partial-control rays open | USRR, both full-control rays returned, partial-control rays open |
| Whole leaf family | Existing recorded status | Exact set relation across all chart values and assemblies | Exact set relation across all chart values and assemblies | Exact set relation across all chart values and assemblies |
| Collective numerical reconstruction | Existing unresolved scope | Unmeasured across components and chart values | Unmeasured, with an observed section gap | Unmeasured across components and chart values |

At lengths $(1,1,.5)$, C excludes $d=(-112,15,0)/113$ at
$P=(1.99-56/113,7.5/113,0)$ with a strict positive lower bound greater than
$0.03045$ on the compatibility polynomial. Another heading has a verified
physical pose at P. The same P and d are feasible for D, and both A and D have
full pointing there. The certified C inner ball at these lengths extends
through radius 0.5. This strengthens the original radius 0.1 control. C's
meridional cell cover used 12,408 rational evaluations and zero IK or
continuation solves. Across its variable-size terminal cells, 174 are full,
2,710 are partial, 2,434 are unreachable, and 1,818 are unresolved. The
swept cover volume of the unresolved cells is $\pi\,(83949/16000)$ in the
cubed source length unit.

The mathematical map gives the all-assembly section image for each frozen
azimuth by exact lift, including poles and chart seams. Individual numerical
curves carry `LOCAL_ONLY` decomposition scope and explicit return or budget
dispositions. All 2,028 saved ray states passed the direct direction comparison.
C/partial had 124 of 339 feasible one-degree bins beyond 0.05 rad of either
measured ray. B/partial and D/partial had four and six proximity hits on
infeasible sampled bins near boundaries. None of their saved poses had an
infeasible direction. Full-control displayed β winding was −1, +1, and −1
for B, C, and D respectively. See the
[measured section comparison](leaves/section_comparisons.json) and
[exact relation and numerical scope](../../docs/theory/POINTING_FAMILIES_LEAVES.md).

## Verification and budget

- Family-specific Python tests cover independent space-frame POE, task
  Jacobian finite differences, constructive IK, singular and equality controls,
  normalized descriptors, exact cell checks, both closure lifts and saved rays.
  The 38 family tests passed in a focused suite of 65 total tests.
- Offline Chrome checked A before and after the changes. B–D passed the family
  switcher, deep links, position invariance on length edits, globe orbit, reach
  and full overlays, 3D workspace, proved and sampled layers, full and partial
  controls, correctly cleared trace selection, playback, and mobile overflow
  checks. Independent Python FK checked 19 browser poses including requested,
  alternate and frozen-child states. The maximum translation, unit direction,
  and individual link errors were $7.39\times10^{-12}$, $4.08\times10^{-16}$,
  and $2.22\times10^{-16}$.
- The full local suite produced 830 passes, one skip and one blocked filesystem
  write in the existing H13H fixture-materialization test. The write denial
  reproduced at the baseline. With the fixture's worktree write available, the
  exact failing test passed. Two baseline numerical-library warnings were logged.
  Ruff, strict mypy, local Markdown links and the existing A math checks passed.
  The supplied main tree was already green on CI. No hosted run was started for
  this isolated branch.
- The separate [PL-ABCD ledger](leaves/ledger.json) records six jobs with twelve
  bidirectional rays, with no repeated solves. The caps were 192 steps per
  ray, 90 seconds per job, and 512 MiB RSS. The original B/full supervisor
  lost its RSS probe after the worker produced the result. The verified
  artifact was retained with RSS unavailable. The five recorded supervisor
  runtimes sum to 12.224 s and B/full launch to artifact was 2.086 s. The
  five measured peak RSS values were at or below 107,376 KiB. Per-job CPU
  times were unavailable. C's exact map took 0.23 s wall and 0.21 s CPU user
  time on the recorded generator run.
- The review independently rechecked all 521 saved PA artifacts against
  their prior SHA-256 manifest. The main, original V2, and primary research
  checkouts retain their prior source and status. Existing L5
  `parent_incomplete`, L6 `scaffold_only`, H13 dispositions, A research
  evidence, and the PA ledger remain in their historical scope.

## Provenance

The clean baseline was the actual V2 worktree at
`43d6745222d071cf6e8d62872cba226ca3c063d9` with the same tree as main
`5c0541249fabaf3c2ca65d7a4e6068f615d5a29b`. See the
[baseline record](baseline.json), [phase status](PLAN_STATUS.md), and
[machine-readable review](review.json). The measured ledger records the
source file hashes from its run. A later strict-typing annotation adds a
type cast at the checked source array index without changing the computed
pose. The checked-in geometry, trace and ledger bytes were retained.
Family E, the extra virtual dimension, roll, general 6R, and neighbor
prediction remain deferred.
