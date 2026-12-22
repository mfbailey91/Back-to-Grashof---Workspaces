# 02F.2A native Lab study

The opt-in Lab and Workspace Atlas share `uru.02f2a.study.v1`. The file
format is described in `configs/uru_02f2a/study.schema.json`. The 02F.2 study
format remains accepted. A link carries the same physical and display
fields in its `study` query. The link can be opened without prior local
storage or a previous comparison click.

- `input` carries the three ordered link lengths, exact target, authored
  joint domains, calibration, and length unit. Decimal and rational
  strings retain their literal values. Each domain is free, a closed
  interval, or an ordered list of closed components. An explicit
  `heading: null` clears the selected direction.
- `reference` binds the comparison to a separate physical geometry and
  profile. The initial profile becomes the automatic reference. The
  reference button explicitly replaces it. Both are carried through
  navigation and rechecked on the current physical lattice.
- `view` carries the axis, offset, sample resolution, optional common
  half-span, layer, section or volume setting, clip and camera. These
  fields do not change a point identity.
- `identities` records the authored and physical request keys, calculation
  and full-pointing keys, and the selected ray key when one exists. An
  exact ray uses rational ratios divided by the square root of the
  recorded squared norm. The camera display vector may be rounded.
- `selection` identifies one checked witness. Selection is restored only
  if that witness belongs to the current request and checked result.
  `grid` separately identifies the current and reference calculations.
  Half-open completion ranges describe the centers checked when saved.

Saved calculation, witness, receipt and completion fields are assertions
to compare with new readback. The Lab and Gallery ask the local service or
the checked replay store for the exact inputs before displaying proofs.
Missing or truncated rows remain visibly unresolved. A malformed physical
request needs correction before it can be evaluated.

The experiment's **Edit joint limits** link reaches its native editor.
The comparison link uses the native Gallery's sampled sections, retaining
the complete current study there and back. Historical mesh routes retain
their existing controls and authored inputs.

## Reproduction

Run the native Lab service from this checkout, then run the browser check
against its loopback origin. Use the verified 02F.2 kit reference folder for
the expected W indices, and use a fresh browser output directory.

```sh
node scripts/check_uru_02f2a_study.cjs "$origin" "$new_output" \
  "$parent/evidence/kit-reference"
node scripts/check_uru_02f2_s6.cjs "$origin" "$gallery_output"
```

The first check saves the automatic reference edit, the explicit reference
edit, the 36 frozen loss indices, clean import and Gallery replay CSVs,
and the byte-identical undo files. It also exercises a calibrated alternate
witness, a stale grid or point identity, a missing reference and a truncated
chunk. The original archived gallery check and original browser evidence
remain scoped to the prior release.
