# PA-03A — Choose a sufficient restricted spatial descriptor

**Execution:** Strong reasoning model for design and independent review; bounded
session. **Depends on:** PA-01A/B and planar conventions. **Deliverable:** a
versioned UURU geometry/output contract and invariance fixtures, before a large
dataset is generated.

## Implemented contract

`parameter_atlas/uuru.py` implements separately versioned geometry, witness
query, features, and metric. The frozen source payload and SF4 standalone JSON
are the reconstructible authorities. The query nominates one source witness
under a stated continuation protocol. Source FK and the virtual leaf orientation
agree on the tool pointing map into S².

The domain is the ideal U-shoulder/R-elbow/U-wrist 5R with \(L_1=1\) m,
\(L_2/L_1\) in {0.68, 0.74, 0.80, 0.86, 0.92, 0.98}, and tool offset ratio in
{0.14, 0.18, 0.20, 0.24}. Each target is the FK image of one of four frozen
configurations. Freeze its source witness's `lambda` in the configured chart
with greatest `abs(sin(beta))`, subject to a 0.05 chart margin. Parent groups
use the two intrinsic ratios and are assigned before generation or fitting.

The 67 entries contain four directed within-body transforms (12 translations
and 36 rotation-matrix entries), 3 tool-local pointing entries, and 8 sine/cosine
pairs for the leaf angle and seven source witness angles. Within-body transforms
remove body frame and common world placement. The projected neighboring
attachment direction fixes the arbitrary elbow-frame roll, with the adjacent
U frame as a fallback. The directed elbow axis remains part of the geometry.
Divide translation by SF4's positive mean attachment separation.

The pilot's versioned fixed-lambda source map assigns standalone axis A to
the beta increment and axis B to alpha. Its physical increments reverse sign
and traversal order to match the source chain. The v2 admission requires
unrestricted full-turn revolute periods.

The metric uses equal-weight RMS blocks for translation, SO(3) rotation,
pointing geodesic, and periodic distance, with angles divided by pi. Family,
observation axes, ground, joint roles, chart and output protocol are hard
partitions. Coordinate zero is anchored at the source witness and can change
with another witness. Component correspondence requires separate evidence.
See the [independent review and pilot receipt](PA_REVIEW_AND_PILOT_RECEIPT.md).

## Minimum context

- [Parameter-space formulation](../../theory/PARAMETER_SPACE_WORKSPACE_FORMULATION.md), spatial sections.
- `spatial_fourbar_solver/models.py`, `source_uuru.py`, and `constraints.py`.
- `spatial_experiments/l5_behavior_atlas/models.py`, `uuru_geometry.py`, and `exporter.py`.
- [R3C-A0](../R3C_A0_BEHAVIOR_ATLAS_CONTRACT.md) and [R3C-A1](../R3C_A1_MANIPULATOR_TO_MECHANISM_EXPORTER.md).

Paths beginning with module names above are under `src/grashof_workspace/`.
Inspect current schemas rather than inventing another incompatible geometry form.

## Scope and decisions

Choose **ordered UURU** with explicit ground, designated U, axis A/B, and physical
joint conventions. Start with actual source-derived specimens that round-trip
through the existing exporter/standalone adapter. Joint limits are absent in this
research domain. The source 5R task is pointing on `S^2`.

Freeze a bounded parent/design range and the allowed task and leaf parameters.
Keep the map `theta=Phi(M,p,lambda)` explicit. Do not sample an arbitrary box of
spatial lengths and imply it represents geometries the manipulator generates.

Preserve a lossless geometry payload alongside any retrieval feature vector:

- ordered joint types, connectivity, ground and observation roles;
- relative attachment positions divided by a stated positive characteristic
  length, plus the original scale;
- relative attachment rotations/axis directions and U-axis ordering;
- fixed unrestricted joint-domain declaration;
- the output frame/map and parameterization convention;
- provenance identifying parent geometry, target position, leaf parameter, and
  any unresolved component identity.

Define the characteristic length explicitly, with a nondegeneracy check. Remove
rigid-world-frame gauge by a documented frame construction; provide a fallback or
explicit rejection for its degenerate cases. Treat reflection/chirality, role
permutations, axis reversal, and ground changes as separate transformations.
Do not silently quotient a transformation unless it preserves the output task
and its coordinate mapping has been verified.

Translations can be scale-normalized; twist/separation angles cannot be divided
by a common length scale or normalized to sum one. If using `sin/cos` for periodic
features or quaternions for rotations, address their representation equivalences.
The stored full payload remains authoritative if compact feature sufficiency is
not yet proved. Descriptor closeness alone does not establish a shared component.

## Output/evidence record

Prefer records with separate fields for assembly feasibility, sampled component
identity/scope, singular or unresolved events, designated-axis image/range/winding,
pointing image where its map exists, continuation quality, and evidence level.
Use `unknown` or `unresolved` explicitly. A sampled angular range is not automatically
a complete component range; one leaf's pointing curve is not a complete 5R sphere.

The 5R fixed-position set is generically two-dimensional at regular points; a
regular sliced UURU child has a one-dimensional local configuration set. Record
rank and singularity status instead of inferring that dimension from the family
word at degenerate geometries. Any future parent reconstruction must account
for the family parameter, leaf coverage, overlap, and component correspondence.
This descriptor packet does not solve those coverage obligations.

## Acceptance checks / design receipt

1. Full geometry round trip reproduces closure and output on valid configurations.
2. Common rigid transformations and positive uniform scaling preserve the declared
   intrinsic descriptor and appropriately transformed output.
3. Role changes that alter behavior remain distinguishable. Equivalent angular
   representations do not create artificial nearest-neighbor discontinuities.
4. Demonstrate why four link lengths fail to determine the spatial geometry; retain
   at least one pair differing in axis/attachment geometry as a negative control.
5. State each intentionally removed gauge, remaining dimension/feature count,
   admissible domain, and unresolved mathematical question. Do not advertise a
   minimal descriptor or global sufficiency theorem without proof.
6. Specify train/calibration/test grouping by parent geometry and all symmetry
   relatives before fitting any metric. Existing SF4 held-out cases are not a
   tuning set for this new program.

Write the contract and small fixture/validation implementation. A strong reviewer
should check the transformation/output logic, then hand the explicit schema to
an ordinary implementation model. This is a technical checkpoint, not a reason
to ask the user to approve routine code.

## Copy-paste task

```text
Implement the bounded descriptor-contract task PA-03A. Start with source-generated
ordered UURU and unrestricted joints, preserving the existing source provenance.
Define a lossless payload, normalized retrieval representation, output map, gauge
rules, and evidence vocabulary. Verify round-trip and invariance controls. Explain
remaining insufficiency rather than forcing a small feature vector. Do not run a
large campaign, infer parent completeness, or start a generic 6R study.
```
