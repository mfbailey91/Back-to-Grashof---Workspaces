# Codex execution guide

Use the corresponding numbered chapter as the implementation specification. The parent roadmap remains authoritative for promotion of reconstruction evidence. This extension adds controlled experiments and production work orders in separate steps. The included comparison scripts are independent references to preserve while building the production paths.

## Start here

The reviewed local branch is `codex/pointing-six-families`, commit `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a`. Its immediate predecessors for the A–D parity work and the first V2 merge are `37f2cca` and `5c05412`. A clone on the latter alone lacks the six-family implementation. The older `r3a-h13h-source-convergence` checkout holds earlier history and unrelated untracked files. Leave it in place.

From a repository that has this commit, create a fresh worktree for future implementation. Set `package` to the extracted directory containing the patch. If already integrated, omit the apply step and review the existing files. In a later descendant inspect divergent changes and keep the newer code and evidence.

```sh
set -eu
base=c48dfd9ef38c2e7bb345f313b107a472b17e2d2a
git worktree list
git cat-file -e "$base^{commit}"
git worktree add -b research/pointing-program-01 ../pointing-program-01 "$base"
cd ../pointing-program-01
git apply --check "$package/pointing_program.patch"
git apply "$package/pointing_program.patch"
git status --short
```

The patch installs the numbered chapters, this guide, supporting files and the roadmap entry. It does not contain the original lab or datasets. If the commit is missing, acquire the local six-family history before modifying an older implementation. Do not assume the branch was published. Use a Python 3.11+ environment with the pinned checkout's project dependencies, including the development extra, and Node. Use `PYTHONPATH=src` to avoid importing an editable package from a different worktree. Record the actual import path. Run the checks in [Verification](VERIFICATION.md).

## Ordered work and dependency gates

| Work | Can start from | First test to write | Return to the reviewer |
|---|---|---|---|
| 01 | Six-family baseline | Fix the target and change only the plane. Check the 8/9 sphere fraction and both circle states | Linked methods, deterministic replay comparison, receipt for archive availability |
| 02 | 01 geometry and FK | Accept the alternate wrist after the presenter’s first pose fails. Recover ideal A at free travel | Two-stop map, all-branch regular query, list of singular sets still unknown |
| 03 | 01 geometry and FK | At (5,7,5), recover **both** B rings on the equatorial path. Keep C’s five undecided tangencies explicit | B analytic events and renderer, C zero-offset cut, bounded positive-offset map and Lab review |
| 04 | 02 limit semantics plus matching 03 ideal test | B height endpoint and C root surviving only through a reversed normal | Per-profile loss maps with actual source lifts. Stage B and C separately |
| 05 | 01 and source geometry from 03 | Reproduce marked versus sorted result and A rank loss. Add B rotated frame | Linked plots and witnesses for three planar restrictions, with an exclusion outside the plane |
| 06 | 01 for exact controls, 08 aligned-roll assumption for orientation | One prefix fails, two cover, axial witness just beyond the ball fails | Circle and rail controls, map composition, benchmark log with matched tasks |
| 07 | 01 for direct model, 02 for limits | Recover the A direction image by elbow slices at zero split. Keep both signed branches | Expanded chain and offset comparison against 06. Separate unknowns by cause |
| 08 | 01 for frame contract, 07 for generic axes | Test the tilted on-axis reduction and the off-axis 70.47% spin case | Roll display and witness transport, then independent orientation reference under the R4 gate |

**Practical order.** Start 01. After the baseline, 02 and the B part of 03 are independent. Do the embedding fixtures from 05 before editing the shared atlas. The C proof and B limits can proceed independently. Build 07's zero-split and offset controls together with 06's matched comparison. Define the axis-six frame contract early. Full 6R and 7R reconstruction campaigns remain downstream of the existing R3, R4, R5 and R6 dependencies. Work that cannot yet support such a campaign can still yield proofs, counterexamples and isolated reference tests.

