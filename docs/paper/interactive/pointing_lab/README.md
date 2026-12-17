# Pointing Laboratory

## Six architecture controls

The [offline V2 family lab](index.html?lab=v2) includes the original A route
and the B, C, D, F and G physical chains. See the
[family guide](FAMILIES.md) and the
[implementation and review index](FAMILY_IMPLEMENTATION_INDEX.md) for the
geometry, controls, offline assets, and evidence.

[Offline laboratory](index.html) · [Ten-arm workspace atlas](workspace_atlas/index.html) · [Mesh exports and validation](workspace_atlas/MESH_EXPORTS.md) · [Integration receipt](MESH_ROBOT_RECEIPT.md)

## Work 02C joint-limited URU review

[Open the articulated V2 Lab](index.html?lab=v2) · [Open the joint-limit editor](uru.html) · [Review refined boundaries](review.html) · [02C authoritative release evidence](../../../../results/pointing_program/02c_uru/2026-12-17_work02c_release_authoritative/manifest.json)

Earlier 02C packaging candidates remain historical; the linked package is the
current authoritative release.

The articulated Lab keeps the movable five-revolute robot, pose controls,
animation and shared camera. Its workspace area pairs translucent Ideal and
Joint-limited panes so the arm remains visible inside the surfaces. The
standalone editor exposes the detailed stops, atlas and query evidence. Both
routes use the same solver-V3 request identity and preserve authored decimal
provenance through links, history and saved JSON. Earlier solver queries are recomputed.

Reach, a particular requested direction and full pointing are separate
questions. The five-stop full layer is explicitly empty, while confirmed and
possible reach evidence remain distinct. A valid direction witness establishes
reach, and a rejected direction can exclude full pointing without excluding the
target. The limited mesh volumes and topology are review aids only and remain
quantitatively `BLOCKED`. Open **Five stops · URU** in the joint-limit editor.
Amber denotes an unresolved position. Violet means reach is established
and full directional coverage remains undecided. Use **Inspect unresolved**
and **Save query JSON** to reproduce the selected point.
The interactive preview uses the fast grid. The separate 02C OBJ release
also refines crossing edges and audits triangle centers.

## Workspace atlas and articulated arm

**Change arm only** sets the three ordered lengths and keeps the Cartesian
target and requested direction. **Workspace atlas / Examples** opens the ten
frozen cases at a common scale. Each row links back to the laboratory with
its geometry, target and direction. The gallery compares reachable, full
pointing and combined boundary meshes. Use the print view for the two
five-arm plates and the central sections for interior gaps. The combined
view overlays both layers. The orange dot marks the tool target.

In the laboratory, **Central xy section** places the target's xy projection
in the physical plane through the shoulder. **Analytical mesh** tessellates
the exact radial intervals. **Sampled mesh** uses the saved 81³ Cartesian
marching-cubes boundary for the frozen arms. For slider-defined lengths,
**Build sampled mesh** runs a 41³ browser preview with a physical step shown
in the readout. The offline [mesh generator](workspace_atlas/MESH_EXPORTS.md)
provides higher-resolution comparisons and OBJ/MTL exports. The sampled
preview may miss small regions. Case 09 has two isolated radii, represented
by the origin and a sphere of radius 1.5. Both have zero analytical volume.
Case 07's full-pointing set is empty.

The facsimile uses the actual five-revolute source transforms. R₁ and R₂
intersect at the shoulder and R₄ and R₅ at the wrist. Bearings can sit along
their own axes, and the intervening yokes show the two intermediate bodies.
Housing styles change appearance. The physical links, infinite joint axes
and kinematics are fixed. The dashed virtual ground is shoulder to tool,
and the virtual spherical closure is shown in the decomposition. The
facsimile is an illustration of intersecting axes with unrestricted joints.

**Isolated joint FK demo** alternates shoulder yaw, shoulder pitch, wrist
yaw and wrist pitch. The target follows the FK tool point in this mode.
Leaving the demo restores the saved target and direction. Use **Pointing
great-circle** for a fixed-target sweep across independently solved poses,
or **Saved trace** for actual archived samples.

## V4 direction-space results

[Open the offline laboratory](index.html) · [Open the URU methods example](index.html?lab=v2&lengths=1%2C0.8%2C0.3&target=0.3%2C0%2C0&mode=sweep&lambda=0&beta=90) · [Plane comparison animation](captures/plane-comparison.gif) · [Printable pointing slide](captures/pointing-slide.pdf)

V4 integrates the supplied standalone V3 prototype on the PA branch. It
retains the synchronized physical 5R facsimile and axis skeleton, decomposition
gallery, four normalized radii, orbit camera, colored square bipyramid, both
parameter-space cuts, radial workspace and dashboard/slide views. Open
`index.html` directly in a browser with this folder intact.

## Read the comparison

Use **Partial pointing**, then **Directed circle**. For the same
\((a,b,c)=(1,0.8,0.3)\) and \(p=(0.3,0,0)\), change only λ.

| Plane azimuth λ | Selected circle | Whole pointing sphere |
| ---: | --- | --- |
| 0° | Partial, 282.115° feasible | Partial |
| 90° | Full, 360° feasible | Partial |

The exact whole-sphere area fraction is \(8/9\) in both rows. The worked-example
link opens the infeasible \(+x\) request at λ = 0° and labels the separately
constructed feasible reference pose. Changing only λ to 90° rotates the fixed
β = 90° section request from \(+x\) to the feasible \(+y\), without changing the
arm, target, atlas point or sphere result. See the
[URU methods record](../../../pointing_program/01_URU_METHODS.md) and the
[01A hardening case table](../../../../results/pointing_program/01a_uru_hardening/2026-12-16_work01a/CASE_TABLE.md).

