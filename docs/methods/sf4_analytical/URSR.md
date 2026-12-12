# URSR Analytical Note

Scope: standalone ideal-joint mechanism evidence under ADR-064.

## Sources and assumptions

| Item | Declared scope |
|---|---|
| Full loop | `constraints.py::joint_transition_matrix` with the ordered body-local `URSR` geometry; valid for every schema-valid specimen, not only the planted control |
| Reduced equations | `reduced.py::ReducedSphericalCenterProblem`; the S center is cut and its orientation is recovered in the declared `Rx Ry Rz` chart, with chart singularity reported separately |
| Physical model | Rigid bodies and ideal R/U/S joints; collision, compliance, loading and manufacturing tolerances are excluded |
| Evidence boundary | Matrix identities are exact; the same-length attachment-axis witness is deterministic numerical evidence checked in the original residual; no held-out outcomes or component behavior are used |
| Program boundary | `mechanism_explorer_only`, `accepted_for_reconstruction=false`; ADR-064 historical and workspace gates are unchanged |

## Defining equations — proved within scope

The ordered loop is
`A0 U(a,b) B0^-1 A1 R(c) B1^-1 A2 S(d,e,f) B2^-1 A3 R(g) B3^-1 = I`.
The full chart has seven coordinates and six closure equations. The reduced
formulation cuts S and imposes three center equations on four U/R coordinates,
then reconstructs S orientation for the original-equation check.

## Disproved criterion

Normalized body lengths alone do not determine closure equations. Same-length
axis perturbations change the exact residual.

## Unresolved obligations

- No length-only A/B behavior criterion is established.
- No universal Grashof inequality is established.
- Global component count and transition varieties remain open.
- Alternating order is not itself a proved behavior invariant.
