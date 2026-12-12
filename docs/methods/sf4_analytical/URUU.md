# URUU Analytical Note

Scope: standalone ideal-joint mechanism evidence under ADR-064.

## Sources and assumptions

| Item | Declared scope |
|---|---|
| Full loop | `constraints.py::joint_transition_matrix` with the ordered body-local `URUU` geometry; valid for every schema-valid specimen, not only the planted control |
| Reduced equations | `assembly.py::ReducedUniversalCutProblem`; the designated U is cut and its orientation is recovered only where the declared `Rx(a) Ry(b)` chart applies |
| Physical model | Rigid bodies and ideal R/U joints; collision, compliance, loading and manufacturing tolerances are excluded |
| Evidence boundary | Matrix identities are exact; the same-length attachment-axis witness is deterministic numerical evidence checked in the original residual; no held-out outcomes or component behavior are used |
| Program boundary | `mechanism_explorer_only`, `accepted_for_reconstruction=false`; ADR-064 historical and workspace gates are unchanged |

## Defining equations — proved within scope

The ordered loop is
`A0 U(a,b) B0^-1 A1 R(c) B1^-1 A2 U(d,e) B2^-1 A3 U(f,g) B3^-1 = I`.
The full chart has seven coordinates and six closure equations. Cutting the
designated U leaves five coordinates constrained by center coincidence and one
U axis-compatibility equation.

## Disproved criterion

Normalized body lengths alone do not determine the closure equations. An exact
same-length attachment-axis perturbation changes the residual at the recorded
witness.

## Unresolved obligations

- No length-only A/B behavior rule is established.
- No universal spatial Grashof inequality is established.
- Component count and singular connection rules remain open.
- Reordering the U/R/U joints is not a proved behavior symmetry.