The λ control selects the oriented world plane spanned by
\((\cos\lambda,\sin\lambda,0)\) and \(+z\). In **Directed circle**, β
measures from \(+z\) toward that horizontal axis. The endpoints 0° and
360° show the same direction at distinct phases. The plane stays selected
at both poles. In **Polar / azimuth**, θ is the ordinary 0–180° polar
angle and changing λ affects the section readout independently. An
off-plane direction stays visible on the 3D sphere.

Feasible arcs and endpoints come from the exact wrist-shell interval
roots. The evaluator normalizes by characteristic length and uses
\(64\) times machine epsilon for roundoff in its comparisons. It preserves
isolated feasible directions at tangency, constant-distance sections,
zero terminal offset and equal-link folded contact. A selected
circle's result leaves the full-sphere parameter atlas and radial
workspace intact. Analytical playback draws individual verified 5R
source poses. The pose sequence establishes pointwise reachability across
admissible assemblies.

Near an ill-conditioned shell boundary, the nominal cosine calculation,
the retained numerical tolerance result and a conservative conditioning
interval are reported separately. If those classifications do not agree,
the sphere and selected circle are **Unknown**, the numerical arc is amber,
and a tolerance-only physical assembly is not labeled verified. The guard
interval is an uncertainty report, not a global certificate.

| Browser capture | Evidence shown |
| --- | --- |
| [Full circle, full sphere](captures/full-circle-full-sphere.png) | Both predicates are full at \(\rho=1\). |
| [Partial circle](captures/partial-circle.png) | Inner-shell gap at \(\rho=0.3,\lambda=0^\circ\). |
| [Full circle, partial sphere](captures/full-circle-partial-sphere.png) | The same \(\rho=0.3\) target at \(\lambda=90^\circ\). |
| [Horizontal atlas cut](captures/atlas-horizontal.png) · [fixed-arm-line cut](captures/atlas-armline.png) | V3 parameter-space sections and the matching 3D solid. |
| [Saved trace](captures/saved-replay.png) · [narrow view](captures/narrow.png) | Read-only replay and responsive layout. |

The [animation](captures/plane-comparison.gif) has 64 browser-captured frames.
It sweeps β at λ=0°, then λ=90°, at the same geometry and Cartesian target.

## Saved replay

**Saved trace** loads each control's own archived geometry, target and
positive h/4 samples. The extractor verifies all three refinement receipts,
the qualified winding, independent source FK and the fixed-lambda ZYZ_WORLD
map with identity basis/reference and tool-local \(e_z\). In this map
\(A=\beta-\beta_0\). Sample selection is discrete. The timeline reports
unwrapped measured A, sample span, qualified winding and confirmation run.
The two replay controls retain windings −1 and 0. The second spans about
4.612 rad. Requested sweep phase has its own controls and readout.

## Historical V4 checks and reproduction

The app uses the supplied V3 HTML as its presentation baseline. The
Downloads prototype was preserved. Its SHA-256 is
`e700ff3e56c7ad282191db8289e53458636d538657650ae59784a8b498fd2e0b`.
The supplied [14 analytical controls](controls.json) are retained verbatim.
The isolated branch is `codex/pa-overnight-20261209` and the PA base was
`136cc82`.

| Check | Actual result |
| --- | --- |
| Analytical JavaScript | 14 controls and 80 deterministic property cases passed. Tests check exact interval boundaries, shell membership, scale and plane rotations, seam/poles, and V3 radial agreement. |
| Independent source FK | 3,984 feasible analytical poses and three browser-captured poses passed the production source chain. The largest position residual among the analytical poses was \(1.09\times10^{-15}\) m. |
| Saved evidence | Revalidated 1,617 h/4 samples across the two positive rays. The extracted browser input reproduced byte-for-byte. |
| Browser | Chrome 158 passed offline checks for fixed-query invariance, mode preservation, play/reset/scrub, replay, camera, both V3 cuts, target/morph, narrow layout and print. |
| Retained checks | 49 planar tests passed. Ruff and local Markdown links passed. All 103 transect run files matched their recorded checksums. |

Run from the repository root, with the project's Python dependencies.
Set the Playwright module and Chrome executable paths when needed.

```bash
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
node "$lab/check_uru_methods.cjs" "$out/uru-methods.json" "$out/uru-poses.json"
PYTHONPATH=src python -B "$lab/check_source_fk.py" "$out/uru-poses.json"
node "$lab/check_math.cjs" "$out/math-poses.json"
PYTHONPATH=src python -B "$lab/check_source_fk.py" "$out/math-poses.json"
PYTHONPATH=src python -B "$lab/export_replay.py" "$out/replay_data.js"
cmp "$out/replay_data.js" "$lab/replay_data.js"
PA_POINTING_CAPTURE_ANIMATION=1 node "$lab/check_browser.cjs" "$lab" "$out/captures"
PYTHONPATH=src python -B "$lab/check_source_fk.py" "$out/captures/browser-poses.json"
python -B "$lab/encode_capture.py" "$out/captures/frames" "$out/plane-comparison.gif"
PYTHONPATH=src python -B -m pytest -o addopts='' -q -p no:cacheprovider tests/test_parameter_atlas_planar.py tests/test_planar3r.py
ruff check .
python -B scripts/check_markdown_links.py
```

**Research boundary.** The V4 integration ran zero new research solves. The ledger remains
at 40 charges. Source-component identity remains unresolved,
`accepted_for_reconstruction=false`, and existing L5/L6 and H13I gates
remain in force. The next eligible contract work is a separately scoped
source-child mapping and coverage-union design under the
[pointing-slice contract](../../../methods/SPATIAL_POINTING_SLICE_CONTRACT.md).
