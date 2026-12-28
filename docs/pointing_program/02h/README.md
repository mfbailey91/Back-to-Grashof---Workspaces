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

## Commands

The original package stays outside the branch. Point the shell variables below
at the existing outer project, its extracted planning kit and a fresh output
folder. Run from a clean 02H.0 worktree. The original 02G.5 worktree is used
by the historical replay script.

```sh
export PYTHONPATH="$PWD/src"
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
