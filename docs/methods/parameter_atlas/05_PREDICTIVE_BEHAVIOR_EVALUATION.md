# PA-05 — Evaluate empirical behavior prediction at its evidence level

**Execution:** Ordinary model for baseline fitting/plots; strong model for split,
uncertainty and scientific-claim review. **Depends on:** PA-03B data and PA-04's
solver/evidence accounting. **Deliverable:** a reproducible selective predictor,
evaluation report and qualified conclusion, including a negative conclusion.

## Minimum context

- PA-03A schema, PA-03B data/split manifests, PA-04 benchmark report.
- [Paper outline](../../paper/PARAMETER_SPACE_PAPER_OUTLINE.md).
- `spatial_fourbar_solver/behavior.py` and the current evidence taxonomy.

## Start with one well-defined target

Choose a behavior observable supported by the solved data: for example a
designated-axis range on a verified returned component, a numerical winding
class under explicit return conditions, or another measured component behavior.
State the geometry, task, component and evidence scope in the label definition.
Do not call all of these "dexterous" or convert failed discovery to infeasibility.

Source-generated children already carry a valid assembly witness, so assembly
existence is generally a uniformly positive target in this dataset. Do not report
a useful feasibility classifier from that bank alone. A separate feasibility
experiment would require independently justified negative specimens; construction
errors and failed numerical discovery cannot provide those negatives.

Use a transparent nearest-neighbor baseline first. Keep unknown/unresolved labels
in the dataset and report their fraction. Supervised fitting may use sufficiently
resolved records, but test reporting must show both predictive performance on the
reference-resolved subset and the unresolved fraction of all attempted cases.

## Evaluation design

1. Split by parent geometry, with all symmetry copies, task points and related
   leaves grouped. If the scientific claim is transfer to new architectures,
   add a separate architecture holdout; do not infer it from within-family splits.
2. Fit feature scales, neighbor count and abstention thresholds only on training
   and calibration sets. Freeze these choices before final evaluation. Preserve
   the original SF4 held-out set and its distinct acceptance obligations.
3. Abstain outside the supported geometry domain, for incompatible roles, large
   neighbor distance, disagreeing neighbors, low reference quality, or transition
   ambiguity. A high vote fraction is not a certificate.
4. Report coverage versus error as abstention varies, class-wise confusion,
   errors near transitions, and the composition of unresolved/abstained cases.
   Use group-level uncertainty estimates where appropriate; nearby leaves are
   not independent samples for confidence calculations.
5. Evaluate analytical controls separately: the planar oracle has exact labels;
   the spatial numerical bank generally does not have certified global labels.
   Do not mix their evidence levels into one accuracy number.

## Required claims table

For each output, record one of: analytical identity, independently checked witness,
local numerical trace, numerically supported component behavior, globally
validated/certified specimen result, empirical predictive result, or unresolved.
Only use the stronger categories when their validators and artifacts exist.

Finite held-out accuracy describes performance on the declared distribution. It
does not establish an exact parameter-region boundary or a universal Grashof-like
law. Recovering a parent workspace additionally requires the existing verified
mechanism-to-parent coverage/compatibility map; this packet does not supply it.

## Acceptance checks

- Re-running the frozen pipeline reproduces splits, fitted settings and metrics.
- A sibling-leaf/symmetry leakage control is rejected by the split validator.
- Unknown outcomes never become negative training labels implicitly.
- Calibration and evaluation identities are separate and inspectable.
- Unsupported queries abstain and can request a direct solver evaluation.
- The report states evidence level, geometry/task domain, reference limitations,
  all-case denominators and practical utility. A failed classifier is a valid
  outcome and triggers a diagnosis of descriptor, labels or sample support.

## Copy-paste task

```text
Implement PA-05 with a transparent nearest-neighbor baseline, group-disjoint
splits, calibration-only threshold choice, and explicit abstention. Choose one
behavior label whose evidence is actually available. Preserve unknowns and report
all attempted cases. Compare planar exact controls separately from spatial numerical
references. Return reproducible metrics and a claims table; do not promote empirical
prediction to a spatial theorem or parent-workspace reconstruction.
```
