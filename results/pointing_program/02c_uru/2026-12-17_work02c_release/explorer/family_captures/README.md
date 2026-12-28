# Offline pointing and articulation companions

These captures use the same interactive controls as the offline V2 lab.
The [capture manifest](manifest.json) records the browser build, geometry,
target, section results, dimensions, frame counts and SHA-256 for each
artifact. The original Family A assets remain in the
[original capture guide](../README.md#saved-replay).

| Family | Two directed sections | Isolated five-joint FK | Printable pointing slide |
| --- | --- | --- | --- |
| B · R–U–U | [GIF](B-plane-comparison.gif) | [GIF](B-articulated-joint-demo.gif) | [PDF](B-pointing-slide.pdf) |
| C · U–U–R | [GIF](C-plane-comparison.gif) | [GIF](C-articulated-joint-demo.gif) | [PDF](C-pointing-slide.pdf) |
| D · S–R–R | [GIF](D-plane-comparison.gif) | [GIF](D-articulated-joint-demo.gif) | [PDF](D-pointing-slide.pdf) |

Each section GIF holds the selected arm and Cartesian target fixed.
It sweeps the directed angle twice, once per plane. The sphere is partial
at that target in both views. B and D switch from λ = 0° to λ = 90°.
Their first sections cover 229.249° and 240.780° respectively, and their
second sections cover 360°. C switches from λ = 90° to the
target-aligned meridian at λ ≈ 2.543°. The first section has a certified
lower coverage bound of 115° and a conservative upper bound of 360°,
with infeasible direct samples. The aligned meridian is exactly full.
The PDF shows the second section at β = 60°.

The direction sweep evaluates each heading independently. The separate
articulation GIF exercises R1 through R5 one at a time with the actual
source FK and the two synchronized render styles. Its displayed tool
point follows that source motion. These assets use zero continuation runs.

The section GIFs have 64 frames at 965 × 702 pixels. The articulation GIFs
have 60 frames at 965 × 614 pixels, with 12 samples for each of the five
physical revolutes. Both GIFs use 120 ms per frame. Each PDF is one
landscape letter page, 792 × 612 points.

## Reproduction

From the repository root, use local Playwright, Chrome and the project
Python environment. Set `PA_POINTING_PLAYWRIGHT` to the installed
Playwright module and `PA_POINTING_CHROME` to the local Chrome executable
when the defaults are unavailable.

```sh
lab=docs/paper/interactive/pointing_lab
out=$(mktemp -d)
node "$lab/capture_family_companions.cjs" "$lab" "$out/raw"
PYTHONPATH=src python -B scripts/verify_pointing_family_browser.py "$out/raw/browser-poses.json"
python -B "$lab/encode_family_companions.py" "$out/raw" "$out/companions"
```

The recorded run independently checked 372 browser poses against Python FK.
The maximum residuals were 5.55e−16 in position, 3.14e−16 in the unit
direction vector and 3.33e−16 in link length. Browser and platform versions
can change rendering and PDF metadata.
