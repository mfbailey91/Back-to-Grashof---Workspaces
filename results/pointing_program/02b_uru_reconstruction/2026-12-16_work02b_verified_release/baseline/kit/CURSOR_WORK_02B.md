# Cursor sprint 02B · URU joint-limited workspace reconstruction

**Goal** — Put defensible, side-by-side ideal and joint-limited meshes in the URU Pointing Lab and the ten-arm Pointing Workspace Atlas. A reader should be able to pick a position, see which directions survive, inspect an actual joint configuration or an exclusion, and reproduce the same answer from the exported record.

**Priority** — Solve position reach first. A direction sampler currently reports zero reachable volume for a mechanism that reaches 47.64749 cubic units. Until this is fixed, the pruned atlas cannot support comparisons of workspace volume.

**Scope** — Family A only. Independent, closed, lifted joint domains. Preserve source angle order $z,y,y,z,y$, home tool $+x$, the existing ideal path, the ten frozen geometries and identifiers, the W control and historical evidence. Retain the existing calibration and units contract. Use radians internally and degrees at the controls. No manufacturing assumptions, collision modeling, full orientation, continuous motion claims, new architecture or changes to Work 03–05.

## 0 · Reproduce the exact starting tree

The reviewed code spans the uncommitted corrective worktree and the separate Work 02 patch. The package uses the existing Mac checkout. It is not a standalone repository clone. The source commit by itself lacks the corrections. Leave the original worktrees and historical exports intact.

Open the extracted kit in Cursor and use `START_CURSOR_02B.txt`. Use `kit` for its actual absolute folder. Read the following project files in the corrective worktree and the review in the kit. Start with `.cursor/rules/research-code.mdc`, `docs/CURRENT_STATUS.md`, `docs/ROADMAP.md`, `docs/pointing_program/02_URU_LIMITS.md` and `reference/URU_02_implementation_review.md`. Apply the project evidence and certificate conventions.

```sh
set -eu
kit="$HOME/Documents/Back to Grashof - Workspaces/outputs/Cursor_Work_02B"
src="$HOME/.codex/worktrees/pointing-program-01/Back-to-Grashof---Workspaces"
dst="$HOME/Documents/Back-to-Grashof-URU-02B"
base=c48dfd9ef38c2e7bb345f313b107a472b17e2d2a
export NODE_PATH="$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules"
export PATH="$HOME/Documents/Back to Grashof - Workspaces/.venv/bin:$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin:$PATH"
(cd "$kit" && shasum -a 256 -c SHA256SUMS)
python3 -B "$kit/prepare_02b.py" --source "$src"
git -C "$src" worktree list
# Execute the next two lines once, only for a new branch and a new path.
git -C "$src" worktree add -b research/uru-02b "$dst" "$base"
python3 -B "$kit/prepare_02b.py" --source "$src" --install-into "$dst"
cd "$dst"
export PYTHONPATH="$PWD/src" MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
export MPLCONFIGDIR="$out/mpl"
python -c 'import grashof_workspace as g; print(g.__file__)'
node "$lab/check_uru_limits.cjs"
python -B "$kit/reference/check_position_reduction.py"
node "$lab/export_uru_limits.cjs" "$out/Meshes"
ln -s "$PWD/docs" "$out/docs"
node "$kit/reference/review_uru_02.cjs" "$out" > "$out/baseline.json"
cmp "$out/baseline.json" "$kit/reference/probes.json"
```

Check measurements against `reference/probes.json`. This script records observations, so a successful process exit is insufficient. Convert each failure into a new assertion before changing production code. Preserve the diagnostic and historical files unchanged. Record the source SHA, working changes, overlay manifest and patch hash. Do not merge, push, reset, stash or discard edits. If resuming, work from the existing 02B integration and skip setup. If the source has advanced, compare differing files and preserve newer work in the integration. Never force the old patch over divergent files.

## Delivery sequence

| Order | Deliverable | Depends on | Exit condition |
|---|---|---|---|
| 1 | Regressions and shared decision contract | Baseline | Every issue below has a failing control or an explicit missing-capability test |
| 2 | Position-only solver | 1 | Locked/free shells, generated feasible samples and domain nesting pass |
| 3 | Direction and whole-sphere decisions | 1, then 2 for position fallback | Five-stop exclusion and alternate wrist controls pass |
| 4 | Reconstruction and volume validation | 2–3 | Narrow shell resolved, containment validated, uncertain cells reported |
| 5 | Lab and atlas integration | Shared contract, then 4 | Identical request, profile and results through every route |
| 6 | Fresh exports and audited closeout | 1–5 | All gates backed by reproducible evidence |

