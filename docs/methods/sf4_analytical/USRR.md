# USRR Analytical Note

Scope: standalone ideal-joint mechanism evidence under ADR-064.

## Sources and assumptions

| Item | Declared scope |
|---|---|
| Full loop | `constraints.py::joint_transition_matrix` with the ordered body-local `USRR` geometry; valid for every schema-valid specimen, not only the planted control |
| Reduced equations | `reduced.py::ReducedSphericalCenterProblem`; the S center is cut and its orientation is recovered in the declared `Rx Ry Rz` chart, with chart singularity reported separately |
| Physical model | Rigid bodies and ideal R/U/S joints; collision, compliance, loading and manufacturing tolerances are excluded |
| Evidence boundary | Matrix identities are exact; the same-length attachment-axis witness is deterministic numerical evidence checked in the original residual; no held-out outcomes or component behavior are used |
| Program boundary | `mechanism_explorer_only`, `accepted_for_reconstruction=false`; ADR-064 historical and workspace gates are unchanged |

## Defining equations — proved within scope

The ordered loop is
`A0 U(a,b) B0^-1 A1 S(c,d,e) B1^-1 A2 R(f) B2^-1 A3 R(g) B3^-1 = I`.
The full chart has seven coordinates and six closure equations. Cutting S leaves
the four U/R angles and three spherical-center coincidence equations. The S
orientation is reconstructed only for verification; its Euler chart is not a
global physical identity.

## Disproved criterion

Normalized body lengths do not determine the defining equations; attachment
axis data remains essential.

## Unresolved obligations

- No length-only A/B behavior criterion is established.
- S-chart seams must be excluded from physical singularity claims.
- No universal Grashof inequality or component-count rule is established.
- Transfer to RRUS requires a proved role-preserving transformation.
