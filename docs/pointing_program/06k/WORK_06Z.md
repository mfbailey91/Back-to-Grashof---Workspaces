# 06Z · Matched KUKA sphere and center pilot

## Source and protocol identity

The 2007 paper's Justin-arm examples and the 2011 dissertation's
KUKA model have separate identities. The pilot uses the admitted KUKA
Table B.2 and Equation B.5 geometry. The DLR terminal-frame hold
prevents a direct Justin reproduction. The pilot adopts the sphere
and roll aggregation from the dissertation's §4.2, Equations
4.14–4.31, and the reference discretization examined in §4.3.
Algorithm 4.1 samples joint configurations and uses them to select
voxels and seed IK. This pilot uses a geometry-only stratified voxel
roster and independently implemented inverse methods. Published
pose-prediction accuracy from Table 4.4 belongs to a separate test.
[Zacharias 2011](https://mediatum.ub.tum.de/doc/1004822/1004822.pdf#page=51)
[Zacharias, Borst and Hirzinger 2007](https://elib.dlr.de/51226/)

The grid centers use shoulder-frame 50 mm integer coordinates.
Each cell uses a 25 mm sphere, 200 Saff–Kuijlaars spiral headings
and 12 rolls at 30° increments. The deterministic roll frame chooses
the projection of +Z for x, uses +X at either pole, and sets y=d×x.
The spiral rays are registered as nearby exact rational unit vectors
by a 42-bit stereographic representation. Pole identity and the
physical roll seam are explicit. These implementation choices
have a known replay and are recorded as adaptations.
[Saff and Kuijlaars 1997](https://doi.org/10.1007/BF03024331)

For center $g$ the surface point is $p=g-25d$ and the wrist is
$g-(c+25)d$. Consequently the surface experiment at c=118 mm uses
the same wrist centers as an inline 143 mm tool at the center.
At c=40 mm the equivalent center tool is 65 mm, past the 06K.2
threshold. The two tasks share direction and roll phase and still
have distinct pose request identities.

## Estimates and proof boundaries

A bin has a witnessed full pose, a verified physical exclusion, or
OPEN. $D^-$ is the proportion of headings with at least one
witnessed roll, and $D^+$ includes headings with at least one
unresolved roll. $D_o^-$ and $D_o^+$ count the corresponding bins
on the same 2400-bin denominator. Each actual witness carries all
seven physical joint angles. Numerical pose search misses remain
OPEN. A direction exclusion may exclude every roll after independent
all-elbow readback. A valid upstream pose makes a 340° legal terminal
arc and covers at least eleven of twelve equally spaced roll bins;
the geometric phase and source FK decide the actual bins.

A second analytic pose search uses separate circle candidates and
signed inverse formulas. Its search budget and actual roll poses
are recorded. The matched pilot additionally replays named
disagreements using bounded full-pose numerical IK. Failed starts
and their termination are retained. Directional discrimination,
pose search differences and surface displacement have separate
comparisons with identical denominators where applicable.

Continuous angular bounds use admitted analytic claims. A sampled
full heading score is a finite observation. The bootstrap clusters
by voxel and describes variation within the design strata. It
does not propagate missed-search uncertainty or infer an unsampled
workspace. The million-draw historical campaign and the separate
prediction experiment remain outside the pilot.
