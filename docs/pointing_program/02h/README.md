# 02H.0 · Analytical and geometric verification

The reviewed parent is the URU 02G.5 checkpoint
`abda81a0db98ad5672accb508fbe330297cf972b`. This branch supplies versioned
technical receipts for the boundary study. The released 02G.5 readers remain
available for historical replay.

## Evidence scopes

| Result | Authority |
|---|---|
| Full pointing on a line | Closed-set radial and clipped angular predicates for the admitted Typical90 geometry, with independently read ordered event enclosures |
| Position at a selected tip | A calibrated position predicate with a numeric pose replayed through the independent FK chain when available |
| Full pointing at that tip | A guarded full-direction point predicate, including its radial and angular conditions |
| One requested direction | A legal pose for that direction or a separately verified all-branch exclusion |
| Mesh validity | Tests on the emitted coordinates and indexed faces. A crossing refutes closed solid realization in that wire. Mesh validity alone gives no physical workspace certificate. |

Section parameters use exact rationals or isolated outward enclosures. Request
endpoints retain physical ownership and a separate outside-request grade.
Overlapping root enclosures retain ambiguity. Point contacts and positive-length
intervals have separate representations. Reversal maps a bracket `[s,t]` to
`[1-t,1-s]`, swaps incident grades and reverses endpoint ownership.

The offline point inspector binds Arm 02 Typical90 in shoulder XYZ. The signed
cap construction evaluates its radial clearance in squared model units.
The cap-center displacement supplies a candidate direction, and the inverse
search tests the physical branches under the closed stops. An analytical grade,
a numerical FK witness and a requested-heading result are distinct fields.
An incomplete receipt records unresolved grades or the absence of a required
witness. Metadata and authoritative fields are re-evaluated during readback.

Mesh replay uses the actual 02G.5 exports. It distinguishes exact intersections
of candidate triangle pairs, geometric audits on complete control meshes and
the ancestry of a failing export. The six registered failures remain holds for
the affected wires. The 02G.5 coupled-profile ledger is a separate result.

## Corrective review of the 02H.0 checkpoint

The starting revision for this pass was `5498daeaeef6e7d91a12a38f79bc8a66763adae3`.
The scope is unchanged. Historical 02G.5 and initial 02H.0 packets retain their
original readers. Rebuild changed successor receipts from their exact requests.

### Signed equatorial sections

For constant negative x and |z| = a, write X = −x and Y = |y| on one signed
half-line, C = cos(10°) and S = sin(10°). Where the entire request is strictly
inside the radial shell and X < C(b−c), the rear sector up to d = 0 is legal
because its radius is at most X/C. In the lateral chart with 0 < h < b, d < c
and u > 0, the meridian residual factors by rotation into

    (h−b)² + d² − c² = (Y−bS)² − D,     D = c² − (X−bC)².

Strictly negative D proves one continuous span. Strictly positive D permits a
gap only after proving both roots are interior, on the active branch and
disjoint. The writer isolates the cosine by a triple-angle polynomial. The
reader isolates the sine separately and completes the square. Both enclosures
must agree. The width selector controls dispatch only. The symbolic tangent
uses its own receipt. Unsupported cases use the general arrangement.

The exact axial reduction keeps the radial boundaries and the coincident rear
join. The polar tangent plane keeps the pole as a singleton if the request
hits it. When a finite budget exhausts or a box absorbs an endpoint the
general arrangement preserves both endpoints and holds the span OPEN.
A historical section used for comparison must itself reopen.

### Point and geometry evidence

The signed wrist sphere intersects the limiting yaw plane in a circle. Its
radial extrema give two additional candidate headings. The inverse and
independent FK checks still enforce the physical stops. A finite-precision
chart OPEN is incomplete. If the independent coarse reader is inconclusive,
the chart's 88-bit interval calculation binds its recorded grade and the
sharper physical reader must support any decisive answer. The fixed browser
test requires the nine named queries, their expected grades and complete
evidence for each. Individual queries can still use `verify_point`.

Run the pinned six-pair geometry gate with `--require-baseline` and both prior
paths. With that flag the roster, emitted faces, source trace, first failing
step and final intersections must agree. Custom subset replays are diagnostics.
No topology or whole-mesh acceptance follows from detecting the six pairs.

## Commands

The original package stays outside the branch. Point the shell variables below
at the existing outer project, its extracted planning kit and a fresh output
folder. Run from a clean 02H.0 worktree. The original 02G.5 worktree is used
by the historical replay script.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts"
export PYTHONDONTWRITEBYTECODE=1 MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
parent="$PROJECT/outputs/uru_02g5_002"
python -I "$KIT/checks/preflight.py" --project "$PROJECT"
python -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02h_*.py
python scripts/uru_02h_sections.py build \
  --models "$KIT/inputs/treatment_models.json" --requests "$KIT/inputs/cut_roster.json" \
  --packets "$OUTPUT/sections.jsonl"
python scripts/uru_02h_sections.py verify \
  --models "$KIT/inputs/treatment_models.json" --requests "$KIT/inputs/cut_roster.json" \
  --packets "$OUTPUT/sections.jsonl" --baseline "$parent/analytical/boundary-cuts.jsonl" --reversal
python scripts/uru_02h_geometry_replay.py --require-baseline --run "$parent" \
  --roster "$KIT/evidence/uru_mesh_readback.json" \
  --prior-run "$PROJECT/outputs/uru_02g2_handoff" \
  --prior-kit "$PROJECT/outputs/uru_02g5_inputs_001/02g2-kit" > "$OUTPUT/crossings.json"
python scripts/uru_02h0_preview.py build --stage 02H.0 \
  --parent-receipt "$parent/SHA256SUMS" --inputs "$parent/delivery/atlas/research-data.json" \
  --output "$OUTPUT/preview"
python scripts/uru_02h0_preview.py package --stage 02H.0 \
  --parent-receipt "$parent/SHA256SUMS" --inputs "$parent/delivery/atlas/research-data.json" \
  --output "$OUTPUT/preview" --archive "$OUTPUT/URU_02H0_Offline_Inspector.zip"
```

Open the exported `preview/index.html` directly. For offline testing use
`scripts/check_uru_02h0_preview.cjs` with the extracted preview and a fresh
download directory. Set `NODE_PATH` if Playwright lives outside the project,
and set `PA_POINTING_CHROME` for a locally installed Chrome binary. Reopen the
downloaded JSON in a separate process using `uru_02h0_preview.py verify
--downloads` with the same parent and input arguments. Geometry replay uses
`scripts/uru_02h_geometry_replay.py`.

The cut and point readers support 02H.1 controls in their verified scopes.
Transfer, broader boundary incidence and solid reconstruction have independent
gates in the later stages.