Run the entire sprint in order. Keep working on independent gates when a solver case is unresolved. Report exactly which results can be promoted.

## 1 · Separate questions and protect boundaries

Start in `src/grashof_workspace/pointing_families/` and `docs/paper/interactive/pointing_lab/`. Reuse `limits.py`, `limited_a.py`, `limited_a_inverse.py`, `source.py`, `pointing_math.js`, `uru_inverse.js` and `uru_model.js`. Add one shared set of JSON controls consumed by Python and Node.

- **Position** asks if any physical configuration reaches $p$. **Direction** fixes both $p,d$. Use YES, NO or UNKNOWN for each. **Full pointing** asks whether every $d\in S^2$ has at least one assembly. Keep the Boolean full-coverage question separate from the set class FULL, PARTIAL, NONE or UNKNOWN.
- A valid witness must respect a literal lifted domain and pass source FK plus the independent product-of-exponentials route. A numerical residual alone cannot override a stop. A missing direction rules out FULL. PARTIAL additionally requires a feasible direction. NONE requires exhaustive exclusion of position reach.
- Track proof, numerical witness, sample and unresolved status separately. Include geometry, units, frame, joint order, profile digest, request, provenance, tolerance, resolution, time budget, solver version and limiting reason. A finite miss cannot authorize NO.
- Keep typed decimals distinct from coordinates derived via sliders. Propagate radius and rotation provenance through copies, URLs and saved queries. Bound cancellation in $w=p-cd$. Use signed Cartesian sector tests, both yaw sheets, both elbow signs and alternate wrist solutions. Preserve singular cases when representative angles fail.

### Boundary regressions

Use W for $(a,b,c)=(1,1,0.25)$. The broad preset `sector` has yaw ±45° and elbow 15°–145°. The narrow preset `worked` has yaw ±15° and elbow 80°–140°. Both leave the other joints free. The `five` preset has intervals [−60°,60°], [−135°,120°], [15°,145°], [−165°,165°], [−165°,165°] in source order.

| Setup | Required result |
|---|---|
| Broad profile, $(1,1,0.1)$, $p=(0.0801,0.0601,1)$, $d=(0.8,0.6,0)$ | YES at exactly +45° yaw |
| Same profile and lengths, $p=(0.0601,0.08010000000000002,1)$, $d=(0.6,0.8,0)$ | NO for exact decimal input. Reject the out-of-range value before rounding the bearing |
| Free $(1,1,0)$, radius 2, azimuth 90°, elevation 0° | FULL and $+x$ YES for that derived cardinal request. The explicitly authored $(10^{-16},2,0)$ lies outside the shell |
| $(1,1,0.25)$, $p=(1.25,0,0)$, $+x$, only $q_4=[170,190]°$, $q_5=[-130,-110]°$ | Recover $(0,-60,120,180,-120)°$ or an independently verified equivalent |
| Narrow profile, $(1,1,0.25)$ | FULL at $(\pm1,0,0)$, NONE at $(0,1,0)$, PARTIAL at $(0.45,0.2,0)$, NONE at $(0.35,0.3,0)$ |

## 2 · Compute positional reach directly

Add `limited_a_position.py` and `uru_position.js` or small equivalent modules. Keep the unrestricted analytical bands and the two-stop nearest/farthest wrist-distance test as fast paths. A restricted position query must retain the base-frame vector. Do not revolve a slice unless the symmetry survives the chosen profile.

### Proposed reduction for independent stops

For a fixed wrist pair $(q_4,q_5)$, write

$$
v=(b+c\cos q_4\cos q_5,\ c\sin q_4\cos q_5,\ -c\sin q_5),\quad
u=a e_x+R_y(q_3)v,\quad p=R_z(q_1)R_y(q_2)u.
$$

The radius removes the shoulder coordinates. Let $A=\operatorname{hypot}(v_x,v_z)$ and $D=(\|p\|^2-a^2-\|v\|^2)/(2a)$. For $A>0$ enumerate

$$
q_3=\operatorname{atan2}(v_z,v_x)\pm\arccos(D/A).
$$

For each admissible elbow, compute $u$ and enumerate $h=\pm\sqrt{p_x^2+p_y^2-u_y^2}$. Recover

$$
q_1=\operatorname{atan2}(p_y,p_x)-\operatorname{atan2}(u_y,h),\qquad
q_2=\operatorname{atan2}(u_z,u_x)-\operatorname{atan2}(p_z,h).
$$

