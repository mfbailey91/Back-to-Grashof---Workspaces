# From URU to orientation capability

**Characterization of Manipulator Workspaces · Research program · 15 December 2026**

The strongest current result is an exact answer to a pointwise question. At a fixed tool point, which directions can the physical arm produce if it may use any assembly? In URU, taking the tool offset back along each requested direction produces a sphere of required wrist centers. The entire proof rests on knowing the actual wrist region and showing the last two axes can supply every residual direction. The most persuasive next step is to show exactly where that reasoning survives a change in the mechanism.

**Review the implementation.** Open the [offline 01A–05 results index](../../results/pointing_program/index.html) for gate status, primary release files, representative Lab captures, verification totals and the exact evidence needed to resume each held case. The [Work 02C authoritative release](../../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json) is the current limited-URU reference; the [01A–05 corrective bundle](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/manifest.json) remains current for those earlier packages. Pre-review, 02B and the earlier 02C packaging candidates are preserved as historical evidence.

**Work 02D development review.** Compare the cylindrical and Cartesian experiments at shared physical targets and open the articulated Lab from the selected point. Both candidates remain local previews. [Review the cutaways and downloads](../../results/pointing_program/02d_uru/2026-12-17_work02d_review/index.html) · [Methods and gate disposition](02D_URU.md).

**Work 02D.1 review.** Compare the frozen search with the new B1 strips at
the same arm 10 coordinates, and inspect W's independently verified missing
heading. [Offline comparison](../../results/pointing_program/02d1_uru/2026-12-17_work02d1_review/index.html)
· [Methods and gate disposition](02D1_URU.md).

**Work 02D.2 review.** Download and reopen the B2 cut windows for arm 09,
arm 10 and W. The local cuts pass their preserved probes. Whole-domain
selection remains held. [Open the offline Atlas and Lab](../../results/pointing_program/02d2_uru/2026-12-17_work02d2_review/index.html)
· [Methods and gate disposition](02D2_URU.md).

**Start in the lab.** At lengths 1, 0.8, 0.3 and target (0.3, 0, 0), rotate the section plane from 0° to 90°. The feasible circle grows from about 282° to a full turn, yet one ninth of the sphere remains missing. The six measured designs include two examples of the same distinction at the outer boundary. This is the shortest way to explain why a good four-bar animation cannot settle the workspace question.

## The eight work packages

| Part | Deliverable in this package | Next decision |
|---|---|---|
| [01 · URU methods](01_URU_METHODS.md) · [corrected source release](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work01a/manifest.json) | History, equations, parameter maps, continuation, failures, exact shell decisions, numerical evidence and reproducible Lab walkthrough | Use the hardened unrestricted predicate as the reference for limited URU |
| [02 · URU limits](02_URU_LIMITS.md) · [02C reconstruction review](02C_URU.md) · [current 02C authoritative release](../../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json) · [corrected source release](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work02/manifest.json) | Exact two-stop control, alternate assemblies, complete reviewed five-stop point classification and a profile-specific full-pointing exclusion for ten arms plus W | Resolve the 601 angular classifications and 288 direction-solver cases; repair yaw-crease meshes before any quantitative/topological promotion; keep motion separate |
| [03 · RUU and UUR](03_FAMILY_ATLASES.md) · [corrected source release](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work03/manifest.json) | Six-family audit, exact RUU events and UUR exact sections | Certify the positive-offset C cap before Lab promotion |
| [04 · Limits across families](04_FAMILY_LIMITS.md) · [corrected source release](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work04/manifest.json) | RUU height slab, UUR hinge constraint and limited B/C inverses | Add profile-aware UI, then run D/F/G as a distinct study |
| [05 · Planar slice](05_PLANAR_SLICE.md) · [corrected source release](../../results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/work05/manifest.json) | Explicit A/B/C planar lifts, marked Grashof equivalence and counterexamples | Reconstruct one non-gauge yoke/offset variant before generalizing |
| [06 · Redundancy](06_REDUNDANCY.md) | Exact circular prefix, sharp cooperative ball, comparison with an offset shoulder and timing protocol | Test the full direction union against sweeping fully dexterous positions |
| [07 · General 5R](07_GENERAL_5R.md) | Elbow sections, loop counts, an exactly testable offset and general descriptors | Match URU first and break one concurrency at a time |
| [08 · Roll](08_ROLL.md) | Circle fibers, last-axis reduction, moving test points and a full-pointing counterexample | Validate the 5R reference before claiming six-axis orientation coverage |

