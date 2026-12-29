# 02H.2 · Analytical B-rep

The stage applies to the calibrated Arm 02 Typical90 full-pointing region.
The parent checkpoint is `08eb3944d528e82f03cd5b872cca7b05fcec2282`.
The primitive fixtures establish the incidence conventions before the
mechanism is built. The stage writes face, edge, vertex, shell, and contact
ledgers independently of any triangulation.

## Exact incidence and sections

The clipped sphere shares one circle between its sphere and plane faces.
The ring torus uses a square chart with two periodic edge identifications
and an Euler characteristic of zero. Its ordered physical fixture uses
major radius a and tube radius b−c. The concentric shell's cavity face
has inward orientation. Empty and isolated contact fixtures preserve
their different dimensions.

For the URU model, the clipped strip and local links are described in
[the Arm 02 construction](BREP_ARM02.md). The removed angular region on
each radius lies strictly in the negative-X hemisphere. In the middle
strip,

```
d_eff²/(r²−Z²) ≤ (a/b)(c+u)/(r+Z) ≤ 2 a c/(b r_i) < 1/2.
```

The first bound uses `r−Z ≥ (b/a)(c−u)`. The low strip has its maximum
at the join-height endpoint and inherits the same bound. In the rear
hemisphere, projection to `(y,z)` is one-to-one. There the omitted set
has positive continuous lateral half-width for `|z| < t1(r)`. Its upper
and lower limits are horizontal arcs on the inner radial face, and
collapse to vertices on the outer radial face. This proves that each
retained radial face is a disk. The closed face graph has 28 regular
edges, 56 directed uses and one cyclic vertex link at each of its
18 vertices. The two pole contacts refer to existing vertices.

The rational line reader restricts radial, rear, low and middle support
carriers directly to a directed line. It isolates roots with rational
enclosures, applies the signed sheet guards and grades one-sided cells
using the unsquared meridian. Unresolved enclosures survive the replay.
At an exact outer pole, factoring the shifted carriers retains multiple
incident owners and the existing pole vertex. In the clipped sphere a
line tangent to the shared rim retains both the sphere and clip owners.
The contact of the exact equatorial circle has its own algebraic request
because the x coordinate uses the ten-degree cosine. Both sides of that
one-point touch are legal, so the section contains one continuous span.

Planes retain axis order, exact offsets and dimension. The horizontal
and central Arm 02 planes have exact region descriptions, with the
outer pole planes reducing to points. Generic oblique Arm 02 restrictions
carry signed analytic carriers and an open arrangement disposition.
The section plate samples the admitted curves for display.

## Ordered replay

Run from this stage checkout with the project Python and the extracted kit.
The result directory must be fresh, with `results/`, `requests/` and
`verification/` created. Use the verified 02H.1 handoff in all phases.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts" PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MPLBACKEND=Agg
options=(--output "$RUN" --parent-receipt "$H1/handoff.json" --models "$KIT/inputs/treatment_models.json")
python scripts/uru_02h2.py build --stage 02H.2 --phase primitives "${options[@]}"
python scripts/uru_02h2.py verify --stage 02H.2 --phase primitives "${options[@]}" \
  --receipt "$RUN/verification/primitives-reopened.json"
python scripts/uru_02h2.py build --stage 02H.2 --phase arm "${options[@]}"
python scripts/uru_02h2.py verify --stage 02H.2 --phase arm "${options[@]}"
python scripts/uru_02h2_cut_controls.py build "${options[@]}"
python scripts/uru_02h2_cut_controls.py verify "${options[@]}"
python scripts/uru_02h2_archived_sections.py build --graph "$RUN/results/arm/graph.json" \
  --predecessor "$H0" --output "$RUN/results/sections/archived-lines.json"
python scripts/uru_02h2_archived_sections.py verify --graph "$RUN/results/arm/graph.json" \
  --predecessor "$H0" --output "$RUN/results/sections/archived-lines.json"
```

Create `results/sections/` before the last two commands. The archived
comparison is reader-only and reuses the parent requests by physical ID.
The local handoff records expected checks, preserved holds, command logs
and numerical display files.
