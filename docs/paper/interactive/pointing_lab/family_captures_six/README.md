# F and G offline pointing and articulation companions

The [capture manifest](manifest.json) records the offline Chromium build,
capture source and artifact SHA-256 values, pose count, physical lengths,
targets, section angles, and section classifications.

| Family | Directed section comparison | Isolated five-joint FK | Printable pointing slide |
| --- | --- | --- | --- |
| F · R–S–R | [GIF](F-plane-comparison.gif) | [GIF](F-articulated-joint-demo.gif) | [PDF](F-pointing-slide.pdf) |
| G · R–R–S | [GIF](G-plane-comparison.gif) | [GIF](G-articulated-joint-demo.gif) | [PDF](G-pointing-slide.pdf) |

For each GIF the selected arm lengths and Cartesian target stay fixed
during the two pointing sweeps. At the F partial control, the λ = 0°
section covers 229.249° and the λ = 90° section covers 360°. At G's
singular section control, the λ = 0° section covers the entire meridian
and the sphere remains PARTIAL. The λ = 90° section contains exactly the
two polar contacts at β = 0° and 180°, with zero arc measure. The G PDF
shows that second section at the north-pole contact.

The isolated articulation captures exercise the physical R1 through R5
joints and follow source FK. The nominated G regular lengths are used for
this articulation. The measured frozen children are available separately
in the lab's trace controls. Capture used zero continuation jobs.

Each section GIF contains 64 frames at 965 × 702 pixels. Each articulation
GIF contains 60 frames at 965 × 614 pixels, with 12 frames per physical
revolute. Both GIF variants use 120 ms per frame. The PDFs each use one
landscape letter page, 792 × 612 points. The original B–D captures remain
in [their separate artifact directory](../family_captures/README.md).

## Reproduction

Set `PA_POINTING_PLAYWRIGHT` and `PA_POINTING_CHROME` for the local
Playwright package and Chromium executable if needed. Then run from the
repository root:

```sh
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
node "$lab/capture_family_companions.cjs" "$lab" "$out/raw" FG
PYTHONPATH=src python -B scripts/verify_pointing_family_browser.py "$out/raw/browser-poses.json" --families F G
python -B "$lab/encode_family_companions.py" "$out/raw" "$out/companions"
```

The recorded verification checked 248 rendered browser poses against Python
FK. Maximum residuals were 2.48e−16 in position, 2.29e−16 in unit direction,
and 3.33e−16 in physical link length. Browser and platform versions can
change image rendering and printable PDF metadata.
