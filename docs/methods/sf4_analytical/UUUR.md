# UUUR Analytical Note

Scope: standalone ideal-joint mechanism evidence under ADR-064. This note does
not create manipulator reconstruction evidence.

## Sources and assumptions

| Item | Declared scope |
|---|---|
| Full loop | `constraints.py::joint_transition_matrix` with the ordered body-local `UUUR` geometry; valid for every schema-valid specimen, not only the planted control |
| Reduced equations | `assembly.py::ReducedUniversalCutProblem`; the designated U is cut and its orientation is recovered only where the declared `Rx(a) Ry(b)` chart applies |
| Physical model | Rigid bodies and ideal R/U joints; collision, compliance, loading and manufacturing tolerances are excluded |
| Evidence boundary | Matrix identities are exact; the same-length attachment-axis witness is deterministic numerical evidence checked in the original residual; no held-out outcomes or component behavior are used |
| Program boundary | `mechanism_explorer_only`, `accepted_for_reconstruction=false`; ADR-064 historical and workspace gates are unchanged |

## Defining equations — proved within scope

The ordered loop is
`A0 U(a,b) B0^-1 A1 U(c,d) B1^-1 A2 U(e,f) B2^-1 A3 R(g) B3^-1 = I`.
The full chart has seven coordinates and six closure equations. Cutting the
designated U leaves five coordinates with three center equations and the U
compatibility equation `x_A·y_B=0`.

## Disproved criterion

Normalized link lengths do not determine the defining equations: rotating one
designated-U body attachment preserves all four lengths but changes the loop
residual. Reproduce the exact record with `write_sf4_analytical_report.py`.

## Unresolved obligations

- No length-only A/B behavior criterion is established.
- No universal spatial Grashof inequality is established.
- Global component count and singular transition sets remain open.
- Transfer to UURU or URUU requires an explicit coordinate/role map.
