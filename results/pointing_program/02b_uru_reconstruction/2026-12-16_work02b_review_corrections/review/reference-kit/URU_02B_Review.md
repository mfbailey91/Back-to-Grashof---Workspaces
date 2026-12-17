# Work 02B review · URU joint-limited workspaces

**16 December 2026 · Request changes before using the limited meshes for volume or topology comparisons.**

The largest source of uncertainty is the position search. On the shipped five-stop grid, a separate geometric replay found a numerical decision for every previously unresolved position. There is also an independent classification problem. In several profiles the Lab has enough evidence to say PARTIAL or FULL and still displays UNKNOWN. Fixing the first problem alone leaves the second visible.

## Scope

I reviewed the 20:52 verified release in the research/uru-02b worktree, including its uncommitted files. The base commit is c48dfd9ef38c2e7bb345f313b107a472b17e2d2a. The release directory is `results/pointing_program/02b_uru_reconstruction/2026-12-16_work02b_verified_release`. All 119 release checksums verified. The 31 recorded source hashes agreed at the start of review. Some UI and build files changed during review. References below are anchored to the verified release. I left both worktrees unchanged.

The reproduced Python suite passed 423 tests. The Node checks for the 02B controls, request identity, URU limits and the 48 serialized meshes passed. I ran the exported explorer’s embedded code with a simulated DOM, including its JSON save handler. No fresh live-browser pass was performed. The companion section report was tested in Node with canvas rendering, point selection, resets and all 33 arm/plane combinations.

Here, “reachable” means some legal configuration places the tip at a point. “Full pointing” means every unit direction is available there, allowing different assemblies for different directions. A point with at least one available direction and at least one missing direction is PARTIAL. The five-stop result excludes full pointing globally. Its reachable positions therefore have partial pointing. Collision, continuous motion, manufacturer-specific limits and independent roll are outside this review.

## 1 · The five-stop reach mesh drops recoverable points · P1

The default stops are shoulder yaw [−60°, 60°], shoulder pitch [−135°, 120°], elbow [15°, 145°] and two wrist intervals [−165°, 165°]. The grid has 52 divisions, giving 53 sample coordinates per axis. The release sends only targets with positive relaxed yaw/elbow reach margin to the position solver. The denominator below is that screened-in set across ten arms and control W. It is neither the whole grid nor a volume fraction.

| Position result | Nodes |
|---|---:|
| Entered position search | 608,463 |
| Already had a pose | 450,078 |
| Originally unresolved | 158,385 |
| Recovered by a new valid pose | 22,349 |
| Excluded by distance to the wrist center | 135,938 |
| Excluded after adding wrist constraints | 98 |
| Unresolved after numerical replay | 0 |

The 158,385 original unknowns represent **26.03%** of the candidates. Of those, **14.11%** have a recovered pose. A separate check of the original direction samples already recovers 9,244 of these same positions using verified IK. The replay used 126 directions for the ten arms and 54 for W for this cross-check only. None of those directions is needed by the new position calculation.

### Why it happens

- `uru_position.js` at lines 62 and 198 uses nine evenly spaced angles plus special angles for each wrist coordinate. Missing every pair returns UNKNOWN. The Python path in `limited_a_position.py` at lines 347 and 523 uses a different, smaller list. Neither implements exhaustive continuous wrist search.
- `uru_model.js` at line 286 assigns the same negative value to UNKNOWN and NO before extracting the surface. The ledger retains the count, but the surface cuts through uncertain space. This can carve false gaps and discard reachable points.
- `uru_ui.js` at lines 149 and 156 keeps a successful direction solution separate from position evidence. The integrated Lab does the same. On W with the five stops, target (0.1, 0, 0.5) and direction −x, the saved result contains a feasible pose with residual 8.33 × 10⁻¹⁷ and UNKNOWN for both position and class. The verified direction establishes reach. The five-stop exclusion establishes PARTIAL.

### Results by geometry

| Arm | Prior YES | Prior UNKNOWN | Recovered YES | Distance exclusion | Wrist exclusion |
|---|---:|---:|---:|---:|---:|
| 01 | 43,304 | 14,066 | 2,525 | 11,523 | 18 |
| 02 | 32,721 | 15,583 | 452 | 15,127 | 4 |
| 03 | 40,192 | 15,570 | 1,876 | 13,678 | 16 |
| 04 | 48,533 | 12,972 | 3,410 | 9,562 | 0 |
| 05 | 47,856 | 12,935 | 3,591 | 9,344 | 0 |
| 06 | 30,424 | 16,212 | 327 | 15,862 | 23 |
| 07 | 43,660 | 16,196 | 2,780 | 13,416 | 0 |
| 08 | 53,330 | 9,929 | 3,423 | 6,506 | 0 |
| 09 | 43,369 | 16,035 | 2,973 | 13,045 | 17 |
| 10 | 29,069 | 14,407 | 24 | 14,383 | 0 |
| W | 37,620 | 14,480 | 968 | 13,492 | 20 |

