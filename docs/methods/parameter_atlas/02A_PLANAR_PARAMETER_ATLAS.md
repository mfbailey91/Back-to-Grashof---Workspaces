# PA-02A — Build the exact planar parameter atlas

**Execution:** Ordinary coding model; bounded strong-model review of mathematics
only if it changes the supplied contract. **Depends on:** PA-01A/B integrated.
**Deliverable:** exact predicates, coordinate transforms, trajectory and small
export command. No learned classifier is needed for this control.

## Minimum context

- [Parameter-space formulation](../../theory/PARAMETER_SPACE_WORKSPACE_FORMULATION.md).
- `src/grashof_workspace/planar3r.py`, `fourbar.py`, and `atlas.py`.
- `tests/test_planar3r.py` and `tests/test_fourbar.py`.

Read the relevant definitions and tests rather than the complete spatial history.

## Mathematical contract

Keep physical labels `l1`, `l2`, `l3`, ordered base to tip. The virtual ground is
`r = ||p||`. The existing four-bar convention is
`(ground,input,coupler,output) = (r,l3,l2,l1)`; do not change that API.

Let `P=l1+l2+l3+r` and `x=(l1,l2,l3,r)/P`. For a nondegenerate four-bar all four
entries are positive, sum to one, and assemblability requires `max(x)<1/2`.
Equality is the assembly boundary. Preserve its explicit status.

Use the three contrast coordinates

```text
u = x1+x2-x3-x4
v = x1+x3-x2-x4
w = x1+x4-x2-x3

x1 = (1+u+v+w)/4
x2 = (1+u-v-w)/4
x3 = (1-u+v-w)/4
x4 = (1-u-v+w)/4
```

The positive, strictly assemblable interior is `abs(u)+abs(v)+abs(w)<1`.
Within that domain, strict Grashof has `u*v*w<0`; non-Grashof has `u*v*w>0`.
Coordinate planes are change-point boundaries. These are analytic identities,
not labels inferred by a grid.

Full terminal-angle coverage is the role-aware predicate

```text
r+l3 <= l1+l2
abs(r-l3) >= abs(l1-l2)
```

or equivalently `u>=0 and v*w<=0` on the admissible domain. Preserve distinctions
among full coverage including singular headings, strict interior coverage, and
continuous nonsingular traversal. Do not label every Grashof point dexterous.

At `r=0`, the ground degenerates. Evaluate the original wrist-annulus condition
`abs(l1-l2)<=l3<=l1+l2` directly and mark the degenerate case. Do not send it to a
positive-ground-only four-bar inversion routine.

For a fixed arm with `A=l1+l2+l3`, use

```text
t = r/(A+r)
x(r) = (1-t)*(l1/A,l2/A,l3/A,0) + t*(0,0,0,1)
```

The trajectory is a line in normalized space, with nonlinear physical-radius
parameterization. Record both `r` and `t`; label physical axes in physical units.

## Implementation

Add a small `src/grashof_workspace/parameter_atlas/` package, beginning with
`planar.py` and a narrow CLI. Reuse `Planar3R` and its exact wrist/radial methods
as an independent oracle. Keep `atlas.py`'s existing output contract intact.

Suggested result fields: physical ordered lengths, radius, normalization factor,
normalized vector, contrast vector, assembly class, Grashof class, terminal
coverage class, boundary flags, tolerance, and schema version. Use separate
classifications instead of overloading one Boolean.

Use dimensionless tolerances for normalized coordinates and explicitly scaled
tolerances for physical comparisons. Do not compare a product of three nearly
zero coordinates to an unrelated length tolerance. Provide an exact rational
path in tests where it simplifies identity checks; a floating implementation
must still report boundary bands honestly.

Export a deterministic JSON/CSV trajectory and a small fixed control set. The
visualization packet will consume this data. No dense 4D grid is required.

## Export

```bash
PYTHONPATH=src python -m grashof_workspace.parameter_atlas export-planar \
  --lengths 1.2 1.0 0.6 --length-unit m --output outputs/parameter_atlas/planar-control
```

`trajectory.json` contains the schema version, unit label, labeled physical links,
reachable radial span, closed full-coverage intervals in `r` and `t`, and a fixed
set of control mechanisms. `trajectory.csv` contains the sampled path for plotting.
Radius uses the supplied length unit while `t` and the chart coordinates are
dimensionless. Samples include analytic boundary radii as well as uniform radial
samples.

For this arm the closed full-coverage set is `[0, 0.4] ∪ [0.8, 1.6]` in the
supplied length unit. The origin has degenerate virtual ground and strict wrist
margins. At `0.4`, `0.8`, and `1.6`, full coverage includes a singular heading.
The `full-boundary` point label includes the numerical equality band. The interval
endpoints come from the analytic radial oracle independently of that point
classification tolerance.

## Acceptance checks

1. Round-trip both coordinate transforms, preserve sum one, and verify scale
   invariance over a deterministic range of positive lengths.
2. Compare normalized assembly/Grashof classification with `FourBar` away from
   boundary tolerances; exercise every sign sector and each boundary plane.
3. Compare terminal coverage with `Planar3R.is_dexterous_radius` and the wrist
   extrema, including `r=0`, change points, nonassembly, and degenerate widths.
4. Explicit role counterexample: `(l1,l2,l3,r)=(1,3,2,2.5)` is Grashof but not
   terminal-complete; `(2,3,1,2.5)` is terminal-complete. Sorting the same lengths
   must not collapse these task labels.
5. For `(1.2,1.0,0.6)`, recover dexterous radii `[0,0.4] union [0.8,1.6]`, with
   endpoint/boundary semantics stated. Sampled IK may support the exact result
   but must not define it.
6. Check the fixed-arm trajectory is collinear and its interval intersections
   recover those same radial components. Invalid input is rejected explicitly.

Add only focused tests for these mathematical and serialization obligations.
Do not test every formatting helper or mirror the implementation line by line.

## Copy-paste task

```text
Implement PA-02A from docs/methods/parameter_atlas/02A_PLANAR_PARAMETER_ATLAS.md.
Reuse the existing planar oracle and preserve physical link labels. Build exact
normalized/contrast transforms and separate assemblability, Grashof, and designated
terminal coverage. Include r=0 and equality semantics. Export a deterministic
fixed-arm path for the next visualization packet. Stop after this packet's
focused tests and handoff; do not build the spatial predictor yet.
```
