# PA-02B Stage 1 receipt

The three static paper figures are indexed with captions in the
[storyboard](../PARAMETER_SPACE_FIGURE_STORYBOARD.md#5-static-paper-panels).
Each has an SVG, a one-page PDF at 7.2-inch width, and a 450 dpi PNG.
The [renderer](make_parameter_space_concept_figure.py) calls PA-02A for
classifications, chart coordinates, and the fixed-arm trajectory. The
[example JSON](parameter_space_concept.json) records the states, source hashes,
pose data, and numerical checks.

- **Planar tests** passed all 62 cases in the atlas, planar 3R, and four-bar suites.
- **Kinematics** checked all four displayed poses and the plotted wrist arcs
  against the existing solver. A 721-heading grid per state also checked the
  excluded arcs. At \(r=1.9\) m, \(\phi=0\) solved and \(\phi=\pi\) was rejected.
  The largest observed FK target residual across the checked arcs was
  \(1.2\times10^{-15}\) m rounded up.
- **Paper proofs** were rendered from all three final PDFs with Poppler at
  150 dpi and inspected for panel identity, labels, contrast, and scale.
  A second build produced byte-identical SVG, PDF, PNG, and JSON exports.
- **Repository checks** passed Ruff lint and formatting and the local
  Markdown-link check.

Stage 1 ends with the static exports. The interaction and animation stages
remain staged.
