# Work 01A · numerical and reproducibility hardening receipt

## Outcome

Work 01A is closed with every required gate executed: the archive-present release run has **41 PASS**, and a second fresh destination with a space in its path has **35 PASS and one intentional archive-regeneration SKIP**. There are no failed or blocked gates. Deterministic data and all compared browser pose exports are byte-identical across the two runs.

The implementation remains uncommitted on `codex/pointing-program-01` at reviewed HEAD `c48dfd9ef38c2e7bb345f313b107a472b17e2d2a`. No commit, merge, push, history rewrite, replacement solve or research continuation was performed.

## Preserved baseline and discriminator

Before editing, the modified and untracked Work 01 descendant was preserved as a scoped diff plus an untracked-source archive under `/private/tmp/pointing-work01a-baseline-20261216T0900Z`. [The snapshot ledger](logs/baseline-snapshot.log) records its identity and member hashes. All 38 artifacts in the original Work 01 receipt verified first; the original directory remains unchanged.

The distinguishing source test is `check_uru_hardening.cjs`. Against the frozen old behavior it reached the intended assertions and exposed seven semantic failures: C2 and C3 were promoted to FULL, the adjacent outer/inner contact cases lost their thin cap or exclusion, and the false-full section was promoted to FULL. [The red output](logs/baseline-old-behavior.log) is retained separately from missing-tool or import diagnostics. The browser discriminator independently failed at C2 because the old Lab displayed FULL instead of PARTIAL.

## Calculation and evidence boundary

For authored exact inputs, the classifier compares the shell inequalities before estimating a measure. With `m=|a-b|`, `M=a+b`, `A=p·p+c²`, `L=A-M²`, and `U=A-m²`, a direction is feasible exactly when

`L ≤ 2c(p·d) ≤ U`.

For a sphere or selected plane, the attainable scalar has squared radius `S=4c²R²`. Direct sign comparisons against `S`, escalated to integer/rational arithmetic near equality, decide NONE, FULL or PARTIAL while retaining singleton contacts. Only then are arcs and area fractions estimated. Cardinal bases are exact; derived trigonometric projections carry bounds and may remain UNKNOWN.

The v2 record keeps three categories structurally separate:

| Category | Artifact | Permitted claim |
| --- | --- | --- |
| Reference calculations | [v2 record](data/uru-hardening-v2.json) · `reference_calculations` | Exact structured-URU shell, section and direction decisions for the named profiles |
| Measured returns | [measured artifact](data/uru-hardening-measured.json) and v2 `measured_returns` | The original T2/T5 positive returned rays: 585 and 579 samples; no source-component inference |
| New numerical estimates | v2 `new_numerical_estimates`, pose artifacts and browser exports | Finite estimates, enclosures and FK residuals for the named cases; no global certificate |

The strict Python v1/v2 reader binds model, geometry, profile, section, experiment, witness, artifact and receipt identities. Adversarial tests reject swapped categories, unsupported versions, stale plane IDs, invalid intervals/fractions, missing support, non-finite values, corrupt digests and broken artifact pointers. Historical v1 records remain readable.

The complete expected/observed decision ledger, endpoints, witnesses, exclusions and uncertainty is in [CASE_TABLE.md](CASE_TABLE.md).

## Physical and Lab checks

- Seven v2 physical poses passed the production source chain with maximum `(Δp,Δd,Δw)=(2.54e-16,1.30e-16,2.99e-16)`.
- Six new browser-emitted hardening poses passed with maximum `(Δp,Δd,Δw)=(4.48e-16,2.83e-16,2.22e-16)`.
- Independent product-of-exponentials checks cover both elbow signs, contacts, transformations and limits in the Python source suite.
- The source controls cover C1–C3, both binary64 contact triplets, the false-full counterexample, opening/T2/T5, scales `.01/1/100`, four cardinal rotations, seam and phase reversal, zero/positive/subnormal terminal offsets and an explicit unresolved branch.
- All five offline browser suites passed: core, V2, A–D, reviewed six-family and mesh/print, plus the dedicated hardening suite. There are 61 fresh PNG captures. The hardening captures preserve requested versus displayed directions and never mark an excluded or UNKNOWN pose verified.

The Lab uses the sphere decision for whole-target labels and the section decision for the selected circle. It verifies a displayed arm only after both an affirmative direction decision and FK. An inward replacement is identified as a feasible reference with its displacement, never as an unsupported closest heading.

## Reproducibility and prior-evidence correction

Run commands are recorded verbatim in [reproducible-commands.log](reproducible-commands.log); environment and import identity are in [environment.log](logs/environment.log). The primary full run used Python 3.14.0 from the project virtual environment and Node on PATH.

The archive-present mode located `codex/pa-overnight-20261209` at `a19826ae7fb907a38e57c786a41c3ad92ca02aa3`. It regenerated 1,617 replay samples and the six-row transect with current source, matching the tracked artifacts byte for byte. Their hashes are `b6744a114184e10c425bbea15b0488a3ad41913c8749fc62bbaeaa990e6a3cbc` and `6ee7e361c98861a97d2e3ec11054f63a0718daa2cff90c7b21d18e662fce83e9`. This corrects Work 01’s “archive unavailable” statement without altering its receipt. A present-but-corrupt fixture correctly fails the runner.

The archive-absent rerun used `/private/tmp/Pointing Work 01A absent run`, explicitly skipped regeneration, and still ran analytical, tracked-playback, test, static-analysis and browser gates. [The rerun comparison](logs/independent-rerun.log) records the byte-identical data and pose files. Screenshots, timestamps, durations and caches are reported as run-specific, not deterministic scientific outputs.

Repository-default pytest reported **928 passed, 1 skipped, 3 deselected** with two known warnings in 319.10 s. The targeted suite reported **192 passed** in 36.10 s. Ruff over the repository, mypy over 156 source files, local Markdown links and `git diff --check` passed. The working `c_polar_probe.py` differs from the supplied original only by Ruff import ordering; both hashes and the untouched package hash are in [provenance.log](logs/provenance.log).

## Claim boundary and next gate

These results establish the named exact decisions for the structured unrestricted URU model and independently checked pointwise lifts. They do not establish source-component reconstruction, collision freedom, general 5R coverage or a global result from any finite trace or grid. H13H remains stopped.

The smallest unresolved 01A case is the derived-plane enclosure `λ∈[-1e-16,1e-16]` at the outer singleton for `(a,b,c)=(1,.5,.5)`, `p=(2,0,0)`. It is UNKNOWN between NONE and PARTIAL. Resume only with an exact/cardinal angle token or a tighter independently justified directed-rounding enclosure of the plane projection.

The unrestricted predicate is now eligible as Work 02’s reference. Work 02 must begin with the alternate-wrist control and recover this ideal set when joint travel becomes unrestricted; rejecting one displayed posture cannot exclude a direction.

The runner’s immutable run manifest is [manifest.json](manifest.json), the gate ledger is [gates.tsv](gates.tsv), the release metadata is [release-manifest.json](release-manifest.json), and all release files are covered by [RELEASE_SHA256SUMS](RELEASE_SHA256SUMS).