**Visual control.** In arm 08’s YZ section at x = 0, all 325 unresolved samples are reachable. In arm 10 only 24 of the 14,407 unresolved samples in the entire grid are reachable. Treating all unknowns alike produces geometry-dependent bias.

## 2 · How the replay resolves positions

The first three joints place the wrist center w. For terminal link length c, reaching p requires **‖p − w‖ = c**. Temporarily free only the last two joints. The allowed proximal joint box is connected, so the continuous distance function attains every value between its minimum and maximum.

1. At fixed shoulder pitch s and elbow e, write H = x cos(q₁) + y sin(q₁). The squared distance is affine in H. Its extrema in yaw occur at the yaw endpoints or accessible parallel and antiparallel bearings.
2. For each extreme H, project p into the pitch plane at (H, −z). The proximal map is a planar 2R arm. Its Jacobian is nonsingular for the shipped elbow range 15° to 145°. Test interior planar IK and the four boundary arcs of the pitch/elbow rectangle. Arc endpoints and aligned or anti-aligned radii give the remaining extrema. Include the perpendicular distance to the pitch plane.
3. If c is outside the attainable distance range by more than 10⁻⁹, exclude the target. Otherwise bracket crossings from the minimizer toward the maximizer and several other legal joint triples. At each crossing, recover the required tool direction, invert both wrist branches, check literal angle limits and verify the full pose. A failed crossing alone cannot establish a negative.
4. For the remaining 98 targets, subdivide shoulder yaw and pitch. Compute the same distance bounds on each box. Let A be the elbow, and u, v the tool direction’s first two components in the forearm frame. Then u = (‖p − A‖² − b² − c²)/(2bc) and v = (−x sin(q₁) + y cos(q₁))/c. For these particular wrist stops both wrist branches fail when u < 0, v² < u² tan²(15°), and u² + v² > cos²(15°). Apply those inequalities only when their bounds hold over the whole box. This took 3,332 boxes, maximum depth 25.

**Cross-check.** All 22,349 newly accepted poses respected the five literal limits and passed the independent Python source FK. The maximum Python position error was 1.724 × 10⁻¹⁵. A second implementation projected to the nearest point of each circular arc. It agreed with the first minimum-distance result within 8.35 × 10⁻¹⁵ over all 158,385 targets. The smallest initial distance exclusion margin was 5.29 × 10⁻⁶. The last 98 use guarded floating-point subdivision. The Python check verifies their tree counts, without independently proving every wrist bound.

**Evidence limit.** The numerical replay tests the selected nodes of one preset. A production implementation needs outward-rounded bounds, explicit equality cases, singular elbow handling for other domains and a remaining-uncertainty policy. It cannot infer whole-cell coverage from point tests. Do not use zero UNKNOWN as a general release requirement.

## 3 · The coverage classifier leaves known answers unresolved · P1

In `uru_model.js` at lines 52 and 78, any restriction on q₂, q₄ or q₅ activates a branch that returns UNKNOWN except for a direct NO or a reached point under the exact five-stop preset. The limitation is visible even on simple controls.

| W control, lengths (1, 1, 0.25) | Released result | Available conclusion |
|---|---|---|
| Free q₁–q₄ and q₅ from −90° to 90° | All 66,539 strict ideal-reach nodes UNKNOWN | Free wrist yaw plus this pitch interval covers the local unit sphere. Reuse ideal coverage, giving 31,343 FULL and 35,196 PARTIAL |
| Free q₁–q₄ and q₅ locked at 0° | 66,458 UNKNOWN and 81 NONE | Each of the 66,458 has a position witness and a rejected +x request. Each is PARTIAL |
| Five stops with yaw upper limit tightened from 60° to 59° | At (1, 0, 0), position YES and class UNKNOWN | Tightening stops cannot create full pointing. The parent exclusion and this pose establish PARTIAL |

For W with q₅ locked to zero, one can also rule out full pointing geometrically. Pick headings d in a vertical plane containing p. Except when p − cd is vertical, the proximal links lie in that plane. An in-plane heading at this wrist lock must be parallel or antiparallel to the forearm. This requires ‖p − (c ± b)d‖ = a. For nonzero p and these lengths, that gives at most two values of p·d, while the meridian sweeps a continuum. The origin is outside the locked reach shell.

**Fix.** Keep reach, particular direction and full-sphere decisions separate. Accumulate validated data for the same request. A valid direction implies reach. Any excluded direction disproves full pointing. Where both are known, show PARTIAL. Preserve inclusion results under nested domains. Canonicalize wrist domains with complete spherical coverage before using the general fallback. Expose the specific unresolved question and obstruction.