## Shared result contract

Keep existing schemas for existing evidence. Introduce a separate versioned record for new experiments. Begin with a Python typed model and JSON round-trip tests. The UI must consume the same conventions.

| Field group | Required contents |
|---|---|
| Physical identity | Family, ordered axis lines and center roles, mounting, home frame, tool point and axis, length scale and units, sign convention, model revision |
| Query | Position and world frame, optional direction or rotation, ordered lengths, section basis and held angles where applicable |
| Domains | Independent or coupled, joint numbers, radians with signed turns, inclusivity, interval unions, branch constraints, collisions modeled or omitted |
| Question | Position, direction, whole sphere, section, specified orientation, whole orientation group or path. All assemblies or identified component |
| Decision | Direction or pose uses YES, NO or UNKNOWN. Sets use FULL, PARTIAL, NONE or UNKNOWN. Keep boundary, singularity, proof method, tolerance and numerical status separate |
| Evidence | Admissible physical solutions or lift intervals, FK residuals, exclusion inequality or enclosure, known and possible coverage, unresolved cells by dimension, component and return status |
| Reproduction | Source revision, geometry and profile digests, code and input identity, command, precision, seed, environment, budgets, elapsed time and artifact hashes |

A direction needs one valid witness to prove existence. To claim exclusion, account for every branch or provide a global bound. For PARTIAL provide both a success and an exclusion. A sampled miss leaves an unknown. Never turn every location failing a full predicate into PARTIAL. A known empty reachable set gives NONE. A singular witness counts for closed-set feasibility unless the task explicitly requests regularity. Area and volume integrals cannot certify the absence of a missing point.

**Implementation discipline.** Match by explicit axes and roles. Reuse the current geometry and independent product-of-exponentials checker. Keep display findings separate from analytical decisions and measured components. Give an atlas event a dimension, endpoints and inclusivity, retain singleton contacts, and hash a changed plane or profile separately. Preserve requested and fallback poses as distinct fields. Test UI resets after changing family, lengths, chart or limits. Use degree labels only at the user interface.

## Entry prompt for Codex

> Work from the reviewed six-family descendant. Read docs/ROADMAP.md, docs/CURRENT_STATUS.md and docs/pointing_program/README.md, CODEX.md and VERIFICATION.md. Implement the next eligible numbered milestone using its chapter. First record the commit and existing changes, identify the test that distinguishes the proposed result from the baseline, and run it against the old behavior. Reuse the physical source and independent FK verifier. Keep reference calculations, measured returns and new numerical estimates separate. Add source tests before updating Lab presentation. Check exact contacts, periodic seams, all relevant branches, unit rescaling, a counterexample, and the free-limit or zero-perturbation limit. For a changed UI run the offline browser tests and inspect the corresponding physical configurations. Preserve old artifacts. Report new outputs in a fresh directory with a manifest and reproducible commands. Continue independent work if an experiment fails. State the smallest unresolved case and the evidence required to resume. Never convert a local trace or sampled grid into a global certificate. Do not merge, push, or rewrite historical evidence as part of this implementation.

## Review and handoff

For each milestone record a separate change set, an updated short derivation, the smallest failing or discriminating case, test counts, input and output hashes, UI screenshots when screens changed, the remaining unknowns and a next action. Check changes against the branch baseline. A handoff may record a proved exclusion, a counterexample, a bounded result or a blocked test. Keep the scientific claim no broader than that evidence.

**Historical reconstruction track.** H13H stopped before a source policy was validated. Isolate the refinement disagreement with exact source levels and measured versus synthetic latitudes as in 01. If a new source policy is defensible, validate it under the recorded five-probe requirements before H13I. The R3B transfer and R3C held-out round trip still require their respective references. R4 establishes direct orientation evidence, R5 reconstructed orientation, and R6 redundancy and gauge. Do not spend PA or SF4 campaign budgets to generate substitutes for these checks.
