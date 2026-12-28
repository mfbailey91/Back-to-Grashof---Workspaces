# Starting tree verification · December 16, 2026

The setup was rehearsed in a separate temporary checkout at c48dfd9ef38c2e7bb345f313b107a472b17e2d2a on a disposable research/uru-02b-rehearsal branch. The intended production branch remains available.

| Check | Observed result |
|---|---|
| Source manifest and staged patch | Verified 403 corrective paths and 17 patched paths |
| Fresh installation into a clean checkout with a space in the path | Passed |
| Targeted Python suite | 403 passed |
| Work 01A–05 review | 25 of 25 diagnostic groups passed |
| Work 02 JavaScript limits check | Passed |
| Fresh mesh export | All 34 OBJ files and associated data matched the reviewed export byte for byte |
| Historical failure reproduction | Exact match with reference/probes.json |
| Regular wrist-pair reduction | 4,096 of 4,096 source poses recovered modulo turns, maximum position error 6.01e−15 or smaller |

These are pre-sprint controls. The historical failures are present by design in this baseline. The regular-pose experiment supplies the wrist angles and tests the inverse equations. It does not establish completeness over continuous wrist intervals. The browser checks and implementation of the new sprint remain future work.

Run the commands in section 0 of CURSOR_WORK_02B.md to recreate the baseline on this Mac. Keep the existing corrective worktree available. The kit contains its file hashes and a separate Work 02 patch.