## 4 · Some definitive answers are wrong · P1

| Reproduction | Observed behavior and required correction |
|---|---|
| W, original five stops, p = (−1, 0, 0) | The supplied missing heading (0.375, 0, +√55/8) is attainable. The admitted pose is approximately (0°, 112.0243°, 112.0243°, 0°, 67.9757°). The corrected heading has negative z. Use the legal signed yaw plane in `uru_position.js` at line 232 and `limited_a_position.py` at line 185 |
| Arm 03, (1.4, 1.1, 0.5), all joints locked at zero | Python returns PROVED NO for the home target (3, 0, 0), while source FK and +x IK agree exactly. Of 1,024 cardinal lock combinations with known targets, 96 were falsely excluded. Guard endpoint reconstruction and evaluate literal locks directly. A failed lifted candidate at a tangent cannot justify exhaustive exclusion. See `limited_a_position.py` at lines 425 and 543 |
| (1, 1, 1.5), only q₅ locked at zero | JavaScript reports PROVED NO at (0.5, 0, 0). The pose (0°, 0°, 0°, 180°, 0°) reaches it. The claimed lower radius c requires c ≤ a for this equal-proximal formula. Check `uru_position.js` at lines 45 and 179 |
| Two supplied decimal contact controls | The released explorer reverses both decisions. For (1, 1, 0.1) and ±45° yaw, the control at p = (0.0801, 0.0601, 1), d = (0.8, 0.6, 0) should pass. The control at p = (0.0601, 0.08010000000000002, 1), d = (0.6, 0.8, 0) should fail. The unit test passes input provenance explicitly. The UI omits it at `uru_ui.js` line 156. Preserve authored values through all routes |

Across 49,357 negative-x targets strictly inside the relaxed full-pointing region, the released “missing direction” was feasible at 14,596. Selecting the negative horizontal branch gave 49,357 rejected requests and zero unknowns in that check. **The five-stop empty-full-pointing argument survives. The per-target witness generator must be corrected.**

## 5 · The mesh quality checks can pass with impossible geometry · P1

- **Thin shell.** At `uru_model.js` line 302 the code copies the full-pointing surface into reach when the raw reach estimate is smaller. It does flag the omitted partial layer. On (1, 1, 0.001), yaw ±45° and elbow 45° to 46°, the two serialized surfaces each have 1,832 of 79,200 triangle centroids below the minimum physically reachable radius 1.840009707. Face 101 is at radius 1.668791552. The 0.0716% full-volume error hides a large local surface error.
- **Missing reach.** Set L = 2 cos(23°) and U = 2 cos(22.5°). Even restricting the tool to radial headings in the two allowed yaw sectors yields reach volume at least 2π[(U + c)³ − (L − c)³]/3 = 0.187008. The exported value is 0.101329, at least 45.8% below that bound.
- **Five-stop OBJs.** Of 395,232 vertices, 3,762 violate the relaxed yaw/elbow reach test by more than 10⁻¹⁰. So do 5,858 of 791,244 face centroids. These are geometric approximation errors requiring explicit bounds. Nine of eleven reach meshes have multiple positive boundary components. The image of a connected joint box under continuous FK is connected. Disconnected solid components require investigation of missed samples, lower-dimensional connections and reconstruction before they can be interpreted physically.

## Recommended order for Work 02C

1. **Protect the decisions.** Add failing controls for the signed yaw branch, home locks, long terminal link and authored decimals. Check the actual saved explorer JSON and the Python result. Never allow a valid pose and a PROVED NO to coexist for the same input.
2. **Resolve positions.** Implement the proximal distance range and wrist verification in Python and JavaScript. Feed every valid pose back into the position decision. Compare against the supplied ledger and an independent shifted or refined grid. Require explanations for disagreements, not a hard-coded count.
3. **Resolve coverage separately.** Add equivalent-domain and tightened-profile tests. Retain UNKNOWN for unresolved direction patches. Keep the ideal atlas immutable.
4. **Rebuild the limited surfaces.** Store separate evidence for confirmed reach, exclusion and unresolved space. Refine boundary cells and narrow radial bands. Measure triangle violations, both volume errors, mesh containment and topology. Carry a geometric error budget into the Lab and export. Show an explicitly empty full layer for the five-stop preset.
5. **Promote only after independent checks.** Repeat all 11 geometries, off-grid controls, exact contacts and saved-file round trips. Compare against the reviewed tests in this archive and explain any residual uncertainty.

The next decision is whether the joint-limited surfaces can support quantitative comparisons. That remains open until the mesher and its acceptance checks are repaired.
