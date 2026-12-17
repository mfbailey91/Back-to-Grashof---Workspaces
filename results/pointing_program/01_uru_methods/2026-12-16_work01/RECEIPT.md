# Work 01 · URU methods receipt

## Scope and provenance

This is the next eligible numbered milestone from the reviewed six-family
descendant. Work started from `codex/pointing-six-families` commit
`c48dfd9ef38c2e7bb345f313b107a472b17e2d2a` in the clean worktree branch
`codex/pointing-program-01`.

Before implementation, the pre-existing checkout was recorded at
`9addd6e1241278bb00f22c2b4a5065f10a37e9f1` on
`r3a-h13h-source-convergence`, with its modified and untracked files listed in
[original-tree-status.txt](original-tree-status.txt). That checkout was not
modified. No merge, push, commit, history rewrite or research continuation was
performed.

The source package ZIP has SHA-256
`fc4a06a0afe55e778441f4aebf415e266f95310e8983b7237ec809e13884146f`;
its patch has SHA-256
`cb935240e60f0783f52699b8189dc55174ec5205275a1d2d7e5c238e4acebb24`.
The package control documents remain byte-exact.

## Baseline discriminator

The source-side discriminator is
`docs/paper/interactive/pointing_lab/check_uru_methods.cjs`. It asks for the
whole-sphere direction set of the canonical opening example
`(a,b,c)=(1,0.8,0.3)`, `p=(0.3,0,0)`, before testing the two selected
planes and physical lifts.

Against the old `c48dfd9` behavior it stops at the first distinguishing call:
`PointingMath.directionCoverage` is undefined. The captured old-behavior
failure is [baseline-old-behavior.log](baseline-old-behavior.log). Against the
implemented behavior it passes the exact `8/9` area result, the 282.115°
partial plane, the 360° full plane, seams, contacts, both elbow signs, scale
changes, counterexamples and zero-offset limits.

The discriminator and physical source tests were added and run before the Lab
presentation was updated.

## Evidence separation

| Category | Stored result | Claim boundary |
| --- | --- | --- |
| Reference calculations | [uru-methods.json](data/uru-methods.json) · `reference_calculations` | Exact opening formulas: cosine interval `[-1,7/9]`, area `8/9`, and exact plane formulas |
| Measured returns | [uru-methods.json](data/uru-methods.json) · `measured_returns` | Preserved T2/T5 returned-ray receipts only; no all-component inference |
| New numerical estimates | [uru-methods.json](data/uru-methods.json) · `new_numerical_estimates` | Finite FK residuals and conditioning guards only |

The Python `PointingExperimentRecord` enforces the three categories, a
versioned schema, finite JSON values and deep immutability; the JavaScript record
round-trips through that typed boundary.

## Result

- Whole direction sphere: partial with exact area fraction `8/9`.
- `λ=0`: partial, exact arc `2π-2 arccos(7/9)=282.115...°`; the requested
  `+x` direction is infeasible and the displayed fallback is a separately
  constructed heading.
- `λ=π/2`: full selected circle; the `+y` request has a verified physical
  source pose.
- Exact inner contact uses `d=(7/9,sqrt(32)/9,0)`, and both `q3=+π` and
  `q3=-π` periodic fold representations pass the production source and
  independent POE checks.
- The result is invariant under the tested `0.01` and `100` unit rescalings.
- The exact outer singleton contact, `β=0/2π` seam, ordinary positive and
  negative elbow branches, `c=0` free-direction limit, positive-`c`
  singular limit, a near-outside counterexample and subnormal `c` are covered.
- Ill-conditioned positive-`c` boundary inputs remain `UNKNOWN`; the UI uses
  amber unresolved states and does not label tolerance-only assemblies verified.

## Verification

- Targeted Python suite: **156 passed**.
- Work 01 typed/source subset: **13 passed**.
- Existing analytical controls: **14 controls, 80 property cases and 3,984
  poses passed**.
- Work 01 independent production-source check: **4 poses**, maximum
  `(Δp,Δd,ΔW)=(1.25,1.12,1.36)e-16`.
- Existing analytical independent source check: **3,984 poses**, maximum
  position residual `1.09e-15`.
- Browser-emitted Work 01 check: **5 poses**, maximum position residual
  `4.58e-16`.
- All five offline Chrome suites passed: core Lab, V2, A–D families, reviewed
  six-family F/G routes and mesh/print routes.
- The plane-0 fallback, plane-90 source pose, and both amber boundary-band
  configurations were visually inspected in the saved captures.
- Marked-control, joint-stop and C-polar checks passed. The C-polar output
  explicitly says it provides no whole-sphere or boundary certification.
- Mypy, local Markdown links, JavaScript syntax, `git diff --check`, and Ruff
  on every changed Python file passed.

The repository-wide Ruff command still reports the pre-existing import-order
finding in the package-exact `docs/pointing_program/c_polar_probe.py`. It is
recorded in
[ruff-full-known-package-failure.log](logs/ruff-full-known-package-failure.log)
and was not rewritten. The scoped changed-file Ruff result is
[ruff-changed.log](logs/ruff-changed.log).

The original replay archive was not available, so archive regeneration was not
attempted. The tracked replay and analytical paths were exercised successfully
by the offline core browser suite. Historical replay data, bridge data, captures,
research evidence and existing `results/` artifacts were not changed.

## Claim boundary and smallest unresolved case

These tests establish exact formulas for the stated structured URU model and
pointwise physical witnesses for the saved configurations. They do **not**
certify every source component, every lift, or any global parent. No sampled
grid, trace or finite pose list is treated as a global certificate. H13H remains
the broader documented source-component stop.

The smallest unresolved Work 01 numerical case is a positive terminal offset
approaching zero at a shell boundary, where floating-point error in target
radius is divided by `c`. For the retained `c=1e-14`, `rho=a+b` control,
the conservative area guard is `[0,1]`, so the answer is `UNKNOWN`, not a
nominal 50% certificate. To resume and narrow this case, provide exact-decimal
or rational inputs plus an independent interval or directed-rounding evaluation
of the factored squared-shell inequalities; the bound must be stable under
rotation and unit rescaling.

Reproduction commands are in [commands.sh](commands.sh), environment versions
in [environment.log](logs/environment.log), and hashes in
[SHA256SUMS](SHA256SUMS).