Use squared gaps and stable angle formulas near contacts. Enumerate legal turns, deduplicate only established coincidences, and forward-check every accepted witness. The included regular-case control recovered 4,096 seeded FK poses with known wrist angles. This checks the algebra only. It leaves the continuous wrist search open.

Reduce locks to fixed coordinates and split interval unions. Search the remaining wrist domains using bounded subdivision with outward-rounded enclosures or an equally justified analytic elimination. Split seams, angular branches and tangencies. Exclude a box only after every branch fails. Preserve UNKNOWN over unresolved boxes and name the obstruction. Avoid classifying a whole Cartesian cell from its center. Prefer offline bounded computation and cached evidence for expensive profiles.

| Singular case | Required treatment |
|---|---|
| $A=0$ | Require $D=0$. The elbow is free and does not change $u$ |
| Zero horizontal target radius | Require $u_y=0$. Intersect the free yaw set with its actual domain |
| $u_x=u_z=0$ | Require $h=p_z=0$. Pitch is free |
| Origin | Require $u=0$. Both shoulder angles are free |
| Locks or tangent preimages | Retain measure-zero solutions. Isolate equalities or preserve UNKNOWN |

**First acceptance test.** Set $a=b=1,c=0.25$, lock only $q_5=0$. The exact radial shell is $[0.25,2.25]$ with volume $47.6474885794$. Setting $q_4=0$ constructs the shell. The squared radius $c^2+2(1+\cos q_3)(1+c\cos q_4)$ bounds it. Recover $p=(1.25,0,-1)$ from $(0,90,-90,0,0)°$. Reopening $q_5$ to ±0.1° and ±1° must retain the entire shell. Varying the direction count must leave positional decisions unchanged. For a tessellated shell compare against a declared geometric error budget.

## 3 · Resolve full pointing and preserve negative evidence

Let $[L,U]$ be the image of the elbow interval under $\sqrt{a^2+b^2+2ab\cos q_3}$. Use the established two-stop containment predicates, then implement the proven exclusion for the shipped five-stop preset. Read the detailed derivation and case 03 illustration in `reference/`. Validate actual domains, axes and positive lengths before applying the result. Avoid a check based only on the preset name.

1. Two-stop necessity gives $r_{xy}>c$ and $L+c\le\|p\|\le U-c$. The strictly positive elbow sheet excludes straight and folded extrema. Thus $b>c$ or the necessary interval is empty.
2. Construct $p=a e+(b-c)f$ in the signed yaw plane, choosing the positive elbow. The heading $d=-f$ forces $w=a e+b f$. There is at most one admissible yaw and elbow sheet and a fixed shoulder pitch modulo turns.
3. This requires local wrist $-x$, forcing a half-turn on $q_4$ or $q_5$. Both stop at ±165°. If the proximal angles already fail, the same heading is excluded earlier.
4. Preserve the per-target missing direction or the earlier excluding inequality. Distinguish empty **full-pointing workspace** from empty reach. Test changed domains and the free profile to guard against overgeneralization.

**Acceptance.** All ten preset arms plus W have empty full-pointing sets. Replay the old 52-division, 126-direction mask separately. Counts for cases 02, 03, 06 and 10 must be 27, 1, 22 and 260. Reproduce all 310 explicit exclusions and the 1,339 W exclusions at 54 directions. Historical candidate meshes remain inspectable as samples. The physical full group for the preset is empty and carries a proof record.

For other profiles use direction-patch bounds, beginning with six normalized cube faces. A single branch that covers a whole patch can establish inclusion. Exclusion requires exhausting every admissible branch including singular families. Refine or retain UNKNOWN. Report lower and upper solid-angle fractions with unresolved patches and isolated contacts. FULL requires every direction, including patch edges and poles. A missed point can have zero area.

## 4 · Reconstruct and validate the meshes

Work in `uru_model.js`, `uru_surface.js` and `export_uru_limits.cjs`. Keep exact radial bands and analytical sector surfaces. For reach, seed the adaptive construction at elbow-shell extrema and angular events, including thin shells that contain no grid centers. Validate spatial bounds and exported triangles against the predicates. Do not fill holes or add missing islands merely to pass a volume check.

