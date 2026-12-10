# Parameter-space visual selection

The linked Stage 2 demonstration uses these two displays alongside the arm and
physical workspace. The [static paper set](PARAMETER_SPACE_FIGURE_STORYBOARD.md#5-static-paper-panels)
retains its own 3D contrast atlas and slice.

1. **2D slice through the arm path.** Intersect the canonical contrast atlas with
   the plane containing the fixed-arm line and chart origin. This makes the
   region containing the current point easier to read. The horizontal scale is
   the dimensionless path parameter \(t=r/(l_1+l_2+l_3+r)\). For an equal-link arm
   the line passes through the origin, so select the slice using a fixed auxiliary
   direction.
2. **Assemblable ratios: a square bipyramid.** Display the canonical PA-02A
   contrast coordinates via \(A=(v+w)/2,\ B=(v-w)/2,\ C=u\). The inverse is
   \(u=C,\ v=A+B,\ w=A-B\). The strict assemblable interior is
   \(2\max(|A|,|B|)+|C|<1\). The boundary includes collinear assemblies and
   zero-length limits. Tint each face for its adjacent interior sector and
   emphasize the two task-complete portions of the example arm’s path.

The transform preserves the full three-dimensional chart. Both atlas markers,
the solved arm, and the workspace target use the same state.
