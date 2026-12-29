# Full-pose numerical replay for 06Z

The base replay uses the frozen KUKA source card and the same exact center or sphere-surface tip, inward heading and 30° roll registration as the paired pilot. It measures a separate bounded full-frame numerical optimizer on one representative per grade pair, tool offset, task and voxel stratum. The selected case, heading and roll use the original frozen order. The packet keeps the population of each selected group visible. This replay is an adaptation of a seeded inverse-kinematics comparison.

Each request gets seven ordered starts. One uses zero joint coordinates, three come from the nearest frames in a fixed 128-draw forward bank, and three are legal uniform draws from the registered physical request ID. The bank contains only independently generated joint configurations and their forward poses. The optimizer receives only the desired full pose and the seven geometry-generated starts.

Bounded trust-region least squares uses the ordered MDH model, the tip residual divided by link-plus-tool length, and all nine entries of the rotation difference divided by √2. Its analytical Jacobian differentiates the position and frame columns about each world joint line. Every start has a cap of 80 function evaluations. The receipt saves the initial and final ordered joints, separately checked travel contacts, termination code, evaluations, iterations and residuals.

A second implementation based on space screws measures each recovered pose. A numerical witness requires the original closed stops, tip error at most 10⁻⁸ mm and normalized rotation-matrix difference at most 10⁻¹⁰. A missed bounded search is OPEN. The geometry controls include an incorrect initial roll with the same tip and pointing direction, literal simultaneous joint endpoints, and a tip beyond the link sum. The last one keeps analytically separate exclusion and search-miss evidence.

From the 06Z worktree, `pilot` refers to the sealed pilot folder and `replay` to a fresh local folder.

```sh
PYTHONPATH=src python scripts/pointing_06z_pose_replay.py build --pilot "$pilot" --output "$replay"
PYTHONPATH=src python scripts/pointing_06z_pose_replay.py verify --pilot "$pilot" --output "$replay"
PYTHONPATH=src python -m pytest -q tests/test_pointing_06z_pose_ik.py
```

The cold reader reconstructs the original representative roster, reads the actual serialized joints, checks strict FK, and repeats every bounded initialization. The resulting measurements apply to their registered pose bins.
