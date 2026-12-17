# Ten-arm pointing workspace atlas

Open [the gallery](index.html) in a current browser. It is self-contained within the Pointing Laboratory directory and works offline, including mesh downloads. The [comparison PDF](plates/comparison.pdf) contains both five-case plates and the ten central Cartesian sections. The same views are available as [plate 1](plates/plate-1.png), [plate 2](plates/plate-2.png), and [cross sections](plates/cross-sections.png).

The default comparison uses one orthographic camera and one physical scale. Unlink the cameras to inspect a case without moving the others. The analytical readouts apply to both displayed mesh routes. The analytical cut faces show the exposed radial intervals. The sampled route shows the actual marching-cubes surface with an open display cut. WebGL 2 is required for the sampled display. The exact route shows case 09 as an isolated origin and a radius-1.5 spherical surface. Its volume is zero. Both the analytical and sampled full-pointing sets for case 07 are empty.

Each preset uses a verified source FK pose. The gallery accepts an explicit target and requested direction from the laboratory, and preparing a new radius is an explicit query change. Use **Open in lab** to transfer the ordered lengths, target and direction, including infeasible requests. The amber dot and arrow in the workspace and arm panels identify the query. The central Cartesian section displays its physical radius along the horizontal axis. The robot hardware distinguishes the five joints of the original intersecting-axis model. The dashed segment is virtual ground.

## Reproduction

Generate the source mesh, mask, and validation files with the atlas exporter documented in the [laboratory notes](../README.md). Pass that output directory to the payload packer. Then open the gallery or use the focused browser check to regenerate the captures and print file.

```sh
cd docs/paper/interactive/pointing_lab/workspace_atlas
python pack_gallery.py /path/to/mesh-export gallery_data.js
node check_gallery.cjs /path/to/plate-export
```

The browser check uses Playwright with Chromium. Set `PA_POINTING_PLAYWRIGHT` to the installed Playwright module and `PA_POINTING_CHROME` to a Chromium executable when using a system browser. The documented gallery source version includes the shared exact interval code, production-source FK, renderer, and frozen controls. The source identity embedded in `gallery_data.js` is the SHA-256 of the exported atlas metadata.

The offline payload keeps the case/query metadata and compressed vertex/index data. It packs sampled binary-isosurface vertices onto the half-step lattice after verifying each exported coordinate against a (10^{-6}) length-unit tolerance. The index stream preserves face order and winding. The inline export reconstructs complete OBJ boundaries with separate material groups and an explicit OBJ point for the lower-dimensional origin. The review bundle carries the original full-precision files. Gallery exports retain the material filename `workspace.mtl`. Analytical exports use the common sphere template scaled at the exact radii. Sampled exports contain only positive-volume boundaries.

The static plates report across-assembly existence for the unrestricted structured 5R pointing task on S². The central sections and mesh topology follow the exact radial result. The meshes discretize the geometry for inspection. Numerical recovery from source-derived mechanism leaves remains a separate research step.
