# Pointing workspace mesh exports

The ten frozen cases use the unrestricted intersecting-axis shoulder-U / elbow-R / wrist-U 5R control. The ordered physical lengths are `a,b,c`. The fourth normalized radius comes from the virtual ground `rho = ||p||`. These are workspaces for an **S² pointing task** at the tool point across admissible assemblies. The renders place the shoulder at the Cartesian origin and use a common arbitrary length unit.

## Reproduce and check

From the repository root with the project Python environment and Node on PATH:

```sh
lab=docs/paper/interactive/pointing_lab
python -m pip install -r "$lab/workspace_atlas/mesh-requirements.txt"
python "$lab/workspace_atlas/build_meshes.py" --output /tmp/pointing-mesh-exports
python "$lab/workspace_atlas/check_mesh_exports.py" /tmp/pointing-mesh-exports
```

Use `--node /absolute/path/to/node` if needed. Specify an empty or new output directory. To export edited geometry, use `--lengths A B C --step H` with a physical step `H`. The custom grid is symmetric about the shoulder, pads beyond the arm extent by at least one step, and is capped at 161 samples per axis. For example, `--lengths 1.0 0.8 0.3 --step 0.08` produces full-pointing intervals `[0,0.1] ∪ [0.5,1.5]`. The browser mesh previews have their own display resolution.

The production [PointingMath](../pointing_math.js) routines supply normalized membership, exact decimal atlas-line intersections, and the FK reference poses. The generator compares the intersections with the unchanged [frozen controls](../workspace_cases.json) and independent rational wrist-shell arithmetic. It compares Cartesian masks with the separate wrist-shell membership computation.

Each frozen arm uses an 81³ Cartesian grid from −3.2 to 3.2 on each axis, step 0.08. The `closed_membership` NPZ arrays retain all closed memberships as flags in x/y/z order, with bits 0 and 1 for reachable and full pointing. The grid resolves volume boundaries with Lewiner marching cubes at level 0.5, without degenerate triangles. Interval metadata excludes isolated lower-dimensional members from solid occupancy before extraction. The mesh is approximate and its volume is measured from triangles.

The `atlas_boundary` OBJ/MTL exports tessellate analytical boundary radii with a level-4 icosphere. Inner cavities have inward-facing winding. Combined files group both layers and preserve material assignments. The isolated sphere and origin in case 09 have explicit OBJ groups and dimensional metadata. An empty full-pointing record contains no vertices or faces. All exported volume boundaries are complete surfaces. Cutaways are rendered views and include display clipping only.

## Fresh qualification

The [case metadata](mesh_atlas_data.json) records lengths, analytical intervals and volumes, component dimensions, the common grid, and the FK pose from the original fixture joint angles. The [validation record](mesh_validation.json) includes the source hashes, tool versions, bounds, windings, watertightness, surface component counts, and timing. The independent grid comparison uses 64 double-precision epsilons times the characteristic length. Exact analytical and frozen interval endpoints were compared with the same scale-aware tolerance, with singleton status checked separately.

- All ten frozen geometries agreed with independent shell arithmetic. On the ten 81³ grids, both normalized membership decisions matched the independent oracle at all 5,314,410 positions.
- All positive-volume baseline boundary meshes were watertight with consistent winding and the expected sequence of outward and cavity surfaces. The boundary tessellations underestimated analytical positive volumes by 0.2161%. The largest sampled full-pointing relative error at baseline was 15.36% in case 08.
- Case 07 has no full-pointing membership. For case 09, each sampled grid contains one full-pointing member at the origin but no solid occupancy. The analytical record keeps the isolated origin and the radius-1.5 sphere. The sphere encloses a region, while the represented full-pointing set has zero volume.
- The export checker read the written OBJ bytes and verified indices, groups, analytical radii, winding signs, material assignments, and represented volume. It checked all 50 OBJ and ten NPZ records against the manifest. It also checked the five OBJ records and mask for the edited V3 default example above.

| Full-pointing volume error | 41³ | 81³ | 161³ |
| --- | ---: | ---: | ---: |
| 03, central ball plus shell | +0.718% | −0.255% | −0.0485% |
| 08, small central ball | −45.0% | +15.36% | −3.58% |
| 09, origin plus isolated sphere | Zero solid occupancy | Zero solid occupancy | Zero solid occupancy |

The mesh build took 4.19 seconds on an Apple M4 Max with 36 GiB RAM and macOS 15.7.9. Baseline normalized classification including Node startup took 0.394 seconds across all ten arms, marching-cubes extraction 0.148 seconds, and OBJ writing 1.103 seconds. These timings cover the mesh build and diagnostics. Gallery rendering is a separate check. This export ran zero research correction, discovery, or continuation jobs.
