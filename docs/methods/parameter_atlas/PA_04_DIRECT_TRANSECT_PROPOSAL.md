# Proposed direct positive-control transect

**Status:** Planned, unexecuted. All historical allocations remain exhausted.
The purpose is to compare changes in nominated returned traces with the
known parent and fixed-lambda circle boundaries across a narrow geometry
slice. The two reciprocal controls remain training evidence.

## Design and frozen inputs

Use the unrestricted U-shoulder/R-elbow/U-wrist 5R positive-control parent
and its ordered source-generated \(U_v,U_\mathrm{phys},R_\mathrm{phys},
U_\mathrm{phys}\) child. Fix \(L_1=1\) m and
\(q_0=(0.4,-0.6,1.25,0.45,-0.35)\) rad. At each geometry set
\(p=FK(M,q_0)\), ZYZ_WORLD with identity basis and reference, local
pointing \(e_z\), and the witness-derived azimuth \(\lambda\) held fixed
along each leaf. Require the existing regular-chart, source-witness,
standalone fast and independent-body admission checks. Axis A is
witness-relative beta. Keep the existing unrestricted periodic domains.

| \(r=L_2/L_1\) | Existing h/h/2/h/4 control | New \(t=\mathrm{offset}/L_1\) | Known parent oracle at new points |
| ---: | ---: | --- | --- |
| 0.68 | 0.14 | 0.150, 0.180 | COMPLETE, PARTIAL |
| 0.98 | 0.24 | 0.185, 0.215 | COMPLETE, PARTIAL |

The new points straddle the displayed parent equality boundary on each
line. Their analytical labels follow from FK and the existing
`point_completeness_oracle` evaluated at the proposed coordinates during
closeout. This is an analytical input-selection check. Record fixed-lambda
analytic arc lengths separately and before any numerical runs. A change
in parent sphere coverage and a change in this circle's coverage can occur
at different geometries.

Group all query witnesses, symmetry variants, and resolutions of one
physical parent in the same \((r,t)\) group. The transect is a design
exercise using known-family analytical selection. Keep it outside the
frozen held-out evaluation. Reuse the qualified references for the two
existing groups from the [confirmation receipt](PA_03B_CONFIRMED_CONTROLS.md).
A future retrieval study must preserve the direct source-witness baseline
and freeze grouped inputs, thresholds, baselines, and eligible reference
labels before opening any held-out outcomes.

## Implementation and validation if separately authorized

Reuse positive-control FK/oracles and the source adapter used by
`parameter_atlas/uuru.py`. Create a separate manifest for the four new
geometry groups. Reuse source and trace checks in `uuru_pilot.py` and
three-resolution qualification in `uuru_confirmation.py` and
`uuru_reference.py`. Freeze group identities, coordinates, source and
solver bytes, resolution schedule, and the full resource ledger before
a worker starts. Test data round trip, chart and anchor admission, both
wrist-shell bounds, interrupted-slot accounting, and read-only resume
with fixtures first.

Proposed ceiling is four new geometries at h, h/2 and h/4, for **12 new
charged direct jobs**, one worker, at most 120 seconds and 4 GiB sampled
RSS per job, and zero automatic retries. Retain both rays, every disposition,
and the cumulative ledger. Use the current frozen SF4 settings and
resolution rules. This proposal authorizes zero additional charges.
Run only direct source-witness traces. Leave neighbor, alternate-seed,
homotopy, predictor, and full-corpus allocations to their existing gates.

For each group require a physically returned train of evidence under the
existing h/h/2/h/4 qualification, independent-body closure, and independent
source FK and pointing verification. Record signed winding and the interval
of unwrapped A where qualified, and compare the finite output samples to
the analytical arc with correct periodic alignment. Track discretization
and refinement sensitivity separately from parent analytical boundary
classification. Failed admission, time or memory exhaustion, lack of stable
return, or inconsistent winding stay visible as unresolved with no numerical
label. Do not replace those rows with the parent oracle. Finish once each
frozen slot has a disposition and the report lists qualified and unresolved
groups. The work would retain `UNRESOLVED_SOURCE_COMPONENT` and
`accepted_for_reconstruction=false`.