- Enforce full ⊆ reachable ⊆ ideal reachable and limited full ⊆ ideal full. Verify geometry and set witnesses in addition to scalar volume. Tightening stops cannot expand either physical set.
- For connected independent joint intervals without collision constraints, the continuous FK image of the joint box is connected. Investigate detached reach components and publish unresolved connections separately. Do not impose this rule on full pointing or disjoint domains.
- Verify the serialized OBJ for closed solid edges, opposite incidence, finite nondegenerate triangles, winding, signed cavity volumes, containment and connected components. Preserve points and isolated surfaces separately. Preserve an empty group with a reason.
- Publish spatial resolution, refinement history and uncertainty. Use distinct exports for established geometry and samples. Block authoritative volume or mesh promotion when containment fails or unresolved regions prevent the claim.

**Thin-shell gate.** Use $(1,1,0.001)$, yaw ±45°, elbow 45°–46°, other joints free. At 52 divisions the previous reach estimate was 0.000947 while full was 0.101133. Integrated full is about 0.101402064. Exercise 32, 52, 76 and 100 divisions. Resolve the band geometrically and demonstrate convergence. Proposed release targets at the highest setting are less than 1% error against the independent full-volume reference for this fixture, the broad and narrow W controls. Compare locked-wrist reach against the exact shell volume with the same target. For tiny or zero measures use explicit contact or absolute bounds. A tolerance failure must remain visible.

## 5 · One request throughout the atlas and Lab

Edit `uru_ui.js`, `lab_workspace_view.js`, `enhancements.js`, `workspace_atlas/gallery.js` and their HTML entry points. Use one serialized query for geometry, target, direction, stop profile, frame, units, resolution, direction count, solver version and evidence identity. Separate the geometry cache key from the per-target decision key.

- Round-trip W and a custom arm through comparison → lab → atlas → reconstruction → JSON. Preserve the 52/54 request. The old 40/126 substitution and fallback to geometry 03 must fail a test. A reduced preview must show its effective settings and keep the requested settings.
- Edit W narrow from $(1,0,0)$ to $(0,1,0)$ and press Rebuild. Commit the visible request or mark it pending and block stale exports. Ensure the badge, linked URL, witness, mesh and saved JSON agree.
- Keep ideal and limited panels at the same scale with linked cameras, sections, target and direction, stop editing and independent arm poses. Show the active constraints, missing direction, admitted lift and unknown regions. Never present an ideal fallback as a physical witness.
- Test both standalone and integrated offline entry points, all ten atlas cards, locks, seams, resets and downloads in a real browser. Capture two side-by-side controls, the locked reach shell and case 03 with the rejected heading. Mark browser verification pending if the environment cannot run it.

## 6 · Verification and delivery

Run the following checks from the integrated worktree, plus the new Python and browser suites. Keep the 403 original targeted cases and 25 review groups passing. Preserve independent controls. Extend tests that previously expected UNKNOWN when a new proof resolves a case, and document the reason.

```sh
python -B -m pytest -p no:cacheprovider -o addopts= -q -rs \
  tests/test_pointing*.py tests/test_uru*.py tests/test_parameter_atlas_planar.py \
  tests/test_planar3r.py tests/test_l5_pointing_oracle.py \
  tests/test_l5_positive_control_geometry.py tests/test_spatial_v06_corpus.py \
  tests/test_spatial_v06_parent_local.py tests/test_spatial_v06d1_level_sets.py
python -B results/pointing_program/corrective_01a_05/2026-12-16_review_repairs/review/review_pointing_01a_05.py "$PWD"
for check in check_uru_limits check_uru_hardening check_uru_methods check_live_mesh check_workspace check_v2_pose
do
  node "$lab/$check.cjs"
done
node "$lab/check_uru_hardening_browser.cjs" "$lab" "$out/browser"
python -B -m ruff check --no-cache src scripts tests
MYPY_CACHE_DIR="$out/mypy" python -B -m mypy --strict src
```

Create a fresh release under `results/pointing_program/02b_uru_reconstruction/<run-id>/`. Include the ten arms and W, profiles, OBJ groups, contact records, bounds and CSV, reference calculations, independent witnesses, rejection reasons, before/after regression table, mesh integrity report, browser evidence, reproducible build commands, source hashes, working diff and dependency versions. Version the standalone builder. Generate a single-file explorer and a full offline lab ZIP from the same source. Regenerate twice, including a path containing spaces. Compare deterministic payloads separately from timing metadata. Reopen the delivered files.

**Closeout** — Report PASS, FAIL, BLOCKED or NOT_RUN per gate with the exact artifact path, evidence and smallest unresolved case. Keep certificate status distinct. Finish all independent work before returning. The sprint can deliver a validated restricted atlas while general profiles remain explicitly unresolved. Do not claim general five-joint certification from sampled convergence.
