# Proposed direct positive-control transect

**Status:** Proposal only, unexecuted. The ledger remains at 22 charges
(12 historical, 6 confirmations, 4 reciprocal). The proposed run would
require a separate allocation.

**Question.** On each of two geometry lines, does the nominated source-witness
trace's pointing span match the analytical fixed-\(\lambda\) section on both
sides of the full-sphere boundary, then contract to the partial arc beyond
the section boundary? The between-boundaries cases distinguish the two
predictions. Direct traces would test numerical return, winding stability,
and pointing span for the nominated witness. The analytical oracle
supplies feasibility across admissible assemblies.

## Family, query and sample selection

Use the unrestricted U-shoulder/R-elbow/U-wrist 5R positive control and its
ordered source-generated \(U_v,U_\mathrm{phys},R_\mathrm{phys},
U_\mathrm{phys}\) child. Set \(L_1=1\) m, \(r=L_2/L_1\),
\(t=\mathrm{offset}/L_1\), and \(q_0=(0.4,-0.6,1.25,0.45,-0.35)\) rad.
Each geometry gets its own target \(p=FK(M,q_0)\). Hold that target
fixed throughout all three refinements. Use ZYZ_WORLD with identity
basis and reference, tool-local \(e_z\), and the witness-derived
\(\lambda=0.8343065114048661\) rad, held fixed along each leaf.
Axis A is the witness-relative beta increment. Keep the existing
unrestricted periodic joint domains.

The [analytical bridge](../../theory/PLANAR_SPATIAL_PARAMETER_BRIDGE.md)
gives two active outer-shell thresholds on each line. The inner-shell
constraint is strict throughout these samples. Use the tabulated
\(t\) values as fixed inputs. Boundary coordinates are rounded for display.

| \(r\) | Full-sphere boundary | Full-section boundary | Below both \(t\) | Between boundaries \(t\) | Above both \(t\) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.68 | 0.163516387 | 0.169560230 | 0.1600 | 0.1665 | 0.1730 |
| 0.98 | 0.197286741 | 0.204428313 | 0.1940 | 0.2010 | 0.2080 |

| \(r\) | \(t\) | Known-family sphere | Fixed-\(\lambda\) circle | Feasible circle arc (rad) |
| ---: | ---: | --- | --- | ---: |
| 0.68 | 0.1600 | Complete | Full | \(2\pi\) |
| 0.68 | 0.1665 | Partial | Full | \(2\pi\) |
| 0.68 | 0.1730 | Partial | Partial | 5.691752 |
| 0.98 | 0.1940 | Complete | Full | \(2\pi\) |
| 0.98 | 0.2010 | Partial | Full | \(2\pi\) |
| 0.98 | 0.2080 | Partial | Partial | 5.728531 |

Input selection was checked with existing positive-control FK and the
parent completeness oracle at \(10^{-10}\) m, and the bridge's analytical
circle extrema and arc calculation. All selected sphere and circle
outer margins are separated from zero by over 0.0056 m. Each line has
samples on both sides of each threshold. The equality cases have
[analytic checks](../../assets/parameter_space_bridge/planar_spatial_bridge.json)
and are outside the proposed solve schedule.

Treat each \((r,t)\) as one parent group, including all resolutions,
witnesses and symmetry variants. These six groups lie outside the frozen
96-input grid and are development-only. Use the existing \(t=0.14\) at
\(r=0.68\) and \(t=0.24\) at \(r=0.98\) as read-only reference controls
from the [confirmation receipt](PA_03B_CONFIRMED_CONTROLS.md).
Any later policy evaluation uses distinct parent groups and the existing
held-out freeze. Freeze the policy, thresholds, eligible labels and
direct source-witness baseline before opening final outcomes.

## Execution and qualification if separately authorized

Reuse the positive-control FK, shell oracles, and fixed-lambda adapter
used by `parameter_atlas/uuru.py`. The current generator admits the
frozen corpus grid. Prepare a separate six-group manifest through the
same source-capsule construction without extending that grid. Before any
worker starts, freeze parent and query identities, analytical arc
intervals, admitted witnesses, producer and configuration hashes,
one direct attempt per group and resolution, and the resource ledger.
Use exact capsule round-trip, independent admission, both wrist-shell
bounds, checkpoint resume, and charge-once fixture checks as prerequisites.

The proposed ceiling is **18 new charged direct jobs** across six
parents at h, h/2 and h/4. Use one worker, at most 120 seconds and
4 GiB sampled RSS per job, and zero automatic retries. The worker
wall-time ceiling is 36 minutes. Each charged slot gets an immutable
receipt, including interrupted, timed-out and memory-limited attempts.
Resume only remaining authorized slots. Retain both rays and the
existing solver settings and refinement rules.

## Observables and stop conditions

1. Qualify each group's positive-ray return through the existing
   three-resolution checks. Record signed A winding, unwrapped A
   extrema, termination of each ray, and source/FK and independent
   body checks. Keep the existing \(10^{-6}\) normalized physical
   return tolerance and \(10^{-8}\) source-verification limits.
2. Use the saved positive-ray extrema of \(\beta_0+A\) to form a
   numerical span proxy on the circle. Wrap at \(2\pi\), splitting arcs
   at the seam and capping the total span at \(2\pi\). Use the common
   world chart and witness phase. Compare the proxy with the exact
   feasible set by reporting its missing and excess arc lengths.
   Record the largest gap between ordered saved directions within the
   measured span and verify saved pointing against the wrist shell.
3. For this comparison, predeclare 0.02 rad for the change between the
   h/2 and h/4 span proxies and for the h/4 discrepancy from the exact
   feasible set, measured by symmetric-difference arc length. This is
   a reporting tolerance for the transect. The solver and qualification
   thresholds stay in force. The proposed prediction is supported if
   all six qualified, stable spans agree with their analytical section
   within that tolerance. A stable, qualified mismatch counts against
   the prediction. A failed or unstable return, inconsistent winding,
   or an unstable span comparison stays unresolved for the affected
   observable. Keep qualified numerical winding separate from sampled
   coverage, and retain the analytical labels separately.
4. Finish once each frozen slot has a disposition and report each
   group's qualified, mismatched or unresolved comparison. Leave
   component identity at `UNRESOLVED_SOURCE_COMPONENT` and
   `accepted_for_reconstruction=false`.

The decision before execution is whether to authorize this six-parent,
18-job ceiling. The current proposal leaves PA-04 Pass 2, PA-05, the full
corpus, and reconstruction under their existing gates.
