# Work 02G.3 · Arm 02 boundary follow-up

This work starts from verified 02G.2 commit
`c9719c1900a5fbffc39cb4061fdc1cd30c74589a`. It targets two independent
questions on the same ordered arm with different physical stop profiles.

| Work item | Physical question | Verification |
| --- | --- | --- |
| Arm 02 Typical90 rear seam | Do the new serialized full-pointing meshes recover the material on the two reflected registered edges? | Replay the physical event brackets and edge cuts separately. Compare the three levels and independently read all 118 registered edges in both formats. |
| `G-02-160-150-150` | How many continuous full-pointing components exist under these Narrow yaw and elbow stops and 160°/150°/150° shoulder and wrist stops? | Recheck the whole-profile inequalities, their closed contacts, and the signed point controls. See [the derivation](ARM02_MIXED_TOPOLOGY.md). |

The Typical90 construction splits shared interior cap edges near the rear
equator and projects each inserted point to the relevant physical sphere.
The original patch boundary is preserved. An independent reader checks the
exact vertical-line cap equation and the inherited physical section chart.
The serialized roots are measurements of triangles. The stage retains
its whole-solid hold independently of the registered edge result.

The topology proof concerns a continuous physical set. It does not use the
Typical90 meshes or count mesh shells as physical components. It does not
calculate the exact height at which each negative-sheet fiber ends.

## Replay

Use the project's Python environment. Set `PREVIOUS` to the verified
02G.2 handoff directory and `KIT` to the original extracted 02G.2 kit.
The kit is also present under `kit/` in the checksummed 02G.2
reproducibility archive. Use a new destination outside the source, previous
run, and kit trees.

```sh
export PYTHONPATH="$PWD/src:$PWD/scripts"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python scripts/uru_02g3.py --previous "$PREVIOUS" --kit "$KIT" --output "$OUT"
python scripts/uru_02g3.py --previous "$PREVIOUS" --kit "$KIT" --output "$OUT" --verify
URU02G2_TEST_RUN="$PREVIOUS" URU02G2_TEST_KIT="$KIT" \
  python -m pytest -p no:cacheprovider -o addopts= -q tests/test_uru_02g2*.py tests/test_uru_02g3*.py
```

`--stage BASE` runs only the old behavior. The two new stages may be
run separately. `--resume` reopens written receipts before continuing.
The input source, kit and read-only 02G.2 stage packets are pinned in the
manifest. The 02G.3 meshes are generated outside Git.

The subsequent analytical integration and its replay commands are in [INTEGRATION.md](INTEGRATION.md).