The [review-corrected 02B release](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_review_corrections_final/manifest.json)
and [earlier 02B V2 release](../../results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_v2_lab_release/manifest.json)
are preserved as historical review evidence. Their sampled meshes are not the
current implementation reference and are not quantitative certificates.

[Source investigation](SOURCES_KUMAR.md) covers Vijaykumar’s thesis, a translating prefix, and the 2007 capability-map comparison. [Codex execution](CODEX.md) gives the sequence, dependencies and handoff. [Verification](VERIFICATION.md) records what was actually exercised.

## What connects the eight problems

At a target, keep the physical solutions, the directions they produce, and their remaining spin. The order in which we discard information determines which questions we can still answer.

* **Joint limits** remove physical solutions. Projecting to a binary direction too early loses alternate postures and turns.
* **A planar restriction** picks motions whose active axes stay parallel. The terminal-heading criterion can then be compared with a sphere by asking where the extrema occur.
* **An added base joint** moves both position and frame. A union of partial direction sets can cover a sphere where every individual base setting fails.
* **A final revolute** can be removed from a pose query by asking what point and directed axis the first five joints must realize. With an offset tool, that point moves with the desired orientation.

There is an especially useful experimental comparison between parts 06 and 07. In the split-shoulder arm the two signed yaw branches give two distances to the wrist. Add an independent yaw and the entire interval between them becomes available. When the offset is small compared with the shell thickness this freedom cannot improve the ideal direction set. When it is larger, one can construct a missing direction that only the redundant arm recovers. This puts the benefit of redundancy in a measurable design parameter.

## What I would build first

1. **Make the reference reproducible.** Keep the original output conventions and solved poses. Turn the section-versus-sphere example into an automated Lab check. Pair it with direct, independent FK checks.
2. **Work in parallel on two bounded problems.** Build the yaw/elbow stop case in A and the two-ring regression in B. Both force the interface to show equality and the physical reason for a lost direction. Run the planar embeddings alongside them as independent controls.
3. **Invest the main mathematical effort in C.** Its ideal field appears to admit a latitude boundary at each radius. Start with zero tool offset. For positive offset, give the unknown band a measured width before trying to erase it. Use the independent direction equation to check every exclusion.
4. **Test generality through an offset.** Compare the unreduced elbow construction and the frozen virtual chart, then the matched redundant and nonredundant arms. Retain feasible spin while doing this. It is expensive to recover after the fact.
5. **Keep reconstruction as its own experiment.** The stopped numerical reconstruction is still a useful falsification problem with known truth. H13I remains conditional. Analytical results can advance independently without changing the historical evidence.

## Claims worth separating in a paper

The first paper can stand on structured source geometries, exact or bounded capability sets, changes of topology, construction of witnesses, and the limits of planar transfer. It should lead with one prediction that the current display misses, such as the two zero-volume rings, and show how the corrected atlas preserves them. The strongest experimental challenge is whether the C boundary survives independent checks and can be certified efficiently.

A second study could address how capability changes under prefix motion and off-axis terminal joints. It needs matched tasks, cold and amortized costs, exact controls and a clear distinction between static coverage and feasible motion. A universal spatial Grashof theorem and a general speed advantage are open research claims. Neither is needed to state the results already in hand.

**Scope.** The reference commit remains the clean six-family descendant at `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a`; the corrective implementation is an uncommitted working-tree change set over that commit. The older H13H checkout is a different branch. Paths to Lab code and evidence in these chapters refer to the six-family revision. The corrected 01A–05 source gates pass, while their historical local-file browser replay remains blocked. Work 02C has its own passing Solver-V3 offline browser evidence, including the refined-atlas round trip; that result does not rewrite the older blocked gate. No historical acceptance decision is rewritten.
