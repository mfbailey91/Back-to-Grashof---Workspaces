# 02H.1 common wire scorer

The score compares emitted meshes on matched full-pointing requests for the
admitted Typical90 physical cards. It includes the frozen chart wires and the
new voxel and chart-correction constructions. A file observation is keyed by
candidate ID, format and byte hash. A segment request is keyed by the physical
card and exact unordered endpoints. The ordered traversal is retained on each
registration. A plane request retains its ordered basis, exact offset and
bounded domain.

The comparison retains each inherited cohort, even when the same physical set
has several registrations. The old chart score is replayed from its sealed
observations under the original policy. These observations are accepted for the
comparison only after confirming the actual wire digests against the original
surface receipt. New cohorts and the new candidate meshes are queried from
both decoded formats. The line intersection reader uses binary rationals for
JS vertices and literal decimal rationals for OBJ vertices. Numerical plane
areas come from the deployed decoded paths and retain their estimate status.

The common line gate uses the worst error against each physical crossing
enclosure. It requires both the configured absolute error limit of
`L/4000` and a maximum error of ten percent of the smallest positive cell
width. The first and last cells are included. Point contacts and closed
request endpoints are compared as separate strata. A probe that remains
unresolved keeps its numerical wire outcome open. Loss of a tangent contact
or a spurious gap is visible even when most regular crossings agree.

The surface comparison keeps every inherited plane. Historical area thresholds
use the original 20 numerical references per arm and format. The researcher
can compare original polar estimates to a separate integration of analytical
slice lengths with meridian events. Both estimates and the latter's numerical
uncertainty appear in the error table. Numerical area and local fidelity grades
carry no scientific solid qualification.

The holdout policy is committed before candidate generation. Draw it once after
the full wire byte inventory is sealed. Supply one fresh external seed and
record its literal value. The policy attempts 24 oblique rear chords, 12 clipped
seam chords, 12 polar chords and eight signed pairs of polar planes per arm.
Duplicate physical requests and clips without relevant active strata remain
in the roster. The policy uses no wire measurements, classifications or
previous scores to select requests.

Run from the 02H.1 worktree with `PYTHONPATH=src` and the project Python.
The run directory should be the fresh results root and `candidates.json` the
sealed inventory created by the stage runner.

```sh
flags=(--run "$run" --frozen-run "$g5" --parent-run "$h0" --kit "$kit"
       --candidates "$run/results/candidates.json" --roster "$run/requests/comparison.json")
python scripts/uru_02h1_score.py draw "${flags[@]}" --seed "$(cat "$run/requests/comparison-external-seed.txt")"
python scripts/uru_02h1_score.py build "${flags[@]}" --output "$run/results/comparison" --jobs 3
python scripts/uru_02h1_score.py verify "${flags[@]}" --output "$run/results/comparison" --jobs 3
```

The fresh verifier re-derives the analytical roster against the sealed
candidate inventory, reads all actual wires again and compares the scientific
outputs byte for byte. Timing is recorded separately and is expected to vary.
The triangle budget pairing table uses the nominal level and the closest
available triangle counts. A difference over one fifth of the larger count is
flagged as a poor match.
