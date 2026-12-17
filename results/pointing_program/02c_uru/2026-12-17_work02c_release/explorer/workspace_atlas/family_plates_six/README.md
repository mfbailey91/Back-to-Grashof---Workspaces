# Family F and G workspace plates

The offline [Family F gallery](../families.html?family=F) and
[Family G gallery](../families.html?family=G) show ten fixed-length examples
each. Each row uses one common physical scale for the source arm and its
position workspace. Select an example to vary the target, inspect the
meridional section, switch the workspace view, or download geometry
and query provenance.

| Family | First five queries | Next five queries | Meridional sections | Print comparison |
| --- | --- | --- | --- | --- |
| F · R–S–R | [Plate 1](F-plate-1.png) | [Plate 2](F-plate-2.png) | [Sections](F-cross-sections.png) | [Three-page PDF](F-comparison.pdf) |
| G · R–R–S | [Plate 1](G-plate-1.png) | [Plate 2](G-plate-2.png) | [Sections](G-cross-sections.png) | [Three-page PDF](G-comparison.pdf) |

F uses the common B/F finite-extrema workspace predicate and poses the
independent R–S–R source chain. G separates ordinary position reachability
from the exact full-pointing strata. No teal full-pointing volume belongs
to G. The exceptional cases show the origin as a point and the zero-tool
wrist set as a surface. The hull and meridional raster of the ordinary
position set are display approximations to the direct distance criterion.
[Workspace and mesh conventions](../FAMILY_MESHES.md)

The [asset manifest](assets.json) records the offline Chromium build,
source and artifact SHA-256 values, PNG dimensions, and PDF page counts.
The first two PNGs are 2000 × 2868. The section PNG is 2000 × 1126.
The preserved A–D assets have separate paths and manifests.

To regenerate or verify from the repository root, provide local Playwright
and a Chromium executable via `PA_POINTING_PLAYWRIGHT` and
`PA_POINTING_CHROME` if needed:

```sh
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
node "$lab/workspace_atlas/capture_family_plates.cjs" "$out" FG
node "$lab/check_extended_family_gallery.cjs" "$out/smoke"
```

The gallery test checks the checked-in assets, both offline routes, all 20
catalog decisions, lower-dimensional OBJ exports, page controls, and links
to the live F/G lab.
