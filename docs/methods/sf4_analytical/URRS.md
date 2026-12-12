# URRS Analytical Note

Scope: standalone ideal-joint mechanism evidence under ADR-064.

## Sources and assumptions

| Item | Declared scope |
|---|---|
| Full loop | `constraints.py::joint_transition_matrix` with the ordered body-local `URRS` geometry; valid for every schema-valid specimen, not only the planted control |
| Reduced equations | `reduced.py::ReducedSphericalCenterProblem`; the S center is cut and its orientation is recovered in the declared `Rx Ry Rz` chart, with chart singularity reported separately |
| Physical model | Rigid bodies and ideal R/U/S joints; collision, compliance, loading and manufacturing tolerances are excluded |
| Evidence boundary | Matrix identities are exact; the same-length attachment-axis witness is deterministic numerical evidence checked in the original residual; no held-out outcomes or component behavior are used |
| Program boundary | `mechanism_explorer_only`, `accepted_for_reconstruction=false`; ADR-064 historical and workspace gates are unchanged |

## Defining equations — proved within scope

The ordered loop is
`A0 U(a,b) B0^-1 A1 R(c) B1^-1 A2 R(d) B2^-1 A3 S(e,f,g) B3^-1 = I`.
The full chart has seven coordinates and six closure equations. Cutting S gives
a four-coordinate/three-center-equation model; reconstructed S orientation must
pass the full loop and independent body checks.

## Disproved criterion

Normalized body lengths alone do not determine the defining equations because
the body-local attachment axes are independent geometric data.

## Unresolved obligations

- No length-only A/B behavior criterion is established.
- No universal spatial Grashof inequality is established.
- Component count, singular connections and range transitions remain open.
- Reversal/cyclic loop identities do not automatically preserve designated roles.
