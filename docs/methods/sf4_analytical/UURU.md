# UURU Analytical Note

Scope: standalone ideal-joint mechanism evidence under ADR-064. The real source
adapter remains `workspace_equivalence=false`.

## Sources and assumptions

| Item | Declared scope |
|---|---|
| Full loop | `constraints.py::joint_transition_matrix` with the ordered body-local `UURU` geometry; valid for every schema-valid specimen, not only the planted or source-derived controls |
| Reduced equations | `assembly.py::ReducedUniversalCutProblem`; the designated U is cut and its orientation is recovered only where the declared `Rx(a) Ry(b)` chart applies |
| Physical model | Rigid bodies and ideal R/U joints; collision, compliance, loading and manufacturing tolerances are excluded |
| Evidence boundary | Matrix identities are exact; the same-length attachment-axis witness is deterministic numerical evidence checked in the original residual; no held-out outcomes or component behavior are used |
| Program boundary | `mechanism_explorer_only`, `accepted_for_reconstruction=false`; the source adapter remains `workspace_equivalence=false` and ADR-064 gates are unchanged |

## Defining equations — proved within scope

The ordered loop is
`A0 U(a,b) B0^-1 A1 U(c,d) B1^-1 A2 R(e) B2^-1 A3 U(f,g) B3^-1 = I`.
The full chart has seven coordinates and six closure equations. Cutting the
designated U gives a five-coordinate/four-equation reduced problem: three center
constraints plus `x_A·y_B=0`.

## Disproved criterion

Normalized link lengths do not determine the defining equations. The committed
search rotates attachment-axis geometry without changing any body length.

## Unresolved obligations

- No length-only A/B behavior criterion is established.
- The source-derived control does not prove source-component correspondence.
- No universal Grashof inequality or component-count rule is established.
- Equality, singular and denominator-zero cases remain part of the proof scope.
